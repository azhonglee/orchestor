from __future__ import annotations

import json
from pathlib import Path
import time

from .common import detect_codex_dir


def _version_file_candidates() -> tuple[Path, Path]:
    home_dir = Path.home()
    cwd = Path.cwd()
    return (
        detect_codex_dir(cwd) / "orchestrator" / "VERSION",
        detect_codex_dir(home_dir) / "orchestrator" / "VERSION",
    )


def _load_installed_version() -> tuple[str, Path | None]:
    for candidate in _version_file_candidates():
        try:
            if candidate.exists():
                return candidate.read_text(encoding="utf-8").strip() or "0.0.0", candidate
        except OSError:
            continue
    return "0.0.0", None


def main() -> int:
    installed, source = _load_installed_version()
    cache_root = detect_codex_dir(Path.home()) / "cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    cache_file = cache_root / "orchestrator-update-check.json"

    payload = {
        "update_available": False,
        "installed": installed,
        "latest": installed,
        "checked": int(time.time()),
    }
    if source is None:
        payload["warning"] = "No installed Orchestrator VERSION file found"

    cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
