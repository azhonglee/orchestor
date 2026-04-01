from __future__ import annotations

from pathlib import Path
import re

from ..command_refs import replace_command_references
from .common import emit_hook_context, read_project_config, read_stdin_payload

ALLOWED_PATTERNS = [
    re.compile(r"\.gitignore$"),
    re.compile(r"\.env"),
    re.compile(r"CLAUDE\.md$"),
    re.compile(r"AGENTS\.md$"),
    re.compile(r"GEMINI\.md$"),
    re.compile(r"settings\.json$"),
]


def main() -> int:
    data = read_stdin_payload()
    tool_name = data.get("tool_name")
    if tool_name not in {"Write", "Edit"}:
        return 0

    if data.get("session_type") == "task":
        return 0

    tool_input = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    if tool_input.get("is_subagent"):
        return 0

    file_path = str(tool_input.get("file_path") or tool_input.get("path") or "")
    if ".planning/" in file_path or ".planning\\" in file_path:
        return 0
    if any(pattern.search(file_path) for pattern in ALLOWED_PATTERNS):
        return 0

    cwd = Path(str(data.get("cwd") or Path.cwd()))
    config = read_project_config(cwd)
    hook_config = config.get("hooks") if isinstance(config.get("hooks"), dict) else {}
    if not hook_config.get("workflow_guard"):
        return 0

    message = (
        f"⚠️ WORKFLOW ADVISORY: You're editing {Path(file_path).name} directly without a Symphony command. "
        "This edit will not be tracked in STATE.md or produce a SUMMARY.md. "
        "Consider using $symphony-fast for trivial fixes or $symphony-quick for larger changes "
        "to maintain project state tracking. "
        "If this is intentional (e.g., user explicitly asked for a direct edit), proceed normally."
    )
    message = replace_command_references(message, cwd=cwd)
    return emit_hook_context("PreToolUse", message)


if __name__ == "__main__":
    raise SystemExit(main())
