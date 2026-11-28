"""Shared HTTP application setup for Cue Studio launchers."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse


def load_release_version(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip() or "0.0.0+unknown"
    except OSError:
        return "0.0.0+unknown"


def create_api(version: str) -> FastAPI:
    api = FastAPI(title="Cue Studio API", version=version)
    api.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost|\d+\.localhost)(:\d+)?$",
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @api.exception_handler(Exception)
    async def generic_exception_handler(_request: Request, _exc: Exception):
        body = (
            "<!DOCTYPE html><html>"
            "<head><meta charset='utf-8'><title>Error</title></head>"
            "<body style='font-family:system-ui,sans-serif;margin:40px;text-align:center'>"
            "<h1>Something went wrong.</h1>"
            "<p>An unexpected error occurred on the server. Our team has been notified "
            "and will investigate shortly.</p>"
            "<p>If this problem persists, please try again later or contact support.</p>"
            "</body></html>"
        )
        return HTMLResponse(
            status_code=500,
            content=body.encode("utf-8"),
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    @api.get("/health/version", include_in_schema=False)
    def _health_version() -> JSONResponse:
        return JSONResponse({"name": "cue-studio", "version": version})

    return api
