"""Tests for E1: F4 media validation/mux fix, F3 diagnostics, and F1 selective resume/repair."""
from __future__ import annotations

import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest
import torch

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def _make_test_mp4(path: Path, *, frames: int = 25, fps: int = 25, with_audio: bool = True, audio_dur: float | None = None, color: str = "red") -> Path:
    dur = frames / float(fps)
    a_dur = dur if audio_dur is None else audio_dur
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s=128x96:r={fps}:d={dur}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-t", str(a_dur)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if with_audio:
        cmd += ["-c:a", "aac"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)
    return path


def test_combine_and_concatenate_preserves_73_frames_when_source_audio_dur_nonzero(tmp_path):
    from shared.utils.audio_video import save_video, combine_and_concatenate_video_with_audio_tracks
    from services.media_publication import validate_media_contract

    tensor = torch.linspace(-1.0, 1.0, 73).view(1, 73, 1, 1).expand(3, 73, 128, 192).clone()
    raw_mp4 = tmp_path / "raw73.mp4"
    save_video(tensor, str(raw_mp4), fps=25)

    wav = tmp_path / "audio_285.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "2.85", str(wav)],
        check=True,
    )
    muxed = tmp_path / "muxed73.mp4"
    combine_and_concatenate_video_with_audio_tracks(
        str(muxed), str(raw_mp4), [], [str(wav)], 0.04, 48000, new_audio_from_start=True
    )

    receipt = validate_media_contract(
        muxed,
        profile="exact_export",
        expected_frames=73,
        expected_fps=25.0,
        require_audio=True,
        receipt_path=tmp_path / "muxed73.validation.json",
    )
    assert receipt["passed"] is True
    assert receipt["measured"]["video"]["decoded_frames"] == 73
    assert receipt["measured"]["video"]["duration"] == pytest.approx(2.92, abs=0.04)
    assert (tmp_path / "muxed73.validation.json").is_file()


def test_validate_media_contract_rejects_av_drift_and_quarantines_preserving_approved(tmp_path):
    from services.media_publication import MediaValidationError, publish_video, validation_receipt_path

    approved = tmp_path / "take.mp4"
    _make_test_mp4(approved, frames=25, fps=25, with_audio=True, audio_dur=1.0)
    approved_bytes = approved.read_bytes()

    # Audio is 2.5s while video is 1.0s -> 1.5s A/V drift exceeds multiclip 0.25s limit
    def bad_writer(tmp_file: str) -> bool:
        _make_test_mp4(Path(tmp_file), frames=25, fps=25, with_audio=True, audio_dur=2.5)
        return True

    receipt_file = validation_receipt_path(approved)
    with pytest.raises(MediaValidationError) as exc_info:
        publish_video(
            approved,
            bad_writer,
            profile="multiclip",
            expected_frames=25,
            expected_fps=25.0,
            require_audio=True,
            receipt_path=receipt_file,
            keep_failed=True,
        )

    assert "drift" in str(exc_info.value).lower()
    assert approved.read_bytes() == approved_bytes
    assert exc_info.value.quarantined_path
    assert Path(exc_info.value.quarantined_path).is_file()
    saved_receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
    assert saved_receipt["passed"] is False
    assert saved_receipt["status"] == "failed"


