"""Receipts in docs/ must point at commits this repository actually has.

The 25/11 stabilisation round produced its receipts on local validation
checkouts that were never pushed, so `docs/E3_GPU_ACCEPTANCE_2026-11-25.json`
and friends cite commits that do not exist on `origin/main`. That breaks the
release rule "evidence bound to a single SHA": a reader cannot check out what
the receipt measured. These tests keep the gap visible instead of letting it
grow silently, and they fail as soon as a *new* receipt cites a commit that is
not in the repository.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS = REPO_ROOT / "docs"

COMMIT_KEYS = ("git_commit", "source_commit")

# Receipts whose commit was never published. Each entry states why the
# evidence cannot be reproduced from the remote; the companion test below
# fails once the commit becomes reachable, so the exemption cannot rot.
UNPUBLISHED_COMMITS = {
    "E3_GPU_ACCEPTANCE_2026-11-25.json": (
        "Measured on the local candidate a2ffafc, which was squashed into "
        "66ab73d and never pushed."
    ),
    "E3_GPU_ACCEPTANCE_2026-11-25_7808fc2.json": (
        "Measured on the local candidate 7808fc2, which was never pushed."
    ),
    "MUSICAL_GPU_SENTINEL_2026-11-25_0978815.json": (
        "Measured on the local candidate 0978815, which was never pushed."
    ),
}

# The receipt filename declares the stage it belongs to.
STAGE_BY_PREFIX = {"E0_": "E0", "E3_": "E3"}

# The 16/11 E3 receipt was written by a runner that still reused the E0
# schema, so it declares the wrong stage. The runner now passes stage="E3"
# and refuses an existing --out path; the historical file is kept as measured.
MISLABELLED_STAGE = {
    "E3_GPU_ACCEPTANCE_2026-11-16.json": (
        "Written before scripts/e3_gpu_acceptance.py recorded the real stage."
    ),
}


def _receipts() -> list[Path]:
    return sorted(DOCS.glob("*.json"))


def _commit_fields(payload: object) -> dict[str, str]:
    """Every commit-ish field in a receipt, keyed by its JSON path."""
    found: dict[str, str] = {}

    def walk(node: object, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in COMMIT_KEYS and isinstance(value, str):
                    found[f"{path}{key}"] = value
                walk(value, f"{path}{key}.")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}].")

    walk(payload, "")
    return found


def _commit_exists(sha: str) -> bool:
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def _is_shallow_clone() -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() == "true"


def _require_git_checkout() -> None:
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("not a git checkout — commit provenance cannot be verified")


@pytest.mark.parametrize("receipt", _receipts(), ids=lambda path: path.name)
def test_receipt_commits_exist_in_the_repository(receipt: Path):
    _require_git_checkout()
    commits = _commit_fields(json.loads(receipt.read_text(encoding="utf-8")))
    if not commits:
        pytest.skip("receipt records no commit")

    if receipt.name in UNPUBLISHED_COMMITS:
        pytest.skip(UNPUBLISHED_COMMITS[receipt.name])

    missing = {path: sha for path, sha in commits.items() if not _commit_exists(sha)}
    if missing and _is_shallow_clone():
        pytest.skip(
            "shallow clone — the cited commits cannot be checked. CI checks out "
            "the full history so this guard is enforced there."
        )

    assert not missing, (
        f"{receipt.name} cites commits that are not in this repository: {missing}. "
        "Publish the commit, or record the receipt as unpublished evidence in "
        "UNPUBLISHED_COMMITS with the reason it cannot be reproduced."
    )


def test_unpublished_exemptions_are_still_needed():
    """An exemption that no longer applies must be removed, or it hides drift."""
    _require_git_checkout()
    stale = []
    for name in UNPUBLISHED_COMMITS:
        path = DOCS / name
        if not path.is_file():
            stale.append(f"{name}: receipt no longer exists")
            continue
        commits = _commit_fields(json.loads(path.read_text(encoding="utf-8")))
        if commits and all(_commit_exists(sha) for sha in commits.values()):
            stale.append(f"{name}: its commit is reachable now")

    assert not stale, (
        "These receipts are exempted as unpublished but no longer need it: "
        f"{stale}. Drop them from UNPUBLISHED_COMMITS so the guard covers them."
    )


def test_ci_checks_out_the_history_the_guard_needs():
    """The guard is only real in CI if the job can see the whole history."""
    workflow = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "fetch-depth: 0" in text, (
        "The CI checkout must use fetch-depth: 0. With the default depth of 1 "
        "the commits cited by the receipts in docs/ are absent and this guard "
        "can only skip."
    )


@pytest.mark.parametrize("receipt", _receipts(), ids=lambda path: path.name)
def test_receipt_stage_matches_its_filename(receipt: Path):
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    stage = payload.get("stage") if isinstance(payload, dict) else None
    if not isinstance(stage, str):
        pytest.skip("receipt declares no stage")

    expected = next(
        (value for prefix, value in STAGE_BY_PREFIX.items() if receipt.name.startswith(prefix)),
        None,
    )
    if expected is None:
        pytest.skip("filename does not declare a stage")

    if receipt.name in MISLABELLED_STAGE:
        assert stage != expected, (
            f"{receipt.name} now declares the right stage — remove it from "
            "MISLABELLED_STAGE."
        )
        pytest.skip(MISLABELLED_STAGE[receipt.name])

    assert stage == expected, (
        f"{receipt.name} declares stage {stage!r} but its filename says "
        f"{expected!r}."
    )
