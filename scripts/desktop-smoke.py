#!/usr/bin/env python3
"""Exercise the packaged Tauri desktop; inference is optional and explicit.

Requires tauri-driver and WebKitWebDriver on Linux. It creates its own data
directory, never touches the user's backend, and removes its WebDriver session
before returning.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CUE_DESKTOP_BINARY", ROOT / "ui/src-tauri/target/debug/cue-studio-desktop"))
DRIVER = Path(os.environ.get("TAURI_DRIVER", Path.home() / ".cargo/bin/tauri-driver"))
WEBKIT = Path(os.environ.get("WEBKIT_WEBDRIVER", ROOT / "app/.cache/desktop-tools/unpacked/usr/bin/WebKitWebDriver"))


def request(base: str, method: str, path: str, body: object | None = None, extra_headers: dict[str, str] | None = None, *, timeout: float = 30) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json", **(extra_headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = response.read()
            return response.status, json.loads(payload or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def start_webdriver_session(base: str, driver: subprocess.Popen, binary: Path, log_path: Path, *, timeout: float = 30) -> str:
    deadline = time.monotonic() + timeout
    last_status = "no response"
    capabilities = {"capabilities": {"alwaysMatch": {
        "browserName": "wry",
        "tauri:options": {"application": str(binary)},
    }}}
    while (remaining := deadline - time.monotonic()) > 0:
        if (exit_code := driver.poll()) is not None:
            raise RuntimeError(f"WebDriver exited with code {exit_code}; see {log_path}")
        creating = False
        try:
            # tauri-driver forwards /status to the native driver. The
            # intermediary can accept TCP before WebKit is listening.
            code, payload = request(base, "GET", "/status", timeout=min(2, remaining))
            last_status = f"HTTP {code}: {payload}"
            if code == 200 and payload.get("value", {}).get("ready") is True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                creating = True
                code, payload = request(base, "POST", "/session", capabilities, timeout=remaining)
                session = payload.get("value", {}).get("sessionId")
                if code < 300 and isinstance(session, str) and session:
                    return session
                raise RuntimeError(f"WebDriver rejected the session (HTTP {code}): {payload}; see {log_path}")
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            # A timed-out POST may have created a session.
            if creating and isinstance(reason, TimeoutError):
                raise RuntimeError(f"WebDriver session request timed out; see {log_path}") from exc
            if not isinstance(reason, (ConnectionError, TimeoutError)):
                raise
            last_status = str(exc)
        time.sleep(max(0, min(0.25, deadline - time.monotonic())))
    raise RuntimeError(f"WebDriver was not ready after {timeout:g}s ({last_status}); see {log_path}")


def main() -> int:
    if not BINARY.is_file() or not DRIVER.is_file() or not WEBKIT.is_file():
        raise SystemExit("build the desktop binary and provide tauri-driver/WebKitWebDriver first")
    cache = ROOT / 'app/.cache'
    cache.mkdir(parents=True, exist_ok=True)
    managed = os.environ.get('CUE_DESKTOP_MANAGED_DATA')
    data_dir = Path(managed) if managed else Path(tempfile.mkdtemp(prefix="cue-desktop-smoke-", dir=cache))
    runtime_env = {**os.environ, "CUE_DESKTOP_DATA_DIR": str(data_dir), "CUE_OFFLINE_STRICT": "1"}
    navigation_test = os.environ.get('CUE_DESKTOP_TEST_NAVIGATION') == '1'
    if navigation_test:
        data_dir.mkdir(parents=True, exist_ok=True)
        browser_log = data_dir / 'external-browser.log'
        browser_log.unlink(missing_ok=True)
        stub = data_dir / 'test-browser'
        stub.write_text('#!/usr/bin/env python3\nimport os,sys\nfrom pathlib import Path\nwith Path(os.environ["CUE_TEST_BROWSER_LOG"]).open("a") as f: f.write(sys.argv[1]+"\\n")\n')
        stub.chmod(0o700)
        runtime_env.update(BROWSER=str(stub), CUE_TEST_BROWSER_LOG=str(browser_log))
    expect_setup = os.environ.get("CUE_DESKTOP_EXPECT_SETUP") == "1"
    install_runtime = os.environ.get('CUE_DESKTOP_INSTALL') == '1'
    if not expect_setup and not managed and not install_runtime:
        runtime_env.setdefault("CUE_DESKTOP_RUNTIME_ROOT", str(ROOT))
        runtime_env.setdefault("CUE_DESKTOP_PYTHON", str(ROOT / "app/env/bin/python"))
    with socket.socket() as first, socket.socket() as second:
        first.bind(('127.0.0.1', 0))
        second.bind(('127.0.0.1', 0))
        driver_port, native_port = first.getsockname()[1], second.getsockname()[1]
    driver_base = f'http://127.0.0.1:{driver_port}'
    data_dir.mkdir(parents=True, exist_ok=True)
    driver_log_path = data_dir / 'desktop-webdriver.log'
    driver_log = os.fdopen(os.open(driver_log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w')
    driver = subprocess.Popen([str(DRIVER), "--port", str(driver_port), "--native-port", str(native_port), "--native-driver", str(WEBKIT)], stdout=driver_log, stderr=subprocess.STDOUT, env=runtime_env, start_new_session=True)
    session = None
    worker_pid: int | None = None
    report: dict[str, object] = {"binary": str(BINARY), "dataDir": str(data_dir)}
    try:
        session = start_webdriver_session(driver_base, driver, BINARY, driver_log_path)
        base = f"{driver_base}/session/{session}"
        def script(source):
            for attempt in range(4):
                code, payload = request(base, 'POST', '/execute/sync', {'script': source, 'args': []})
                if code < 300:
                    return payload.get('value')
                # The splash navigates to another origin when the worker is ready.
                value = payload.get('value', {})
                message = value.get('message', '')
                transient = message == 'Could not parse script result' or (
                    value.get('error') == 'no such frame'
                    and message == 'Callback was not called before the unload event.'
                )
                if transient and attempt < 3:
                    time.sleep(.25)
                    continue
                raise RuntimeError(f'WebDriver script failed: {payload}')
        def api(path, body=None):
            code, response = request(base, 'POST', '/execute/async', {
                'script': "const done=arguments[arguments.length-1]; fetch(arguments[0], arguments[1] === null ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(arguments[1])}).then(async r=>done({status:r.status,body:await r.json()})).catch(e=>done({error:String(e)}));",
                'args': [path, body],
            })
            payload = response.get('value') or {}
            assert code < 300 and payload.get('status', 500) < 300, payload
            return payload['body']
        if install_runtime:
            for _ in range(60):
                if script("return !!document.querySelector('#install:not([hidden])')"):
                    script("document.querySelector('#install').click(); return true")
                    break
                time.sleep(.5)
            else:
                raise SystemExit('Runtime installation button was not available')
            deadline = time.monotonic() + 1800
            marker = data_dir / 'runtime/runtime-ready.json'
            while not marker.is_file() and time.monotonic() < deadline:
                message = script("return document.querySelector('#status')?.textContent || ''") or ''
                if 'Runtime installation failed' in message:
                    raise SystemExit(f'{message}; data directory: {data_dir}')
                time.sleep(2)
            if not marker.is_file():
                raise SystemExit(f'Runtime installation did not finish; see {data_dir}/desktop-install.log')
            report['runtimeInstalledFromUI'] = json.loads(marker.read_text())
        if expect_setup:
            for _ in range(30):
                body = script("return document.body ? document.body.innerText : ''") or ""
                if "Install AI runtime" in body:
                    report["setupScreenVisible"] = True
                    return 0
                time.sleep(.5)
            raise SystemExit("installed package did not show the runtime setup screen")
        ready_files = []
        for attempt in range(640):
            ready_files = [path for path in data_dir.glob('worker-*.json')
                           if Path(f"/proc/{json.loads(path.read_text())['pid']}").exists()]
            if ready_files:
                break
            if attempt % 10 == 0:
                message = script("return document.querySelector('#status')?.textContent || ''") or ''
                if 'AI engine exited' in message or 'startup timed out' in message:
                    raise SystemExit(message)
            time.sleep(.5)
        if not ready_files:
            raise SystemExit("desktop worker did not publish readiness")
        ready = json.loads(ready_files[-1].read_text())
        worker_pid = int(ready["pid"])
        report["workerPid"] = worker_pid
        # A fresh profile opens Projects and shows onboarding. Navigate through
        # the real controls before asserting that the Studio is usable.
        for _ in range(90):
            if script("return !!document.querySelector('[data-testid=application-header]')"):
                break
            time.sleep(.5)
        expected_project = os.environ.get('CUE_DESKTOP_EXPECT_PROJECT')
        if expected_project:
            open_label = json.dumps(f"Open {expected_project} in Director")
            for _ in range(60):
                opened = script(
                    "const tab = document.querySelector('#tab-projects');"
                    "if (tab && tab.getAttribute('aria-selected') !== 'true') { tab.click(); return false; }"
                    "const open = Array.from(document.querySelectorAll('button[aria-label]'))"
                    f".find(button => button.getAttribute('aria-label') === {open_label});"
                    "if (!open || open.disabled) return false;"
                    "open.click(); return true;"
                )
                if opened:
                    report['importedProjectVisible'] = expected_project
                    break
                time.sleep(.5)
            assert report.get('importedProjectVisible') == expected_project, 'Imported project did not appear'
            for _ in range(60):
                if script("return !!document.querySelector('#tab-studio:not(:disabled)')"):
                    break
                time.sleep(.5)
            else:
                raise SystemExit(f"Could not activate the smoke project {expected_project!r}")
        for _ in range(60):
            studio = script(
                "for (const b of document.querySelectorAll('button')) { if (b.textContent.trim() === 'Get started') b.click(); }"
                "const tab = document.querySelector('#tab-studio');"
                "if (tab?.getAttribute('aria-selected') !== 'true') { tab?.click(); return ''; }"
                "return document.querySelector('#panel-studio')?.innerText || '';"
            ) or ""
            if "Generate" in studio and ("Prompt" in studio or "Model" in studio):
                break
            time.sleep(.5)
        report["studioVisible"] = "Generate" in studio
        report["controlsVisible"] = "Prompt" in studio or "Model" in studio
        if not report["studioVisible"] or not report['controlsVisible']:
            report['bodyPreview'] = (script("return document.body?.innerText || ''") or "")[:2000]
            raise SystemExit("desktop window did not reach the application UI")
        port = int(ready["port"])
        report["unauthenticatedStatus"] = request(f"http://127.0.0.1:{port}", "GET", "/api/v1/models")[0]
        report["foreignOriginStatus"] = request(f"http://127.0.0.1:{port}", "GET", "/api/v1/models", extra_headers={"Origin": "http://evil.invalid"})[0]
        assert report['unauthenticatedStatus'] == 401, report
        assert report['foreignOriginStatus'] == 403, report
        if navigation_test:
            origin = script('return location.origin')
            for suffix, target in [('popup', '_blank'), ('navigation', '_self')]:
                script(f"document.querySelector('#cue-smoke-link')?.remove(); const a=document.createElement('a'); a.id='cue-smoke-link'; a.href='https://example.org/cue-desktop-{suffix}'; a.target='{target}'; a.textContent='Desktop navigation test'; a.style.cssText='position:fixed;top:0;left:0;z-index:2147483647;background:white;color:black;padding:10px'; document.body.prepend(a); return true")
                code, found = request(base, 'POST', '/element', {'using': 'css selector', 'value': '#cue-smoke-link'})
                assert code < 300, found
                element = next(iter(found['value'].values()))
                code, clicked = request(base, 'POST', f'/element/{element}/click', {})
                assert code < 300, clicked
            for _ in range(40):
                if browser_log.is_file() and len(browser_log.read_text().splitlines()) >= 2:
                    break
                time.sleep(.25)
            assert browser_log.is_file(), 'External links did not reach the browser handler'
            opened = browser_log.read_text().splitlines()
            assert set(opened) == {'https://example.org/cue-desktop-popup', 'https://example.org/cue-desktop-navigation'}, opened
            assert script('return location.origin') == origin, 'External page replaced the application'
            report['externalNavigationVerified'] = True
        if os.environ.get('CUE_DESKTOP_TEST_SINGLE_INSTANCE') == '1':
            second = subprocess.Popen([str(BINARY)], env=runtime_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                assert second.wait(timeout=15) == 0, 'second instance failed'
                live = [path for path in data_dir.glob('worker-*.json') if Path(f"/proc/{json.loads(path.read_text())['pid']}").exists()]
                assert len(live) == 1, 'second instance started another worker'
                report['singleInstanceVerified'] = True
            finally:
                if second.poll() is None:
                    second.terminate()
        generation = os.environ.get('CUE_DESKTOP_GENERATION_JSON')
        if generation:
            submitted = api('/api/v1/generate', json.loads(Path(generation).read_text()))
            job_id = submitted['job_id']
            deadline = time.monotonic() + 1800
            while time.monotonic() < deadline:
                job = api(f'/api/v1/status/{job_id}')
                if job['status'] in ('completed', 'done', 'failed', 'error', 'cancelled'):
                    break
                time.sleep(2)
            assert job['status'] in ('completed', 'done'), job
            assert job.get('output_files'), job
            report['generation'] = job
        media = os.environ.get('CUE_DESKTOP_MEDIA_FILENAME')
        if not media and generation:
            media = report['generation']['output_files'][0]
        if os.environ.get('CUE_DESKTOP_TEST_EXPORT') == '1':
            assert expected_project and media, 'The export check needs a project and one-second fixture'
            project = api('/api/v1/editor/projects', {
                'workspace': expected_project, 'name': 'Desktop smoke export',
                'canvas': {'width': 64, 'height': 64, 'fps': 24},
            })
            project['assets'] = {'source': {
                'id': 'source', 'name': media, 'path': media, 'type': 'video',
                'origin': 'output', 'workspace': expected_project, 'duration': 1, 'has_audio': True,
            }}
            project['tracks'][0]['items'] = [{'id': 'clip', 'asset_id': 'source', 'start': 0, 'duration': 1}]
            project['export'].update(encoder='software', frame_rate=24, filename=f'desktop-export-{time.time_ns()}')
            job_id = api('/api/v1/editor/export', {'workspace': expected_project, 'project': project})['job_id']
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                job = api(f'/api/v1/status/{job_id}')
                if job.get('status') in ('completed', 'failed', 'cancelled'):
                    break
                time.sleep(.5)
            else:
                raise TimeoutError('Desktop Editor export did not terminate')
            assert job['status'] == 'completed', job.get('error')
            output = next((data_dir / 'projects' / expected_project).rglob(job['output_files'][0]))
            streams = json.loads(subprocess.check_output([
                'ffprobe', '-v', 'error', '-count_frames', '-show_entries',
                'stream=codec_type,nb_read_frames,duration', '-of', 'json', str(output),
            ]))['streams']
            video = next(stream for stream in streams if stream['codec_type'] == 'video')
            audio = next(stream for stream in streams if stream['codec_type'] == 'audio')
            assert int(video['nb_read_frames']) == 24, streams
            assert abs(float(audio['duration']) - 1) <= 0.025, streams
            report['editorExport'] = {'filename': output.name, 'streams': streams}
        if media:
            media_url = "/api/v1/file/" + urllib.parse.quote(media, safe="")
            if expected_project:
                media_url += "?" + urllib.parse.urlencode({"workspace": expected_project})
            code, response = request(base, 'POST', '/execute/async', {
                'script': "const done=arguments[arguments.length-1]; fetch(arguments[0],{headers:{Range:'bytes=0-0'}}).then(r=>{const result={status:r.status,type:r.headers.get('Content-Type')};void r.body?.cancel();done(result);}).catch(e=>done({error:String(e)}));",
                'args': [media_url],
            })
            media_response = response.get('value') or {}
            report['mediaResponse'] = media_response
            assert code < 300 and media_response.get('status') in {200, 206}, media_response
            script("const v=document.createElement('video');v.id='cue-smoke-video';v.muted=true;v.preload='auto';v.src=" + json.dumps(media_url) + ";document.body.append(v);v.load();v.play().catch(()=>{});return true")
            for _ in range(60):
                playback = script("""
                    const v = document.querySelector('#cue-smoke-video');
                    return {
                        ready: v.readyState, network: v.networkState,
                        width: v.videoWidth, height: v.videoHeight,
                        error: v.error?.code ?? null, message: v.error?.message ?? null,
                        h264: v.canPlayType('video/mp4; codecs="avc1.42001e, mp4a.40.2"'),
                    };
                """)
                report['videoPlayback'] = playback
                assert not playback['error'], playback
                if playback['ready'] >= 2 and playback['width'] > 0:
                    break
                time.sleep(.5)
            else:
                raise TimeoutError('WebKit did not decode the video fixture/output')
        return 0
    except (Exception, SystemExit) as error:
        report["error"] = str(error)
        raise
    finally:
        if session:
            try:
                request(driver_base, "DELETE", f"/session/{session}")
            except Exception as error:
                report['sessionCleanupError'] = str(error)
        # Session deletion may request a normal close and leave the native
        # confirmation dialog open. End our host process group before testing
        # its parent-death cleanup; never signal the worker directly.
        report['shutdownMode'] = 'terminate owned WebDriver/host process group after session deletion'
        try:
            os.killpg(driver.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            driver.wait(timeout=5)
        except subprocess.TimeoutExpired:
            driver.kill()
        driver_log.close()
        if worker_pid is not None:
            for _ in range(20):
                if not Path(f"/proc/{worker_pid}").exists():
                    break
                time.sleep(.5)
            report["workerStoppedAfterExit"] = not Path(f"/proc/{worker_pid}").exists()
        (data_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        if artifact_root := os.environ.get("CUE_DESKTOP_SMOKE_ARTIFACTS"):
            Path(artifact_root).mkdir(parents=True, exist_ok=True)
            artifacts = Path(tempfile.mkdtemp(prefix=f"{BINARY.name}-", dir=artifact_root))
            for name in ("desktop-webdriver.log", "desktop-worker.log", "desktop-install.log", "report.json"):
                source = data_dir / name
                if source.is_file():
                    shutil.copy2(source, artifacts / name)
        print(json.dumps(report, indent=2))
        if worker_pid is not None:
            assert report['workerStoppedAfterExit'], report


if __name__ == "__main__":
    raise SystemExit(main())
