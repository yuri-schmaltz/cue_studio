"""Exercise the emitted route chunks, including shared-store initialization."""
import os
from pathlib import Path

import pytest

from tests.test_wizard_e2e_browser import _start_backend, _stop_backend

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def production_browser(tmp_path_factory):
    home = tmp_path_factory.mktemp("production-browser")
    artifacts = Path(
        os.environ.get("SHELL_TEST_ARTIFACTS") or os.environ.get("E0_ARTIFACTS_DIR") or home / "artifacts"
    )
    ui_dist = Path(__file__).resolve().parents[1] / "ui" / "dist"
    assert (ui_dist / "index.html").is_file(), "Run npm run build before browser tests"
    proc, port = _start_backend(
        data_dir=home / "backend", ready_file=home / "ready.json",
        log_path=artifacts / "production-bundle-backend.log", ui_dist=ui_dist,
    )
    try:
        yield f"http://127.0.0.1:{port}", artifacts
    finally:
        _stop_backend(proc)


def test_built_routes_mount_without_javascript_errors(production_browser):
    url, artifacts = production_browser
    from playwright.sync_api import sync_playwright, expect

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script("localStorage.setItem('cue-studio_welcome_seen_v1', '1')")
        # Read the live application, but never submit jobs or persist fixture
        # settings into the production used by the GPU acceptance run.
        page.route("**/api/v1/**", lambda route: route.continue_()
                   if route.request.method in {"GET", "HEAD"} else route.fulfill(json={}))
        # Select a fixture project so project-scoped tabs are enabled without
        # creating directories or altering the real generation workspace.
        def workspace_fixture(route):
            if route.request.url.endswith('/setup'):
                route.fulfill(json={"setup": {}})
            elif route.request.url.endswith('/director-draft'):
                route.fulfill(json={"draft": None})
            else:
                route.fulfill(json={"workspaces": [{"name": "bundle-fixture", "path": "fixture", "file_count": 0, "setup": {}}], "active": "bundle-fixture"})
        page.route("**/api/v1/workspaces**", workspace_fixture)
        page.route("**/api/v1/jobs", lambda route: route.fulfill(json={"jobs": []}))
        page.route("**/api/v1/director/pipelines", lambda route: route.fulfill(json={"pipelines": []}))
        page.goto(url, wait_until="networkidle")
        dismiss = page.get_by_role("button", name="Dismiss", exact=True)
        if dismiss.is_visible():
            dismiss.click()
        for section in ["projects", "director", "studio", "editor", "medias", "queue", "configurations"]:
            page.locator(f"#tab-{section}").click()
            expect(page.locator(f"#panel-{section}")).to_be_visible()
            # Allow lazy chunks and mount effects to run, then inspect errors.
            page.wait_for_timeout(300)
            assert not errors, errors
        loaded = page.evaluate("performance.getEntriesByType('resource').map(e => e.name)")
        assert any("/assets/EditorWorkspace-" in name for name in loaded)
        assert any("/assets/StudioPage-" in name for name in loaded)
        assert not any("/src/" in name for name in loaded), "Expected the production build"
        page.screenshot(path=str(artifacts / "production-bundle.png"))
        browser.close()


