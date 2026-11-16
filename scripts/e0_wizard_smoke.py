#!/usr/bin/env python3
"""Single local command to reproduce the E0 smoke and collect baseline receipts.

Modes:
  - deterministic (default): validates the 22-scene/255s reference script,
    runs the Wizard browser E2E journey (create, save, restart on a different
    port, resume, approve, produce with fixtures, assemble, and export in Editor),
    and executes 3 comparable repetitions of the deterministic pipeline smoke to
    compute median/worst baselines.
  - gpu: executes comparable repetitions of the real 3s narrative production on
    local GPU checkpoints (via ``scripts/acceptance_director.py`` logic) plus
    the 22-scene/255s structure check.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

from services.e0_baseline import (  # noqa: E402
    E0_REFERENCE_PROJECTS,
    build_e0_receipt,
    metric_estimated,
    metric_measured,
    metric_missing,
    summarize_repetitions,
    validate_e0_checkpoints,
    validate_musical_22_scene_reference,
    write_e0_receipt,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("deterministic", "gpu"),
        default="deterministic",
    )
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument(
        "--receipt-out",
        type=Path,
        default=ROOT / "app/.cache" / f"e0-baseline-{time.strftime('%Y%m%d-%H%M%S')}" / "receipt.json",
    )
    parser.add_argument("--skip-browser", action="store_true")
    return parser.parse_args()


def _http_json(url: str, body: dict | None = None, timeout: int = 120) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _run_deterministic_repetition(rep_idx: int, work_dir: Path) -> dict:
    from tests.test_wizard_e2e_browser import _ffprobe_stream_summary, _start_backend, _stop_backend

    ui_dist = ROOT / "ui" / "dist"
    data_dir = work_dir / f"rep_{rep_idx}"
    proc = None
    try:
        t0 = time.monotonic()
        proc, port = _start_backend(
            data_dir=data_dir,
            ready_file=work_dir / f"ready_{rep_idx}.json",
            log_path=work_dir / f"server_{rep_idx}.log",
            ui_dist=ui_dist,
        )
        load_ms = round((time.monotonic() - t0) * 1000.0, 2)
        base = f"http://127.0.0.1:{port}"
        spec = E0_REFERENCE_PROJECTS["brief_narrative_3s"]
        _http_json(f"{base}/api/v1/workspaces", {"name": "e0-brief-3s"})

        t_plan_start = time.monotonic()
        pid = _http_json(
            f"{base}/api/v1/director/pipeline/start",
            {
                "workspace": "e0-brief-3s",
                "pipeline_type": spec.pipeline_type,
                "skill_type": spec.skill_type,
                "auto_mode": False,
                "use_director_v2": True,
                "scene_description": spec.scene_description,
                "target_duration": spec.target_duration,
                "narrative_mode": False,
                "characters": [],
                "seamless": False,
                "shot_image_guidance": "generate",
                "fps": spec.fps,
                "frames_steps": 8,
                "frames_minimum": 9,
                "image_model": spec.image_model,
                "image_params": {"resolution": spec.resolution, "num_inference_steps": 4, "guidance_scale": 1},
                "video_model": spec.video_model,
                "video_params": {"resolution": spec.resolution, "num_inference_steps": 8, "guidance_scale": 1},
                "llm_provider": "local",
                "llm_device": "cpu",
            },
        )["pipeline_id"]

        planning_ms = None
        t_render_start = None
        state = {}
        deadline = time.monotonic() + 120.0
        while time.monotonic() < deadline:
            state = _http_json(f"{base}/api/v1/director/pipeline/{pid}")
            status = state.get("status")
            if status == "paused":
                if planning_ms is None and state.get("pause_reason") == "review_prompts":
                    planning_ms = round((time.monotonic() - t_plan_start) * 1000.0, 2)
                if state.get("pause_reason") == "review_render" and t_render_start is None:
                    t_render_start = time.monotonic()
                _http_json(
                    f"{base}/api/v1/director/pipeline/{pid}/continue",
                    {
                        "clip_plans": state.get("clip_plans", []),
                        "review_digest": state.get("review_digest"),
                    },
                )
            elif status == "completed":
                break
            elif status in ("failed", "cancelled"):
                raise RuntimeError(f"Repetition {rep_idx} failed: {state}")
            time.sleep(0.2)
        else:
            raise TimeoutError(f"Repetition {rep_idx} timed out")

        render_ms = round(
            ((time.monotonic() - (t_render_start or t_plan_start)) * 1000.0), 2
        )
        total_ms = round((time.monotonic() - t0) * 1000.0, 2)
        mp4s = sorted((data_dir / "projects").rglob("*.mp4"))
        assert mp4s, "Expected rendered mp4 output"
        probe = _ffprobe_stream_summary(mp4s[0])

        return {
            "repetition": rep_idx + 1,
            "cache_state": "cold" if rep_idx == 0 else "warm",
            "metrics": {
                "queue_ms": metric_measured(0.0, unit="ms", source="single_job"),
                "load_ms": metric_measured(load_ms, unit="ms"),
                "planning_ms": metric_measured(planning_ms or 0.0, unit="ms"),
                "render_ms": metric_measured(render_ms, unit="ms"),
                "export_ms": metric_missing("Covered in Wizard E2E run", unit="ms"),
                "total_ms": metric_measured(total_ms, unit="ms"),
                "peak_ram_mb": metric_missing("Per-process RSS sampling deferred to GPU/E1", unit="MB"),
                "peak_vram_mib": metric_missing("Deterministic CPU mode", unit="MiB"),
                "tokens_per_second": metric_missing("Deterministic planner stub", unit="tok/s"),
                "ttft_ms": metric_missing("Deterministic planner stub", unit="ms"),
            },
            "frames": {
                "planned": metric_measured(
                    state.get("planned_clips", [{}])[0].get("duration_frames", 73),
                    unit="frames",
                ),
                "delivered": metric_measured(probe["video_frames"], unit="frames", source="ffprobe"),
                "video_seconds": metric_measured(probe["video_seconds"], unit="s", source="ffprobe"),
                "container_seconds": metric_measured(probe["container_seconds"], unit="s", source="ffprobe"),
            },
        }
    finally:
        _stop_backend(proc)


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


def _parse_llm_telemetry(log_text: str) -> tuple[float | None, float | None]:
    import re

    tok_matches = re.findall(r"tok_s=([0-9]+(?:\.[0-9]+)?)", log_text)
    ttft_matches = re.findall(r"ttft_ms=([0-9]+(?:\.[0-9]+)?)", log_text)
    tok = float(tok_matches[-1]) if tok_matches else None
    ttft = float(ttft_matches[-1]) if ttft_matches else None
    return tok, ttft


def _run_gpu_repetitions(count: int) -> list[dict]:
    """Run real RTX 3060 3s productions against the current checkout."""
    import os
    import threading
    import urllib.error
    import uuid

    from tests.test_wizard_e2e_browser import _ffprobe_stream_summary

    spec = E0_REFERENCE_PROJECTS["brief_narrative_3s"]
    runs: list[dict] = []
    batch_stamp = time.strftime("%Y%m%d-%H%M%S")

    for idx in range(count):
        data_dir = ROOT / "app/.cache" / f"e0-gpu-{batch_stamp}-rep{idx + 1}"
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
        (data_dir / "config/wgp_config.json").write_text(
            json.dumps(config, indent=2), encoding="utf-8"
        )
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
        t_start = time.monotonic()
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

        def _req(base: str, path: str, body: dict | None = None) -> dict:
            data = None if body is None else json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                base + path,
                data=data,
                headers={
                    "x-cue-desktop-token": token,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.load(resp)

        try:
            base = ""
            for _ in range(90):
                if worker.poll() is not None:
                    raise RuntimeError(f"GPU worker exited during startup ({worker.returncode})")
                if ready.exists():
                    base = "http://127.0.0.1:" + str(json.loads(ready.read_text())["port"])
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError("GPU worker did not start within 45s")

            # Wait for /health/version 200
            for _ in range(30):
                try:
                    _req(base, "/health/version")
                    break
                except Exception:
                    time.sleep(0.25)
            load_ms = round((time.monotonic() - t_start) * 1000.0, 2)

            _req(base, "/api/v1/workspaces", {"name": "e0-gpu-smoke"})
            t_plan_start = time.monotonic()
            pid = _req(
                base,
                "/api/v1/director/pipeline/start",
                {
                    "workspace": "e0-gpu-smoke",
                    "pipeline_type": spec.pipeline_type,
                    "skill_type": spec.skill_type,
                    "auto_mode": False,
                    "use_director_v2": True,
                    "scene_description": spec.scene_description,
                    "target_duration": spec.target_duration,
                    "narrative_mode": False,
                    "characters": [],
                    "seamless": False,
                    "shot_image_guidance": "generate",
                    "fps": spec.fps,
                    "frames_steps": 8,
                    "frames_minimum": 9,
                    "image_model": spec.image_model,
                    "image_params": {
                        "resolution": spec.resolution,
                        "num_inference_steps": 4,
                        "guidance_scale": 1,
                    },
                    "video_model": spec.video_model,
                    "video_params": {
                        "resolution": spec.resolution,
                        "num_inference_steps": 8,
                        "guidance_scale": 1,
                        "input_video_strength": 0.7,
                    },
                    "director_resolution_preset": "480p",
                    "director_aspect_ratio": "16:9",
                    "llm_provider": "local",
                    "llm_device": "cuda",
                    "llm_model_id": "Abhiray/gemma-4-E4B-it-heretic-GGUF",
                },
            )["pipeline_id"]

            planning_ms = None
            t_render_start = None
            state = {}
            deadline = time.monotonic() + 1800.0
            while time.monotonic() < deadline:
                state = _req(base, f"/api/v1/director/pipeline/{pid}")
                status = state.get("status")
                if status == "paused":
                    reason = state.get("pause_reason")
                    if planning_ms is None and reason == "review_prompts":
                        planning_ms = round((time.monotonic() - t_plan_start) * 1000.0, 2)
                    if reason == "review_render" and t_render_start is None:
                        t_render_start = time.monotonic()
                    _req(
                        base,
                        f"/api/v1/director/pipeline/{pid}/continue",
                        {
                            "clip_plans": state.get("clip_plans", []),
                            "review_digest": state.get("review_digest"),
                        },
                    )
                elif status == "completed":
                    break
                elif status in ("failed", "cancelled"):
                    raise RuntimeError(f"GPU rep {idx + 1} failed: {state.get('error')}")
                time.sleep(1.5)
            else:
                raise TimeoutError(f"GPU rep {idx + 1} exceeded 30 minutes")

            render_ms = round((time.monotonic() - (t_render_start or t_plan_start)) * 1000.0, 2)
            total_ms = round((time.monotonic() - t_start) * 1000.0, 2)

            mp4s = sorted((data_dir / "projects").rglob("*.mp4"))
            assert mp4s, f"No mp4 generated in {data_dir}"
            probe = _ffprobe_stream_summary(mp4s[0])

            log_fh.flush()
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
            tok_s, ttft_ms = _parse_llm_telemetry(log_text)

            planned_frames = (
                (state.get("planned_clips") or [{}])[0].get("duration_frames")
                or 73
            )
            runs.append({
                "repetition": idx + 1,
                "cache_state": "cold" if idx == 0 else "warm",
                "run_dir": str(data_dir.relative_to(ROOT)),
                "pipeline_id": pid,
                "metrics": {
                    "queue_ms": metric_measured(0.0, unit="ms", source="single_job"),
                    "load_ms": metric_measured(load_ms, unit="ms"),
                    "planning_ms": metric_measured(planning_ms or 0.0, unit="ms"),
                    "render_ms": metric_measured(render_ms, unit="ms"),
                    "export_ms": metric_missing("Measured separately in Editor suite", unit="ms"),
                    "total_ms": metric_measured(total_ms, unit="ms"),
                    "peak_ram_mb": (
                        metric_measured(max(peak_ram), unit="MB", source="psutil")
                        if peak_ram
                        else metric_missing("psutil unavailable", unit="MB")
                    ),
                    "peak_vram_mib": (
                        metric_measured(max(peak_vram), unit="MiB", source="nvidia-smi")
                        if peak_vram
                        else metric_missing("nvidia-smi unavailable", unit="MiB")
                    ),
                    "tokens_per_second": (
                        metric_measured(tok_s, unit="tok/s", source="llama-server")
                        if tok_s is not None
                        else metric_missing("No tok_s telemetry in engine.log", unit="tok/s")
                    ),
                    "ttft_ms": (
                        metric_measured(ttft_ms, unit="ms", source="llama-server")
                        if ttft_ms is not None
                        else metric_missing("No ttft_ms telemetry in engine.log", unit="ms")
                    ),
                },
                "frames": {
                    "planned": metric_measured(planned_frames, unit="frames"),
                    "delivered": metric_measured(probe["video_frames"], unit="frames", source="ffprobe"),
                    "video_seconds": metric_measured(probe["video_seconds"], unit="s", source="ffprobe"),
                    "container_seconds": metric_measured(probe["container_seconds"], unit="s", source="ffprobe"),
                },
            })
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

    return runs


def main() -> int:
    args = _parse_args()
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    musical_check = validate_musical_22_scene_reference()
    if not musical_check["passed"]:
        raise AssertionError(f"22-scene 255s reference failed: {musical_check}")

    scenarios: dict = {
        "musical_22_scenes_255s": {
            "validation": musical_check,
            "render": metric_missing("Structure-only gate before full render", unit="s"),
        }
    }
    checkpoints: dict[str, bool] = {}

    if args.mode == "deterministic":
        with tempfile.TemporaryDirectory(prefix="cue-e0-smoke-") as tmp:
            tmp_path = Path(tmp)
            if not args.skip_browser:
                from tests.test_wizard_e2e_browser import run_wizard_e2e_journey

                browser_artifacts = (
                    args.receipt_out.parent / "browser_artifacts"
                    if "app/.cache" in str(args.receipt_out)
                    else tmp_path / "browser_artifacts"
                )
                browser_receipt = run_wizard_e2e_journey(
                    tmp_path / "wizard_e2e",
                    browser_artifacts,
                )
                checkpoints = dict(browser_receipt["wizard_checkpoints"])
                validate_e0_checkpoints(checkpoints)
                scenarios["three_clip_reviewed"] = browser_receipt["scenarios"]["three_clip_reviewed"]

            runs = [
                _run_deterministic_repetition(i, tmp_path / "reps")
                for i in range(max(1, args.repetitions))
            ]
            scenarios["brief_narrative_3s"] = {
                "runs": runs,
                "summary": summarize_repetitions(runs),
                "reuse": {
                    "jobs_reused": metric_measured(0, unit="jobs"),
                    "files_reused": metric_measured(0, unit="files"),
                },
            }
    else:
        runs = _run_gpu_repetitions(max(1, args.repetitions))
        scenarios["brief_narrative_3s_gpu"] = {
            "runs": runs,
            "summary": summarize_repetitions(runs),
        }

    receipt = build_e0_receipt(
        repo_root=ROOT,
        mode=args.mode,
        checkpoints=checkpoints,
        scenarios=scenarios,
    )
    write_e0_receipt(args.receipt_out, receipt)
    print(f"E0 baseline receipt written to {args.receipt_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
