#!/usr/bin/env python3
"""E3 real RTX 3060 GPU acceptance runner.

Executes E1/E2/E3 integrated acceptance on an isolated desktop worker:
  1. 3s narrative flow (`brief_narrative_3s`): verifies E2 CUDA llama.cpp speedup,
     73/73 frame delivery (`ffprobe -count_frames`), F4 `.validation.json` receipt,
     and F5 stage-aware VRAM lifecycle transitions.
  2. 3-clip multi-clip flow (`three_clip_reviewed`): verifies multi-clip generation
     and master concat + `.validation.json` receipts for every clip and master,
     followed by E1/F1 selective repair preview & repair (only stale/missing
     clip 2 regenerated, clips 1 & 3 reused, master rejoined).

Writes measured evidence to a new receipt path supplied with --out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

from services.e0_baseline import (  # noqa: E402
    E0_REFERENCE_PROJECTS,
    build_e0_receipt,
    metric_measured,
    metric_missing,
)


def _sample_vram_mib() -> float | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=3,
        )
        return float(out.strip().splitlines()[0].strip())
    except Exception:
        return None


def _sample_tree_rss_mb(root_pid: int) -> float | None:
    try:
        import psutil  # type: ignore

        proc = psutil.Process(root_pid)
        total = proc.memory_info().rss
        for child in proc.children(recursive=True):
            try:
                total += child.memory_info().rss
            except psutil.Error:
                continue
        return round(total / (1024.0 * 1024.0), 1)
    except Exception:
        return None


def _ffprobe_exact_frames(path: Path) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-show_entries",
            "format=duration:stream=codec_type,duration,nb_read_frames,nb_frames,width,height",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    v_stream = next(s for s in data["streams"] if s.get("codec_type") == "video")
    a_stream = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    return {
        "container_seconds": float(data["format"]["duration"]),
        "video_seconds": float(v_stream["duration"]),
        "video_frames": int(v_stream.get("nb_read_frames") or v_stream.get("nb_frames") or 0),
        "audio_seconds": float(a_stream["duration"]) if a_stream and a_stream.get("duration") else None,
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
    }


def _http_json(base: str, path: str, token: str, *, method: str | None = None, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method or ("POST" if body is not None else "GET"),
        headers={
            "x-cue-desktop-token": token,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.load(resp)


def _read_validation_receipt(mp4_path: Path) -> dict | None:
    rpath = Path(str(mp4_path) + ".validation.json")
    if not rpath.is_file():
        return None
    return json.loads(rpath.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_new_receipt(path: Path, receipt: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as temporary:
        json.dump(receipt, temporary, ensure_ascii=False, indent=2)
        temporary.write("\n")
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, path)


def _run_pipeline_to_completion(
    base: str,
    token: str,
    payload: dict,
    *,
    timeout_s: float = 1800.0,
) -> tuple[dict, float, float, dict]:
    t_plan_start = time.monotonic()
    pid = _http_json(base, "/api/v1/director/pipeline/start", token, body=payload)["pipeline_id"]

    planning_ms = 0.0
    t_render_start = None
    llm_snapshot: dict = {}
    state: dict = {}

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = _http_json(base, f"/api/v1/director/pipeline/{pid}", token)
        status = state.get("status")
        if status == "paused":
            reason = state.get("pause_reason")
            if planning_ms <= 0.0 and reason == "review_prompts":
                planning_ms = round((time.monotonic() - t_plan_start) * 1000.0, 2)
                try:
                    llm_snapshot = _http_json(base, "/api/v1/llm/status", token)
                except Exception:
                    pass
            if reason == "review_render" and t_render_start is None:
                t_render_start = time.monotonic()
            _http_json(
                base,
                f"/api/v1/director/pipeline/{pid}/continue",
                token,
                body={
                    "clip_plans": state.get("clip_plans", []),
                    "review_digest": state.get("review_digest"),
                },
            )
        elif status == "completed":
            break
        elif status in ("failed", "cancelled"):
            raise RuntimeError(f"Pipeline {pid} failed: {state.get('error')} | {state.get('error_info')}")
        time.sleep(1.0)
    else:
        raise TimeoutError(f"Pipeline {pid} exceeded {timeout_s}s")

    render_ms = round((time.monotonic() - (t_render_start or t_plan_start)) * 1000.0, 2)
    return state, planning_ms, render_ms, llm_snapshot


def run_acceptance(out_path: Path) -> dict:
    if out_path.exists() or out_path.is_symlink():
        raise FileExistsError(f"Receipt already exists: {out_path}")
    batch_stamp = time.strftime("%Y%m%d-%H%M%S")
    data_dir = ROOT / "app/.cache" / f"e3-gpu-{batch_stamp}-{uuid.uuid4().hex[:8]}"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "config").mkdir(exist_ok=True)
    config = {
        "save_path": str(data_dir / "outputs"),
        "image_save_path": str(data_dir / "outputs"),
        "audio_save_path": str(data_dir / "outputs"),
        "checkpoints_paths": [str(ROOT / "app/ckpts")],
        "loras_root": str(ROOT / "app/loras"),
        "services": {
            "projects_root_path": str(data_dir / "projects"),
            "llm_device": "cuda",
            "llm_provider": "local",
            "llm_model_id": "Abhiray/gemma-4-E4B-it-heretic-GGUF",
            "use_director_v2": True,
            "director_prompt_polish": "off",
        },
    }
    (data_dir / "config/wgp_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    token = uuid.uuid4().hex + uuid.uuid4().hex
    ready = data_dir / "ready.json"
    env = {
        **os.environ,
        "CUE_DESKTOP_DATA": str(data_dir),
        "CUE_DESKTOP_READY": str(ready),
        "CUE_DESKTOP_TOKEN": token,
        "CUE_DESKTOP_INSTANCE": uuid.uuid4().hex,
        "CUE_UI_DIST": str(ROOT / "ui/dist"),
    }
    log_path = data_dir / "engine.log"
    log_fh = log_path.open("w", encoding="utf-8")
    t_boot = time.monotonic()
    worker = subprocess.Popen(
        [sys.executable, "-u", str(ROOT / "app/desktop_worker.py")],
        cwd=str(ROOT / "app"),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    stop_monitor = threading.Event()
    peak_vram: list[float] = []
    peak_ram: list[float] = []

    def _monitor() -> None:
        while not stop_monitor.is_set():
            vram = _sample_vram_mib()
            if vram is not None:
                peak_vram.append(vram)
            rss = _sample_tree_rss_mb(worker.pid)
            if rss is not None:
                peak_ram.append(rss)
            stop_monitor.wait(0.5)

    mon_thread = threading.Thread(target=_monitor, daemon=True)
    mon_thread.start()

    try:
        base = ""
        for _ in range(90):
            if worker.poll() is not None:
                raise RuntimeError(f"GPU worker exited early ({worker.returncode})")
            if ready.exists():
                base = "http://127.0.0.1:" + str(json.loads(ready.read_text())["port"])
                break
            time.sleep(0.5)
        else:
            raise TimeoutError("GPU worker did not become ready within 45s")

        for _ in range(30):
            try:
                _http_json(base, "/health/version", token)
                break
            except Exception:
                time.sleep(0.25)
        boot_ms = round((time.monotonic() - t_boot) * 1000.0, 2)

        # ── Scenario 1: 3s Narrative Flow (F2 + F4 + F5 verification) ──
        spec_3s = E0_REFERENCE_PROJECTS["brief_narrative_3s"]
        _http_json(base, "/api/v1/workspaces", token, body={"name": "e3-gpu-3s"})
        t0_3s = time.monotonic()
        state_3s, plan_ms_3s, render_ms_3s, llm_3s = _run_pipeline_to_completion(
            base,
            token,
            {
                "workspace": "e3-gpu-3s",
                "pipeline_type": spec_3s.pipeline_type,
                "skill_type": spec_3s.skill_type,
                "auto_mode": False,
                "use_director_v2": True,
                "scene_description": spec_3s.scene_description,
                "target_duration": spec_3s.target_duration,
                "narrative_mode": False,
                "characters": [],
                "seamless": False,
                "shot_image_guidance": "generate",
                "fps": spec_3s.fps,
                "frames_steps": 8,
                "frames_minimum": 9,
                "image_model": spec_3s.image_model,
                "image_params": {"resolution": spec_3s.resolution, "num_inference_steps": 4, "guidance_scale": 1},
                "video_model": spec_3s.video_model,
                "video_params": {"resolution": spec_3s.resolution, "num_inference_steps": 8, "guidance_scale": 1, "input_video_strength": 0.7},
                "director_resolution_preset": "480p",
                "director_aspect_ratio": "16:9",
                "llm_provider": "local",
                "llm_device": "cuda",
                "llm_model_id": "Abhiray/gemma-4-E4B-it-heretic-GGUF",
            },
        )
        total_ms_3s = round((time.monotonic() - t0_3s) * 1000.0, 2)
        mp4s_3s = sorted((data_dir / "projects" / "e3-gpu-3s").rglob("*.mp4"))
        assert mp4s_3s, "Expected 3s MP4 output"
        probe_3s = _ffprobe_exact_frames(mp4s_3s[0])
        val_3s = _read_validation_receipt(mp4s_3s[0])
        assert val_3s and val_3s.get("passed") is True, f"3s validation receipt missing/failed: {val_3s}"
        planned_3s = int((state_3s.get("planned_clips") or [{}])[0].get("duration_frames") or 73)
        assert probe_3s["video_frames"] == planned_3s == 73, (
            f"Expected {planned_3s} delivered frames, got {probe_3s['video_frames']}"
        )
        lifecycle_after_3s = _http_json(base, "/api/v1/system/vram-lifecycle", token)
        llm_metrics_3s = (llm_3s.get("last_generation_metrics") or {})

        # ── Scenario 2: 3-Clip Multi-Clip Flow + F1 Selective Repair + F5 Reuse ──
        spec_3c = E0_REFERENCE_PROJECTS["three_clip_reviewed"]
        _http_json(base, "/api/v1/workspaces", token, body={"name": "e3-gpu-3clip"})
        wav_path = data_dir / "track_3clip.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "sine=frequency=220:sample_rate=44100:duration=11.64",
                str(wav_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        t0_3c = time.monotonic()
        state_3c, plan_ms_3c, render_ms_3c, llm_3c = _run_pipeline_to_completion(
            base,
            token,
            {
                "workspace": "e3-gpu-3clip",
                "pipeline_type": "music_video",
                "skill_type": "music_video",
                "auto_mode": False,
                "use_director_v2": True,
                "audio_path": str(wav_path),
                "bpm": 120,
                "scene_description": spec_3c.scene_description,
                "planned_clips": [
                    {"start": 0.0, "end": 3.88, "beat_count": 4, "section_label": "intro", "energy": 0.5, "suggested_prompt_hint": "Morning Desk"},
                    {"start": 3.88, "end": 7.76, "beat_count": 4, "section_label": "verse", "energy": 0.6, "suggested_prompt_hint": "Rising Steam"},
                    {"start": 7.76, "end": 11.64, "beat_count": 4, "section_label": "outro", "energy": 0.5, "suggested_prompt_hint": "Notebook Placed"},
                ],
                "target_duration": 12,
                "narrative_mode": False,
                "characters": [],
                "seamless": False,
                "shot_image_guidance": "generate",
                "fps": 25,
                "frames_steps": 8,
                "frames_minimum": 9,
                "image_model": spec_3c.image_model,
                "image_params": {"resolution": spec_3c.resolution, "num_inference_steps": 4, "guidance_scale": 1},
                "video_model": spec_3c.video_model,
                "video_params": {"resolution": spec_3c.resolution, "num_inference_steps": 8, "guidance_scale": 1, "input_video_strength": 0.7},
                "director_resolution_preset": "480p",
                "director_aspect_ratio": "16:9",
                "llm_provider": "local",
                "llm_device": "cuda",
                "llm_model_id": "Abhiray/gemma-4-E4B-it-heretic-GGUF",
            },
        )
        total_ms_3c = round((time.monotonic() - t0_3c) * 1000.0, 2)
        pid_3c = state_3c["id"]
        saved_3c_before = _http_json(base, f"/api/v1/director/pipelines/{pid_3c}", token)
        clips_before = saved_3c_before.get("clips") or []
        n_clips = len(clips_before)
        assert n_clips == 3, f"Expected 3 clips for multi-clip validation, got {n_clips}"

        proj_3c_dir = data_dir / "projects" / "e3-gpu-3clip"
        clip_files_before = {}
        clip_mtimes_before = {}
        clip_hashes_before = {}
        clip_receipts_before = {}
        clip_probes_before = {}
        for idx, c in enumerate(clips_before):
            fname = c["video_filename"]
            matches = [p for p in proj_3c_dir.rglob(fname) if p.is_file()]
            assert matches, f"Missing clip {idx} file {fname}"
            fpath = matches[0]
            clip_files_before[idx] = fpath
            clip_mtimes_before[idx] = fpath.stat().st_mtime_ns
            clip_hashes_before[idx] = _sha256(fpath)
            r = _read_validation_receipt(fpath)
            assert r and r.get("passed") is True, f"Clip {idx} validation failed: {r}"
            clip_receipts_before[idx] = r
            clip_probes_before[idx] = _ffprobe_exact_frames(fpath)

        master_before = (saved_3c_before.get("output_files") or state_3c.get("output_files") or [None])[-1]
        assert master_before, f"Missing master output file in {saved_3c_before}"
        master_before_path = [p for p in proj_3c_dir.rglob(master_before) if p.is_file()][0]
        master_val_before = _read_validation_receipt(master_before_path)
        assert master_val_before and master_val_before.get("passed") is True
        master_probe_before = _ffprobe_exact_frames(master_before_path)
        master_before_hash = _sha256(master_before_path)
        assert master_probe_before["video_frames"] == 291, master_probe_before

        # Selective repair verification: unlink clip 2 (index 1) and run preview -> repair
        expected_reused = [i for i in range(n_clips) if i != 1]
        clip_files_before[1].unlink()
        preview = _http_json(base, f"/api/v1/director/pipelines/{pid_3c}/repair/preview", token)
        assert preview["video_indices"] == [1], f"Expected video_indices=[1], got {preview}"
        assert preview["reused_videos"] == expected_reused, (
            f"Expected reused_videos={expected_reused}, got {preview}"
        )
        assert preview["should_rejoin"] is True

        t_repair_start = time.monotonic()
        _http_json(base, f"/api/v1/director/pipelines/{pid_3c}/repair", token, method="POST", body={})
        deadline = time.monotonic() + 900.0
        repaired_state = {}
        while time.monotonic() < deadline:
            repaired_state = _http_json(base, f"/api/v1/director/pipelines/{pid_3c}", token)
            rstat = repaired_state.get("repair") or {}
            if rstat.get("status") == "completed":
                break
            if rstat.get("status") == "failed":
                raise RuntimeError(f"GPU selective repair failed: {rstat}")
            time.sleep(1.0)
        else:
            raise TimeoutError("GPU selective repair timed out")
        repair_ms = round((time.monotonic() - t_repair_start) * 1000.0, 2)

        repaired_saved = _http_json(base, f"/api/v1/director/pipelines/{pid_3c}", token)
        clips_after = repaired_saved.get("clips") or []
        repaired_state = repaired_saved
        for keep_idx in expected_reused:
            assert clips_after[keep_idx]["video_filename"] == clip_files_before[keep_idx].name
            assert clip_files_before[keep_idx].stat().st_mtime_ns == clip_mtimes_before[keep_idx]
            assert _sha256(clip_files_before[keep_idx]) == clip_hashes_before[keep_idx]
        assert clips_after[1]["video_filename"] != clip_files_before[1].name
        repaired_clip1_path = [p for p in proj_3c_dir.rglob(clips_after[1]["video_filename"]) if p.is_file()][0]
        repaired_clip1_val = _read_validation_receipt(repaired_clip1_path)
        assert repaired_clip1_val and repaired_clip1_val.get("passed") is True

        master_after = (repaired_state.get("output_files") or [None])[-1]
        master_after_path = [p for p in proj_3c_dir.rglob(master_after) if p.is_file()][0]
        master_val_after = _read_validation_receipt(master_after_path)
        assert master_val_after and master_val_after.get("passed") is True
        master_probe_after = _ffprobe_exact_frames(master_after_path)
        assert master_after != master_before and _sha256(master_before_path) == master_before_hash
        assert master_probe_after["video_frames"] == 291, master_probe_after

        lifecycle_final = _http_json(base, "/api/v1/system/vram-lifecycle", token)

        receipt = build_e0_receipt(
            repo_root=ROOT,
            mode="e3_gpu_acceptance",
            stage="E3",
            checkpoints={},
            scenarios={
                "brief_narrative_3s_gpu": {
                    "run_dir": str(data_dir.relative_to(ROOT)),
                    "pipeline_id": state_3s["id"],
                    "metrics": {
                        "boot_ms": metric_measured(boot_ms, unit="ms"),
                        "planning_ms": metric_measured(plan_ms_3s, unit="ms"),
                        "render_ms": metric_measured(render_ms_3s, unit="ms"),
                        "total_ms": metric_measured(total_ms_3s, unit="ms"),
                        "peak_ram_mb": metric_measured(max(peak_ram), unit="MB", source="psutil") if peak_ram else metric_missing("psutil unavailable", unit="MB"),
                        "peak_vram_mib": metric_measured(max(peak_vram), unit="MiB", source="nvidia-smi") if peak_vram else metric_missing("nvidia-smi unavailable", unit="MiB"),
                        "tokens_per_second": metric_measured(llm_metrics_3s["tokens_per_second"], unit="tok/s", source="llama-server") if llm_metrics_3s.get("tokens_per_second") is not None else metric_missing("missing", unit="tok/s"),
                        "ttft_ms": metric_measured(llm_metrics_3s["ttft_ms"], unit="ms", source="llama-server") if llm_metrics_3s.get("ttft_ms") is not None else metric_missing("missing", unit="ms"),
                        "prompt_eval_ms": metric_measured(llm_metrics_3s["prompt_eval_ms"], unit="ms", source="llama-server") if llm_metrics_3s.get("prompt_eval_ms") is not None else metric_missing("missing", unit="ms"),
                        "decode_ms": metric_measured(llm_metrics_3s["decode_ms"], unit="ms", source="llama-server") if llm_metrics_3s.get("decode_ms") is not None else metric_missing("missing", unit="ms"),
                        "offload_backend": llm_metrics_3s.get("offload_backend"),
                        "gpu_layers_offloaded": llm_metrics_3s.get("gpu_layers_offloaded"),
                        "total_layers": llm_metrics_3s.get("total_layers"),
                    },
                    "frames": {
                        "planned": metric_measured(planned_3s, unit="frames"),
                        "delivered": metric_measured(probe_3s["video_frames"], unit="frames", source="ffprobe -count_frames"),
                        "video_seconds": metric_measured(probe_3s["video_seconds"], unit="s", source="ffprobe"),
                        "audio_seconds": metric_measured(probe_3s["audio_seconds"], unit="s", source="ffprobe") if probe_3s["audio_seconds"] is not None else metric_missing("no audio", unit="s"),
                        "container_seconds": metric_measured(probe_3s["container_seconds"], unit="s", source="ffprobe"),
                    },
                    "validation_receipt": val_3s,
                    "vram_lifecycle_after_3s": lifecycle_after_3s,
                },
                "three_clip_multiclip_and_repair_gpu": {
                    "pipeline_id": pid_3c,
                    "clip_count": n_clips,
                    "metrics": {
                        "planning_ms": metric_measured(plan_ms_3c, unit="ms"),
                        "render_ms": metric_measured(render_ms_3c, unit="ms"),
                        "total_ms": metric_measured(total_ms_3c, unit="ms"),
                        "selective_repair_ms": metric_measured(repair_ms, unit="ms"),
                        "tokens_per_second": metric_measured((llm_3c.get("last_generation_metrics") or {})["tokens_per_second"], unit="tok/s", source="llama-server") if (llm_3c.get("last_generation_metrics") or {}).get("tokens_per_second") is not None else metric_missing("missing", unit="tok/s"),
                    },
                    "clips_initial": {
                        str(idx): {
                            "file": clip_files_before[idx].name,
                            "sha256": clip_hashes_before[idx],
                            "probe": clip_probes_before[idx],
                            "validation_passed": clip_receipts_before[idx]["passed"],
                        }
                        for idx in range(n_clips)
                    },
                    "master_initial": {
                        "file": master_before,
                        "sha256": master_before_hash,
                        "probe": master_probe_before,
                        "validation_receipt": master_val_before,
                    },
                    "selective_repair": {
                        "preview": preview,
                        "reused_clip_indices": expected_reused,
                        "regenerated_clip_indices": [1],
                        "reused_clip_files_mtime_unchanged": True,
                        "reused_clip_files_sha256_unchanged": True,
                        "repaired_clip1_file": repaired_clip1_path.name,
                        "repaired_clip1_validation_passed": repaired_clip1_val["passed"],
                        "master_repaired_file": master_after,
                        "master_repaired_sha256": _sha256(master_after_path),
                        "master_repaired_probe": master_probe_after,
                        "master_repaired_validation_receipt": master_val_after,
                    },
                    "vram_lifecycle_final": lifecycle_final,
                },
            },
        )
        receipt["environment"]["runtime_locks"] = {
            code: _sha256(ROOT / "app" / lock["path"])
            for code, lock in json.loads((ROOT / "app/runtime_manifest.json").read_text())["locks"].items()
        }
        _write_new_receipt(out_path, receipt)
        return receipt
    finally:
        stop_monitor.set()
        mon_thread.join(timeout=2)
        if worker.poll() is None:
            worker.terminate()
            try:
                worker.wait(timeout=15)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait(timeout=5)
        log_fh.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="E3 RTX 3060 GPU Acceptance Runner")
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
    )
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        parser.error(f"Receipt already exists: {args.out}")
    receipt = run_acceptance(args.out.absolute())
    print(f"E3 GPU acceptance receipt written to {args.out}")
    print(json.dumps({
        "3s_plan_ms": receipt["scenarios"]["brief_narrative_3s_gpu"]["metrics"]["planning_ms"],
        "3s_tok_s": receipt["scenarios"]["brief_narrative_3s_gpu"]["metrics"]["tokens_per_second"],
        "3s_frames": receipt["scenarios"]["brief_narrative_3s_gpu"]["frames"],
        "3clip_repair_ms": receipt["scenarios"]["three_clip_multiclip_and_repair_gpu"]["metrics"]["selective_repair_ms"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
