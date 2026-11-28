import http.client
import importlib.util
from pathlib import Path
from unittest.mock import Mock
from urllib.error import URLError

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "desktop-smoke.py"
spec = importlib.util.spec_from_file_location("desktop_smoke", SCRIPT)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def test_waits_for_native_webdriver_and_retries_startup_disconnect(monkeypatch, tmp_path):
    request = Mock(side_effect=[
        URLError(ConnectionRefusedError()),
        (200, {"value": {"ready": False}}),
        (200, {"value": {"ready": True}}),
        http.client.RemoteDisconnected(),
        (200, {"value": {"ready": True}}),
        (200, {"value": {"sessionId": "smoke-session"}}),
    ])
    monkeypatch.setattr(smoke, "request", request)
    monkeypatch.setattr(smoke.time, "sleep", Mock())
    driver = Mock()
    driver.poll.return_value = None
    binary = tmp_path / "cue-studio-desktop"
    log = tmp_path / "desktop-webdriver.log"

    assert smoke.start_webdriver_session("http://localhost", driver, binary, log) == "smoke-session"
    assert [call.args[1:3] for call in request.call_args_list] == [
        ("GET", "/status"), ("GET", "/status"), ("GET", "/status"),
        ("POST", "/session"), ("GET", "/status"), ("POST", "/session"),
    ]


def test_webdriver_exit_fails_with_diagnostic(monkeypatch, tmp_path):
    request = Mock()
    monkeypatch.setattr(smoke, "request", request)
    driver = Mock()
    driver.poll.return_value = 42
    log = tmp_path / "desktop-webdriver.log"

    with pytest.raises(RuntimeError, match="exited with code 42.*desktop-webdriver.log"):
        smoke.start_webdriver_session("http://localhost", driver, tmp_path / "cue", log)
    request.assert_not_called()


@pytest.mark.parametrize(
    ("response", "message"),
    [
        ((500, {"value": {"message": "invalid binary"}}), "rejected the session"),
        (TimeoutError(), "session request timed out"),
    ],
)
def test_webdriver_does_not_repeat_failed_session_creation(monkeypatch, tmp_path, response, message):
    request = Mock(side_effect=[(200, {"value": {"ready": True}}), response])
    monkeypatch.setattr(smoke, "request", request)
    driver = Mock()
    driver.poll.return_value = None

    with pytest.raises(RuntimeError, match=message):
        smoke.start_webdriver_session("http://localhost", driver, tmp_path / "cue", tmp_path / "driver.log")
    assert request.call_count == 2
