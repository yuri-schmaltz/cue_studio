"""Behaviour of the daily H3 Turbo upstream monitor.

The workflow only checks that the script and the manifest exist, so a monitor
that reported "nothing changed" for the wrong reason would pass CI forever.
The 25/11 plan asks for the three cases that matter: the same revision, a new
revision, and an unavailable upstream — the last one must fail loudly instead
of looking like "no change".

Every response is injected through the `opener` argument, so these tests
never touch the network.
"""
from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path

import pytest

from scripts.check_h3_turbo_upstream import (
    compare_manifest_to_upstream,
    fetch_upstream_state,
    load_manifest,
    write_github_outputs,
)

REPO_ID = "MiniMaxAI/MiniMax-H3-Turbo"
OBSERVED = "a" * 40
NEW_REVISION = "b" * 40


class _FakeResponse(io.StringIO):
    """A context-manager response that `json.load` can read."""

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()
        return False


def _opener(model_payload, tree_payload):
    def opener(request, timeout=30):
        url = request.full_url
        payload = tree_payload if "/tree/" in url else model_payload
        return _FakeResponse(json.dumps(payload))

    return opener


def _manifest(observed: str = OBSERVED, repo_id: str = REPO_ID) -> dict:
    return {
        "repo_id": repo_id,
        "upstream_watch": {
            "observed_main_revision": observed,
            "model_card_url": f"https://huggingface.co/{repo_id}",
        },
    }


def _model_payload(sha: str = OBSERVED) -> dict:
    return {"sha": sha, "lastModified": "2026-11-25T00:00:00.000Z", "siblings": []}


def _tree_payload() -> list:
    return [
        {
            "path": "model-00002-of-00002.safetensors",
            "size": 20,
            "lfs": {"oid": "2" * 64},
            "xetHash": "xet-2",
        },
        {
            "path": "config.json",
            "size": 1,
        },
        {
            "path": "model-00001-of-00002.safetensors",
            "size": 10,
            "lfs": {"oid": "1" * 64},
            "xetHash": "xet-1",
        },
        {
            "path": "tokenizer.bin",
            "size": 5,
        },
    ]


def test_same_revision_reports_no_change():
    upstream = fetch_upstream_state(
        REPO_ID, opener=_opener(_model_payload(OBSERVED), _tree_payload())
    )
    result = compare_manifest_to_upstream(_manifest(OBSERVED), upstream)

    assert result["changed"] is False
    assert result["latest_revision"] == OBSERVED
    assert result["observed_revision"] == OBSERVED


def test_new_revision_reports_a_change():
    upstream = fetch_upstream_state(
        REPO_ID, opener=_opener(_model_payload(NEW_REVISION), _tree_payload())
    )
    result = compare_manifest_to_upstream(_manifest(OBSERVED), upstream)

    assert result["changed"] is True
    assert result["latest_revision"] == NEW_REVISION
    assert result["observed_revision"] == OBSERVED


def test_only_safetensors_are_collected_and_sorted():
    upstream = fetch_upstream_state(
        REPO_ID, opener=_opener(_model_payload(), _tree_payload())
    )

    assert upstream["safetensors"] == [
        "model-00001-of-00002.safetensors",
        "model-00002-of-00002.safetensors",
    ]
    metadata = {item["filename"]: item for item in upstream["safetensor_metadata"]}
    # The content SHA-256 comes from the LFS oid; the xet hash is a different
    # identifier and must not be confused with it.
    assert metadata["model-00001-of-00002.safetensors"]["sha256"] == "1" * 64
    assert metadata["model-00001-of-00002.safetensors"]["xet_hash"] == "xet-1"
    assert metadata["model-00002-of-00002.safetensors"]["size"] == 20


def test_upstream_without_a_revision_is_an_error():
    with pytest.raises(RuntimeError, match="no repository revision"):
        fetch_upstream_state(
            REPO_ID, opener=_opener({"lastModified": "2026-11-25"}, _tree_payload())
        )


def test_upstream_without_a_file_tree_is_an_error():
    with pytest.raises(RuntimeError, match="no repository file tree"):
        fetch_upstream_state(REPO_ID, opener=_opener(_model_payload(), {"path": "x"}))


def test_unreachable_upstream_fails_instead_of_reporting_no_change():
    def opener(request, timeout=30):
        raise urllib.error.URLError("name resolution failed")

    with pytest.raises(urllib.error.URLError):
        fetch_upstream_state(REPO_ID, opener=opener)


def test_manifest_without_a_repo_id_is_rejected(tmp_path: Path):
    broken = tmp_path / "turbo_presets.json"
    broken.write_text(json.dumps({"upstream_watch": {}}), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid H3 Turbo manifest"):
        load_manifest(broken)


def test_model_card_url_falls_back_to_the_repo():
    manifest = {"repo_id": REPO_ID, "upstream_watch": {"observed_main_revision": OBSERVED}}
    upstream = fetch_upstream_state(
        REPO_ID, opener=_opener(_model_payload(), _tree_payload())
    )

    result = compare_manifest_to_upstream(manifest, upstream)

    assert result["model_card_url"] == f"https://huggingface.co/{REPO_ID}"


def test_github_outputs_are_single_line_and_appended(tmp_path: Path):
    output = tmp_path / "github_output"
    output.write_text("existing=1\n", encoding="utf-8")
    result = compare_manifest_to_upstream(
        _manifest(OBSERVED),
        fetch_upstream_state(
            REPO_ID, opener=_opener(_model_payload(NEW_REVISION), _tree_payload())
        ),
    )

    write_github_outputs(output, result)

    lines = output.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "existing=1"
    values = dict(line.split("=", 1) for line in lines[1:])
    assert values["changed"] == "true"
    assert values["repo_id"] == REPO_ID
    assert values["latest_revision"] == NEW_REVISION
    assert values["observed_revision"] == OBSERVED
    # The safetensors list has to survive as one line of JSON.
    assert json.loads(values["safetensors_json"]) == result["safetensors"]
    assert all("\n" not in line for line in lines)
