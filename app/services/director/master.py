"""Build the output contract for a saved Director timeline."""

import math
import subprocess
from pathlib import Path

from services.media_publication import probe_media_metrics


def pipeline_master_filename(output_files: list[str], *, require_joined: bool) -> str | None:
    for filename in reversed(output_files):
        path = Path(filename)
        if path.suffix.lower() not in {".mp4", ".mkv", ".mov", ".webm"}:
            continue
        if not require_joined or path.stem.lower().endswith("_multiclip"):
            return filename
    return None


def _positive_number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def saved_master_contract(state: dict, video_files: list[str], audio_path: str | None) -> dict:
    snapshot = state.get("_params_snapshot") or {}
    profiles = (
        state.get("video_execution_profile"),
        snapshot.get("_director_video_execution_profile"),
        snapshot.get("video_execution_profile"),
    )
    fps = next(
        (rate for profile in profiles if isinstance(profile, dict)
         if (rate := _positive_number(profile.get("fps"))) is not None),
        None,
    )
    total_frames = 0
    has_audio = []
    for index, (clip, path) in enumerate(zip(state["clips"], video_files), start=1):
        try:
            media = probe_media_metrics(path, count_frames=False)
        except (subprocess.SubprocessError, ValueError) as exc:
            raise ValueError(f"Could not read video for clip {index}: {Path(path).name}") from exc
        video = media.get("video") or {}
        rate = _positive_number(video.get("fps"))
        duration = _positive_number(video.get("duration"))
        if not rate or not duration:
            raise ValueError(f"Clip {index} does not have a valid video stream")
        if fps is None:
            fps = rate
        if not math.isclose(rate, fps, rel_tol=1e-4):
            raise ValueError(f"Clip {index} has {rate:g} FPS but the timeline requires {fps:g} FPS")

        planned_frames = _positive_number((clip.get("planned_clip") or {}).get("duration_frames"))
        measured_frames = video.get("nb_frames") or round(duration * fps)
        total_frames += int(planned_frames or measured_frames)
        has_audio.append(bool(media.get("audio")))

    if not audio_path and any(has_audio) and not all(has_audio):
        raise ValueError("Some clips are missing embedded audio. Restore their audio or provide a soundtrack before rejoining.")
    return {
        "profile": "multiclip",
        "expected_frames": total_frames,
        "expected_fps": fps,
        "require_audio": bool(audio_path or any(has_audio)),
    }
