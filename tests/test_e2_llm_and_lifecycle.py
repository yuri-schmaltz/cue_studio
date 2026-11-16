"""Tests for E2: F2 local LLM acceleration/telemetry/scope isolation & F5 stage lifecycle."""
from __future__ import annotations

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def test_llm_prompt_cache_scope_isolation_and_metrics(monkeypatch):
    from services import llm_service

    monkeypatch.setattr(llm_service, "_provider", "local")
    monkeypatch.setattr(llm_service, "_model_id", "Abhiray/gemma-4-E4B-it-heretic-GGUF")
    monkeypatch.setattr(llm_service, "_last_load_ms", 1234.5)
    monkeypatch.setattr(
        llm_service,
        "_offload_info",
        {"backend": "cuda", "gpu_layers_offloaded": 35, "total_layers": 35},
    )
    llm_service.reset_retry_telemetry()
    llm_service.record_retry_telemetry(420.25)

    # First call in project scope misses prefix cache; second call with same system prompt reuses it.
    llm_service.set_prompt_cache_scope("project-A")
    assert llm_service._should_reuse_prompt_cache("sys-prompt-1") is False
    assert llm_service._should_reuse_prompt_cache("sys-prompt-1") is True

    # Switching project scope resets prefix reuse immediately.
    llm_service.set_prompt_cache_scope("project-B")
    assert llm_service._should_reuse_prompt_cache("sys-prompt-1") is False

    metrics = llm_service._build_generation_metrics(
        usage={"prompt_tokens": 500, "completion_tokens": 100},
        timings={"prompt_ms": 210.4, "predicted_ms": 1800.6, "predicted_per_second": 55.53},
        finish_reason="stop",
        reasoning_text="",
        answer_text="[]",
        resolved_effort=None,
        thinking_budget=0,
        max_new_tokens=256,
        total_tokens=256,
        ttft_ms=225.0,
    )
    assert metrics["load_ms"] == 1234.5
    assert metrics["prompt_eval_ms"] == 210.4
    assert metrics["decode_ms"] == 1800.6
    assert metrics["retry_ms"] == 420.25
    assert metrics["retry_count"] == 1
    assert metrics["offload_backend"] == "cuda"
    assert metrics["gpu_layers_offloaded"] == 35
    assert metrics["total_layers"] == 35
    assert metrics["tokens_per_second"] == 55.53


def test_parse_llama_offload_info_detects_cuda_layers():
    from services import llm_service

    cuda_info = llm_service._parse_llama_offload_info(
        [
            "ggml_cuda_init: found 1 CUDA devices:",
            "llm_load_tensors: offloaded 35/35 layers to GPU",
        ],
        device_requested="cuda",
        backend_available="cuda",
    )
    assert cuda_info["backend"] == "cuda"
    assert cuda_info["gpu_layers_offloaded"] == 35
    assert cuda_info["total_layers"] == 35
    assert cuda_info["device_actual"] == "cuda"

    cpu_info = llm_service._parse_llama_offload_info(
        ["llm_load_tensors: offloaded 0/35 layers to GPU"],
        device_requested="cpu",
        backend_available=None,
    )
    assert cpu_info["backend"] == "cpu"
    assert cpu_info["gpu_layers_offloaded"] == 0


def test_has_gpu_backend_and_subprocess_env(tmp_path):
    from services import llm_service

    assert llm_service._has_gpu_backend(str(tmp_path)) is None
    if os.name != "nt":
        (tmp_path / "libggml-cuda.so.0").write_bytes(b"cuda")
        assert llm_service._has_gpu_backend(str(tmp_path)) == "cuda"
        env = llm_service._llama_subprocess_env(str(tmp_path))
        assert env["LD_LIBRARY_PATH"].startswith(str(tmp_path))


def test_model_lifecycle_protects_in_use_and_coordinates_release(monkeypatch):
    from services import model_lifecycle

    class FakeLlm:
        loaded = True
        unloaded = 0
        active = False

        def is_loaded(self):
            return self.loaded

        def get_status(self):
            return {"loaded": self.loaded, "provider": "local", "device": "cuda", "model_id": "gemma4"}

        def has_active_requests(self):
            return self.active

        def unload_model(self):
            self.loaded = False
            self.unloaded += 1

    class FakeWgp:
        wan_model = object()
        transformer_type = "ltx2_22B_distilled_1_1"
        released = 0

        def release_model(self):
            self.wan_model = None
            self.released += 1

    monkeypatch.setattr(
        model_lifecycle,
        "probe_gpu_memory",
        lambda: {"available": True, "total_mb": 12288.0, "free_mb": 2000.0, "used_mb": 10288.0},
    )
    monkeypatch.setattr(model_lifecycle, "detect_external_vram_holders", lambda **k: [])
    monkeypatch.setattr(model_lifecycle, "flush_torch_cuda", lambda: None)

    llm = FakeLlm()
    wgp = FakeWgp()

    # While LLM is pinned in use, transition to video MUST NOT evict it
    with model_lifecycle.use_stage("llm", model_id="gemma4"):
        res_pinned = model_lifecycle.prepare_for_stage(
            "video",
            model_id="ltx2_22B_distilled_1_1",
            llm_service=llm,
            wgp_module=wgp,
        )
    assert llm.unloaded == 0
    assert "llm" in res_pinned["kept"]

    # Once LLM is no longer pinned, transition to video releases LLM and keeps matching video model
    res_released = model_lifecycle.prepare_for_stage(
        "video",
        model_id="ltx2_22B_distilled_1_1",
        llm_service=llm,
        wgp_module=wgp,
    )
    assert llm.unloaded == 1
    assert "llm" in res_released["released"]
    assert "wgp:ltx2_22B_distilled_1_1" in res_released["kept"]

    # Transition back to LLM releases WGP generation model
    res_to_llm = model_lifecycle.prepare_for_stage(
        "llm",
        model_id="gemma4",
        llm_service=llm,
        wgp_module=wgp,
    )
    assert wgp.released == 1
    assert "wgp" in res_to_llm["released"]


def test_model_lifecycle_surfaces_external_vram_holder_wait_status(monkeypatch):
    from services import model_lifecycle

    checks = {"count": 0}
    def fake_probe():
        checks["count"] += 1
        if checks["count"] < 2:
            return {"available": True, "total_mb": 12288.0, "free_mb": 1200.0, "used_mb": 11088.0}
        return {"available": True, "total_mb": 12288.0, "free_mb": 9000.0, "used_mb": 3288.0}

    monkeypatch.setattr(model_lifecycle, "probe_gpu_memory", fake_probe)
    monkeypatch.setattr(
        model_lifecycle,
        "detect_external_vram_holders",
        lambda **k: [{"pid": 999999, "process_name": "external-blender", "used_mb": 8500.0}],
    )
    waits: list[str] = []
    ok, snap, _ = model_lifecycle.wait_for_vram_budget(
        6000.0,
        timeout_s=2.0,
        poll_interval_s=0.02,
        on_wait_status=lambda msg, holders: waits.append(msg),
    )
    assert ok is True
    assert snap["free_mb"] == 9000.0
    assert waits and "external-blender" in waits[0]


def test_positive_llama_build_handles_semver_and_legacy_formats():
    from services import llm_service

    assert (
        llm_service._positive_llama_build(
            "version: 1.0.0-dev (build 12359, commit b1b70d90)"
        )
        == 12359
    )
    assert llm_service._positive_llama_build("version: 10450 (abcd1234)") == 10450
    assert llm_service._positive_llama_build("version: b8192") == 8192
    assert llm_service._positive_llama_build("version: 0 (unknown)") is None