def test_error_diagnostics_distinguishes_cuda_vs_ram_oom_and_scrubs_secrets():
    from services.error_diagnostics import build_error_diagnostic

    fake_tok = "hf_" + "secretToken1234567890"
    cuda_diag = build_error_diagnostic(
        RuntimeError(f"CUDA out of memory. Tried to allocate 512 MiB with {fake_tok}"),
        phase="video_gen",
        clip_index=1,
        job_id="job-123",
        pipeline_id="pipe-1",
        oom_info={"is_oom": True, "current_coefficient": 0.8, "suggested_coefficient": 0.7, "message": "oom"},
    )
    assert cuda_diag["category"] == "cuda_oom"
    assert cuda_diag["clip_index"] == 1
    assert cuda_diag["job_id"] == "job-123"
    assert cuda_diag["phase"] == "video_gen"
    assert cuda_diag["recoverable"] is True
    assert fake_tok not in cuda_diag["cause"]
    assert fake_tok not in cuda_diag["technical_details"]
    assert any(a["id"] == "lower_vram_coefficient" for a in cuda_diag["actions"])

    ram_diag = build_error_diagnostic(
        RuntimeError(
            "CUDA error: out of memory host RAM exhausted, reduce perc_reserved_mem_max; "
            "Authorization: Bearer super_secret_token_value_999"
        ),
        phase="video_gen",
        job_id="job-456",
        pipeline_id="pipe-2",
        oom_info={"is_oom": True, "current_coefficient": 0.8, "suggested_coefficient": 0.7, "message": "ram"},
    )
    assert ram_diag["category"] == "ram_oom"
    assert "super_secret_token" not in ram_diag["cause"]
    assert not any(a["id"] == "lower_vram_coefficient" for a in ram_diag["actions"])
    assert any(a["id"] == "adjust_ram_profile" for a in ram_diag["actions"])


def test_director_dependency_invalidation_preview_and_crashed_diagnostic(tmp_path):
    from services import director_pipeline as dp

    pid = "e1preview1"
    pipe_dir = tmp_path / "proj" / ".director" / pid
    pipe_dir.mkdir(parents=True)
    img0 = pipe_dir / "c0.png"
    img1 = pipe_dir / "c1.png"
    img0.write_bytes(b"img0")
    img1.write_bytes(b"img1")
    vid0 = _make_test_mp4(pipe_dir / "c0.mp4", frames=25, fps=25)
    vid1 = _make_test_mp4(pipe_dir / "c1.mp4", frames=25, fps=25)

    state = {
        "version": dp.PIPELINE_STATE_VERSION,
        "pipeline_id": pid,
        "status": "running",  # simulates worker died before completion
        "phase": "generating_video",
        "shot_image_policy": "generate",
        "video_model": "ltx2_22B_distilled_1_1",
        "review_approvals": {"review_prompts": "dig1"},
        "clips": [
            {
                "index": 0,
                "planned_clip": {"duration_frames": 25},
                "image_prompt": "shot 1",
                "video_prompt": "action 1",
                "start_image_filename": img0.name,
                "video_filename": vid0.name,
                "video_stale": False,
                "_director_continuity_group": "room",
            },
            {
                "index": 1,
                "planned_clip": {"duration_frames": 25},
                "image_prompt": "shot 2",
                "video_prompt": "action 2",
                "image_source": "previous",
                "start_image_filename": img1.name,
                "video_filename": vid1.name,
                "video_stale": False,
                "_director_continuity_group": "room",
            },
        ],
        "_params_snapshot": {
            "pipeline_type": "short_film_story",
            "seamless": False,
            "image_model": "flux2_klein_9b",
            "video_model": "ltx2_22B_distilled_1_1",
        },
    }
    state_file = pipe_dir / f"{dp._PIPELINE_FILE_PREFIX}{pid}.json"
    state_file.write_text(json.dumps(state), encoding="utf-8")

    # Interrupted status surfaced with recoverable interrupted error_info
    status = dp.get_pipeline_status(pid, str(tmp_path))
    assert status is not None
    assert status["status"] == "failed"
    assert status["error_info"]["category"] == "interrupted"
    assert status["error_info"]["recoverable"] is True

    # Editing clip 0 prompt invalidates clip 0 and notifies continuity-linked clip 1
    upd = dp.update_clip_inputs(str(tmp_path), pid, 0, video_prompt="updated action 1")
    assert upd["video_stale"] is True
    assert 1 in upd["continuity_affected"]

    preview = dp.preview_pipeline_repair(str(tmp_path), pid)
    assert preview["reused_images"] == [0, 1]
    assert preview["reused_reviews"] == ["review_prompts"]
    assert 0 in preview["video_indices"]
    assert 1 in preview["video_indices"]
    assert 1 in preview["continuity_affected"]
    assert preview["should_rejoin"] is True
    assert preview["stale_reasons"]["0"] == "prompt_changed"