def test_project_switch_can_retry_after_connection_loss(production_browser):
    from playwright.sync_api import expect, sync_playwright

    url, artifacts = production_browser
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 430, "height": 850})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script("localStorage.setItem('cue-studio_welcome_seen_v1', '1')")
        for name in ("retry-target", "retry-initial"):
            response = page.request.post(f"{url}/api/v1/workspaces", data={"name": name})
            assert response.ok, response.text()
        response = page.request.put(f"{url}/api/v1/workspaces/active", data={"name": "retry-initial"})
        assert response.ok, response.text()
        page.goto(url, wait_until="domcontentloaded")
        expect(page).to_have_title("Cue Studio - retry-initial")
        # The CPU-only banner can overlap top navigation in a narrow window.
        dismiss = page.get_by_role("button", name="Dismiss", exact=True)
        if dismiss.is_visible():
            dismiss.click()
        page.locator("#tab-projects").focus()
        page.locator("#tab-projects").press("Enter")
        open_target = page.get_by_role("button", name="Open retry-target in Director", exact=True)

        def drop_activation(route):
            route.abort("internetdisconnected")

        activation = "**/api/v1/workspaces/active"
        page.route(activation, drop_activation, times=1)
        open_target.press("Enter")
        expect(page.get_by_role("alert")).to_contain_text("Could not open this project")
        expect(page).to_have_title("Cue Studio - retry-initial")
        expect(open_target).to_be_focused()
        page.screenshot(path=str(artifacts / "project-switch-offline.png"))

        page.keyboard.press("Enter")
        expect(page).to_have_title("Cue Studio - retry-target")
        expect(page.locator("#tab-director")).to_have_attribute("aria-selected", "true")
        page.locator("#tab-queue").focus()
        page.locator("#tab-queue").press("Enter")
        expect(page.get_by_role("heading", name="Queue is empty")).to_be_visible()
        expect(page.get_by_role("button", name="Start all")).to_be_disabled()
        assert not errors, errors
        browser.close()


@pytest.mark.parametrize("width", [430, 1440])
def test_director_queue_reorders_by_keyboard_and_keeps_focus(production_browser, width):
    from playwright.sync_api import expect, sync_playwright

    url, _ = production_browser
    queue_url = f"{url}/api/v1/director/queue"
    titles = [f"Keyboard queue {width} shot {number}" for number in range(1, 4)]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.add_init_script("localStorage.setItem('cue-studio_welcome_seen_v1', '1')")
        workspace = f"keyboard-queue-{width}"
        response = page.request.post(f"{url}/api/v1/workspaces", data={"name": workspace})
        assert response.ok, response.text()
        response = page.request.put(f"{url}/api/v1/workspaces/active", data={"name": workspace})
        assert response.ok, response.text()
        entry_ids = []
        try:
            for title in titles:
                response = page.request.post(queue_url, data={"params": {"scene_description": title}})
                assert response.ok, response.text()
                entry_ids.append(response.json()["entries"][-1]["id"])
            page.goto(url, wait_until="domcontentloaded")
            expect(page).to_have_title(f"Cue Studio - {workspace}")
            dismiss = page.get_by_role("button", name="Dismiss", exact=True)
            if dismiss.is_visible():
                dismiss.press("Enter")
            queue_tab = page.locator("#tab-queue")
            queue_tab.press("Enter")
            expect(queue_tab).to_have_attribute("aria-selected", "true")
            panel = page.locator("#panel-queue")
            rows = panel.locator(".queue-card-title")
            expect(rows).to_have_text(titles)
            moved_row = panel.locator(".queue-card").filter(has_text=titles[0])
            move_down = moved_row.get_by_role("button", name="Move down")
            # A live-region update must still reach the DOM when paint frames are suspended.
            page.evaluate("window.requestAnimationFrame = () => 0")
            move_down.focus()
            page.keyboard.press("Enter")
            expect(rows).to_have_text([titles[1], titles[0], titles[2]])
            expect(move_down).to_be_focused()
            page.keyboard.press("Space")
            expect(rows).to_have_text([titles[1], titles[2], titles[0]])
            expect(move_down).to_be_focused()
            expect(move_down).to_be_disabled()
            expect(panel.get_by_role("status", name="Queue reordering")).to_have_text(
                f"{titles[0]} moved to position 3 of 3."
            )
            page.keyboard.press("Shift+Tab")
            expect(moved_row.get_by_role("button", name="Move up")).to_be_focused()
            page.keyboard.press("Enter")
            expect(rows).to_have_text([titles[1], titles[0], titles[2]])
            entries = page.request.get(queue_url).json()["entries"]
            assert [entry["id"] for entry in entries] == [entry_ids[1], entry_ids[0], entry_ids[2]]
        finally:
            for entry_id in entry_ids:
                page.request.delete(f"{queue_url}/{entry_id}")
            browser.close()
