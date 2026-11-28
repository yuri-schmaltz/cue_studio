#!/usr/bin/env python3
"""Check source upgrade and project preservation using an isolated desktop profile."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def wait_for_worker(host: subprocess.Popen, data: Path, host_log: Path) -> None:
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        if host.poll() is not None:
            raise RuntimeError(f"Desktop exited with code {host.returncode}; see {host_log}")
        for ready_file in data.glob("worker-*.json"):
            try:
                ready = json.loads(ready_file.read_text())
                environ = (Path("/proc") / str(ready["pid"]) / "environ").read_bytes()
                token = next(part.split(b"=", 1)[1].decode() for part in environ.split(b"\0")
                             if part.startswith(b"CUE_DESKTOP_TOKEN="))
                request = urllib.request.Request(
                    f"http://127.0.0.1:{ready['port']}/__desktop/status",
                    headers={"x-cue-desktop-token": token},
                )
                with urllib.request.urlopen(request, timeout=3) as response:
                    if response.status == 200:
                        return
            except (OSError, StopIteration, KeyError, ValueError):
                continue
        time.sleep(0.5)
    raise TimeoutError(f"Updated desktop worker did not become ready; see {host_log}")


def check_upgrade(binary: Path, data: Path, managed: Path, expected_app: Path, previous_app: Path | None) -> dict:
    copied_app = data / "runtime/app"
    if previous_app is not None:
        shutil.copytree(previous_app, copied_app)
    else:
        copied_app.mkdir(parents=True)
        (copied_app / "desktop_worker.py").write_text("# stale source must be replaced before boot\n")
    (data / "runtime/env").symlink_to(managed / "env", target_is_directory=True)
    shutil.copyfile(managed / "runtime-ready.json", data / "runtime/runtime-ready.json")

    preserved = {
        "runtime/app/ckpts/user.gguf": "user weights sentinel",
        "projects/upgrade-fixture/director_draft.json": '{"directorSceneDescription":"Preserve this briefing"}',
        "projects/_director_queue.json": '{"version":1,"entries":[],"paused":true}',
        "last-folder.json": json.dumps(str(data)),
    }
    for name, content in preserved.items():
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    config = data / "config/wgp_config.json"
    config.parent.mkdir()
    config.write_text(json.dumps({
        "upgrade_test_sentinel": "preserve settings",
        "save_path": str(data / "outputs"),
        "services": {"projects_root_path": str(data / "projects")},
    }), encoding="utf-8")
    host_log = data / "host.log"
    env = {**os.environ, "CUE_DESKTOP_DATA_DIR": str(data), "CUE_OFFLINE_STRICT": "1",
           "APPIMAGE_EXTRACT_AND_RUN": "1"}
    env.pop("CUE_DESKTOP_RUNTIME_ROOT", None)
    env.pop("CUE_DESKTOP_PYTHON", None)
    with host_log.open("w") as log:
        host = subprocess.Popen([str(binary)], env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            wait_for_worker(host, data, host_log)
            expected_manifest = (expected_app / "runtime-code-manifest.json").read_bytes()
            expected_revision = hashlib.sha256(expected_manifest).hexdigest()
            assert (copied_app / ".runtime-code-revision").read_text().strip() == expected_revision
            for name, digest in json.loads(expected_manifest)["files"].items():
                assert hashlib.sha256((copied_app / name).read_bytes()).hexdigest() == digest, name
            for name, content in preserved.items():
                assert (data / name).read_text(encoding="utf-8") == content, name
            assert json.loads(config.read_text())["upgrade_test_sentinel"] == "preserve settings"
            return {
                "status": "passed", "binary": str(binary), "source_revision": expected_revision,
                "previous_source": str(previous_app) if previous_app else "stale-source fixture",
                "http_ready": True, "preserved": [*preserved, "config/wgp_config.json"],
            }
        finally:
            try:
                os.killpg(host.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                host.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(host.pid, signal.SIGKILL)
                host.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--managed-runtime", type=Path, default=Path.home() / ".local/share/studio.cue.desktop/runtime")
    parser.add_argument("--expected-app", type=Path, default=ROOT / "ui/src-tauri/runtime/app")
    parser.add_argument("--previous-app", type=Path)
    parser.add_argument("--artifacts", type=Path)
    args = parser.parse_args()
    if args.artifacts:
        args.artifacts.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="cue-desktop-upgrade-") as directory:
        data = Path(directory)
        try:
            report = check_upgrade(args.binary.resolve(), data, args.managed_runtime.resolve(),
                                   args.expected_app.resolve(), args.previous_app)
            if args.artifacts:
                (args.artifacts / "report.json").write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps(report, indent=2))
        finally:
            if args.artifacts:
                for name in ("host.log", "desktop-worker.log"):
                    if (data / name).is_file():
                        shutil.copyfile(data / name, args.artifacts / name)


if __name__ == "__main__":
    main()
