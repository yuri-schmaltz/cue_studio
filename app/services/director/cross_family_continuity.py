"""Alias de compatibilidade: cross-family continuity em app/services/director/."""

from __future__ import annotations

from app.services.cross_family_continuity import *  # noqa: F401,F403
try:
    from app.services.cross_family_continuity import __all__ as _all
except Exception:  # pragma: no cover
    _all = None
