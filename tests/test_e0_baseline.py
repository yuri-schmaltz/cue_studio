"""Fast unit tests for E0 reference projects, receipts, and checkpoint gates."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

from services.e0_baseline import (  # noqa: E402
    E0_REFERENCE_PROJECTS,
    E0_WIZARD_CHECKPOINTS,
    build_e0_receipt,
    metric_estimated,
    metric_measured,
    metric_missing,
    summarize_repetitions,
    validate_e0_checkpoints,
    validate_musical_22_scene_reference,
)


def test_three_reference_projects_are_fixed():
    assert set(E0_REFERENCE_PROJECTS.keys()) == {
        "brief_narrative_3s",
        "three_clip_reviewed",
        "musical_22_scenes_255s",
    }
    assert E0_REFERENCE_PROJECTS["brief_narrative_3s"].target_duration == 3
    assert E0_REFERENCE_PROJECTS["brief_narrative_3s"].expected_clips == 1
    assert E0_REFERENCE_PROJECTS["three_clip_reviewed"].expected_clips == 3
    assert E0_REFERENCE_PROJECTS["three_clip_reviewed"].auto_mode is False
    assert E0_REFERENCE_PROJECTS["musical_22_scenes_255s"].target_duration == 255
    assert E0_REFERENCE_PROJECTS["musical_22_scenes_255s"].expected_clips == 22


def test_musical_22_scene_reference_validates_full_255s_track():
    result = validate_musical_22_scene_reference()
    assert result["passed"] is True
    assert result["scene_count"] == 22
    assert result["anchored_scene_count"] == 22
    assert result["status"] == "full_track"
    assert result["uncovered_seconds"] == 0
    assert result["gap_count"] == 0


def test_repetition_summary_computes_median_and_worst_and_gates_p95():
    runs = [
        {
            "metrics": {
                "total_ms": metric_measured(1200.0, unit="ms"),
                "tokens_per_second": metric_measured(18.0, unit="tok/s"),
                "peak_vram_mib": metric_missing("CPU deterministic mode", unit="MiB"),
            }
        },
        {
            "metrics": {
                "total_ms": metric_measured(1000.0, unit="ms"),
                "tokens_per_second": metric_measured(22.0, unit="tok/s"),
                "peak_vram_mib": metric_missing("CPU deterministic mode", unit="MiB"),
            }
        },
        {
            "metrics": {
                "total_ms": metric_measured(1500.0, unit="ms"),
                "tokens_per_second": metric_measured(15.0, unit="tok/s"),
                "peak_vram_mib": metric_missing("CPU deterministic mode", unit="MiB"),
            }
        },
    ]

    summary = summarize_repetitions(
        runs,
        metric_keys=("total_ms", "tokens_per_second", "peak_vram_mib"),
    )
    assert summary["repetition_count"] == 3
    assert summary["metrics"]["total_ms"]["median"]["value"] == 1200.0
    assert summary["metrics"]["total_ms"]["worst"]["value"] == 1500.0
    assert summary["metrics"]["total_ms"]["p95"]["kind"] == "missing"

    # Throughput worst is the minimum, not maximum.
    assert summary["metrics"]["tokens_per_second"]["median"]["value"] == 18.0
    assert summary["metrics"]["tokens_per_second"]["worst"]["value"] == 15.0

    # Missing metrics remain explicitly missing.
    assert summary["metrics"]["peak_vram_mib"]["median"]["kind"] == "missing"

    many_runs = [
        {"metrics": {"total_ms": metric_measured(100.0 + i, unit="ms")}}
        for i in range(20)
    ]
    summary_20 = summarize_repetitions(many_runs, metric_keys=("total_ms",))
    assert summary_20["metrics"]["total_ms"]["p95"]["kind"] == "measured"


def test_checkpoint_gate_fails_when_checkpoint_or_transition_is_removed():
    all_ok = {name: True for name in E0_WIZARD_CHECKPOINTS}
    validate_e0_checkpoints(all_ok)

    for removed in E0_WIZARD_CHECKPOINTS:
        dropped = {k: v for k, v in all_ok.items() if k != removed}
        with pytest.raises(AssertionError, match=removed):
            validate_e0_checkpoints(dropped)

        false_state = {**all_ok, removed: False}
        with pytest.raises(AssertionError, match=removed):
            validate_e0_checkpoints(false_state)


def test_receipt_distinguishes_measured_estimated_and_missing_without_secrets():
    receipt = build_e0_receipt(
        repo_root=ROOT,
        mode="deterministic",
        checkpoints={name: True for name in E0_WIZARD_CHECKPOINTS},
        scenarios={
            "three_clip_reviewed": {
                "timings": {
                    "total_ms": metric_measured(3450.0, unit="ms"),
                    "estimated_gpu_ms": metric_estimated(420000.0, unit="ms"),
                    "peak_vram_mib": metric_missing("No GPU in CI", unit="MiB"),
                }
            }
        },
    )
    serialized = json.dumps(receipt)
    assert '"kind": "measured"' in serialized
    assert '"kind": "estimated"' in serialized
    assert '"kind": "missing"' in serialized
    assert "x-cue-desktop-token" not in serialized.lower()