def test_selective_resume_reuses_valid_clip_and_repairs_only_missing(tmp_path, monkeypatch):
    from services import director_pipeline as dp

    pid = "e1resume1"
    pipe_dir = tmp_path / "proj" / ".director" / pid
    pipe_dir.mkdir(parents=True)
    img0 = pipe_dir / "c0.png"
    img1 = pipe_dir / "c1.png"
    img0.write_bytes(b"img0")
    img1.write_bytes(b"img1")
    vid0 = _make_test_mp4(pipe_dir / "c0.mp4", frames=25, fps=25)
    master = pipe_dir / "joined.mp4"

    state = {
        "version": dp.PIPELINE_STATE_VERSION,
        "pipeline_id": pid,
        "status": "failed",
        "phase": "generating_video",
        "error": "CUDA out of memory",
        "shot_image_policy": "generate",
        "video_model": "ltx2_22B_distilled_1_1",
        "clips": [
            {
                "index": 0,
                "planned_clip": {"duration_frames": 25, "duration_sec": 1.0},
                "image_prompt": "p0",
                "video_prompt": "v0",
                "start_image_filename": img0.name,
                "video_filename": vid0.name,
                "video_stale": False,
            },
            {
                "index": 1,
                "planned_clip": {"duration_frames": 25, "duration_sec": 1.0},
                "image_prompt": "p1",
                "video_prompt": "v1",
                "start_image_filename": img1.name,
                "video_filename": None,  # missing after crash on clip 2
                "video_stale": False,
            },
        ],
        "output_files": [vid0.name],
        "_params_snapshot": {
            "pipeline_type": "short_film_story",
            "scene_description": "Two shot story",
            "seamless": False,
            "auto_mode": True,
            "image_model": "flux2_klein_9b",
            "video_model": "ltx2_22B_distilled_1_1",
            "video_execution_profile": {"fps": 25, "normalized_resolution": "128x96"},
            "video_params": {"resolution": "128x96"},
        },
    }
    state_file = pipe_dir / f"{dp._PIPELINE_FILE_PREFIX}{pid}.json"
    state_file.write_text(json.dumps(state), encoding="utf-8")

    # Stub external runtime dependencies in director_pipeline for isolated unit execution
    monkeypatch.setattr(dp, "validate_director_inputs", lambda *a, **k: None)
    monkeypatch.setattr(dp, "_validate_director_models", lambda *a, **k: None)
    monkeypatch.setattr(dp, "_wait_for_gpu", lambda *a, **k: True)
    monkeypatch.setattr(dp, "_validate_saved_profile_for_current_hardware", lambda *a, **k: None)
    monkeypatch.setattr(dp, "validate_director_execution_frames", lambda *a, **k: None)
    monkeypatch.setattr(
        dp,
        "_saved_director_video_execution_profile",
        lambda *a, **k: {"fps": 25, "normalized_resolution": "128x96"},
    )

    class FakeWgp:
        save_path = str(tmp_path)
        server_config = {"vram_safety_coefficient": 0.80}
        @staticmethod
        def get_model_def(_name):
            return {"fps": 25, "frames_minimum": 17, "frames_steps": 8}

    monkeypatch.setattr(dp, "_wgp", FakeWgp)

    reran_indices: list[int] = []
    def fake_rerun_video(out_dir_arg, pid_arg, idx):
        reran_indices.append(idx)
        vid1 = _make_test_mp4(pipe_dir / "c1.mp4", frames=25, fps=25)
        return {"filename": vid1.name, "clip_index": idx, "validation": {"passed": True, "status": "passed"}}

    def fake_rejoin(out_dir_arg, pid_arg, **kwargs):
        _make_test_mp4(master, frames=50, fps=25)
        return {"filename": master.name, "validation": {"passed": True, "status": "passed"}}

    monkeypatch.setattr(dp, "_rerun_clip_video_impl", fake_rerun_video)
    monkeypatch.setattr(dp, "_rejoin_clips_impl", fake_rejoin)

    # Clear in-memory state cleanly
    with dp._pipeline_lock:
        dp._pipelines.pop(pid, None)
        dp._pipeline_threads.pop(pid, None)

    ok, msg = dp.resume_pipeline(pid, str(tmp_path))
    assert ok is True
    assert msg == "resumed"

    # Wait for background worker thread to finish
    for _ in range(100):
        st = dp.get_pipeline_status(pid, str(tmp_path))
        if st and st.get("status") in ("completed", "failed"):
            break
        time.sleep(0.05)

    final_st = dp.get_pipeline_status(pid, str(tmp_path))
    assert final_st is not None
    assert final_st["status"] == "completed"
    # Clip 0 was already valid and MUST NOT be re-rendered! Only clip 1!
    assert reran_indices == [1]
    assert final_st["output_files"][0] == vid0.name
    assert final_st["master_validation"]["passed"] is True


