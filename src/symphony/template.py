from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from pathlib import Path
from typing import Any

from .core import to_posix_path
from .frontmatter import reconstruct_frontmatter
from .workstream import find_phase_internal
from .workstream import normalize_phase_name

__all__ = ["cmd_template_fill", "cmd_template_select"]


def cmd_template_select(
    cwd: str | Path,
    plan_path: str,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not plan_path:
        return _marshal_json({"error": "plan-path required"}, raw)

    full_path = Path(cwd) / plan_path
    template_path = "templates/summary-standard.md"
    result: dict[str, Any]

    try:
        content = full_path.read_text(encoding="utf-8")
        task_count = len(re.findall(r"###\s*Task\s*\d+", content, re.IGNORECASE))
        has_decisions = bool(re.search(r"decision", content, re.IGNORECASE))

        file_mentions: set[str] = set()
        for match in re.finditer(r"`([^`]+\.[a-zA-Z]+)`", content):
            value = match.group(1)
            if "/" in value and not value.startswith("http"):
                file_mentions.add(value)
        file_count = len(file_mentions)

        template_type = "standard"
        if task_count <= 2 and file_count <= 3 and not has_decisions:
            template_path = "templates/summary-minimal.md"
            template_type = "minimal"
        elif has_decisions or file_count > 6 or task_count > 5:
            template_path = "templates/summary-complex.md"
            template_type = "complex"

        result = {
            "template": template_path,
            "type": template_type,
            "taskCount": task_count,
            "fileCount": file_count,
            "hasDecisions": has_decisions,
        }
    except OSError as exc:
        result = {
            "template": template_path,
            "type": "standard",
            "error": str(exc),
        }

    return _marshal_json(result, raw, raw_value=result["template"])


def cmd_template_fill(
    cwd: str | Path,
    template_type: str,
    options: dict[str, Any],
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not template_type:
        return _marshal_json({"error": "template type required: summary, plan, or verification"}, raw)
    if not options.get("phase"):
        return _marshal_json({"error": "--phase required"}, raw)

    phase_info = find_phase_internal(cwd, options.get("phase"), ws=options.get("ws"))
    if not phase_info or not phase_info.get("found"):
        return _marshal_json({"error": "Phase not found", "phase": options.get("phase")}, raw)

    padded = normalize_phase_name(options["phase"])
    today = datetime.now(timezone.utc).date().isoformat()
    phase_name = options.get("name") or phase_info.get("phase_name") or "Unnamed"
    phase_slug = phase_info.get("phase_slug") or _slugify(str(phase_name))
    phase_id = f"{padded}-{phase_slug}"
    plan_num = str(options.get("plan") or "01").zfill(2)
    fields = dict(options.get("fields") or {})

    if template_type == "summary":
        frontmatter = {
            "phase": phase_id,
            "plan": plan_num,
            "subsystem": "[primary category]",
            "tags": [],
            "provides": [],
            "affects": [],
            "tech-stack": {"added": [], "patterns": []},
            "key-files": {"created": [], "modified": []},
            "key-decisions": [],
            "patterns-established": [],
            "duration": "[X]min",
            "completed": today,
        }
        frontmatter.update(fields)
        body = "\n".join(
            [
                f"# Phase {options['phase']}: {phase_name} Summary",
                "",
                "**[Substantive one-liner describing outcome]**",
                "",
                "## Performance",
                "- **Duration:** [time]",
                "- **Tasks:** [count completed]",
                "- **Files modified:** [count]",
                "",
                "## Accomplishments",
                "- [Key outcome 1]",
                "- [Key outcome 2]",
                "",
                "## Task Commits",
                "1. **Task 1: [task name]** - `hash`",
                "",
                "## Files Created/Modified",
                "- `path/to/file.ts` - What it does",
                "",
                "## Decisions & Deviations",
                "[Key decisions or \"None - followed plan as specified\"]",
                "",
                "## Next Phase Readiness",
                "[What's ready for next phase]",
            ]
        )
        file_name = f"{padded}-{plan_num}-SUMMARY.md"
    elif template_type == "plan":
        plan_type = options.get("type") or "execute"
        wave = _parse_int(options.get("wave"), default=1)
        frontmatter = {
            "phase": phase_id,
            "plan": plan_num,
            "type": plan_type,
            "wave": wave,
            "depends_on": [],
            "files_modified": [],
            "autonomous": True,
            "user_setup": [],
            "must_haves": {"truths": [], "artifacts": [], "key_links": []},
        }
        frontmatter.update(fields)
        body = "\n".join(
            [
                f"# Phase {options['phase']} Plan {plan_num}: [Title]",
                "",
                "## Objective",
                "- **What:** [What this plan builds]",
                "- **Why:** [Why it matters for the phase goal]",
                "- **Output:** [Concrete deliverable]",
                "",
                "## Context",
                "@.planning/PROJECT.md",
                "@.planning/ROADMAP.md",
                "@.planning/STATE.md",
                "",
                "## Tasks",
                "",
                "<task type=\"code\">",
                "  <name>[Task name]</name>",
                "  <files>[file paths]</files>",
                "  <action>[What to do]</action>",
                "  <verify>[How to verify]</verify>",
                "  <done>[Definition of done]</done>",
                "</task>",
                "",
                "## Verification",
                "[How to verify this plan achieved its objective]",
                "",
                "## Success Criteria",
                "- [ ] [Criterion 1]",
                "- [ ] [Criterion 2]",
            ]
        )
        file_name = f"{padded}-{plan_num}-PLAN.md"
    elif template_type == "verification":
        frontmatter = {
            "phase": phase_id,
            "verified": _utc_now_iso(),
            "status": "pending",
            "score": "0/0 must-haves verified",
        }
        frontmatter.update(fields)
        body = "\n".join(
            [
                f"# Phase {options['phase']}: {phase_name} - Verification",
                "",
                "## Observable Truths",
                "| # | Truth | Status | Evidence |",
                "|---|-------|--------|----------|",
                "| 1 | [Truth] | pending | |",
                "",
                "## Required Artifacts",
                "| Artifact | Expected | Status | Details |",
                "|----------|----------|--------|---------|",
                "| [path] | [what] | pending | |",
                "",
                "## Key Link Verification",
                "| From | To | Via | Status | Details |",
                "|------|----|----|--------|---------|",
                "| [source] | [target] | [connection] | pending | |",
                "",
                "## Requirements Coverage",
                "| Requirement | Status | Blocking Issue |",
                "|-------------|--------|----------------|",
                "| [req] | pending | |",
                "",
                "## Result",
                "[Pending verification]",
            ]
        )
        file_name = f"{padded}-VERIFICATION.md"
    else:
        return _marshal_json(
            {"error": f"Unknown template type: {template_type}. Available: summary, plan, verification"},
            raw,
        )

    full_content = f"---\n{reconstruct_frontmatter(frontmatter)}\n---\n\n{body}\n"
    out_path = Path(cwd) / str(phase_info["directory"]) / file_name

    if out_path.exists():
        rel_path = to_posix_path(Path(out_path).relative_to(Path(cwd)))
        return _marshal_json({"error": "File already exists", "path": rel_path}, raw)

    out_path.write_text(_normalize_md(full_content), encoding="utf-8")
    rel_path = to_posix_path(out_path.relative_to(Path(cwd)))
    return _marshal_json({"created": True, "path": rel_path, "template": template_type}, raw, raw_value=rel_path)


def _marshal_json(
    payload: dict[str, Any],
    raw: bool,
    *,
    raw_value: str | None = None,
) -> tuple[str | None, str | None]:
    rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    if raw:
        return None, raw_value if raw_value is not None else rendered
    return rendered, None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower())
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "unnamed"


def _parse_int(value: Any, *, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalize_md(content: str) -> str:
    if not content or not isinstance(content, str):
        return content

    text = content.replace("\r\n", "\n")
    lines = text.split("\n")
    result: list[str] = []

    for i, line in enumerate(lines):
        prev = lines[i - 1] if i > 0 else ""
        prev_trimmed = prev.rstrip()
        trimmed = line.rstrip()

        if re.match(r"^#{1,6}\s", trimmed) and i > 0 and prev_trimmed not in {"", "---"}:
            result.append("")

        if re.match(r"^```", trimmed) and i > 0 and prev_trimmed != "" and not _inside_fenced_block(lines, i):
            result.append("")

        if re.match(r"^(\s*[-*+]\s|\s*\d+\.\s)", line) and i > 0 and prev_trimmed != "" and not re.match(
            r"^(\s*[-*+]\s|\s*\d+\.\s)", prev
        ) and prev_trimmed != "---":
            result.append("")

        result.append(line)

        if re.match(r"^#{1,6}\s", trimmed) and i < len(lines) - 1:
            next_line = lines[i + 1]
            if next_line is not None and next_line.rstrip() != "":
                result.append("")

        if re.match(r"^```\s*$", trimmed) and _closing_fence(lines, i) and i < len(lines) - 1:
            next_line = lines[i + 1]
            if next_line is not None and next_line.rstrip() != "":
                result.append("")

        if re.match(r"^(\s*[-*+]\s|\s*\d+\.\s)", line) and i < len(lines) - 1:
            next_line = lines[i + 1]
            if next_line is not None and next_line.rstrip() != "" and not re.match(
                r"^(\s*[-*+]\s|\s*\d+\.\s)", next_line
            ) and not re.match(r"^\s", next_line):
                result.append("")

    text = "\n".join(result)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"\n*$", "\n", text)
    return text


def _inside_fenced_block(lines: list[str], index: int) -> bool:
    fence_count = 0
    for line in lines[:index]:
        if re.match(r"^```", line.rstrip()):
            fence_count += 1
    return fence_count % 2 == 1


def _closing_fence(lines: list[str], index: int) -> bool:
    fence_count = 0
    for line in lines[: index + 1]:
        if re.match(r"^```", line.rstrip()):
            fence_count += 1
    return fence_count % 2 == 0
