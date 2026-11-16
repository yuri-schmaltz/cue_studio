#!/usr/bin/env python3
"""Deterministic local backend server for E0 smoke and CI browser testing.

Boots the real FastAPI application (``app/launch.py``) with isolated storage in
``--data-dir``, serving the compiled React bundle from ``--ui-dist``, while
replacing only heavy model inference (LLM planning, image/video diffusion) with
fast, deterministic Pillow + FFmpeg generators.

Real workspace persistence, SQLite state, Director review checkpoints,
rejoin, Editor timeline import, and FFmpeg video export run unmodified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--ready-file", type=Path, required=True)
    parser.add_argument("--ui-dist", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def _ensure_isolated_dirs(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in ("config", "cache", "outputs", "projects", "models", "loras", "uploads"):
        (data_dir / name).mkdir(exist_ok=True)
    config_path = data_dir / "config" / "wgp_config.json"
    if not config_path.exists():
        config = {
            "save_path": str(data_dir / "outputs"),
            "image_save_path": str(data_dir / "outputs"),
            "audio_save_path": str(data_dir / "outputs"),
            "checkpoints_paths": [str(data_dir / "models")],
            "loras_root": str(data_dir / "loras"),
            "services": {
                "projects_root_path": str(data_dir / "projects"),
                "llm_provider": "local",
                "llm_device": "cpu",
                "use_director_v2": True,
                "director_prompt_polish": "off",
            },
        }
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")


def _parse_resolution(res: str) -> tuple[int, int]:
    try:
        w_str, h_str = str(res or "512x288").lower().split("x", 1)
        w = max(64, int(w_str) // 2 * 2)
        h = max(64, int(h_str) // 2 * 2)
        return w, h
    except Exception:
        return 512, 288


def _render_deterministic_png(path: Path, width: int, height: int, seed_text: str) -> None:
    from PIL import Image, ImageDraw

    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    color = (40 + digest[0] % 160, 40 + digest[1] % 160, 40 + digest[2] % 160)
    img = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle(
        [width // 6, height // 6, width * 5 // 6, height * 5 // 6],
        outline=(240, 240, 240),
        width=4,
    )
    img.save(path, format="PNG")


def _render_deterministic_mp4(
    path: Path,
    width: int,
    height: int,
    fps: int,
    frames: int,
    freq_hz: int,
) -> None:
    duration = max(0.5, float(frames) / float(max(1, fps)))
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate={fps}:duration={duration:.4f}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency={freq_hz}:sample_rate=48000:duration={duration:.4f}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    subprocess.run(cmd, check=True)


def _install_deterministic_generators(
    *,
    launch_mod,
    data_dir: Path,
    seed: int,
) -> None:
    from services import director_pipeline as dp
    from services import llm_service
    from services.audio_analysis import _snap_to_valid_frames
    from services.director.scene_script import parse_scene_script
    from services.job_lifecycle import finish_job, record_job_outputs, try_start

    launch_mod._init_pipeline()
    launch_mod._editor_uploads_root = lambda: str(data_dir / "uploads")

    def _det_plan_short_film(
        story_description: str,
        characters=None,
        reference_image_path=None,
        target_duration: int = 30,
        target_scenes=None,
        narrative_mode: bool = True,
        fps: int = 24,
        frames_steps: int = 4,
        frames_minimum: int = 5,
        max_new_tokens: int = 1024,
    ) -> dict:
        parsed = parse_scene_script(story_description or "")
        clips: list[dict] = []
        clip_plans: list[dict] = []
        if len(parsed.scenes) >= 2:
            for idx, scene in enumerate(parsed.scenes):
                dur = max(1.0, float(scene.end - scene.start))
                snapped = _snap_to_valid_frames(dur, fps, frames_steps, frames_minimum)
                actual_dur = round(float(snapped) / float(max(1, fps)), 4)
                clips.append({
                    "start": round(float(scene.start), 3),
                    "end": round(float(scene.end), 3),
                    "duration_sec": actual_dur,
                    "beat_count": 0,
                    "section_label": "scene",
                    "energy": 0.5,
                    "suggested_prompt_hint": scene.title or f"Scene {idx + 1}",
                    "duration_frames": snapped,
                    "dominant_speaker": None,
                    "dialogue_lines": [],
                })
                body = (scene.body or scene.title or f"Scene {idx + 1}").strip()
                clip_plans.append({
                    "image_prompt": f"Still frame for scene {idx + 1}: {body}",
                    "video_prompt": f"Smooth camera motion for scene {idx + 1}: {body}",
                    "_director_duration_sec": actual_dur,
                })
        else:
            dur = max(1.0, float(target_duration or 3))
            snapped = _snap_to_valid_frames(dur, fps, frames_steps, frames_minimum)
            actual_dur = round(float(snapped) / float(max(1, fps)), 4)
            clips.append({
                "start": 0.0,
                "end": actual_dur,
                "duration_sec": actual_dur,
                "beat_count": 0,
                "section_label": "opening",
                "energy": 0.5,
                "suggested_prompt_hint": "Scene 1",
                "duration_frames": snapped,
                "dominant_speaker": None,
                "dialogue_lines": [],
            })
            text = (story_description or "Deterministic scene").strip()
            clip_plans.append({
                "image_prompt": f"Still frame: {text}",
                "video_prompt": f"Steady shot: {text}",
                "_director_duration_sec": actual_dur,
            })
        return {"clips": clips, "clip_plans": clip_plans}

    def _det_plan_v2(pid: str, params: dict, pipeline_type: str):
        result = _det_plan_short_film(
            story_description=str(params.get("scene_description") or ""),
            characters=params.get("characters"),
            reference_image_path=params.get("reference_image_path"),
            target_duration=int(params.get("target_duration") or 12),
            fps=int(params.get("fps") or 24),
            frames_steps=int(params.get("frames_steps") or 8),
            frames_minimum=int(params.get("frames_minimum") or 9),
        )
        return result["clip_plans"], result["clips"]

    def _det_run_generation(job_id: str) -> bool:
        job = launch_mod._jobs.get(job_id)
        if not job:
            return False
        if not try_start(job, started_at=time.time(), message="Deterministic render..."):
            return False

        params = dict(job.get("params") or {})
        out_dir = Path(job.get("out_dir") or (data_dir / "outputs"))
        out_dir.mkdir(parents=True, exist_ok=True)
        mode = str(params.get("generation_mode") or "video")
        width, height = _parse_resolution(str(params.get("resolution") or "512x288"))
        fps = int(params.get("fps") or 24)
        stamp = time.strftime("%Y-%m-%d-%Hh%Mm%Ss")

        try:
            if mode == "image":
                fname = f"{stamp}_seed{seed}_{job_id}_frame.png"
                _render_deterministic_png(
                    out_dir / fname,
                    width,
                    height,
                    f"{seed}:{job_id}:{params.get('prompt', '')}",
                )
                record_job_outputs(job, [fname])
                finish_job(
                    job,
                    "completed",
                    progress=100,
                    step=1,
                    total_steps=1,
                    phase="",
                    message="Done",
                    output_files=[fname],
                )
                return True

            per_clip_frames = params.get("per_clip_frames")
            if isinstance(per_clip_frames, list) and per_clip_frames:
                output_files: list[str] = []
                clip_outputs: dict[int, str] = {}
                for idx, raw_frames in enumerate(per_clip_frames):
                    frames = max(17, int(raw_frames or 25))
                    fname = f"{stamp}_seed{seed}_{job_id}_clip{idx:02d}.mp4"
                    _render_deterministic_mp4(
                        out_dir / fname,
                        width,
                        height,
                        fps,
                        frames,
                        freq_hz=330 + idx * 110,
                    )
                    output_files.append(fname)
                    clip_outputs[idx] = fname
                record_job_outputs(job, output_files, clip_output_files=clip_outputs)
                finish_job(
                    job,
                    "completed",
                    progress=100,
                    step=len(output_files),
                    total_steps=len(output_files),
                    phase="",
                    message="Done",
                    output_files=output_files,
                )
                return True

            frames = max(17, int(params.get("video_length") or 49))
            fname = f"{stamp}_seed{seed}_{job_id}.mp4"
            _render_deterministic_mp4(
                out_dir / fname,
                width,
                height,
                fps,
                frames,
                freq_hz=440,
            )
            record_job_outputs(job, [fname])
            finish_job(
                job,
                "completed",
                progress=100,
                step=1,
                total_steps=1,
                phase="",
                message="Done",
                output_files=[fname],
            )
            return True
        except Exception as exc:
            finish_job(
                job,
                "failed",
                progress=0,
                step=0,
                total_steps=0,
                phase="",
                message=f"Error: {exc}",
                error=str(exc),
            )
            return False

    llm_service.plan_short_film_from_story = _det_plan_short_film
    llm_service.unload_llm = lambda *a, **kw: {"ok": True}
    dp._ensure_llm_loaded = lambda params: None
    dp._run_planning_v2 = _det_plan_v2
    dp._run_planning_legacy = _det_plan_v2
    dp._run_generation = _det_run_generation


def main() -> None:
    args = _parse_args()
    data_dir = args.data_dir.resolve()
    ready_file = args.ready_file.resolve()
    ui_dist = args.ui_dist.resolve()
    repo_root = Path(__file__).resolve().parents[1]
    app_dir = repo_root / "app"

    _ensure_isolated_dirs(data_dir)
    os.environ["CUE_CONFIG_DIR"] = str(data_dir / "config")
    os.environ["APP_CACHE_DIR"] = str(data_dir / "cache")
    os.environ["APP_SQLITE_PATH"] = str(data_dir / "app_state.sqlite3")
    os.environ["CUE_UI_DIST"] = str(ui_dist)
    os.environ["CUE_OFFLINE_STRICT"] = "1"

    if str(app_dir) not in sys.path:
        sys.path.insert(0, str(app_dir))

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((args.host, args.port))
        port = sock.getsockname()[1]

        sys.argv = [str(app_dir / "launch.py")]
        import launch
        import uvicorn

        _install_deterministic_generators(
            launch_mod=launch,
            data_dir=data_dir,
            seed=args.seed,
        )

        ready_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = ready_file.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"port": port, "pid": os.getpid(), "data_dir": str(data_dir)}),
            encoding="utf-8",
        )
        tmp.replace(ready_file)

        server = uvicorn.Server(
            uvicorn.Config(
                launch.api,
                host=args.host,
                port=port,
                access_log=False,
            )
        )
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