def _saved_join_project(tmp_path, monkeypatch, *, fps=25, frames=25, profile=None):
    import launch
    from services import director_pipeline as dp

    monkeypatch.setattr(dp, "_wgp", launch.wgp)
    pid = "saved-join"
    clips = []
    for index, color in enumerate(("red", "blue")):
        video = _make_test_mp4(
            tmp_path / f"clip{index}.mp4", fps=fps, frames=frames,
            with_audio=False, color=color,
        )
        clips.append({
            "video_filename": video.name,
            "planned_clip": {"duration_frames": frames},
        })
    state = {
        "pipeline_id": pid, "version": dp.PIPELINE_STATE_VERSION,
        "shot_image_policy": dp.SHOT_IMAGE_PROMPT_ONLY,
        "status": "completed", "clips": clips,
        "output_files": [clip["video_filename"] for clip in clips],
    }
    if profile == "saved":
        state["video_execution_profile"] = {"fps": fps}
    if profile == "snapshot":
        state["_params_snapshot"] = {"_director_video_execution_profile": {"fps": fps}}
    state_file = tmp_path / f"{dp._PIPELINE_FILE_PREFIX}{pid}.json"
    state_file.write_text(json.dumps(state))
    return dp, pid, state_file


@pytest.mark.parametrize("fps", [24, 25, 30])
@pytest.mark.parametrize("profile", [None, "saved", "snapshot"])
def test_rejoin_uses_saved_or_probed_fps(tmp_path, monkeypatch, fps, profile):
    dp, pid, _ = _saved_join_project(tmp_path, monkeypatch, fps=fps, frames=6 * fps, profile=profile)

    result = dp.rejoin_clips(str(tmp_path), pid)

    assert result["validation"]["frames"] == 12 * fps
    assert result["validation"]["duration_sec"] == pytest.approx(12.0)


def test_rejoining_twice_keeps_both_masters_and_missing_audio_preserves_them(tmp_path, monkeypatch):
    dp, pid, state_file = _saved_join_project(tmp_path, monkeypatch)
    monkeypatch.setattr(dp.time, "strftime", lambda *_: "2026-11-25-00h00m00s")
    first = dp.rejoin_clips(str(tmp_path), pid)["filename"]
    first_hash = hashlib.sha256((tmp_path / first).read_bytes()).hexdigest()
    state = json.loads(state_file.read_text())
    changed = _make_test_mp4(tmp_path / "replacement.mp4", with_audio=False, color="green")
    state["clips"][1]["video_filename"] = changed.name
    state_file.write_text(json.dumps(state))

    second = dp.rejoin_clips(str(tmp_path), pid)["filename"]
    assert second != first
    second_hash = hashlib.sha256((tmp_path / second).read_bytes()).hexdigest()
    assert first_hash != second_hash
    state = json.loads(state_file.read_text())
    assert state["output_files"][-2:] == [first, second]
    state["_params_snapshot"] = {"audio_path": str(tmp_path / "missing.wav")}
    state_file.write_text(json.dumps(state))
    with pytest.raises(ValueError, match="source soundtrack is missing"):
        dp.rejoin_clips(str(tmp_path), pid)
    assert hashlib.sha256((tmp_path / first).read_bytes()).hexdigest() == first_hash
    assert hashlib.sha256((tmp_path / second).read_bytes()).hexdigest() == second_hash


