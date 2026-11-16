"""Real-browser E2E test for E0 Wizard -> cross-port resume -> Editor export.

Runs against a real FastAPI backend in an isolated temporary directory with
deterministic Pillow + FFmpeg media generation (no GPU weights required).

Invoke locally or in CI with:
    ./app/env/bin/python -m pytest tests/test_wizard_e2e_browser.py -m browser -v
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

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
    validate_e0_checkpoints,
    write_e0_receipt,
)

pytestmark = pytest.mark.browser


def _start_backend(
    *,
    data_dir: Path,
    ready_file: Path,
    log_path: Path,
    ui_dist: Path,
) -> tuple[subprocess.Popen, int]:
    ready_file.unlink(missing_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_fh = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(ROOT / "scripts" / "e0_deterministic_server.py"),
            "--data-dir",
            str(data_dir),
            "--ready-file",
            str(ready_file),
            "--ui-dist",
            str(ui_dist),
            "--port",
            "0",
        ],
        cwd=str(ROOT),
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    proc._e0_log_fh = log_fh  # type: ignore[attr-defined]
    deadline = time.monotonic() + 90.0
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            log_fh.flush()
            tail = log_path.read_text(encoding="utf-8")[-3000:]
            raise RuntimeError(f"Deterministic backend exited early ({proc.returncode}):\n{tail}")
        if ready_file.exists():
            info = json.loads(ready_file.read_text(encoding="utf-8"))
            port = int(info["port"])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health/version", timeout=5) as resp:
                if resp.status == 200:
                    return proc, port
        time.sleep(0.25)
    raise TimeoutError("Deterministic backend did not become ready within 90s")


def _stop_backend(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
    finally:
        log_fh = getattr(proc, "_e0_log_fh", None)
        if log_fh is not None:
            log_fh.close()


def _ffprobe_stream_summary(path: Path) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,duration,nb_frames,width,height",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    v_stream = next(s for s in data["streams"] if s.get("codec_type") == "video")
    return {
        "container_seconds": float(data["format"]["duration"]),
        "video_seconds": float(v_stream["duration"]),
        "video_frames": int(v_stream.get("nb_frames") or 0),
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
    }


def _dismiss_startup_overlays(page) -> None:
    welcome_btn = page.get_by_role("button", name="Get started")
    if welcome_btn.count():
        welcome_btn.first.click()
    # PreflightBanner renders asynchronously after /api/v1/system/preflight;
    # dismiss it when CUDA is absent in CPU-only / CI environments so it
    # doesn't sit over the top navigation bar.
    dismiss_btn = page.get_by_role("button", name="Dismiss")
    if dismiss_btn.count():
        dismiss_btn.first.click()


def run_wizard_e2e_journey(work_dir: Path, artifacts_dir: Path) -> dict:
    """Execute the full Wizard -> restart -> approve -> Editor export journey."""
    from playwright.sync_api import expect, sync_playwright

    ui_dist = ROOT / "ui" / "dist"
    if not (ui_dist / "index.html").is_file():
        raise RuntimeError(f"Compiled UI missing at {ui_dist}. Run: cd ui && npm run build")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg and ffprobe are required for E0 browser E2E")

    data_dir = work_dir / "backend_data"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    spec = E0_REFERENCE_PROJECTS["three_clip_reviewed"]

    checkpoints: dict[str, bool] = {name: False for name in E0_WIZARD_CHECKPOINTS}
    console_errors: list[str] = []
    page_errors: list[str] = []

    proc1 = None
    proc2 = None
    t0 = time.monotonic()

    try:
        proc1, port1 = _start_backend(
            data_dir=data_dir,
            ready_file=work_dir / "ready1.json",
            log_path=artifacts_dir / "backend_run1.log",
            ui_dist=ui_dist,
        )
        t_boot1_ms = round((time.monotonic() - t0) * 1000.0, 2)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                # --- Session 1 on port1: create project + save draft ---
                ctx1 = browser.new_context(viewport={"width": 1440, "height": 960})
                page1 = ctx1.new_page()
                page1.set_default_timeout(30000)
                page1.on("pageerror", lambda err: page_errors.append(str(err)))
                page1.on(
                    "console",
                    lambda msg: console_errors.append(msg.text)
                    if msg.type == "error"
                    else None,
                )

                page1.goto(f"http://127.0.0.1:{port1}/", wait_until="networkidle")
                _dismiss_startup_overlays(page1)

                page1.get_by_role("button", name="New project").click()
                page1.locator("#project-name").fill("e0-wizard-smoke")
                page1.get_by_role("radio", name="Short Film").click()
                page1.get_by_role("button", name="Wizard", exact=True).click()
                page1.get_by_role("button", name="Create project").click()

                expect(page1.get_by_text("WIZARD · e0-wizard-smoke")).to_be_visible()
                checkpoints["project_created"] = True

                # Step 1 (Base): Short film from a story, 12s -> 3 scenes
                page1.get_by_role("button", name="From a story").click()
                page1.get_by_label("Target duration (seconds)").fill(str(spec.target_duration))
                page1.get_by_role("button", name="Continue").click()
                expect(page1.get_by_role("heading", name="2. Story")).to_be_visible()

                # Step 2 (Story): enter 3-scene script and await server draft save
                with page1.expect_response(
                    lambda r: "/api/v1/workspaces/e0-wizard-smoke/director-draft" in r.url
                    and r.request.method == "PUT"
                    and r.status == 200,
                    timeout=15000,
                ):
                    page1.get_by_label("Story and scenes").fill(spec.scene_description)
                checkpoints["draft_saved_before_restart"] = True
                ctx1.close()

                # --- Restart backend on a DIFFERENT port ---
                _stop_backend(proc1)
                proc1 = None
                proc2, port2 = _start_backend(
                    data_dir=data_dir,
                    ready_file=work_dir / "ready2.json",
                    log_path=artifacts_dir / "backend_run2.log",
                    ui_dist=ui_dist,
                )
                assert port2 != port1, f"Expected restart on a different port, got {port2}"
                checkpoints["restarted_on_different_port"] = True

                # --- Session 2 on port2 (fresh context / empty localStorage) ---
                ctx2 = browser.new_context(viewport={"width": 1440, "height": 960})
                page2 = ctx2.new_page()
                page2.set_default_timeout(45000)
                page2.on("pageerror", lambda err: page_errors.append(str(err)))
                page2.on(
                    "console",
                    lambda msg: console_errors.append(msg.text)
                    if msg.type == "error"
                    else None,
                )

                try:
                    page2.goto(f"http://127.0.0.1:{port2}/", wait_until="networkidle")
                    _dismiss_startup_overlays(page2)

                    page2.locator("#tab-wizard").click()
                    expect(page2.get_by_text("WIZARD · e0-wizard-smoke")).to_be_visible()
                    expect(page2.get_by_role("heading", name="2. Story")).to_be_visible()
                    expect(page2.get_by_label("Story and scenes")).to_have_value(
                        spec.scene_description
                    )
                    checkpoints["draft_resumed_after_restart"] = True

                    # Step 2 -> 3 (References) -> 4 (Format) -> 5 (Production)
                    page2.get_by_role("button", name="Continue").click()
                    expect(page2.get_by_role("heading", name="3. References")).to_be_visible()
                    page2.get_by_role("button", name="Continue").click()
                    expect(page2.get_by_role("heading", name="4. Format")).to_be_visible()
                    page2.get_by_role("button", name="Continue").click()
                    expect(page2.get_by_role("heading", name="5. Production")).to_be_visible()

                    t_prod_start = time.monotonic()
                    page2.get_by_role("button", name="Start guided production").click()

                    # Checkpoint 1: Review clip plan
                    expect(page2.get_by_role("heading", name="Review clip plan")).to_be_visible(
                        timeout=30000
                    )
                    checkpoints["production_paused_for_review"] = True
                    page2.get_by_role("button", name="Approve all clips").click()
                    page2.get_by_role("button", name="Continue with approved plan").click()

                    # Checkpoint 2: Approve storyboard
                    expect(page2.get_by_role("heading", name="Approve storyboard")).to_be_visible(
                        timeout=45000
                    )
                    page2.get_by_role("button", name="Approve all clips").click()
                    page2.get_by_role("button", name="Prepare final render plan").click()

                    # Checkpoint 3: Approve final render request
                    expect(
                        page2.get_by_role("heading", name="Approve final render request")
                    ).to_be_visible(timeout=30000)
                    page2.get_by_role("button", name="Approve all clips").click()
                    page2.get_by_role("button", name="Generate approved video").click()

                    # Wait for completion -> Wizard auto-advances to Results or shows completion
                    expect(page2.get_by_role("heading", name="6. Results")).to_be_visible(
                        timeout=90000
                    )
                    t_prod_ms = round((time.monotonic() - t_prod_start) * 1000.0, 2)
                    checkpoints["production_approved_and_completed"] = True

                    # Assemble full video & open in Editor
                    page2.get_by_role("button", name="Assemble full video").click()
                    expect(page2.get_by_text("Video assembled:")).to_be_visible(timeout=45000)

                    page2.get_by_role("button", name="Finish in Editor").click()
                    expect(page2.locator("#tab-editor")).to_have_attribute(
                        "aria-selected", "true", timeout=30000
                    )
                    checkpoints["opened_in_editor"] = True

                    # Export from Editor using real FFmpeg
                    t_export_start = time.monotonic()
                    page2.get_by_role("button", name="Export").first.click()
                    export_btn = page2.get_by_role("button", name="Export video")
                    expect(export_btn).to_be_visible(timeout=15000)
                    with page2.expect_response(
                        lambda r: "/export" in r.url and r.request.method == "POST" and r.status == 200,
                        timeout=15000,
                    ) as export_resp_info:
                        export_btn.click()
                    export_payload = export_resp_info.value.json()
                    export_job_id = export_payload["job_id"]

                    export_status = {}
                    deadline = time.monotonic() + 90.0
                    while time.monotonic() < deadline:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port2}/api/v1/status/{export_job_id}",
                            timeout=5,
                        ) as r:
                            export_status = json.loads(r.read().decode("utf-8"))
                        if export_status.get("status") == "completed":
                            break
                        if export_status.get("status") in ("failed", "cancelled"):
                            raise RuntimeError(f"Editor export failed: {export_status}")
                        time.sleep(0.5)
                    else:
                        raise TimeoutError(f"Editor export timed out: {export_status}")

                    t_export_ms = round((time.monotonic() - t_export_start) * 1000.0, 2)

                    exported_name = export_status["output_files"][0]
                    exported_matches = list((data_dir / "projects").rglob(exported_name)) + list(
                        (data_dir / "outputs").rglob(exported_name)
                    )
                    assert exported_matches, f"Exported file {exported_name} not found under {data_dir}"
                    probe = _ffprobe_stream_summary(exported_matches[0])
                    assert probe["video_frames"] > 0 and probe["video_seconds"] > 0.5
                    checkpoints["editor_exported_valid_mp4"] = True
                    page2.screenshot(path=str(artifacts_dir / "wizard-e2e-success.png"))
                except BaseException:
                    try:
                        page2.screenshot(path=str(artifacts_dir / "wizard-e2e-failure.png"))
                    except Exception:
                        pass
                    raise
                finally:
                    ctx2.close()
            finally:
                browser.close()

        assert not page_errors, f"Uncaught browser page errors: {page_errors}"
        validate_e0_checkpoints(checkpoints)

        receipt = build_e0_receipt(
            repo_root=ROOT,
            mode="deterministic_browser_e2e",
            checkpoints=checkpoints,
            scenarios={
                "three_clip_reviewed": {
                    "ports": {"initial": port1, "restarted": port2},
                    "timings": {
                        "boot_ms": metric_measured(t_boot1_ms, unit="ms"),
                        "guided_production_ms": metric_measured(t_prod_ms, unit="ms"),
                        "editor_export_ms": metric_measured(t_export_ms, unit="ms"),
                        "estimated_gpu_render_ms": metric_estimated(431000.0, unit="ms", source="release_acceptance_reference"),
                        "peak_vram_mib": metric_missing("Deterministic CPU generator used (no GPU weights)", unit="MiB"),
                        "tokens_per_second": metric_missing("Deterministic planner stub used (no llama-server)", unit="tok/s"),
                    },
                    "media": {
                        "exported_file": exported_name,
                        "video_frames_delivered": metric_measured(probe["video_frames"], unit="frames", source="ffprobe"),
                        "video_seconds": metric_measured(probe["video_seconds"], unit="s", source="ffprobe"),
                        "container_seconds": metric_measured(probe["container_seconds"], unit="s", source="ffprobe"),
                    },
                    "console_error_count": len(console_errors),
                }
            },
        )
        write_e0_receipt(artifacts_dir / "e0_browser_receipt.json", receipt)
        return receipt
    finally:
        _stop_backend(proc1)
        _stop_backend(proc2)
        if console_errors:
            (artifacts_dir / "browser_console_errors.log").write_text(
                "\n".join(console_errors) + "\n", encoding="utf-8"
            )
        if page_errors:
            (artifacts_dir / "browser_page_errors.log").write_text(
                "\n".join(page_errors) + "\n", encoding="utf-8"
            )


def test_wizard_create_save_restart_approve_export(tmp_path: Path):
    artifacts_dir = Path(
        os.environ.get("E0_ARTIFACTS_DIR") or (tmp_path / "artifacts")
    )
    receipt = run_wizard_e2e_journey(tmp_path / "work", artifacts_dir)
    assert receipt["musical_22_scene_validation"]["passed"] is True
    validate_e0_checkpoints(receipt["wizard_checkpoints"])
