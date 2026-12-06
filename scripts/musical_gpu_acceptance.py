#!/usr/bin/env python3
"""Musical GPU acceptance runner — the 22-scene, 255 s reference on real hardware.

``scripts/check_musical_master.py`` verifies a completed master against a GPU
receipt, but nothing produced that receipt: the 25/11 sentinel was assembled by
hand. This runner submits the reference musical, waits for the pipeline to
finish and writes the receipt the checker consumes.

Two scopes, matching the checker:

* ``--mode tail``  — the last two windows of scene 22 (the sentinel scope).
* ``--mode full``  — all 88 windows, four per scene.

The soundtrack is synthetic: a 255 s track that alternates two reference tones
per window, so the checker can confirm that the audio advanced across every
script boundary. It validates frame counts, the 21 internal cuts and A/V drift —
not the musical as a work.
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

from services.director.master import pipeline_master_filename  # noqa: E402
from services.e0_baseline import (  # noqa: E402
    E0_REFERENCE_PROJECTS,
    MUSICAL_22_SCENE_BOUNDARIES,
)

FPS = 25
WINDOWS_PER_SCENE = 4
REFERENCE_TONES_HZ = (1020, 1030)
MAX_SHOT_FRAMES = 97


def expected_windows(mode: str) -> list[tuple[int, float, float]]:
    """The windows ``check_musical_master.py`` expects, in order."""
    windows: list[tuple[int, float, float]] = []
    bounds = MUSICAL_22_SCENE_BOUNDARIES
    for scene, (start, end) in enumerate(zip(bounds, bounds[1:]), start=1):
        edges = [start + (end - start) * index / WINDOWS_PER_SCENE for index in range(WINDOWS_PER_SCENE + 1)]
        windows.extend((scene, left, right) for left, right in zip(edges, edges[1:]))
    if mode == "tail":
        return windows[-2:]
    if mode == "full":
        return windows
    raise ValueError(f"Unknown scope: {mode}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sample_vram_mib() -> float | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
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


def _http_json(base: str, path: str, token: str, *, body: dict | None = None, timeout: float = 180.0) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        base + path,
        data=data,
        method="POST" if body is not None else "GET",
        headers={"x-cue-desktop-token": token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def write_reference_track(path: Path, windows: list[tuple[int, float, float]], total_seconds: float) -> list[float]:
    """A 255 s track whose tone changes at every window boundary.

    The tone is the checker's evidence that the conditioning audio advanced
    with the script instead of looping a single window.
    """
    segments = []
    expected = []
    for index, (_scene, start, end) in enumerate(windows):
        tone = REFERENCE_TONES_HZ[index % len(REFERENCE_TONES_HZ)]
        expected.append(float(tone))
        segments.append(
            f"sine=frequency={tone}:sample_rate=44100:duration={end - start:.6f}"
        )
    # Pad the tail so the file covers the whole timeline even in tail scope.
    covered = windows[-1][2] - windows[0][1]
    if covered < total_seconds:
        segments.append(f"anullsrc=r=44100:cl=mono:d={total_seconds - covered:.6f}")
    inputs: list[str] = []
    for segment in segments:
        inputs += ["-f", "lavfi", "-i", segment]
    filter_complex = "".join(f"[{index}:a]" for index in range(len(segments)))
    filter_complex += f"concat=n={len(segments)}:v=0:a=1,atrim=0:{total_seconds:.6f}[a]"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", filter_complex,
         "-map", "[a]", "-ac", "2", "-ar", "44100", str(path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return expected


def build_planned_clips(windows: list[tuple[int, float, float]]) -> list[dict]:
    spec = E0_REFERENCE_PROJECTS["musical_22_scenes_255s"]
    scenes = {}
    for line in spec.scene_description.splitlines():
        if line.startswith("Cena "):
            scenes[line.split("|")[0].strip()] = line.split("—")[-1].strip()
    clips = []
    for index, (scene, start, end) in enumerate(windows):
        clips.append({
            "scene_index": scene,
            "start": start,
            "end": end,
            "duration_sec": end - start,
            "beat_count": 4,
            "section_label": "verse",
            "energy": 0.6,
            "suggested_prompt_hint": scenes.get(f"Cena {scene:02d}", f"Scene {scene}"),
        })
    return clips


def poll_to_completion(base: str, token: str, pid: str, *, timeout_s: float) -> tuple[dict, float, float]:
    """Wait for an already-running pipeline (used after a resume)."""
    started = time.monotonic()
    planning_ms = 0.0
    render_start: float | None = None
    state: dict = {}
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = _http_json(base, f"/api/v1/director/pipeline/{pid}", token)
        status = state.get("status")
        if status == "paused":
            reason = state.get("pause_reason")
            if reason == "review_render" and render_start is None:
                render_start = time.monotonic()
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
        time.sleep(2.0)
    else:
        raise TimeoutError(f"Pipeline {pid} exceeded {timeout_s}s")
    render_ms = round((time.monotonic() - (render_start or started)) * 1000.0, 2)
    return state, planning_ms, render_ms


def run_to_completion(base: str, token: str, payload: dict, *, timeout_s: float) -> tuple[dict, float, float]:
    started = time.monotonic()
    pid = _http_json(base, "/api/v1/director/pipeline/start", token, body=payload)["pipeline_id"]
    planning_ms = 0.0
    render_start: float | None = None
    state: dict = {}
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = _http_json(base, f"/api/v1/director/pipeline/{pid}", token)
        status = state.get("status")
        if status == "paused":
            reason = state.get("pause_reason")
            if planning_ms <= 0.0 and reason == "review_prompts":
                planning_ms = round((time.monotonic() - started) * 1000.0, 2)
            if reason == "review_render" and render_start is None:
                render_start = time.monotonic()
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
        time.sleep(2.0)
    else:
        raise TimeoutError(f"Pipeline {pid} exceeded {timeout_s}s")
    render_ms = round((time.monotonic() - (render_start or started)) * 1000.0, 2)
    return state, planning_ms, render_ms


def run_acceptance(
    out_path: Path,
    mode: str,
    timeout_s: float,
    *,
    resume_pid: str | None = None,
    data_dir: Path | None = None,
    source_commit: str | None = None,
) -> dict:
    if out_path.exists() or out_path.is_symlink():
        raise FileExistsError(f"Receipt already exists: {out_path}")
    windows = expected_windows(mode)
    spec = E0_REFERENCE_PROJECTS["musical_22_scenes_255s"]

    if resume_pid:
        if data_dir is None:
            raise ValueError("--resume-pid needs --data-dir")
        expected_tones = [
            float(REFERENCE_TONES_HZ[index % len(REFERENCE_TONES_HZ)])
            for index in range(len(windows))
        ]
        track = data_dir / "musical_track.wav"
        if not track.is_file():
            raise FileNotFoundError(f"Reference track missing from {data_dir}")
    else:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        data_dir = ROOT / "app/.cache" / f"musical-gpu-{mode}-{stamp}-{uuid.uuid4().hex[:8]}"
        data_dir.mkdir(parents=True, exist_ok=True)
        track = data_dir / "musical_track.wav"
        expected_tones = write_reference_track(track, windows, float(MUSICAL_22_SCENE_BOUNDARIES[-1]))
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
    # A resumed run reuses the directory, and the previous worker's ready file
    # points at a port nothing is listening on any more.
    if ready.exists():
        ready.unlink()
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

    monitor = threading.Thread(target=_monitor, daemon=True)
    monitor.start()

    try:
        base = ""
        for _ in range(120):
            if worker.poll() is not None:
                raise RuntimeError(f"GPU worker exited early ({worker.returncode})")
            if ready.exists():
                base = "http://127.0.0.1:" + str(json.loads(ready.read_text())["port"])
                break
            time.sleep(0.5)
        else:
            raise TimeoutError("GPU worker did not become ready within 60s")

        for _ in range(40):
            try:
                _http_json(base, "/health/version", token)
                break
            except Exception:
                time.sleep(0.25)

        workspace = f"musical-{mode}"
        if resume_pid:
            # The saved state already carries the plan, the params snapshot and
            # the start images; resume re-runs only the missing generation work.
            _http_json(base, f"/api/v1/director/pipeline/{resume_pid}/resume", token, body={})
            state, planning_ms, render_ms = poll_to_completion(base, token, resume_pid, timeout_s=timeout_s)
            pid = resume_pid
        else:
            _http_json(base, "/api/v1/workspaces", token, body={"name": workspace})
            planned_clips = build_planned_clips(windows)
            state, planning_ms, render_ms = run_to_completion(
                base,
                token,
                {
                    "workspace": workspace,
                    "pipeline_type": "music_video",
                    "skill_type": "music_video",
                    "auto_mode": False,
                    "use_director_v2": True,
                    "audio_path": str(track),
                    "bpm": 120,
                    "lock_scene_timing": True,
                    "seamless": False,
                    "scene_description": spec.scene_description,
                    "planned_clips": planned_clips,
                    # The checkpoint's planned_clip comes from here; without it the
                    # master contract and the checker have no window to anchor on.
                    "prepared_planned_clips": planned_clips,
                    "target_duration": spec.target_duration,
                    "narrative_mode": False,
                    "characters": [],
                    "shot_image_guidance": "generate",
                    "fps": FPS,
                    "frames_steps": 8,
                    "frames_minimum": 9,
                    "director_max_shot_frames": MAX_SHOT_FRAMES,
                    "image_model": spec.image_model,
                    "image_params": {"resolution": spec.resolution, "num_inference_steps": 4, "guidance_scale": 1},
                    "video_model": spec.video_model,
                    "video_params": {"resolution": spec.resolution, "num_inference_steps": 8, "guidance_scale": 1, "input_video_strength": 0.7},
                    "director_resolution_preset": "480p",
                    "director_aspect_ratio": "16:9",
                    "llm_provider": "local",
                    "llm_device": "cuda",
                    "llm_model_id": "Abhiray/gemma-4-E4B-it-heretic-GGUF",
                },
                timeout_s=timeout_s,
            )
            pid = state["id"]
        saved = _http_json(base, f"/api/v1/director/pipelines/{pid}", token)
        lifecycle = _http_json(base, "/api/v1/system/vram-lifecycle", token)
    finally:
        stop_monitor.set()
        worker.terminate()
        try:
            worker.wait(timeout=20)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait(timeout=5)
        log_fh.close()

    project_dir = data_dir / "projects" / workspace
    checkpoint = next(iter(sorted(project_dir.rglob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)), None)
    master_name = pipeline_master_filename(saved.get("output_files") or [], require_joined=True)
    if not master_name:
        raise RuntimeError(f"Pipeline {pid} produced no joined master: {saved.get('output_files')}")
    master = next((p for p in project_dir.rglob(Path(master_name).name) if p.is_file()), None)
    if master is None:
        raise RuntimeError(f"Joined master {master_name} not found under {project_dir}")

    receipt = {
        "validation_mode": mode,
        "source_commit": source_commit or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "resumed": bool(resume_pid),
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_duration_seconds": int(MUSICAL_22_SCENE_BOUNDARIES[-1]),
        "scene_count": len({scene for scene, _s, _e in windows}),
        "window_count": len(windows),
        "source_spans_seconds": [[start, end] for _scene, start, end in windows],
        "expected_tone_hz": expected_tones,
        "pipeline_id": pid,
        "checkpoint": str(checkpoint) if checkpoint else "",
        "planning_ms": planning_ms,
        "render_ms": render_ms,
        "master_sha256": _sha256(master),
        "master": master.name,
        "peak_vram_mib": max(peak_vram) if peak_vram else None,
        "peak_rss_mib": max(peak_ram) if peak_ram else None,
        "vram_lifecycle": lifecycle,
        "audio": {"track": track.name, "synthetic": True},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("tail", "full"), default="tail")
    parser.add_argument("--timeout", type=float, default=6 * 3600.0)
    parser.add_argument("--resume-pid", help="Resume a crashed pipeline instead of submitting a new one")
    parser.add_argument("--data-dir", type=Path, help="Existing run directory, required with --resume-pid")
    parser.add_argument(
        "--source-commit",
        help="Commit the pipeline was created under, when resuming across later commits",
    )
    args = parser.parse_args()
    receipt = run_acceptance(
        args.out.absolute(),
        args.mode,
        args.timeout,
        resume_pid=args.resume_pid,
        data_dir=args.data_dir.absolute() if args.data_dir else None,
        source_commit=args.source_commit,
    )
    print(json.dumps({
        "scope": receipt["validation_mode"],
        "windows": receipt["window_count"],
        "master_sha256": receipt["master_sha256"],
        "planning_ms": receipt["planning_ms"],
        "render_ms": receipt["render_ms"],
        "peak_vram_mib": receipt["peak_vram_mib"],
        "checkpoint": receipt["checkpoint"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