def test_rejoin_preserves_the_full_22_scene_soundtrack(tmp_path, monkeypatch):
    from services.e0_baseline import MUSICAL_22_SCENE_BOUNDARIES, validate_musical_22_scene_reference

    dp, pid, state_file = _saved_join_project(tmp_path, monkeypatch, profile="saved")
    assert validate_musical_22_scene_reference()["passed"]
    track = tmp_path / "track.wav"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi",
        "-i", "sine=frequency=220:sample_rate=24000:duration=255", str(track),
    ], check=True)
    clips = []
    for index, (start, end) in enumerate(zip(MUSICAL_22_SCENE_BOUNDARIES, MUSICAL_22_SCENE_BOUNDARIES[1:])):
        frames = (end - start) * 25
        video = _make_test_mp4(tmp_path / f"musical-{index:02}.mp4", frames=frames, with_audio=False)
        clips.append({"video_filename": video.name, "planned_clip": {"start": start, "end": end, "duration_frames": frames}})
    state = json.loads(state_file.read_text())
    state.update(clips=clips, output_files=[], _params_snapshot={"audio_path": track.name})
    state_file.write_text(json.dumps(state))

    result = dp.rejoin_clips(str(tmp_path), pid)

    assert result["validation"]["frames"] == 6375
    assert result["validation"]["duration_sec"] == pytest.approx(255, abs=0.04)
    assert result["validation"]["audio_duration_sec"] == pytest.approx(255, abs=0.05)
    assert result["validation"]["av_drift_sec"] <= 0.05


def test_locked_musical_master_preserves_all_22_scene_cuts(tmp_path, monkeypatch):
    from app.services.reference_acceptance import file_hash
    from scripts.check_musical_master import check_master
    from services.director.clip_schedule import anchored_clip_frame_schedule, covering_clip_frame_schedule
    from services.e0_baseline import MUSICAL_22_SCENE_BOUNDARIES

    dp, pid, state_file = _saved_join_project(tmp_path, monkeypatch, profile="saved")
    soundtrack = tmp_path / "music.wav"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
        "sine=frequency=220:sample_rate=24000:duration=255", str(soundtrack),
    ], check=True)
    plans = []
    for scene, (start, end) in enumerate(zip(MUSICAL_22_SCENE_BOUNDARIES, MUSICAL_22_SCENE_BOUNDARIES[1:]), start=1):
        edges = [start + (end - start) * idx / 4 for idx in range(5)]
        plans.extend({"scene_index": scene, "start": a, "end": b} for a, b in zip(edges, edges[1:]))
    target_frames = anchored_clip_frame_schedule(plans, 25)
    native_frames = covering_clip_frame_schedule(target_frames, 9, 8)
    assert sum(native_frames) > sum(target_frames) == 6375
    clips = []
    for idx, (plan, frames) in enumerate(zip(plans, native_frames)):
        clip = _make_test_mp4(
            tmp_path / f"window-{idx:02}.mp4", frames=frames, with_audio=False,
            color="red" if idx // 4 % 2 == 0 else "blue",
        )
        clips.append({"video_filename": clip.name, "planned_clip": {**plan, "duration_frames": frames}})
    state = json.loads(state_file.read_text())
    state.update(clips=clips, output_files=[], _params_snapshot={
        "audio_path": soundtrack.name, "lock_scene_timing": True,
    })
    state_file.write_text(json.dumps(state))

    result = dp.rejoin_clips(str(tmp_path), pid)

    assert result["validation"]["frames"] == 6375
    assert result["validation"]["duration_sec"] == pytest.approx(255, abs=0.01)
    assert result["validation"]["audio_duration_sec"] == pytest.approx(255, abs=0.01)
    pixels = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(tmp_path / result["filename"]),
        "-an", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-",
    ])
    is_red = [red > blue for red, _, blue in zip(pixels[::3], pixels[1::3], pixels[2::3])]
    assert len(is_red) == 6375
    assert [i for i in range(1, len(is_red)) if is_red[i] != is_red[i-1]] == [
        start * 25 for start in MUSICAL_22_SCENE_BOUNDARIES[1:-1]
    ]
    receipt = tmp_path / "gpu-fixture.json"
    receipt.write_text(json.dumps({
        "validation_mode": "full", "source_commit": "synthetic-fixture",
        "source_spans_seconds": [[plan["start"], plan["end"]] for plan in plans],
        "master_sha256": file_hash(tmp_path / result["filename"]),
    }))
    report = check_master(state_file, receipt, tmp_path / "cut-sheets")
    assert report["frames_match_source_takes"]
    assert len(report["cuts"]) == 87
    assert report["cuts_requiring_visual_confirmation"] == []
    assert any(not cut["distinguishable_from_opposite_side"] for cut in report["cuts"])
    sheet_frames = [frame for sheet in report["contact_sheets"] for frame in sheet["rows"]]
    assert sheet_frames == [start * 25 for start in MUSICAL_22_SCENE_BOUNDARIES[1:-1]]


