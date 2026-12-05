"""``python -m cli`` — dev convenience for running the CLI from a checkout.

The console scripts (``cue-studio`` / ``cue``) resolve ``app.cli:main`` and
are what the wheel installs; this module only makes the documented
``python -m cli status`` work without an install.
"""
from __future__ import annotations

from . import main

if __name__ == "__main__":
    raise SystemExit(main())
