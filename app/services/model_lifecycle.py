"""Stage-aware GPU VRAM budget and model lifecycle coordinator (F5).

Tracks model load/unload timings across ``llm``, ``image``, and ``video``
stages, serializes stage transitions, protects active in-use stages from
eviction, releases incompatible models before heavy stages when VRAM headroom
requires it, and surfaces external GPU VRAM holders instead of failing blind.
"""
from __future__ import annotations

from contextlib import contextmanager
import gc
import os
import subprocess
import threading
import time
from typing import Any, Callable, Iterator, Optional


_lifecycle_lock = threading.RLock()
_transition_lock = threading.RLock()
_active_stage_counts: dict[str, int] = {"llm": 0, "image": 0, "video": 0}
_loaded_stage_models: dict[str, Optional[str]] = {"llm": None, "image": None, "video": None}
_events: list[dict[str, Any]] = []
_MAX_EVENTS = 200
_owned_pids: set[int] = set()


def register_owned_gpu_pid(pid: Optional[int]) -> None:
    """Register a child GPU process PID owned by Cue Studio (e.g. llama-server)."""
    if not pid or int(pid) <= 0:
        return
    with _lifecycle_lock:
        _owned_pids.add(int(pid))


def unregister_owned_gpu_pid(pid: Optional[int]) -> None:
    """Remove a child GPU process PID once terminated."""
    if not pid:
        return
    with _lifecycle_lock:
        _owned_pids.discard(int(pid))