def test_multiclip_join_bounds_external_audio_at_a_late_track_offset(tmp_path):
    import launch
    from services.media_publication import probe_media_metrics

    clips = [
        _make_test_mp4(tmp_path / "first.mp4", frames=73, with_audio=True),
        _make_test_mp4(tmp_path / "second.mp4", frames=81, with_audio=True, color="blue"),
    ]
    soundtrack = tmp_path / "soundtrack.wav"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
        "sine=frequency=330:sample_rate=24000:duration=255", str(soundtrack),
    ], check=True)
    master = tmp_path / "result_multiclip.mp4"

    assert launch.wgp.concatenate_multi_clip_videos(
        clips, master, soundtrack, audio_start_sec=124,
        expected_frames=154, expected_fps=25, require_audio=True, raise_on_error=True,
    )

    metrics = probe_media_metrics(master)
    assert metrics["video"]["decoded_frames"] == 154
    assert metrics["video"]["duration"] == pytest.approx(6.16, abs=0.01)
    assert metrics["audio"]["duration"] == pytest.approx(6.16, abs=0.01)


def test_failed_master_assembly_keeps_validated_takes_for_resume(tmp_path, monkeypatch):
    from services import model_lifecycle

    dp, pid, state_file = _saved_join_project(tmp_path, monkeypatch, profile="saved")
    original = json.loads(state_file.read_text())
    takes = original["output_files"]
    monkeypatch.setattr(dp, "validate_director_inputs", lambda params: None)
    monkeypatch.setattr(dp, "_director_effective_shot_image_policy", lambda params: dp.SHOT_IMAGE_PROMPT_ONLY)
    monkeypatch.setattr(dp, "_wait_for_gpu", lambda pipeline_id: True)
    monkeypatch.setattr(dp, "_run_video_generation", lambda *args, **kwargs: takes)
    monkeypatch.setattr(model_lifecycle, "prepare_for_stage", lambda *args, **kwargs: None)
    monkeypatch.setattr(model_lifecycle, "flush_torch_cuda", lambda: None)
    monkeypatch.setitem(dp._pipelines, pid, {
        "id": pid,
        "status": "running",
        "out_dir": str(tmp_path),
        "clip_plans": [{"video_prompt": "first"}, {"video_prompt": "second"}],
        "_planned_clips": [clip["planned_clip"] for clip in original["clips"]],
        "params": {
            "pipeline_type": "short_film_story", "seamless": False, "auto_mode": True,
            "_director_video_execution_profile": {"fps": 25},
        },
    })

    dp._run_pipeline(pid, resume=True)

    saved = json.loads(state_file.read_text())
    assert saved["status"] == "failed"
    assert "joined master was not published" in saved["error"]
    assert saved["master_validation"] is None and saved["master_stale"]
    assert saved["output_files"] == takes
    assert [clip["video_filename"] for clip in saved["clips"]] == takes
    assert all(clip["media_validation"]["passed"] for clip in saved["clips"])


