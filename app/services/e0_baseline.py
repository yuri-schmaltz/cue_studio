"""E0 reference projects, baseline receipt schema, and checkpoint assertions.

This module defines the three canonical reference projects for production
optimization (``docs/PLANO_OTIMIZACAO_PRODUCAO.md``) and builds structured
baseline receipts that explicitly distinguish:

- ``measured`` values observed directly during a run
- ``estimated`` values computed by a model/heuristic
- ``missing`` values that could not be measured in the current mode/environment

Receipts intentionally exclude credentials, tokens, and arbitrary user prompts.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
from typing import Any, Mapping, Sequence

from .director.scene_script import parse_scene_script, reconcile_scene_script


MUSICAL_22_SCENE_BOUNDARIES: tuple[int, ...] = (
    0, 10, 21, 32, 43, 54, 66, 78, 89, 101, 112, 124,
    136, 148, 160, 172, 184, 196, 208, 220, 232, 244, 255,
)

MUSICAL_22_SCENE_ACT_ENDS: dict[int, int] = {
    1: 66,
    7: 136,
    13: 208,
    19: 255,
}


def build_musical_22_scene_script() -> str:
    """Build the 4-act, 22-scene, 255-second musical reference script."""
    def _clock(sec: int) -> str:
        return f"{sec // 60:02d}:{sec % 60:02d}"

    blocks: list[str] = []
    for idx, (start, end) in enumerate(
        zip(MUSICAL_22_SCENE_BOUNDARIES, MUSICAL_22_SCENE_BOUNDARIES[1:]),
        start=1,
    ):
        if idx in MUSICAL_22_SCENE_ACT_ENDS:
            act_num = (idx - 1) // 6 + 1
            act_end = MUSICAL_22_SCENE_ACT_ENDS[idx]
            blocks.append(
                f"Ato {act_num} — Musical Sequence {act_num}\n"
                f"{_clock(start)}–{_clock(act_end)} | Act overview"
            )
        blocks.append(
            f"Cena {idx:02d} | {_clock(start)}–{_clock(end)} — Shot {idx}\n"
            f"Wide studio shot of a performer on an illuminated stage, scene {idx}."
        )
    return "\n\n".join(blocks)


@dataclass(frozen=True)
class ReferenceProjectSpec:
    """Immutable definition of one E0 reference production scenario."""

    id: str
    title: str
    pipeline_type: str
    skill_type: str
    target_duration: int
    expected_clips: int
    auto_mode: bool
    resolution: str
    fps: int
    seed: int
    image_model: str
    video_model: str
    scene_description: str
    purpose: str


E0_REFERENCE_PROJECTS: dict[str, ReferenceProjectSpec] = {
    "brief_narrative_3s": ReferenceProjectSpec(
        id="brief_narrative_3s",
        title="Tomada narrativa de 3 s",
        pipeline_type="short_film_story",
        skill_type="short_film",
        target_duration=3,
        expected_clips=1,
        auto_mode=False,
        resolution="512x288",
        fps=24,
        seed=848924477,
        image_model="flux2_klein_9b",
        video_model="ltx2_22B_distilled_1_1",
        scene_description=(
            "A single continuous three-second shot of a small red clay cube "
            "on a plain wooden table. Warm steady light, locked camera. "
            "The cube gently rotates a few degrees. Exactly one scene."
        ),
        purpose="Baseline of single-shot planning, render duration, and frame budget.",
    ),
    "three_clip_reviewed": ReferenceProjectSpec(
        id="three_clip_reviewed",
        title="Producao de tres clipes com revisoes manuais",
        pipeline_type="short_film_story",
        skill_type="short_film",
        target_duration=12,
        expected_clips=3,
        auto_mode=False,
        resolution="512x288",
        fps=24,
        seed=381117052,
        image_model="flux2_klein_9b",
        video_model="ltx2_22B_distilled_1_1",
        scene_description=(
            "Cena 01 | 00:00-00:04 — Morning Desk\n"
            "A ceramic mug rests on a wooden desk in soft morning light.\n\n"
            "Cena 02 | 00:04-00:08 — Rising Steam\n"
            "Steam curls slowly upward as sunlight shifts across the wood grain.\n\n"
            "Cena 03 | 00:08-00:12 — Notebook Placed\n"
            "A hand sets an open paper notebook beside the mug."
        ),
        purpose="Baseline of Wizard, cross-port resume, manual approvals, assembly, and Editor export.",
    ),
    "musical_22_scenes_255s": ReferenceProjectSpec(
        id="musical_22_scenes_255s",
        title="Roteiro musical com 22 cenas e 255 s",
        pipeline_type="music_video",
        skill_type="music_video",
        target_duration=255,
        expected_clips=22,
        auto_mode=False,
        resolution="512x288",
        fps=24,
        seed=424242,
        image_model="flux2_klein_9b",
        video_model="ltx2_22B_distilled_1_1",
        scene_description=build_musical_22_scene_script(),
        purpose="Validate 22-scene script structure and 255s audio reconciliation before full render.",
    ),
}


def validate_musical_22_scene_reference() -> dict[str, Any]:
    """Parse and reconcile the 22-scene, 255s reference script."""
    spec = E0_REFERENCE_PROJECTS["musical_22_scenes_255s"]
    parsed = parse_scene_script(spec.scene_description)
    report = reconcile_scene_script(parsed, float(spec.target_duration))
    expected_spans = list(
        zip(MUSICAL_22_SCENE_BOUNDARIES, MUSICAL_22_SCENE_BOUNDARIES[1:])
    )
    actual_spans = [(int(s.start), int(s.end)) for s in parsed.scenes]
    passed = (
        len(parsed.scenes) == 22
        and actual_spans == expected_spans
        and report.status == "full_track"
        and report.anchored_scene_count == 22
        and report.uncovered_seconds == 0
        and not report.gaps
    )
    return {
        "passed": passed,
        "scene_count": len(parsed.scenes),
        "anchored_scene_count": report.anchored_scene_count,
        "status": report.status,
        "uncovered_seconds": report.uncovered_seconds,
        "gap_count": len(report.gaps),
        "track_duration_seconds": spec.target_duration,
    }


def metric_measured(
    value: Any,
    *,
    unit: str = "",
    source: str = "runtime",
) -> dict[str, Any]:
    """Wrap a directly observed runtime measurement."""
    return {
        "kind": "measured",
        "value": value,
        "unit": unit,
        "source": source,
    }


def metric_estimated(
    value: Any,
    *,
    unit: str = "",
    source: str = "heuristic",
) -> dict[str, Any]:
    """Wrap an estimated/derived metric."""
    return {
        "kind": "estimated",
        "value": value,
        "unit": unit,
        "source": source,
    }


def metric_missing(reason: str, *, unit: str = "") -> dict[str, Any]:
    """Wrap a metric that was not available in the executed environment/mode."""
    return {
        "kind": "missing",
        "value": None,
        "unit": unit,
        "reason": reason,
    }


E0_WIZARD_CHECKPOINTS: tuple[str, ...] = (
    "project_created",
    "draft_saved_before_restart",
    "restarted_on_different_port",
    "draft_resumed_after_restart",
    "production_paused_for_review",
    "production_approved_and_completed",
    "opened_in_editor",
    "editor_exported_valid_mp4",
)


def validate_e0_checkpoints(
    checkpoints: Mapping[str, bool],
    expected: Sequence[str] = E0_WIZARD_CHECKPOINTS,
) -> None:
    """Assert that every required E0 checkpoint succeeded.

    Fails loudly whenever any expected checkpoint or transition is absent
    or false so CI cannot pass silently if a stage is skipped.
    """
    missing = [name for name in expected if name not in checkpoints]
    failed = [name for name in expected if name in checkpoints and not checkpoints[name]]
    if missing or failed:
        parts = []
        if missing:
            parts.append(f"missing={missing}")
        if failed:
            parts.append(f"failed={failed}")
        raise AssertionError(
            "E0 Wizard browser gate failed (" + ", ".join(parts) + ")"
        )


def _percentile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = q * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def summarize_repetitions(
    runs: Sequence[Mapping[str, Any]],
    *,
    metric_keys: Sequence[str] = (
        "queue_ms",
        "load_ms",
        "planning_ms",
        "render_ms",
        "export_ms",
        "total_ms",
        "peak_ram_mb",
        "peak_vram_mib",
        "tokens_per_second",
        "ttft_ms",
    ),
    higher_is_better: Sequence[str] = ("tokens_per_second",),
) -> dict[str, Any]:
    """Summarize comparable repetitions with median, worst, and gated p95."""
    summary: dict[str, Any] = {
        "repetition_count": len(runs),
        "metrics": {},
    }
    for key in metric_keys:
        unit = "ms" if key.endswith("_ms") else (
            "MB" if key.endswith("_mb") else (
                "MiB" if key.endswith("_mib") else "tok/s"
            )
        )
        measured_vals: list[float] = []
        missing_reasons: list[str] = []
        for run in runs:
            entry = (run.get("metrics") or {}).get(key)
            if isinstance(entry, Mapping):
                if entry.get("kind") == "measured" and isinstance(entry.get("value"), (int, float)):
                    measured_vals.append(float(entry["value"]))
                elif entry.get("kind") == "missing" and entry.get("reason"):
                    missing_reasons.append(str(entry["reason"]))
        if not measured_vals:
            reason = missing_reasons[0] if missing_reasons else "No measured samples"
            summary["metrics"][key] = {
                "median": metric_missing(reason, unit=unit),
                "worst": metric_missing(reason, unit=unit),
                "p95": metric_missing(reason, unit=unit),
            }
            continue
        med = round(statistics.median(measured_vals), 3)
        worst_val = min(measured_vals) if key in higher_is_better else max(measured_vals)
        worst = round(worst_val, 3)
        if len(measured_vals) >= 20:
            p95_val = round(_percentile(measured_vals, 0.95), 3)
            p95_entry = metric_measured(p95_val, unit=unit, source="aggregated")
        else:
            p95_entry = metric_missing(
                f"Sample size {len(measured_vals)} < 20; p95 deferred until sufficient samples",
                unit=unit,
            )
        summary["metrics"][key] = {
            "sample_count": len(measured_vals),
            "median": metric_measured(med, unit=unit, source="aggregated"),
            "worst": metric_measured(worst, unit=unit, source="aggregated"),
            "p95": p95_entry,
        }
    return summary


def _run_cmd_quiet(args: Sequence[str], *, cwd: Path | None = None) -> str | None:
    try:
        out = subprocess.check_output(
            list(args),
            cwd=str(cwd) if cwd else None,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=5,
        )
        return out.strip()
    except Exception:
        return None


def collect_environment_metadata(repo_root: Path) -> dict[str, Any]:
    """Collect hardware, git revision, and runtime versions without secrets."""
    git_rev = _run_cmd_quiet(["git", "rev-parse", "HEAD"], cwd=repo_root)
    git_dirty = _run_cmd_quiet(["git", "status", "--porcelain"], cwd=repo_root)
    version_file = repo_root / "VERSION"
    app_version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else None

    torch_ver = None
    cuda_ver = None
    try:
        import torch  # type: ignore

        torch_ver = getattr(torch, "__version__", None)
        cuda_ver = getattr(getattr(torch, "version", None), "cuda", None)
    except Exception:
        pass

    node_ver = _run_cmd_quiet(["node", "--version"])
    ffmpeg_line = _run_cmd_quiet(["ffmpeg", "-version"])
    ffmpeg_ver = ffmpeg_line.splitlines()[0] if ffmpeg_line else None

    llama_bin = repo_root / "app/ckpts/llm/bin/llama-server"
    llama_ver = (
        _run_cmd_quiet([str(llama_bin), "--version"])
        if llama_bin.is_file()
        else None
    )

    ram_total_mb = None
    ram_avail_mb = None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        parsed_mem: dict[str, int] = {}
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            parts = line.split(":")
            if len(parts) == 2:
                kb = parts[1].strip().split()[0]
                if kb.isdigit():
                    parsed_mem[parts[0]] = int(kb)
        if "MemTotal" in parsed_mem:
            ram_total_mb = round(parsed_mem["MemTotal"] / 1024.0, 1)
        if "MemAvailable" in parsed_mem:
            ram_avail_mb = round(parsed_mem["MemAvailable"] / 1024.0, 1)

    gpu_info: dict[str, Any]
    if shutil.which("nvidia-smi"):
        smi = _run_cmd_quiet([
            "nvidia-smi",
            "--query-gpu=name,memory.total,memory.free",
            "--format=csv,noheader,nounits",
        ])
        if smi:
            cols = [c.strip() for c in smi.splitlines()[0].split(",")]
            gpu_info = {
                "name": metric_measured(cols[0], source="nvidia-smi"),
                "vram_total_mib": metric_measured(float(cols[1]), unit="MiB", source="nvidia-smi"),
                "vram_free_mib": metric_measured(float(cols[2]), unit="MiB", source="nvidia-smi"),
            }
        else:
            gpu_info = {
                "name": metric_missing("nvidia-smi returned no GPU"),
                "vram_total_mib": metric_missing("nvidia-smi returned no GPU", unit="MiB"),
                "vram_free_mib": metric_missing("nvidia-smi returned no GPU", unit="MiB"),
            }
    else:
        gpu_info = {
            "name": metric_missing("nvidia-smi unavailable in environment"),
            "vram_total_mib": metric_missing("nvidia-smi unavailable in environment", unit="MiB"),
            "vram_free_mib": metric_missing("nvidia-smi unavailable in environment", unit="MiB"),
        }

    return {
        "revision": {
            "git_commit": git_rev or "unknown",
            "git_dirty": bool(git_dirty),
            "app_version": app_version or "unknown",
        },
        "versions": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "pytorch": torch_ver,
            "cuda": cuda_ver,
            "node": node_ver,
            "ffmpeg": ffmpeg_ver,
            "llama_server": llama_ver,
        },
        "hardware": {
            "cpu_count": os.cpu_count(),
            "ram_total_mb": (
                metric_measured(ram_total_mb, unit="MB", source="/proc/meminfo")
                if ram_total_mb is not None
                else metric_missing("RAM info unavailable", unit="MB")
            ),
            "ram_available_mb": (
                metric_measured(ram_avail_mb, unit="MB", source="/proc/meminfo")
                if ram_avail_mb is not None
                else metric_missing("RAM info unavailable", unit="MB")
            ),
            "gpu": gpu_info,
        },
    }


def build_e0_receipt(
    *,
    repo_root: Path,
    mode: str,
    scenarios: Mapping[str, Any],
    checkpoints: Mapping[str, bool] | None = None,
    stage: str = "E0",
) -> dict[str, Any]:
    """Assemble the canonical E0 baseline JSON receipt."""
    return {
        "schema_version": 1,
        "stage": stage,
        "mode": mode,
        "generated_at_utc": _run_cmd_quiet(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"]) or "",
        "environment": collect_environment_metadata(repo_root),
        "reference_projects": {
            key: {
                "id": spec.id,
                "title": spec.title,
                "pipeline_type": spec.pipeline_type,
                "target_duration_s": spec.target_duration,
                "expected_clips": spec.expected_clips,
                "resolution": spec.resolution,
                "fps": spec.fps,
                "seed": spec.seed,
                "image_model": spec.image_model,
                "video_model": spec.video_model,
            }
            for key, spec in E0_REFERENCE_PROJECTS.items()
        },
        "musical_22_scene_validation": validate_musical_22_scene_reference(),
        "wizard_checkpoints": dict(checkpoints or {}),
        "scenarios": dict(scenarios),
    }


def write_e0_receipt(path: Path, receipt: Mapping[str, Any]) -> None:
    """Atomically persist an E0 baseline receipt JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
