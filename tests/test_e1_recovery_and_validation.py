"""Tests for E1: F4 media validation/mux fix, F3 diagnostics, and F1 selective resume/repair."""
from __future__ import annotations

import json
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


def _make_test_mp4(path: Path, *, frames: int = 25, fps: int = 25, with_audio: bool = True, audio_dur: float | None = None) -> Path:
    dur = frames / float(fps)
    a_dur = dur if audio_dur is None else audio_dur
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=red:s=128x96:r={fps}:d={dur}",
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

    def fake_rejoin(out_dir_arg, pid_arg):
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