def test_repair_cancelled_while_encoding_leaves_approved_master(tmp_path, monkeypatch):
    dp, pid, state_file = _saved_join_project(tmp_path, monkeypatch)
    approved = dp.rejoin_clips(str(tmp_path), pid)["filename"]
    approved_hash = hashlib.sha256((tmp_path / approved).read_bytes()).hexdigest()
    encode = dp._wgp._concatenate_multi_clip_videos_unpublished
    encoded, release = threading.Event(), threading.Event()

    def pause_after_encode(*args, **kwargs):
        result = encode(*args, **kwargs)
        encoded.set()
        assert release.wait(timeout=10)
        return result

    monkeypatch.setattr(dp._wgp, "_concatenate_multi_clip_videos_unpublished", pause_after_encode)
    repair = dp.start_pipeline_repair(str(tmp_path), pid)["repair"]
    worker = dp._pipeline_repairs[pid]["thread"]
    try:
        assert encoded.wait(timeout=10)
        duplicate = dp.start_pipeline_repair(str(tmp_path), pid)["repair"]
        assert duplicate["operation_id"] == repair["operation_id"]
        assert dp.cancel_pipeline_repair(str(tmp_path), pid)["status"] == "cancelling"
    finally:
        release.set()
        worker.join(timeout=10)
    assert not worker.is_alive()
    state = json.loads(state_file.read_text())
    assert state["repair"]["status"] == "cancelled"
    assert state["repair"]["result_filename"] is None
    assert [path.name for path in tmp_path.glob("*_rejoin_multiclip.mp4")] == [approved]
    assert hashlib.sha256((tmp_path / approved).read_bytes()).hexdigest() == approved_hash


def test_repair_recovers_published_master_after_interruption(tmp_path, monkeypatch):
    dp, pid, state_file = _saved_join_project(tmp_path, monkeypatch)
    write_state = dp._write_pipeline_json_unlocked
    saved = dp.load_pipeline_state(str(tmp_path), pid)
    originals = list(saved["output_files"])

    def interrupt_recording_master(path, state):
        if state["output_files"] != originals:
            raise OSError("simulated interruption before checkpoint")
        write_state(path, state)

    monkeypatch.setattr(dp, "_write_pipeline_json_unlocked", interrupt_recording_master)
    dp.start_pipeline_repair(str(tmp_path), pid)

    def wait_for_repair():
        with dp._pipeline_lock:
            control = dp._pipeline_repairs.get(pid)
        if control:
            control["thread"].join(timeout=10)
            assert not control["thread"].is_alive()
        return json.loads(state_file.read_text())

    failed = wait_for_repair()
    candidate = failed["repair"]["master_candidate"]["filename"]
    assert failed["repair"]["status"] == "failed"
    assert failed["output_files"] == originals
    published_hash = hashlib.sha256((tmp_path / candidate).read_bytes()).hexdigest()
    # A process killed at the same point leaves the last active checkpoint.
    failed["repair"]["status"] = "running"
    state_file.write_text(json.dumps(failed))
    assert dp.load_pipeline_state(str(tmp_path), pid)["repair"]["status"] == "interrupted"
    monkeypatch.setattr(dp, "_write_pipeline_json_unlocked", write_state)

    def duplicate_encode(*_args, **_kwargs):
        pytest.fail("Restart attempted to re-encode the already published master")

    monkeypatch.setattr(dp._wgp, "concatenate_multi_clip_videos", duplicate_encode)
    dp.start_pipeline_repair(str(tmp_path), pid)
    completed = wait_for_repair()
    assert completed["repair"]["status"] == "completed"
    assert completed["repair"]["result_filename"] == candidate
    assert completed["output_files"] == originals + [candidate]
    assert hashlib.sha256((tmp_path / candidate).read_bytes()).hexdigest() == published_hash