def record_lifecycle_event(
    stage: str,
    action: str,
    *,
    model_id: Optional[str] = None,
    duration_ms: Optional[float] = None,
    detail: Optional[str] = None,
    vram_snapshot: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Append a structured stage lifecycle event for telemetry and diagnostics."""
    snap = vram_snapshot if vram_snapshot is not None else probe_gpu_memory()
    entry: dict[str, Any] = {
        "timestamp": time.time(),
        "stage": str(stage or "unknown"),
        "action": str(action),
        "model_id": model_id,
        "duration_ms": round(float(duration_ms), 2) if duration_ms is not None else None,
        "vram_free_mb": snap.get("free_mb"),
        "vram_used_mb": snap.get("used_mb"),
        "vram_total_mb": snap.get("total_mb"),
        "detail": detail,
    }
    with _lifecycle_lock:
        if action in {"load", "reuse"} and model_id:
            _loaded_stage_models[str(stage)] = model_id
        elif action == "unload":
            _loaded_stage_models[str(stage)] = None
        _events.append(entry)
        if len(_events) > _MAX_EVENTS:
            del _events[: len(_events) - _MAX_EVENTS]
    return entry


def get_lifecycle_snapshot() -> dict[str, Any]:
    """Return active stage pins, currently loaded models, and recent events."""
    with _lifecycle_lock:
        return {
            "active_counts": dict(_active_stage_counts),
            "loaded_models": dict(_loaded_stage_models),
            "events": list(_events[-50:]),
            "vram": probe_gpu_memory(),
        }


def is_stage_in_use(stage: str) -> bool:
    with _lifecycle_lock:
        return _active_stage_counts.get(str(stage), 0) > 0


@contextmanager
def use_stage(stage: str, *, model_id: Optional[str] = None) -> Iterator[None]:
    """Pin *stage* as actively executing so transitions cannot evict it mid-flight."""
    key = str(stage or "unknown")
    with _lifecycle_lock:
        _active_stage_counts[key] = _active_stage_counts.get(key, 0) + 1
        if model_id:
            _loaded_stage_models[key] = model_id
    try:
        yield
    finally:
        with _lifecycle_lock:
            _active_stage_counts[key] = max(0, _active_stage_counts.get(key, 0) - 1)


def probe_gpu_memory() -> dict[str, Any]:
    """Query total/free/used GPU VRAM (MB) safely without mutating CUDA contexts."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.total,memory.free,memory.used",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        if out:
            line = out.splitlines()[0]
            parts = [float(p.strip()) for p in line.split(",")[:3]]
            if len(parts) == 3:
                return {
                    "available": True,
                    "total_mb": round(parts[0], 1),
                    "free_mb": round(parts[1], 1),
                    "used_mb": round(parts[2], 1),
                    "source": "nvidia-smi",
                }
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            free_b, total_b = torch.cuda.mem_get_info()
            return {
                "available": True,
                "total_mb": round(total_b / (1024 * 1024), 1),
                "free_mb": round(free_b / (1024 * 1024), 1),
                "used_mb": round((total_b - free_b) / (1024 * 1024), 1),
                "source": "torch",
            }
    except Exception:
        pass
    return {"available": False, "total_mb": None, "free_mb": None, "used_mb": None, "source": "none"}


def detect_external_vram_holders(*, min_mb: float = 256.0) -> list[dict[str, Any]]:
    """Return non-Cue-Studio processes holding >= *min_mb* MB of GPU VRAM."""
    holders: list[dict[str, Any]] = []
    self_pid = os.getpid()
    with _lifecycle_lock:
        known_pids = set(_owned_pids) | {self_pid}
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-compute-apps=pid,process_name,used_memory",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 3:
                continue
            try:
                pid = int(parts[0])
                used_mb = float(parts[2])
            except ValueError:
                continue
            if pid in known_pids or used_mb < min_mb:
                continue
            holders.append({
                "pid": pid,
                "process_name": parts[1],
                "used_mb": round(used_mb, 1),
            })
    except Exception:
        pass
    return holders


def flush_torch_cuda() -> None:
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.empty_cache()
    except Exception:
        pass


def wait_for_vram_budget(
    required_mb: float,
    *,
    timeout_s: float = 0.0,
    poll_interval_s: float = 1.0,
    on_wait_status: Optional[Callable[[str, list[dict[str, Any]]], None]] = None,
) -> tuple[bool, dict[str, Any], list[dict[str, Any]]]:
    """Check (and optionally wait up to *timeout_s*) for required free VRAM."""
    deadline = time.monotonic() + max(0.0, float(timeout_s))
    while True:
        snap = probe_gpu_memory()
        if not snap.get("available") or snap.get("free_mb") is None:
            return True, snap, []
        free_mb = float(snap["free_mb"])
        if free_mb >= required_mb:
            return True, snap, []
        holders = detect_external_vram_holders()
        if not holders or time.monotonic() >= deadline:
            return False, snap, holders
        if on_wait_status:
            desc = ", ".join(f"{h['process_name']} ({int(h['used_mb'])} MB)" for h in holders[:2])
            on_wait_status(
                f"Waiting for GPU VRAM ({int(free_mb)} MB free < {int(required_mb)} MB needed; "
                f"external process: {desc})...",
                holders,
            )
        time.sleep(min(poll_interval_s, max(0.05, deadline - time.monotonic())))


def prepare_for_stage(
    next_stage: str,
    *,
    model_id: Optional[str] = None,
    required_vram_mb: Optional[float] = None,
    llm_service: Any = None,
    wgp_module: Any = None,
    gen_lock: Any = None,
    wait_timeout_s: float = 0.0,
    on_wait_status: Optional[Callable[[str, list[dict[str, Any]]], None]] = None,
) -> dict[str, Any]:
    """Coordinate release/retention across ``llm`` and ``image``/``video`` stages.

    - Keeps compatible models resident when sufficient free VRAM remains.
    - Releases incompatible stages serialized under ``_transition_lock`` when
      free VRAM falls below ``required_vram_mb`` (or unconditionally on tight
      consumer GPUs <= 16 GB before incompatible model families load).
    - Never evicts an actively pinned stage (``is_stage_in_use`` or active
      ``_gen_lock`` / ``llm_service.has_active_requests``).
    """
    with _transition_lock:
        released: list[str] = []
        kept: list[str] = []
        snap_before = probe_gpu_memory()
        total_mb = float(snap_before.get("total_mb") or 0.0)
        free_mb = float(snap_before.get("free_mb") or 0.0)
        tight_gpu = 0.0 < total_mb <= 16500.0
        target_mb = float(required_vram_mb or (6500.0 if next_stage in {"llm", "video"} else 4500.0))

        if next_stage == "llm":
            # Release wgp generation model if VRAM is tighter than needed (or on <=16 GB GPU)
            if wgp_module is not None and getattr(wgp_module, "wan_model", None) is not None:
                in_use = is_stage_in_use("image") or is_stage_in_use("video")
                if not in_use and (tight_gpu or (snap_before.get("available") and free_mb < target_mb)):
                    acquired = gen_lock.acquire(blocking=False) if gen_lock is not None else True
                    if acquired:
                        try:
                            t0 = time.monotonic()
                            wgp_module.release_model()
                            flush_torch_cuda()
                            record_lifecycle_event(
                                "video" if _loaded_stage_models.get("video") else "image",
                                "unload",
                                duration_ms=(time.monotonic() - t0) * 1000.0,
                                detail=f"released_for_{next_stage}",
                            )
                            released.append("wgp")
                        finally:
                            if gen_lock is not None:
                                gen_lock.release()
                else:
                    kept.append("wgp")
            else:
                flush_torch_cuda()

        elif next_stage in {"image", "video"}:
            # Unload local CUDA LLM if loaded and free VRAM is tight
            if llm_service is not None and callable(getattr(llm_service, "is_loaded", None)) and llm_service.is_loaded():
                st = llm_service.get_status() if callable(getattr(llm_service, "get_status", None)) else {}
                llm_on_gpu = st.get("provider") == "local" and st.get("device") == "cuda"
                active_reqs = False
                if callable(getattr(llm_service, "has_active_requests", None)):
                    active_reqs = bool(llm_service.has_active_requests())
                if llm_on_gpu and not active_reqs and not is_stage_in_use("llm"):
                    if tight_gpu or (snap_before.get("available") and free_mb < target_mb):
                        t0 = time.monotonic()
                        llm_model = st.get("model_id")
                        llm_service.unload_model()
                        flush_torch_cuda()
                        record_lifecycle_event(
                            "llm",
                            "unload",
                            model_id=llm_model,
                            duration_ms=(time.monotonic() - t0) * 1000.0,
                            detail=f"released_for_{next_stage}",
                        )
                        released.append("llm")
                    else:
                        kept.append("llm")
                elif llm_on_gpu:
                    kept.append("llm")

            # Keep same compatible WGP model across same-stage jobs, release otherwise
            if wgp_module is not None:
                cur_type = getattr(wgp_module, "transformer_type", None)
                if getattr(wgp_module, "wan_model", None) is not None and model_id and cur_type == model_id:
                    kept.append(f"wgp:{model_id}")
                    record_lifecycle_event(
                        next_stage,
                        "reuse",
                        model_id=model_id,
                        duration_ms=0.0,
                        detail="same_model_kept_resident",
                    )

        ok, snap_after, holders = wait_for_vram_budget(
            target_mb,
            timeout_s=wait_timeout_s,
            on_wait_status=on_wait_status,
        )
        return {
            "next_stage": next_stage,
            "model_id": model_id,
            "released": released,
            "kept": kept,
            "vram_ok": ok,
            "vram_before": snap_before,
            "vram_after": snap_after,
            "external_holders": holders,
        }
