from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time

from ..command_refs import format_orchestrator_command
from .common import detect_codex_dir, read_stdin_payload

AUTO_COMPACT_BUFFER_PCT = 16.5


def _colorize(used: int, bar: str) -> str:
    if used < 50:
        return f" \x1b[32m{bar} {used}%\x1b[0m"
    if used < 65:
        return f" \x1b[33m{bar} {used}%\x1b[0m"
    if used < 80:
        return f" \x1b[38;5;208m{bar} {used}%\x1b[0m"
    return f" \x1b[5;31m💀 {bar} {used}%\x1b[0m"


def main() -> int:
    data = read_stdin_payload()
    model = (
        data.get("model", {}).get("display_name")
        if isinstance(data.get("model"), dict)
        else None
    ) or "Claude"
    workspace = data.get("workspace") if isinstance(data.get("workspace"), dict) else {}
    directory = str(workspace.get("current_dir") or Path.cwd())
    dirname = Path(directory).name
    session_id = str(data.get("session_id") or "")

    ctx = ""
    context_window = data.get("context_window") if isinstance(data.get("context_window"), dict) else {}
    remaining = context_window.get("remaining_percentage")
    if isinstance(remaining, (int, float)):
        usable_remaining = max(
            0.0,
            ((remaining - AUTO_COMPACT_BUFFER_PCT) / (100 - AUTO_COMPACT_BUFFER_PCT)) * 100,
        )
        used = max(0, min(100, round(100 - usable_remaining)))
        filled = used // 10
        bar = ("█" * filled) + ("░" * (10 - filled))
        ctx = _colorize(used, bar)
        if session_id:
            bridge_path = Path(tempfile.gettempdir()) / f"claude-ctx-{session_id}.json"
            bridge_payload = {
                "session_id": session_id,
                "remaining_percentage": remaining,
                "used_pct": used,
                "timestamp": int(time.time()),
            }
            bridge_path.write_text(json.dumps(bridge_payload, ensure_ascii=False), encoding="utf-8")

    task = ""
    todos_dir = detect_codex_dir(Path.home()) / "todos"
    if session_id and todos_dir.exists():
        candidates = sorted(
            (path for path in todos_dir.glob(f"{session_id}*-agent-*.json") if path.is_file()),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for candidate in candidates[:1]:
            try:
                todos = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(todos, list):
                for item in todos:
                    if isinstance(item, dict) and item.get("status") == "in_progress":
                        task = str(item.get("activeForm") or "")
                        break

    prefix = ""
    cache_file = detect_codex_dir(Path.home()) / "cache" / "orchestrator-update-check.json"
    if cache_file.exists():
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cache = {}
        if cache.get("update_available"):
            prefix = f"\x1b[33m⬆ {format_orchestrator_command('update', cwd=directory)}\x1b[0m │ "
        stale_hooks = cache.get("stale_hooks")
        if isinstance(stale_hooks, list) and stale_hooks:
            prefix += (
                f"\x1b[31m⚠ stale hooks — run {format_orchestrator_command('update', cwd=directory)}\x1b[0m │ "
            )

    if task:
        output = f"{prefix}\x1b[2m{model}\x1b[0m │ \x1b[1m{task}\x1b[0m │ \x1b[2m{dirname}\x1b[0m{ctx}"
    else:
        output = f"{prefix}\x1b[2m{model}\x1b[0m │ \x1b[2m{dirname}\x1b[0m{ctx}"
    print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
