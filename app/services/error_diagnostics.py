"""Structured, credential-scrubbed error diagnostics across workers, jobs, and Director."""
from __future__ import annotations

import os
import re
import traceback
from typing import Any


_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s,;\"']+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1[REDACTED]"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|passwd|hf_token)"
            r"\s*[:=]\s*[\"']?)[^\s,;\"'&]+"
        ),
        r"\1[REDACTED]",
    ),
    (re.compile(r"https?://[^/\s:@]+:[^/\s@]+@"), "https://[REDACTED]@"),
    (re.compile(r"\bhf_[A-Za-z0-9]{10,}\b"), "[REDACTED_HF_TOKEN]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAIza[A-Za-z0-9_-]{12,}\b"), "[REDACTED_GOOGLE_KEY]"),
)

_RECOVERABLE_CATEGORIES = frozenset({
    "cuda_oom",
    "ram_oom",
    "invalid_media",
    "disk_full",
    "cancelled",
    "interrupted",
    "llm_error",
    "network",
    "unknown",
})


def sanitize_diagnostic_text(text: Any, *, max_len: int = 1200) -> str:
    """Scrub API keys, bearer tokens, passwords, and embedded URL credentials."""
    if text is None:
        return ""
    raw = str(text)
    cleaned = raw
    for pattern, repl in _SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = cleaned.strip()
    if max_len > 0 and len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def _unwrap_message(error: Any) -> str:
    if error is None:
        return ""
    msg = getattr(error, "message", None)
    if isinstance(msg, str) and msg.strip():
        return msg
    return str(error)


def classify_error_category(
    error: Any,
    *,
    phase: str | None = None,
    oom_info: dict[str, Any] | None = None,
) -> str:
    """Classify an exception or raw message into a specific operational category."""
    msg = _unwrap_message(error)
    low = msg.lower()
    exc_name = type(error).__name__.lower() if isinstance(error, BaseException) else ""

    if "cancelled" in exc_name or "cancelled" in low or "canceled" in low or "aborted by user" in low or "stop" == low.strip():
        return "cancelled"
    if (
        "server restarted" in low
        or "process exited" in low
        or "worker died" in low
        or "interrupted before completion" in low
        or "interrupted while" in low
    ):
        return "interrupted"

    # Distinguish RAM OOM cleanly from GPU/CUDA VRAM OOM.
    if (
        isinstance(error, MemoryError)
        or "cannot allocate memory" in low
        or "unsufficient ram" in low
        or "insufficient ram" in low
        or "out of ram" in low
        or "out of system memory" in low
        or "perc_reserved_mem_max" in low
        or "cuda error: out of memory" in low
        or "cuda error: too many resources requested" in low
        or "host memory" in low
    ):
        return "ram_oom"

    if (
        "cuda out of memory" in low
        or "cublas_status_alloc_failed" in low
        or "cumemalloc" in low
        or "out of vram" in low
        or "insufficient vram" in low
        or "ran out of vram" in low
        or "vram" in low and "oom" in low
        or (isinstance(oom_info, dict) and oom_info.get("is_oom") is True)
    ):
        return "cuda_oom"

    if (
        "mediavalidationerror" in exc_name
        or "no valid duration or dimensions" in low
        or "decoded frame count" in low
        or "a/v duration drift" in low
        or "container/video duration drift" in low
        or "encoded video has no" in low
        or "expected audio stream is missing" in low
        or "produced no media artifacts" in low
        or "moov atom" in low
        or "invalid data found when processing input" in low
        or phase == "validation"
    ):
        return "invalid_media"

    if (
        "no space left on device" in low
        or "enospc" in low
        or "disk full" in low
        or "free on the output drive" in low
        or "not enough space" in low
    ):
        return "disk_full"

    if (
        "lora" in low
        and ("mismatch" in low or "shape" in low or "invalid" in low or "not found" in low)
    ):
        return "lora_mismatch"

    if (
        "model_not_found" in low
        or "checkpoint" in low and ("missing" in low or "not found" in low)
        or (isinstance(error, FileNotFoundError) and any(ext in low for ext in (".safetensors", ".gguf", ".ckpt", ".bin")))
    ):
        return "model_missing"

    if (
        phase in {"planning", "plan_prompts", "plan_video"}
        or any(k in low for k in ("llama-server", "llm", "jsondecodeerror", "invalid json", "openai", "openrouter", "gemini", "anthropic"))
    ):
        return "llm_error"

    if any(k in low for k in ("connection refused", "timed out", "timeout", "network", "econnrefused", "econnreset", "502", "503", "429")):
        return "network"

    return "unknown"


