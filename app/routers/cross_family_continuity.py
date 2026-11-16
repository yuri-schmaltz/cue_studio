"""Router REST do cross-family continuity (A25b / R10) — alias module."""

from __future__ import annotations

from app.routers.continuity import *  # noqa: F401,F403
from app.routers.continuity import build_continuity_router

build_cross_family_continuity_router = build_continuity_router