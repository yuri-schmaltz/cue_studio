#!/usr/bin/env python3
"""Verify cuts against the original takes after GPU acceptance of the musical."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "app")]

from app.services.reference_acceptance import file_hash  # noqa: E402
from services.director.clip_schedule import anchored_clip_frame_schedule  # noqa: E402
from services.director.master import pipeline_master_filename  # noqa: E402
from services.e0_baseline import MUSICAL_22_SCENE_BOUNDARIES  # noqa: E402
from services.media_publication import validate_media_contract  # noqa: E402

FPS = 25
WIDTH, HEIGHT = 224, 128
FRAME_BYTES = WIDTH * HEIGHT * 3
MAX_MATCH_ERROR = 4.0
MIN_CROSSED_MARGIN = 0.5
CUTS_PER_SHEET = 7
FFMPEG = os.environ.get("FFMPEG_BINARY", "ffmpeg")


def _expected_windows(mode: str) -> list[tuple[int, float, float]]:
    windows = []
    bounds = MUSICAL_22_SCENE_BOUNDARIES
    for scene, (start, end) in enumerate(zip(bounds, bounds[1:]), start=1):
        edges = [start + (end - start) * index / 4 for index in range(5)]
        windows.extend((scene, left, right) for left, right in zip(edges, edges[1:]))
    if mode == "tail":
        return windows[-2:]
    if mode == "full":
        return windows
    raise ValueError(f"Unknown GPU acceptance scope: {mode}")


def _frames(path: Path, indices: set[int]) -> dict[int, bytes]:
    ordered = sorted(indices)
    select = "+".join(f"eq(n\\,{index})" for index in ordered)
    pixels = subprocess.check_output([
        FFMPEG, "-v", "error", "-xerror", "-threads", "1", "-filter_threads", "1",
        "-i", str(path), "-map", "0:v:0", "-an", "-vf",
        f"select={select},scale={WIDTH}:{HEIGHT}", "-fps_mode", "passthrough",
        "-frames:v", str(len(ordered)), "-threads", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ], timeout=120)
    if len(pixels) != FRAME_BYTES * len(ordered):
        raise ValueError(f"Missing decoded frames {ordered} in {path.name}")
    return {
        index: pixels[offset * FRAME_BYTES:(offset + 1) * FRAME_BYTES]
        for offset, index in enumerate(ordered)
    }


def _error(first: bytes, second: bytes) -> float:
    return sum(abs(a - b) for a, b in zip(first, second, strict=True)) / FRAME_BYTES


def _write_sheets(folder: Path, cuts: list[dict], master_frames: dict[int, bytes]) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=False)
    sheets = []
    for start in range(0, len(cuts), CUTS_PER_SHEET):
        group = cuts[start:start + CUTS_PER_SHEET]
        name = f"cuts-{start + 1:02}-{start + len(group):02}.png"
        pixels = b"".join(master_frames[cut["frame"] + offset] for cut in group for offset in (-1, 0))
        subprocess.run([
            FFMPEG, "-v", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
            "-video_size", f"{WIDTH}x{HEIGHT}", "-i", "-", "-vf", f"tile=2x{len(group)}",
            "-frames:v", "1", "-threads", "1", "-update", "1", str(folder / name),
        ], input=pixels, check=True, timeout=30)
        sheets.append({"file": name, "rows": [cut["frame"] for cut in group]})
    return sheets


def check_master(checkpoint: Path, gpu_receipt: Path, contacts: Path | None = None) -> dict:
    state = json.loads(checkpoint.read_text(encoding="utf-8"))
    gpu = json.loads(gpu_receipt.read_text(encoding="utf-8"))
    if state.get("status") != "completed" or not (state.get("master_validation") or {}).get("passed"):
        raise ValueError("Checkpoint has no completed, validated master")
    mode = gpu["validation_mode"]
    expected = _expected_windows(mode)
    clips = state["clips"]
    plans = [clip["planned_clip"] for clip in clips]
    if [(plan["scene_index"], plan["start"], plan["end"]) for plan in plans] != expected:
        raise ValueError("Checkpoint does not match the reference scene windows")
    if gpu["source_spans_seconds"] != [[start, end] for _, start, end in expected]:
        raise ValueError("GPU receipt does not match the reference scene windows")

    filename = pipeline_master_filename(state["output_files"], require_joined=True)
    if not filename:
        raise ValueError("Checkpoint has no joined master")
    master = checkpoint.parent / Path(filename).name
    digest = file_hash(master)
    if digest != gpu["master_sha256"]:
        raise ValueError("Master SHA-256 differs from the GPU receipt")
    counts = anchored_clip_frame_schedule(plans, FPS)
    total = sum(counts)
    probe = validate_media_contract(
        master, profile="scene_timed_master", expected_frames=total, expected_fps=FPS,
        expected_duration_sec=total / FPS, require_audio=True,
    )
    measured = probe["measured"]
    if measured["video"]["decoded_frames"] != total:
        raise ValueError("Decoded master has a different frame count from the reference")
    if abs(measured["audio"]["duration"] - total / FPS) > probe["tolerances"]["duration_tolerance_sec"]:
        raise ValueError("Master audio does not cover the requested timeline")

    boundaries = [0]
    for count in counts:
        boundaries.append(boundaries[-1] + count)
    sample_indices = {0, total - 1}
    for frame in boundaries[1:-1]:
        sample_indices.update((frame - 1, frame))
    master_frames = _frames(master, sample_indices)

    takes, cuts = [], []
    previous_frame = None
    for index, (clip, count, offset) in enumerate(zip(clips, counts, boundaries[:-1], strict=True)):
        source = checkpoint.parent / Path(clip["video_filename"]).name
        last = count - 1
        frames = _frames(source, {0, last})
        first_error = _error(master_frames[offset], frames[0])
        takes.append({
            "filename": source.name,
            "sha256": file_hash(source),
            "first_frame_error": round(first_error, 3),
            "last_frame_error": round(_error(master_frames[offset + last], frames[last]), 3),
        })
        if previous_frame is not None:
            before = takes[-2]["last_frame_error"]
            crossed = min(
                _error(master_frames[offset - 1], frames[0]) - before,
                _error(master_frames[offset], previous_frame) - first_error,
            )
            cuts.append({
                "frame": offset, "master_seconds": offset / FPS,
                "scene_before": plans[index - 1]["scene_index"], "scene_after": plans[index]["scene_index"],
                "before_error": before, "after_error": round(first_error, 3),
                "distinguishable_from_opposite_side": crossed >= MIN_CROSSED_MARGIN,
            })
        previous_frame = frames[last]
    visual_cuts = [cut for cut in cuts if cut["scene_before"] != cut["scene_after"]] if mode == "full" else cuts
    ambiguous = [cut["frame"] for cut in visual_cuts if not cut["distinguishable_from_opposite_side"]]
    sheets = _write_sheets(contacts, visual_cuts, master_frames) if contacts is not None else []
    maximum = max(max(take["first_frame_error"], take["last_frame_error"]) for take in takes)
    return {
        "source_commit": gpu["source_commit"], "scope": mode,
        "master_sha256": digest, "media_validation": probe,
        "max_match_error": maximum, "match_error_limit": MAX_MATCH_ERROR,
        "frames_match_source_takes": maximum <= MAX_MATCH_ERROR,
        "cuts_requiring_visual_confirmation": ambiguous,
        "cuts": cuts, "take_samples": takes, "contact_sheets": sheets,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("gpu_receipt", type=Path)
    parser.add_argument("--contacts", type=Path, help="New directory for the scene-cut contact sheets")
    args = parser.parse_args()
    try:
        report = check_master(args.checkpoint, args.gpu_receipt, args.contacts)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(report, indent=2))
    return 0 if report["frames_match_source_takes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
