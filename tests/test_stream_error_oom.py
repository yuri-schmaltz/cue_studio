"""Regression tests for stream error preservation and OOM detection."""

from pathlib import Path
import sys
import types

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from services.oom_detect import build_stream_error_updates, detect_oom  # noqa: E402


def test_build_stream_error_updates_preserves_cuda_oom_and_attaches_oom_info():
    msg = (
        "The generation of the video has encountered an error: "
        "it is likely that you have insufficient VRAM and you should therefore "
        "reduce the video resolution or its number of frames. "
        "(CUDA out of memory. Tried to allocate 290.00 MiB.)"
    )
    updates = build_stream_error_updates(msg, current_coefficient=0.80)

    assert updates["error"] == msg
    assert updates["message"] == f"Error: {msg}"
    assert updates["oom_info"] == {
        "is_oom": True,
        "current_coefficient": 0.80,
        "suggested_coefficient": 0.70,
        "message": msg[:300],
    }


def test_build_stream_error_updates_handles_gradio_error_and_non_oom():
    fake_gr_error = types.SimpleNamespace(message="Invalid LoRA tensor shape")
    updates = build_stream_error_updates(fake_gr_error, current_coefficient=0.80)

    assert updates == {
        "error": "Invalid LoRA tensor shape",
        "message": "Error: Invalid LoRA tensor shape",
    }

    empty_updates = build_stream_error_updates("", current_coefficient=0.80)
    assert empty_updates["error"] == "Generation failed"


def test_detect_oom_recognizes_wgp_friendly_vram_and_ram_messages():
    vram_err = RuntimeError(
        "The generation of the video has encountered an error: "
        "it is likely that you have insufficient VRAM"
    )
    ram_err = RuntimeError(
        "The generation of the video has encountered an error: "
        "it is likely that you have unsufficient RAM"
    )
    audio_err = RuntimeError("The audio generation ran out of VRAM.")

    assert detect_oom(vram_err, 0.70)["suggested_coefficient"] == 0.60
    assert detect_oom(ram_err, 0.70)["suggested_coefficient"] == 0.60
    assert detect_oom(audio_err, 0.50)["suggested_coefficient"] is None


def test_wgp_and_launch_wire_stream_error_preservation():
    repo_root = Path(__file__).resolve().parents[1]
    wgp_src = (repo_root / "app" / "wgp.py").read_text(encoding="utf-8")
    launch_src = (repo_root / "app" / "launch.py").read_text(encoding="utf-8")

    assert 'raw_cause = " ".join(s.split())[:240]' in wgp_src
    assert 'build_stream_error_updates(data, _coef)' in launch_src
    assert 'resolved_error = None if success else (job.get("error") or failure_reason)' in launch_src