def suggest_diagnostic_actions(
    category: str,
    *,
    phase: str | None = None,
    clip_index: int | None = None,
    oom_info: dict[str, Any] | None = None,
    has_pipeline: bool = False,
    has_job: bool = False,
) -> tuple[str, list[dict[str, Any]]]:
    """Return user-facing guidance and compatible machine-readable recovery actions."""
    actions: list[dict[str, Any]] = []
    suggested_coef = (
        oom_info.get("suggested_coefficient")
        if isinstance(oom_info, dict)
        else None
    )

    if category == "cuda_oom":
        if suggested_coef is not None:
            suggestion = (
                f"GPU ran out of VRAM. Lower VRAM headroom to {float(suggested_coef):.2f} "
                "(or reduce resolution/frames) and resume or retry."
            )
            actions.append({
                "id": "lower_vram_coefficient",
                "label": f"Lower VRAM headroom to {float(suggested_coef):.2f}",
                "params": {"vram_safety_coefficient": float(suggested_coef)},
            })
        else:
            suggestion = "GPU ran out of VRAM. Reduce resolution, frame count, or LoRAs and retry."
        actions.append({
            "id": "adjust_generation_params",
            "label": "Reduce resolution or frames",
        })
    elif category == "ram_oom":
        suggestion = (
            "System host RAM is exhausted. Close background apps, reduce 'perc_reserved_mem_max' "
            "or choose a lighter memory profile, then resume."
        )
        actions.append({
            "id": "adjust_ram_profile",
            "label": "Lower Reserved RAM profile",
        })
    elif category == "invalid_media":
        target_label = f"clip {clip_index + 1}" if isinstance(clip_index, int) and clip_index >= 0 else "output media"
        suggestion = (
            f"Validation failed for {target_label}; the previous approved artifact (if any) was preserved. "
            "Inspect details and regenerate or rejoin."
        )
        if has_pipeline:
            actions.append({"id": "repair_pipeline", "label": "Repair invalid media"})
    elif category == "disk_full":
        suggestion = "Output drive has insufficient free disk space. Free space and resume."
        actions.append({"id": "free_disk_space", "label": "Free disk space"})
    elif category == "cancelled":
        suggestion = "Production stopped cleanly. Completed stages remain saved and can be resumed."
    elif category == "interrupted":
        suggestion = "Run was interrupted before finishing (e.g. restart). Resume to reuse completed steps."
    elif category == "model_missing":
        suggestion = "Required model checkpoint is missing or unreadable. Verify model files before retrying."
    elif category == "lora_mismatch":
        suggestion = "Selected LoRA is incompatible with the chosen base model. Remove or switch LoRAs and retry."
    elif category == "llm_error":
        suggestion = "LLM planning failed or returned invalid output. Verify LLM settings and retry."
    elif category == "network":
        suggestion = "Local server or network request timed out or disconnected. Retry when the service is ready."
    else:
        suggestion = "An unexpected error occurred. Inspect technical details and retry or resume."

    if has_pipeline and category in _RECOVERABLE_CATEGORIES:
        actions.append({"id": "resume_pipeline", "label": "Resume / retry production"})
    elif has_job and category in _RECOVERABLE_CATEGORIES:
        actions.append({"id": "retry_job", "label": "Retry operation"})

    return suggestion, actions


def build_error_diagnostic(
    error: Any,
    *,
    phase: str | None = None,
    clip_index: int | None = None,
    job_id: str | None = None,
    pipeline_id: str | None = None,
    oom_info: dict[str, Any] | None = None,
    technical_details: str | None = None,
    category_override: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a structured diagnostic record for workers, jobs, pipelines, and UI."""
    raw_msg = _unwrap_message(error) or "Operation failed"
    cause = sanitize_diagnostic_text(" ".join(raw_msg.split()), max_len=360)

    if technical_details is None:
        if isinstance(error, BaseException):
            tb_lines = traceback.format_exception(type(error), error, error.__traceback__)
            technical_details = "".join(tb_lines).strip() or raw_msg
        else:
            technical_details = raw_msg
    scrubbed_details = sanitize_diagnostic_text(technical_details, max_len=2400)

    category = category_override or classify_error_category(
        error, phase=phase, oom_info=oom_info
    )
    # Only expose cuda_oom coefficient remediation when it is actually CUDA/VRAM OOM
    effective_oom_info = oom_info if category == "cuda_oom" else None

    suggested_action, actions = suggest_diagnostic_actions(
        category,
        phase=phase,
        clip_index=clip_index,
        oom_info=effective_oom_info,
        has_pipeline=bool(pipeline_id),
        has_job=bool(job_id),
    )
    recoverable = category in _RECOVERABLE_CATEGORIES

    payload: dict[str, Any] = {
        "schema_version": 1,
        "category": category,
        "cause": cause,
        "phase": phase or "unknown",
        "clip_index": clip_index,
        "job_id": job_id,
        "pipeline_id": pipeline_id,
        "recoverable": recoverable,
        "suggested_action": suggested_action,
        "actions": actions,
        "technical_details": scrubbed_details,
    }
    if extra:
        payload["context"] = dict(extra)
    return payload
