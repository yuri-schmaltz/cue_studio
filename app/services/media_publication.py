"""Validate encoded media contracts and publish artifacts atomically."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Any


FLOW_TOLERANCES: dict[str, dict[str, Any]] = {
    "smoke_3s": {
        "duration_tolerance_sec": 0.25,
        "max_av_drift_sec": 0.25,
        "max_container_drift_sec": 0.25,
        "max_frame_delta": None,
    },
    "exact_export": {
        "duration_tolerance_sec": 0.08,
        "max_av_drift_sec": 0.20,
        "max_container_drift_sec": 0.20,
        "max_frame_delta": 1,
    },
    "multiclip": {
        "duration_tolerance_sec": 0.25,
        "max_av_drift_sec": 0.25,
        "max_container_drift_sec": 0.25,
        "max_frame_delta": 1,
    },
    "scene_timed_master": {
        "duration_tolerance_sec": 0.05,
        "max_av_drift_sec": 0.05,
        "max_container_drift_sec": 0.05,
        "max_frame_delta": 0,
    },
    "take": {
        "duration_tolerance_sec": 0.25,
        "max_av_drift_sec": 0.25,
        "max_container_drift_sec": 0.25,
        "max_frame_delta": 1,
    },
    "default": {
        "duration_tolerance_sec": None,
        "max_av_drift_sec": None,
        "max_container_drift_sec": 0.50,
        "max_frame_delta": None,
    },
}


class MediaValidationError(ValueError):
    """Raised when a media artifact violates its structural or timing contract."""

    def __init__(
        self,
        message: str,
        *,
        reasons: list[str] | None = None,
        receipt: dict[str, Any] | None = None,
        artifact_path: str | None = None,
        quarantined_path: str | None = None,
    ) -> None:
        super().__init__(message)
        self.reasons = list(reasons or ([message] if message else []))
        self.receipt = receipt or {}
        self.artifact_path = artifact_path
        self.quarantined_path = quarantined_path


def _parse_rate(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in {"0/0", "N/A", "nan"}:
        return None
    if "/" in text:
        num_s, den_s = text.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            if den <= 0:
                return None
            rate = num / den
            return rate if math.isfinite(rate) and rate > 0 else None
        except ValueError:
            return None
    try:
        rate = float(text)
        return rate if math.isfinite(rate) and rate > 0 else None
    except ValueError:
        return None


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _parse_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            f = float(value)
            return int(f) if math.isfinite(f) else None
        except (TypeError, ValueError):
            return None


def validation_receipt_path(media_path: Path | str) -> Path:
    """Return the deterministic validation sidecar path for a media artifact."""
    p = Path(media_path)
    return p.with_name(f"{p.name}.validation.json")


def _write_json_atomic(target: Path, payload: dict[str, Any]) -> Path:
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
        return target
    finally:
        tmp_path.unlink(missing_ok=True)


def quarantine_failed_media(
    failed_path: Path | str,
    *,
    destination: Path | str | None = None,
) -> Path | None:
    """Preserve a failed encode/take under a sibling *.failed.* name for inspection."""
    src = Path(failed_path)
    if not src.is_file():
        return None
    anchor = Path(destination) if destination is not None else src
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = anchor.suffix or src.suffix or ".mp4"
    stem = anchor.stem if anchor.name else "artifact"
    if stem.endswith(".failed"):
        target = anchor.parent / f"{stem}.{stamp}{suffix}"
    else:
        target = anchor.parent / f"{stem}.failed.{stamp}{suffix}"
    counter = 1
    while target.exists():
        target = anchor.parent / f"{stem}.failed.{stamp}.{counter}{suffix}"
        counter += 1
    try:
        os.replace(src, target)
    except OSError:
        shutil.copy2(src, target)
        src.unlink(missing_ok=True)
    return target


def probe_media_metrics(path: Path | str, *, count_frames: bool = True) -> dict[str, Any]:
    """Probe video/audio streams, decoded frame counts, and container timing via ffprobe."""
    target = Path(path)
    ffprobe_bin = os.environ.get("FFPROBE_BINARY", "ffprobe")
    result = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            *(["-count_frames"] if count_frames else []),
            "-show_entries",
            (
                "stream=index,codec_type,codec_name,width,height,"
                "r_frame_rate,avg_frame_rate,nb_frames,nb_read_frames,"
                "start_time,duration,sample_rate,channels:"
                "format=duration,size"
            ),
            "-of",
            "json",
            str(target),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    probe = json.loads(result.stdout or "{}")
    streams = probe.get("streams") or []
    fmt = probe.get("format") or {}

    video_stream = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"),
        None,
    )
    if video_stream is None and streams:
        # Backward-compat with test mocks or single-stream outputs omitting codec_type
        first = streams[0]
        if isinstance(first, dict) and ("width" in first or "height" in first):
            video_stream = first

    audio_stream = next(
        (s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"),
        None,
    )

    container_duration = _parse_float(fmt.get("duration"))
    container_size = _parse_int(fmt.get("size"))
    if container_size is None and target.is_file():
        try:
            container_size = int(target.stat().st_size)
        except OSError:
            container_size = None

    video_info: dict[str, Any] | None = None
    if video_stream is not None:
        v_dur = _parse_float(video_stream.get("duration"))
        if v_dur is None:
            v_dur = container_duration
        v_fps = _parse_rate(video_stream.get("avg_frame_rate")) or _parse_rate(
            video_stream.get("r_frame_rate")
        )
        nb_frames = _parse_int(video_stream.get("nb_frames"))
        decoded_frames = _parse_int(video_stream.get("nb_read_frames"))
        if decoded_frames is None:
            decoded_frames = nb_frames
        video_info = {
            "codec": video_stream.get("codec_name"),
            "width": _parse_int(video_stream.get("width")) or 0,
            "height": _parse_int(video_stream.get("height")) or 0,
            "fps": round(v_fps, 6) if v_fps is not None else None,
            "nb_frames": nb_frames,
            "decoded_frames": decoded_frames,
            "start_time": _parse_float(video_stream.get("start_time")) or 0.0,
            "duration": v_dur,
        }

    audio_info: dict[str, Any] | None = None
    if audio_stream is not None:
        a_dur = _parse_float(audio_stream.get("duration"))
        if a_dur is None:
            a_dur = container_duration
        audio_info = {
            "codec": audio_stream.get("codec_name"),
            "sample_rate": _parse_int(audio_stream.get("sample_rate")) or 0,
            "channels": _parse_int(audio_stream.get("channels")) or 0,
            "nb_frames": _parse_int(audio_stream.get("nb_frames")),
            "decoded_frames": _parse_int(audio_stream.get("nb_read_frames")),
            "start_time": _parse_float(audio_stream.get("start_time")) or 0.0,
            "duration": a_dur,
        }

    av_drift_sec: float | None = None
    if (
        video_info is not None
        and audio_info is not None
        and video_info.get("duration") is not None
        and audio_info.get("duration") is not None
    ):
        av_drift_sec = round(abs(video_info["duration"] - audio_info["duration"]), 6)

    container_video_drift_sec: float | None = None
    if (
        video_info is not None
        and video_info.get("duration") is not None
        and container_duration is not None
    ):
        container_video_drift_sec = round(abs(video_info["duration"] - container_duration), 6)

    return {
        "video": video_info,
        "audio": audio_info,
        "container": {
            "duration": container_duration,
            "size_bytes": container_size,
        },
        "av_drift_sec": av_drift_sec,
        "container_video_drift_sec": container_video_drift_sec,
    }


def validate_media_contract(
    path: Path | str,
    *,
    profile: str = "default",
    expected_frames: int | None = None,
    expected_fps: float | None = None,
    expected_duration_sec: float | None = None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    require_audio: bool = False,
    receipt_path: Path | str | None = None,
    artifact_label: str | None = None,
) -> dict[str, Any]:
    """Validate structural, frame-count, duration, and A/V sync contract via ffprobe.

    Persists a structured receipt to ``receipt_path`` when given, even on failure,
    and raises ``MediaValidationError`` if any check fails.
    """
    target = Path(path)
    tol = FLOW_TOLERANCES.get(profile, FLOW_TOLERANCES["default"])
    metrics = probe_media_metrics(target)
    video = metrics.get("video")
    audio = metrics.get("audio")
    container = metrics.get("container") or {}

    reasons: list[str] = []
    if not video:
        reasons.append("Encoded video has no video stream")
    else:
        width = int(video.get("width") or 0)
        height = int(video.get("height") or 0)
        v_dur = video.get("duration")
        if width <= 0 or height <= 0 or v_dur is None or not math.isfinite(v_dur) or v_dur <= 0:
            reasons.append("Encoded video has no valid duration or dimensions")
        if expected_width is not None and width != int(expected_width):
            reasons.append(f"Video width {width} != expected {int(expected_width)}")
        if expected_height is not None and height != int(expected_height):
            reasons.append(f"Video height {height} != expected {int(expected_height)}")
        fps = video.get("fps")
        if expected_fps is not None and (
            fps is None or not math.isclose(fps, expected_fps, rel_tol=1e-4)
        ):
            reasons.append(f"Video FPS {fps} differs from expected {expected_fps:g}")

        decoded_frames = video.get("decoded_frames")
        nb_frames = video.get("nb_frames")
        if decoded_frames is not None and decoded_frames <= 0:
            reasons.append("Decoded frame count is zero")
        if decoded_frames is not None and nb_frames is not None:
            if abs(int(decoded_frames) - int(nb_frames)) > 1:
                reasons.append(
                    f"Container frame count {nb_frames} disagrees with decoded frames {decoded_frames}"
                )

        measured_frames = decoded_frames if decoded_frames is not None else nb_frames
        max_frame_delta = tol.get("max_frame_delta")
        if expected_frames is not None and expected_frames > 0 and measured_frames is not None:
            if max_frame_delta is not None and abs(int(measured_frames) - int(expected_frames)) > int(max_frame_delta):
                reasons.append(
                    f"Decoded frame count {measured_frames} differs from expected {int(expected_frames)} "
                    f"(tolerance ±{int(max_frame_delta)})"
                )

        target_dur = expected_duration_sec
        if target_dur is None and expected_frames is not None and expected_fps:
            target_dur = float(expected_frames) / float(expected_fps)
        dur_tol = tol.get("duration_tolerance_sec")
        if target_dur is not None and target_dur > 0 and dur_tol is not None and v_dur is not None:
            fps_for_tol = float(expected_fps or video.get("fps") or 24.0)
            effective_tol = max(float(dur_tol), (1.0 / max(1.0, fps_for_tol)) if profile != "smoke_3s" else float(dur_tol))
            if abs(float(v_dur) - float(target_dur)) > effective_tol:
                reasons.append(
                    f"Video duration {float(v_dur):.3f}s differs from expected {float(target_dur):.3f}s "
                    f"(tolerance ±{effective_tol:.3f}s)"
                )

        if abs(float(video.get("start_time") or 0.0)) > 0.25:
            reasons.append(f"Video stream start_time is non-zero ({video.get('start_time'):.3f}s)")

    if require_audio:
        if not audio:
            reasons.append("Expected audio stream is missing")
        else:
            if int(audio.get("sample_rate") or 0) <= 0 or int(audio.get("channels") or 0) <= 0:
                reasons.append("Audio stream has invalid sample rate or channel count")
            a_dur = audio.get("duration")
            if a_dur is None or not math.isfinite(a_dur) or a_dur <= 0:
                reasons.append("Audio stream has invalid duration")

    max_av_drift = tol.get("max_av_drift_sec")
    av_drift = metrics.get("av_drift_sec")
    if av_drift is not None and max_av_drift is not None and av_drift > float(max_av_drift):
        reasons.append(
            f"A/V duration drift {av_drift:.3f}s exceeds tolerance {float(max_av_drift):.3f}s"
        )

    max_container_drift = tol.get("max_container_drift_sec")
    container_drift = metrics.get("container_video_drift_sec")
    if (
        container_drift is not None
        and max_container_drift is not None
        and container_drift > float(max_container_drift)
        and (expected_frames is not None or audio is not None or profile != "default")
    ):
        reasons.append(
            f"Container/video duration drift {container_drift:.3f}s exceeds tolerance {float(max_container_drift):.3f}s"
        )

    passed = len(reasons) == 0
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "validated_ts": time.time(),
        "profile": profile,
        "passed": passed,
        "status": "passed" if passed else "failed",
        "reasons": reasons,
        "artifact": {
            "path": str(target),
            "filename": artifact_label or target.name,
            "size_bytes": container.get("size_bytes"),
        },
        "expected": {
            "frames": expected_frames,
            "fps": expected_fps,
            "duration_sec": expected_duration_sec,
            "width": expected_width,
            "height": expected_height,
            "require_audio": bool(require_audio),
        },
        "measured": metrics,
        "tolerances": tol,
    }

    if receipt_path is not None:
        _write_json_atomic(Path(receipt_path), receipt)

    if not passed:
        raise MediaValidationError(
            "; ".join(reasons),
            reasons=reasons,
            receipt=receipt,
            artifact_path=str(target),
        )
    return receipt


def validate_video(path: Path, **kwargs: Any) -> dict[str, Any]:
    """Validate an encoded video file (default backward-compatible contract)."""
    return validate_media_contract(Path(path), **kwargs)


def publish_video(
    destination,
    writer,
    *,
    cancelled=None,
    before_publish=None,
    profile: str = "default",
    expected_frames: int | None = None,
    expected_fps: float | None = None,
    expected_duration_sec: float | None = None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    require_audio: bool = False,
    receipt_path: Path | str | None = None,
    keep_failed: bool = False,
) -> bool:
    """Encode beside the destination; rename only after validation and cancel checks.

    A killed encoder may leave a hidden temporary file. It never overwrites
    the destination or registers that partial file as a completed artifact.
    """
    destination = Path(destination).absolute()
    fd, temporary = tempfile.mkstemp(
        prefix=".cue-encode-",
        suffix=".partial" + destination.suffix,
        dir=destination.parent,
    )
    os.close(fd)
    temporary = Path(temporary)
    try:
        if cancelled and cancelled():
            return False
        if not writer(str(temporary)):
            return False
        try:
            receipt = validate_media_contract(
                temporary,
                profile=profile,
                expected_frames=expected_frames,
                expected_fps=expected_fps,
                expected_duration_sec=expected_duration_sec,
                expected_width=expected_width,
                expected_height=expected_height,
                require_audio=require_audio,
                receipt_path=None,
                artifact_label=destination.name,
            )
        except MediaValidationError as exc:
            quarantined = None
            if keep_failed:
                quarantined = quarantine_failed_media(temporary, destination=destination)
                if quarantined is not None and isinstance(exc.receipt, dict):
                    exc.receipt["quarantined_path"] = str(quarantined)
                    exc.quarantined_path = str(quarantined)
            if receipt_path is not None and isinstance(exc.receipt, dict):
                _write_json_atomic(Path(receipt_path), exc.receipt)
            raise
        with temporary.open("rb") as encoded:
            os.fsync(encoded.fileno())
        if cancelled and cancelled():
            return False
        if before_publish is not None and not before_publish():
            return False
        os.replace(temporary, destination)
        if receipt_path is not None:
            receipt["artifact"]["path"] = str(destination)
            receipt["artifact"]["filename"] = destination.name
            _write_json_atomic(Path(receipt_path), receipt)
        return True
    finally:
        temporary.unlink(missing_ok=True)
