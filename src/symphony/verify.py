from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
from typing import Any

from .command_refs import replace_command_references
from .config import load_config
from .core import planning_dir
from .frontmatter import extract_frontmatter
from .frontmatter import parse_must_haves_block
from .output import render_output
from .init import MODEL_PROFILES
from .init import REPO_ROOT
from .init import check_agents_installed
from .workstream import extract_current_milestone
from .workstream import find_phase_internal
from .workstream import normalize_phase_name

__all__ = [
    "cmd_validate_agents",
    "cmd_validate_health",
    "cmd_validate_consistency",
    "cmd_verify_artifacts",
    "cmd_verify_commits",
    "cmd_verify_key_links",
    "cmd_verify_references",
    "cmd_verify_phase_completeness",
    "cmd_verify_plan_structure",
    "cmd_verify_summary",
]


def cmd_verify_summary(
    cwd: str | Path,
    summary_path: str | Path | None,
    check_file_count: int | None = None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not summary_path:
        return render_output({"error": "summary-path required"}, raw=raw, text_value="failed")

    full_path = _resolve_path(cwd, summary_path)
    if not full_path.exists():
        payload = {
            "passed": False,
            "checks": {
                "summary_exists": False,
                "files_created": {"checked": 0, "found": 0, "missing": []},
                "commits_exist": False,
                "self_check": "not_found",
            },
            "errors": ["SUMMARY.md not found"],
        }
        return render_output(payload, raw=raw, text_value="failed")

    try:
        content = full_path.read_text(encoding="utf-8")
    except OSError:
        payload = {
            "passed": False,
            "checks": {
                "summary_exists": False,
                "files_created": {"checked": 0, "found": 0, "missing": []},
                "commits_exist": False,
                "self_check": "not_found",
            },
            "errors": ["SUMMARY.md not found"],
        }
        return render_output(payload, raw=raw, text_value="failed")

    errors: list[str] = []
    mentioned_files: list[str] = []
    seen_files: set[str] = set()
    patterns = [
        re.compile(r"`([^`]+\.[a-zA-Z]+)`"),
        re.compile(r"(?:Created|Modified|Added|Updated|Edited):\s*`?([^\s`]+\.[a-zA-Z]+)`?", re.I),
    ]

    for pattern in patterns:
        for match in pattern.finditer(content):
            file_path = match.group(1)
            if not file_path or file_path.startswith("http") or "/" not in file_path:
                continue
            if file_path in seen_files:
                continue
            seen_files.add(file_path)
            mentioned_files.append(file_path)

    files_to_check = mentioned_files[: (check_file_count or 2)]
    missing = [file for file in files_to_check if not _resolve_path(cwd, file).exists()]

    commit_hashes = re.findall(r"\b[0-9a-f]{7,40}\b", content, re.I)
    commits_exist = False
    for hash_value in commit_hashes[:3]:
        if _git_commit_exists(cwd, hash_value):
            commits_exist = True
            break

    self_check = "not_found"
    self_check_match = re.search(r"##\s*(?:Self[- ]?Check|Verification|Quality Check)", content, re.I)
    if self_check_match:
        check_section = content[self_check_match.start() :]
        fail_pattern = re.compile(r"(?:fail|✗|❌|incomplete|blocked)", re.I)
        pass_pattern = re.compile(r"(?:all\s+)?(?:pass|✓|✅|complete|succeeded)", re.I)
        if fail_pattern.search(check_section):
            self_check = "failed"
        elif pass_pattern.search(check_section):
            self_check = "passed"

    if missing:
        errors.append("Missing files: " + ", ".join(missing))
    if commit_hashes and not commits_exist:
        errors.append("Referenced commit hashes not found in git history")
    if self_check == "failed":
        errors.append("Self-check section indicates failure")

    payload = {
        "passed": not missing and self_check != "failed",
        "checks": {
            "summary_exists": True,
            "files_created": {
                "checked": len(files_to_check),
                "found": len(files_to_check) - len(missing),
                "missing": missing,
            },
            "commits_exist": commits_exist,
            "self_check": self_check,
        },
        "errors": errors,
    }
    return render_output(payload, raw=raw, text_value="passed" if payload["passed"] else "failed")


def cmd_verify_plan_structure(
    cwd: str | Path,
    file_path: str | Path | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not file_path:
        return render_output({"error": "file path required"}, raw=raw, text_value="invalid")

    full_path = _resolve_path(cwd, file_path)
    content = _read_text(full_path)
    if content is None:
        return render_output({"error": "File not found", "path": str(file_path)}, raw=raw, text_value="invalid")

    fm = extract_frontmatter(content)
    errors: list[str] = []
    warnings: list[str] = []

    required = [
        "phase",
        "plan",
        "type",
        "wave",
        "depends_on",
        "files_modified",
        "autonomous",
        "must_haves",
    ]
    for field in required:
        if field not in fm:
            errors.append(f"Missing required frontmatter field: {field}")

    task_pattern = re.compile(r"<task[^>]*>([\s\S]*?)</task>", re.I)
    tasks: list[dict[str, Any]] = []
    for task_match in task_pattern.finditer(content):
        task_content = task_match.group(1)
        name_match = re.search(r"<name>([\s\S]*?)</name>", task_content, re.I)
        task_name = name_match.group(1).strip() if name_match else "unnamed"
        has_files = "<files>" in task_content
        has_action = "<action>" in task_content
        has_verify = "<verify>" in task_content
        has_done = "<done>" in task_content

        if not name_match:
            errors.append("Task missing <name> element")
        if not has_action:
            errors.append(f"Task '{task_name}' missing <action>")
        if not has_verify:
            warnings.append(f"Task '{task_name}' missing <verify>")
        if not has_done:
            warnings.append(f"Task '{task_name}' missing <done>")
        if not has_files:
            warnings.append(f"Task '{task_name}' missing <files>")

        tasks.append(
            {
                "name": task_name,
                "hasFiles": has_files,
                "hasAction": has_action,
                "hasVerify": has_verify,
                "hasDone": has_done,
            }
        )

    if not tasks:
        warnings.append("No <task> elements found")

    wave = _parse_int(fm.get("wave"), default=1)
    depends_on = fm.get("depends_on")
    if wave > 1 and _is_empty_frontmatter_value(depends_on):
        warnings.append("Wave > 1 but depends_on is empty")

    has_checkpoints = bool(re.search(r"<task\s+type=[\"']?checkpoint", content, re.I))
    autonomous_value = fm.get("autonomous")
    if has_checkpoints and str(autonomous_value).lower() != "false":
        errors.append("Has checkpoint tasks but autonomous is not false")

    payload = {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "task_count": len(tasks),
        "tasks": tasks,
        "frontmatter_fields": list(fm.keys()),
    }
    return render_output(payload, raw=raw, text_value="valid" if payload["valid"] else "invalid")


def cmd_verify_phase_completeness(
    cwd: str | Path,
    phase: str | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not phase:
        return render_output({"error": "phase required"}, raw=raw, text_value="incomplete")

    phase_info = find_phase_internal(cwd, phase)
    if not phase_info or not phase_info.get("found"):
        return render_output({"error": "Phase not found", "phase": phase}, raw=raw, text_value="incomplete")

    phase_dir = _resolve_path(cwd, phase_info["directory"])
    try:
        files = sorted(entry.name for entry in phase_dir.iterdir())
    except OSError:
        return render_output({"error": "Cannot read phase directory"}, raw=raw, text_value="incomplete")

    plans = [name for name in files if re.search(r"-PLAN\.md$", name, re.I)]
    summaries = [name for name in files if re.search(r"-SUMMARY\.md$", name, re.I)]
    plan_ids = {re.sub(r"-PLAN\.md$", "", plan, flags=re.I) for plan in plans}
    summary_ids = {re.sub(r"-SUMMARY\.md$", "", summary, flags=re.I) for summary in summaries}

    incomplete_plans = sorted(plan_ids - summary_ids)
    orphan_summaries = sorted(summary_ids - plan_ids)
    warnings: list[str] = []
    if orphan_summaries:
        warnings.append("Summaries without plans: " + ", ".join(orphan_summaries))

    payload = {
        "complete": not incomplete_plans,
        "phase": phase_info["phase_number"],
        "plan_count": len(plans),
        "summary_count": len(summaries),
        "incomplete_plans": incomplete_plans,
        "orphan_summaries": orphan_summaries,
        "errors": [] if not incomplete_plans else [f"Plans without summaries: {', '.join(incomplete_plans)}"],
        "warnings": warnings,
    }
    return render_output(payload, raw=raw, text_value="complete" if payload["complete"] else "incomplete")


def cmd_verify_references(
    cwd: str | Path,
    file_path: str | Path | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not file_path:
        return render_output({"error": "file path required"}, raw=raw, text_value="invalid")

    full_path = _resolve_path(cwd, file_path)
    content = _read_text(full_path)
    if content is None:
        return render_output({"error": "File not found", "path": str(file_path)}, raw=raw, text_value="invalid")

    found: list[str] = []
    missing: list[str] = []

    for ref in re.findall(r"@([^\s\n,)]+\/[^\s\n,)]+)", content):
        resolved = Path.home() / ref[2:] if ref.startswith("~/") else _resolve_path(cwd, ref)
        if resolved.exists():
            found.append(ref)
        else:
            missing.append(ref)

    for ref in re.findall(r"`([^`]+\/[^`]+\.[a-zA-Z]{1,10})`", content):
        if ref.startswith("http") or "${" in ref or "{{" in ref:
            continue
        if ref in found or ref in missing:
            continue
        if _resolve_path(cwd, ref).exists():
            found.append(ref)
        else:
            missing.append(ref)

    payload = {
        "valid": len(missing) == 0,
        "found": len(found),
        "missing": missing,
        "total": len(found) + len(missing),
    }
    return render_output(payload, raw=raw, text_value="valid" if payload["valid"] else "invalid")


def cmd_verify_commits(
    cwd: str | Path,
    hashes: Any,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not hashes:
        return render_output({"error": "At least one commit hash required"}, raw=raw, text_value="invalid")

    if isinstance(hashes, str):
        values = [hashes]
    else:
        values = list(hashes)

    valid: list[str] = []
    invalid: list[str] = []
    for hash_value in values:
        if _git_commit_exists(cwd, hash_value):
            valid.append(hash_value)
        else:
            invalid.append(hash_value)

    payload = {
        "all_valid": len(invalid) == 0,
        "valid": valid,
        "invalid": invalid,
        "total": len(values),
    }
    return render_output(payload, raw=raw, text_value="valid" if payload["all_valid"] else "invalid")


def cmd_verify_artifacts(
    cwd: str | Path,
    plan_file_path: str | Path | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not plan_file_path:
        return render_output({"error": "plan file path required"}, raw=raw, text_value="invalid")

    full_path = _resolve_path(cwd, plan_file_path)
    content = _read_text(full_path)
    if content is None:
        return render_output({"error": "File not found", "path": str(plan_file_path)}, raw=raw, text_value="invalid")

    artifacts = parse_must_haves_block(content, "artifacts")
    if not artifacts:
        return render_output(
            {"error": "No must_haves.artifacts found in frontmatter", "path": str(plan_file_path)},
            raw=raw,
            text_value="invalid",
        )

    results: list[dict[str, Any]] = []
    for artifact in artifacts:
        if isinstance(artifact, str):
            continue
        art_path = artifact.get("path")
        if not art_path:
            continue

        art_full_path = _resolve_path(cwd, art_path)
        exists = art_full_path.exists()
        check = {"path": art_path, "exists": exists, "issues": [], "passed": False}
        if exists:
            file_content = _read_text(art_full_path) or ""
            line_count = len(file_content.splitlines()) or (1 if file_content else 0)

            if artifact.get("min_lines") and line_count < int(artifact["min_lines"]):
                check["issues"].append(f"Only {line_count} lines, need {artifact['min_lines']}")
            if artifact.get("contains") and str(artifact["contains"]) not in file_content:
                check["issues"].append(f"Missing pattern: {artifact['contains']}")
            exports = artifact.get("exports")
            if exports:
                export_values = exports if isinstance(exports, list) else [exports]
                for export in export_values:
                    if str(export) not in file_content:
                        check["issues"].append(f"Missing export: {export}")
            check["passed"] = not check["issues"]
        else:
            check["issues"].append("File not found")
        results.append(check)

    passed = sum(1 for result in results if result["passed"])
    payload = {
        "all_passed": passed == len(results),
        "passed": passed,
        "total": len(results),
        "artifacts": results,
    }
    return render_output(payload, raw=raw, text_value="valid" if payload["all_passed"] else "invalid")


def cmd_verify_key_links(
    cwd: str | Path,
    plan_file_path: str | Path | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not plan_file_path:
        return render_output({"error": "plan file path required"}, raw=raw, text_value="invalid")

    full_path = _resolve_path(cwd, plan_file_path)
    content = _read_text(full_path)
    if content is None:
        return render_output({"error": "File not found", "path": str(plan_file_path)}, raw=raw, text_value="invalid")

    key_links = parse_must_haves_block(content, "key_links")
    if not key_links:
        return render_output(
            {"error": "No must_haves.key_links found in frontmatter", "path": str(plan_file_path)},
            raw=raw,
            text_value="invalid",
        )

    results: list[dict[str, Any]] = []
    for link in key_links:
        if isinstance(link, str):
            continue
        check = {"from": link.get("from"), "to": link.get("to"), "via": link.get("via") or "", "verified": False, "detail": ""}

        source_content = _read_text(_resolve_path(cwd, link.get("from") or ""))
        if not source_content:
            check["detail"] = "Source file not found"
        elif link.get("pattern"):
            try:
                regex = re.compile(str(link["pattern"]))
                if regex.search(source_content):
                    check["verified"] = True
                    check["detail"] = "Pattern found in source"
                else:
                    target_content = _read_text(_resolve_path(cwd, link.get("to") or ""))
                    if target_content and regex.search(target_content):
                        check["verified"] = True
                        check["detail"] = "Pattern found in target"
                    else:
                        check["detail"] = f'Pattern "{link["pattern"]}" not found in source or target'
            except re.error:
                check["detail"] = f"Invalid regex pattern: {link['pattern']}"
        else:
            if str(link.get("to") or "") in source_content:
                check["verified"] = True
                check["detail"] = "Target referenced in source"
            else:
                check["detail"] = f"Target {link.get('to')} not referenced in source"

        results.append(check)

    verified = sum(1 for result in results if result["verified"])
    payload = {
        "all_verified": verified == len(results),
        "verified": verified,
        "total": len(results),
        "links": results,
    }
    return render_output(payload, raw=raw, text_value="valid" if payload["all_verified"] else "invalid")


def cmd_validate_health(
    cwd: str | Path,
    options: dict[str, Any] | None = None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    repair_requested = bool(options and options.get("repair"))
    resolved = Path(cwd).resolve()
    if resolved == Path.home().resolve():
        payload = {
            "status": "error",
            "errors": [
                {
                    "code": "E010",
                    "message": f"CWD is home directory ({resolved}) - health check would read the wrong .planning/ directory. Run from your project root instead.",
                    "fix": "cd into your project directory and retry",
                }
            ],
            "warnings": [],
            "info": [{"code": "I010", "message": f"Resolved CWD: {resolved}"}],
            "repairable_count": 0,
        }
        rendered = json.dumps(payload, indent=2, ensure_ascii=False)
        return rendered, rendered if raw else None

    plan_base = planning_dir(cwd)
    plan_root = plan_base.parent
    project_path = plan_root / "PROJECT.md"
    roadmap_path = plan_base / "ROADMAP.md"
    state_path = plan_base / "STATE.md"
    config_path = plan_root / "config.json"
    phases_dir = plan_base / "phases"

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    info: list[dict[str, Any]] = []
    repairs: list[str] = []

    def add_issue(severity: str, code: str, message: str, fix: str, repairable: bool = False) -> None:
        issue = {
            "code": code,
            "message": replace_command_references(message, cwd=cwd),
            "fix": replace_command_references(fix, cwd=cwd),
            "repairable": repairable,
        }
        if severity == "error":
            errors.append(issue)
        elif severity == "warning":
            warnings.append(issue)
        else:
            info.append(issue)

    if not plan_base.exists():
        add_issue("error", "E001", ".planning/ directory not found", "Run $symphony-new-project to initialize")
        payload = {"status": "broken", "errors": errors, "warnings": warnings, "info": info, "repairable_count": 0}
        rendered = json.dumps(payload, indent=2, ensure_ascii=False)
        return rendered, rendered if raw else None

    if not project_path.exists():
        add_issue("error", "E002", "PROJECT.md not found", "Run $symphony-new-project to create")
    else:
        content = _read_text(project_path) or ""
        for section in ("## What This Is", "## Core Value", "## Requirements"):
            if section not in content:
                add_issue("warning", "W001", f"PROJECT.md missing section: {section}", "Add section manually")

    if not roadmap_path.exists():
        add_issue("error", "E003", "ROADMAP.md not found", "Run $symphony-new-milestone to create roadmap")

    if not state_path.exists():
        add_issue("error", "E004", "STATE.md not found", "Run $symphony-health --repair to regenerate", True)
        repairs.append("regenerateState")
    else:
        state_content = _read_text(state_path) or ""
        phase_refs = [match.group(1) for match in re.finditer(r"[Pp]hase\s+(\d+(?:\.\d+)*)", state_content)]
        disk_phases: set[str] = set()
        try:
            for entry in phases_dir.iterdir():
                if entry.is_dir():
                    match = re.match(r"^(\d+(?:\.\d+)*)", entry.name)
                    if match:
                        disk_phases.add(match.group(1))
        except OSError:
            pass
        for ref in phase_refs:
            candidates = {ref}
            if ref.isdigit():
                candidates.add(str(int(ref, 10)))
                candidates.add(str(int(ref, 10)).zfill(2))
            if not any(candidate in disk_phases for candidate in candidates):
                if disk_phases:
                    add_issue(
                        "warning",
                        "W002",
                        f"STATE.md references phase {ref}, but only phases {', '.join(sorted(disk_phases))} exist",
                        "Review STATE.md manually before changing it; $symphony-health --repair will not overwrite an existing STATE.md for phase mismatches",
                    )

    if not config_path.exists():
        add_issue("warning", "W003", "config.json not found", "Run $symphony-health --repair to create with defaults", True)
        repairs.append("createConfig")
    else:
        try:
            parsed = json.loads(_read_text(config_path) or "{}")
            valid_profiles = ["quality", "balanced", "budget", "inherit"]
            if parsed.get("model_profile") and parsed["model_profile"] not in valid_profiles:
                add_issue("warning", "W004", f'config.json: invalid model_profile "{parsed["model_profile"]}"', f"Valid values: {', '.join(valid_profiles)}")
            if isinstance(parsed, dict) and isinstance(parsed.get("workflow"), dict) and parsed["workflow"].get("nyquist_validation") is None:
                add_issue("warning", "W008", "config.json: workflow.nyquist_validation absent (defaults to enabled but agents may skip)", "Run $symphony-health --repair to add key", True)
                repairs.append("addNyquistKey")
        except Exception as exc:
            add_issue("error", "E005", f"config.json: JSON parse error - {exc}", "Run $symphony-health --repair to reset to defaults", True)
            repairs.append("resetConfig")

    try:
        for entry in phases_dir.iterdir():
            if entry.is_dir() and not re.match(r"^\d{2}(?:\.\d+)*-[\w-]+$", entry.name):
                add_issue("warning", "W005", f'Phase directory "{entry.name}" does not follow NN-name format', "Rename to match pattern (e.g., 01-setup)")
    except OSError:
        pass

    try:
        for phase_dir in phases_dir.iterdir():
            if not phase_dir.is_dir():
                continue
            phase_files = [child.name for child in phase_dir.iterdir() if child.is_file()]
            plans = [name for name in phase_files if name.endswith("-PLAN.md") or name == "PLAN.md"]
            summaries = [name for name in phase_files if name.endswith("-SUMMARY.md") or name == "SUMMARY.md"]
            summary_bases = {summary.replace("-SUMMARY.md", "").replace("SUMMARY.md", "") for summary in summaries}
            for plan in plans:
                plan_base_name = plan.replace("-PLAN.md", "").replace("PLAN.md", "")
                if plan_base_name not in summary_bases:
                    add_issue("info", "I001", f"{phase_dir.name}/{plan} has no SUMMARY.md", "May be in progress")
    except OSError:
        pass

    try:
        for phase_dir in phases_dir.iterdir():
            if not phase_dir.is_dir():
                continue
            phase_files = [child.name for child in phase_dir.iterdir() if child.is_file()]
            has_research = any(name.endswith("-RESEARCH.md") for name in phase_files)
            has_validation = any(name.endswith("-VALIDATION.md") for name in phase_files)
            if has_research and not has_validation:
                research_file = next(name for name in phase_files if name.endswith("-RESEARCH.md"))
                research_content = _read_text(phase_dir / research_file) or ""
                if "## Validation Architecture" in research_content:
                    add_issue("warning", "W009", f"Phase {phase_dir.name}: has Validation Architecture in RESEARCH.md but no VALIDATION.md", "Re-run $symphony-plan-phase with --research to regenerate")
    except OSError:
        pass

    agent_status = check_agents_installed(REPO_ROOT)
    if not agent_status["agents_installed"]:
        if not agent_status["installed_agents"]:
            add_issue(
                "warning",
                "W010",
                f"No Symphony agents found in {agent_status['agents_dir']} - Task(subagent_type=\"symphony-*\") will fall back to general-purpose",
                "Run the local Symphony installer from a repository checkout: sh scripts/install.sh --global",
            )
        else:
            add_issue(
                "warning",
                "W010",
                f"Missing {len(agent_status['missing_agents'])} Symphony agents: {', '.join(agent_status['missing_agents'])} - affected workflows will fall back to general-purpose",
                "Run the local Symphony installer from a repository checkout: sh scripts/install.sh --global",
            )

    if roadmap_path.exists():
        roadmap_content = extract_current_milestone(_read_text(roadmap_path) or "", cwd)
        roadmap_phases = set(match.group(1) for match in re.finditer(r"#{2,4}\s*Phase\s+(\d+[A-Z]?(?:\.\d+)*)\s*:", roadmap_content, re.I))
        disk_phases: set[str] = set()
        try:
            for entry in phases_dir.iterdir():
                if entry.is_dir():
                    match = re.match(r"^(\d+[A-Z]?(?:\.\d+)*)", entry.name, re.I)
                    if match:
                        disk_phases.add(match.group(1))
        except OSError:
            pass

        for phase_num in roadmap_phases:
            padded = str(int(phase_num, 10)).zfill(2) if phase_num.isdigit() else phase_num
            if phase_num not in disk_phases and padded not in disk_phases:
                add_issue("warning", "W006", f"Phase {phase_num} in ROADMAP.md but no directory on disk", "Create phase directory or remove from roadmap")

        for phase_num in disk_phases:
            unpadded = str(int(phase_num, 10)) if phase_num.isdigit() else phase_num
            if phase_num not in roadmap_phases and unpadded not in roadmap_phases:
                add_issue("warning", "W007", f"Phase {phase_num} exists on disk but not in ROADMAP.md", "Add to roadmap or remove directory")

    repairable_count = sum(1 for item in errors + warnings if item.get("repairable"))
    status = "broken" if errors else "degraded" if warnings else "healthy"
    payload = {
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "repairable_count": repairable_count,
    }
    if repair_requested and repairs:
        repair_actions: list[dict[str, Any]] = []
        for repair in repairs:
            try:
                if repair in {"createConfig", "resetConfig"}:
                    defaults = {
                        "model_profile": "balanced",
                        "commit_docs": True,
                        "search_gitignored": False,
                        "branching_strategy": "none",
                        "phase_branch_template": "symphony/phase-{phase}-{slug}",
                        "milestone_branch_template": "symphony/{milestone}-{slug}",
                        "quick_branch_template": None,
                        "workflow": {
                            "research": True,
                            "plan_check": True,
                            "verifier": True,
                            "nyquist_validation": True,
                        },
                        "parallelization": True,
                        "brave_search": False,
                    }
                    config_path.write_text(json.dumps(defaults, indent=2, ensure_ascii=False), encoding="utf-8")
                    repair_actions.append({"action": repair, "success": True, "path": "config.json"})
                elif repair == "regenerateState":
                    milestone = get_milestone_info(cwd)
                    state_content = (
                        "# Session State\n\n"
                        "## Project Reference\n\n"
                        "See: .planning/PROJECT.md\n\n"
                        "## Position\n\n"
                        f"**Milestone:** {milestone['version']} {milestone['name']}\n"
                        "**Current phase:** (determining...)\n"
                        "**Status:** Resuming\n\n"
                        "## Session Log\n\n"
                        f"- {datetime.now(timezone.utc).date().isoformat()}: "
                        "STATE.md regenerated by $symphony-health --repair\n"
                    )
                    state_path.write_text(state_content, encoding="utf-8")
                    repair_actions.append({"action": repair, "success": True, "path": "STATE.md"})
                elif repair == "addNyquistKey":
                    if config_path.exists():
                        config_parsed = json.loads(config_path.read_text(encoding="utf-8") or "{}")
                        if not isinstance(config_parsed, dict):
                            raise ValueError("config.json must contain an object")
                        workflow = config_parsed.get("workflow")
                        if not isinstance(workflow, dict):
                            workflow = {}
                            config_parsed["workflow"] = workflow
                        if workflow.get("nyquist_validation") is None:
                            workflow["nyquist_validation"] = True
                            config_path.write_text(json.dumps(config_parsed, indent=2, ensure_ascii=False), encoding="utf-8")
                        repair_actions.append({"action": repair, "success": True, "path": "config.json"})
                    else:
                        repair_actions.append({"action": repair, "success": False, "error": "config.json not found"})
            except Exception as exc:
                repair_actions.append({"action": repair, "success": False, "error": str(exc)})

        if repair_actions:
            payload["repairs_performed"] = repair_actions

    rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    return rendered, rendered if raw else None


def cmd_validate_agents(
    cwd: str | Path,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    agent_status = check_agents_installed(REPO_ROOT)
    payload = {
        "agents_dir": agent_status["agents_dir"],
        "agents_found": agent_status["agents_installed"],
        "installed": agent_status["installed_agents"],
        "missing": agent_status["missing_agents"],
        "expected": list(MODEL_PROFILES.keys()),
    }
    rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    return rendered, rendered if raw else None


def cmd_validate_consistency(
    cwd: str | Path,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    roadmap_path = planning_dir(cwd) / "ROADMAP.md"
    phases_dir = planning_dir(cwd) / "phases"
    errors: list[str] = []
    warnings: list[str] = []

    if not roadmap_path.exists():
        errors.append("ROADMAP.md not found")
        payload = {"passed": False, "errors": errors, "warnings": warnings}
        return render_output(payload, raw=raw, text_value="failed")

    try:
        roadmap_raw = roadmap_path.read_text(encoding="utf-8")
    except OSError:
        errors.append("ROADMAP.md not found")
        payload = {"passed": False, "errors": errors, "warnings": warnings}
        return render_output(payload, raw=raw, text_value="failed")

    roadmap_content = extract_current_milestone(roadmap_raw, cwd)
    roadmap_phases: set[str] = set()
    for match in re.finditer(r"#{2,4}\s*Phase\s+(\d+[A-Z]?(?:\.\d+)*)\s*:", roadmap_content, re.I):
        roadmap_phases.add(match.group(1))

    disk_phases: set[str] = set()
    try:
        for entry in phases_dir.iterdir():
            if not entry.is_dir():
                continue
            match = re.match(r"^(\d+[A-Z]?(?:\.\d+)*)", entry.name, re.I)
            if match:
                disk_phases.add(match.group(1))
    except OSError:
        pass

    for phase_num in sorted(roadmap_phases):
        if phase_num not in disk_phases and normalize_phase_name(phase_num) not in disk_phases:
            warnings.append(f"Phase {phase_num} in ROADMAP.md but no directory on disk")

    for phase_num in sorted(disk_phases):
        unpadded = str(int(phase_num.split(".")[0], 10)) if phase_num.split(".")[0].isdigit() else phase_num
        if phase_num not in roadmap_phases and unpadded not in roadmap_phases:
            warnings.append(f"Phase {phase_num} exists on disk but not in ROADMAP.md")

    config = load_config(cwd)
    if config.get("phase_naming") != "custom":
        integer_phases = sorted(
            int(phase_num, 10)
            for phase_num in disk_phases
            if "." not in phase_num and phase_num.isdigit()
        )
        for left, right in zip(integer_phases, integer_phases[1:]):
            if right != left + 1:
                warnings.append(f"Gap in phase numbering: {left} → {right}")

    try:
        for phase_dir in sorted(entry for entry in phases_dir.iterdir() if entry.is_dir()):
            phase_files = [entry.name for entry in phase_dir.iterdir()]
            plans = sorted(name for name in phase_files if name.endswith("-PLAN.md"))
            plan_nums = [
                int(match.group(1))
                for name in plans
                if (match := re.search(r"-(\d{2})-PLAN\.md$", name))
            ]
            for left, right in zip(plan_nums, plan_nums[1:]):
                if right != left + 1:
                    warnings.append(f"Gap in plan numbering in {phase_dir.name}: plan {left} → {right}")

            summaries = [name for name in phase_files if name.endswith("-SUMMARY.md")]
            plan_ids = {name.replace("-PLAN.md", "") for name in plans}
            summary_ids = {name.replace("-SUMMARY.md", "") for name in summaries}
            for summary_id in sorted(summary_ids - plan_ids):
                warnings.append(f"Summary {summary_id}-SUMMARY.md in {phase_dir.name} has no matching PLAN.md")
    except OSError:
        pass

    try:
        for phase_dir in sorted(entry for entry in phases_dir.iterdir() if entry.is_dir()):
            for plan_file in sorted(child.name for child in phase_dir.iterdir() if child.name.endswith("-PLAN.md")):
                content = _read_text(phase_dir / plan_file)
                if content is None:
                    continue
                fm = extract_frontmatter(content)
                if "wave" not in fm:
                    warnings.append(f"{phase_dir.name}/{plan_file}: missing 'wave' in frontmatter")
    except OSError:
        pass

    payload = {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "warning_count": len(warnings),
    }
    return render_output(payload, raw=raw, text_value="passed" if payload["passed"] else "failed")


def _resolve_path(cwd: str | Path, path: str | Path) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return Path(cwd) / candidate


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _git_commit_exists(cwd: str | Path, hash_value: str) -> bool:
    candidates = [Path(cwd), REPO_ROOT]
    seen: set[Path] = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            result = subprocess.run(
                ["git", "cat-file", "-t", hash_value],
                cwd=candidate,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            continue
        if result.returncode == 0 and result.stdout.strip() == "commit":
            return True
    return False


def _parse_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _is_empty_frontmatter_value(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip().lower()
    return text in {"", "[]", "null", "none"}
