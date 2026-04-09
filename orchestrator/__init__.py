from __future__ import annotations

from pathlib import Path

_PACKAGE_DIR = Path(__file__).resolve().parent
_SOURCE_PACKAGE_DIR = _PACKAGE_DIR.parent / "src" / "orchestrator"

if _SOURCE_PACKAGE_DIR.is_dir():
    __path__ = [str(_SOURCE_PACKAGE_DIR), str(_PACKAGE_DIR)]
else:
    __path__ = [str(_PACKAGE_DIR)]

from .cli import main

__all__ = ["main"]
