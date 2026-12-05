"""The CLI wheel has to work outside the checkout.

The 25/11 audit found `cue-studio --help` dying with
``ModuleNotFoundError: No module named 'app'`` after installing the wheel,
and the existing CLI tests never caught it because they drive the module
in-process, inside the checkout, with Click's CliRunner.

This test builds the wheel from a clean ``git archive`` of HEAD, installs
it into a fresh virtual environment with only its declared dependencies and
runs the console scripts from a directory that is not the repository. It is
marked ``smoke`` because it needs a build backend, a network install and a
subprocess per command; run it with ``-m smoke``.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.smoke

# The wheel must carry the CLI and the one app service it uses — and must
# not carry the app itself.
EXPECTED_WHEEL_MEMBERS = {
    "app/cli.py",
    "app/services/style_bible/__init__.py",
    "app/services/style_bible/anchors.py",
    "app/services/style_bible/builder.py",
    "app/services/style_bible/registry.py",
}


def _run(args: list[str], cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=600, env=env)


def _run_bytes(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """Same as :func:`_run` but keeps stdout binary (a git archive is a tar)."""
    return subprocess.run(args, cwd=cwd, capture_output=True, timeout=600)


@pytest.fixture(scope="module")
def installed_cli(tmp_path_factory) -> dict[str, Path]:
    """Wheel built from a clean archive, installed in an empty venv."""
    if shutil.which("git") is None:
        pytest.skip("git is required to build the wheel from a clean tree")

    workspace = tmp_path_factory.mktemp("cli-wheel")
    source = workspace / "src"
    source.mkdir()
    archive = _run_bytes(["git", "archive", "HEAD"], cwd=REPO_ROOT)
    if archive.returncode != 0:
        pytest.skip(f"git archive failed: {archive.stderr[-400:]!r}")
    subprocess.run(["tar", "-x", "-C", str(source)], input=archive.stdout, check=True)

    dist = workspace / "dist"
    if importlib.util.find_spec("build") is None:
        pytest.skip("the `build` backend is not installed")
    build = _run([sys.executable, "-m", "build", "--wheel", "--outdir", str(dist)], cwd=source)
    assert build.returncode == 0, (
        "the wheel does not build — a packaging error must fail this gate, "
        f"not skip it:\n{build.stderr[-2000:]}"
    )
    wheels = sorted(dist.glob("*.whl"))
    assert len(wheels) == 1, f"expected one wheel, got {[w.name for w in wheels]}"
    wheel = wheels[0]

    with zipfile.ZipFile(wheel) as members:
        names = set(members.namelist())
    missing = EXPECTED_WHEEL_MEMBERS - names
    assert not missing, f"wheel is missing the CLI slice: {sorted(missing)}"
    assert not any(name.startswith("app/") and name.count("/") == 1 and name != "app/cli.py"
                   for name in names), (
        "the wheel must not ship the rest of app/ (model code, mixed license): "
        f"{sorted(n for n in names if n.startswith('app/'))}"
    )

    env_dir = workspace / "venv"
    created = _run([sys.executable, "-m", "venv", "--clear", str(env_dir)], cwd=workspace)
    assert created.returncode == 0, f"could not create a venv:\n{created.stderr[-2000:]}"
    python = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    install = _run(
        [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", str(wheel)],
        cwd=workspace,
    )
    assert install.returncode == 0, f"wheel install failed:\n{install.stderr[-2000:]}"

    scripts = env_dir / ("Scripts" if os.name == "nt" else "bin")
    return {
        "workspace": workspace,
        "wheel": wheel,
        "python": python,
        "cue-studio": scripts / ("cue-studio.exe" if os.name == "nt" else "cue-studio"),
        "cue": scripts / ("cue.exe" if os.name == "nt" else "cue"),
    }


def _outside_checkout(workspace: Path) -> Path:
    """A cwd that is not the repository, so nothing resolves by accident."""
    outside = workspace / "outside"
    outside.mkdir(exist_ok=True)
    return outside


def test_declared_dependencies_are_installed(installed_cli):
    """Click has to arrive with the wheel, not by luck of the environment."""
    result = _run(
        [str(installed_cli["python"]), "-c", "import click; print(click.__version__)"],
        cwd=_outside_checkout(installed_cli["workspace"]),
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("alias", ["cue-studio", "cue"])
def test_aliases_run_outside_the_checkout(installed_cli, alias):
    cwd = _outside_checkout(installed_cli["workspace"])
    help_result = _run([str(installed_cli[alias]), "--help"], cwd=cwd)
    assert help_result.returncode == 0, help_result.stderr
    assert "style-bible" in help_result.stdout

    status_result = _run([str(installed_cli[alias]), "status"], cwd=cwd)
    assert status_result.returncode == 0, status_result.stderr
    assert "Cue Studio v" in status_result.stdout
    # No repo root exists for an installed wheel, and the paths must not
    # point into site-packages.
    assert "site-packages" not in status_result.stdout, status_result.stdout


def test_style_bible_operation_works_outside_the_checkout(installed_cli, tmp_path):
    """A real Style Bible round-trip, with the registry in a temp dir."""
    cwd = _outside_checkout(installed_cli["workspace"])
    bible_dir = tmp_path / "bibles"
    bible_dir.mkdir()
    bible = {
        "metadata": {"id": "wheel-probe", "title": "Wheel Probe"},
        "characters": {},
        "environments": {},
        "loras": {},
    }
    (bible_dir / "wheel-probe.json").write_text(json.dumps(bible), encoding="utf-8")

    env = dict(os.environ)
    env["CUE_STYLE_BIBLE_DIR"] = str(bible_dir)
    listing = _run([str(installed_cli["cue-studio"]), "style-bible", "list"], cwd=cwd, env=env)
    assert listing.returncode == 0, listing.stderr
    assert "wheel-probe" in listing.stdout

    shown = _run([str(installed_cli["cue-studio"]), "style-bible", "show", "wheel-probe"], cwd=cwd, env=env)
    assert shown.returncode == 0, shown.stderr
    assert "Wheel Probe" in shown.stdout


def test_offline_strict_fails_closed_without_the_app(installed_cli):
    """The flag promises blocked egress; a wheel that cannot enforce it refuses."""
    cwd = _outside_checkout(installed_cli["workspace"])
    result = _run([str(installed_cli["cue-studio"]), "--offline-strict", "status"], cwd=cwd)
    assert result.returncode != 0
    assert "offline-strict" in (result.stderr + result.stdout)
