#!/usr/bin/env python3
"""Local-only installer for Codex Orchestrator assets.

This installer copies repository-managed prompts, workflows, hooks, and
generated agent/skill metadata into a target Codex config directory without
invoking Node.js.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tomllib


Orchestrator_CODEX_MARKER = "# Orchestrator Agent Configuration — managed by orchestrator installer"
Orchestrator_CODEX_HOOKS_OWNERSHIP_PREFIX = "# Orchestrator codex_hooks ownership: "

CODEX_AGENT_SANDBOX = {
    "orchestrator-codebase-mapper": "workspace-write",
    "orchestrator-debugger": "workspace-write",
    "orchestrator-executor": "workspace-write",
    "orchestrator-integration-checker": "read-only",
    "orchestrator-phase-researcher": "workspace-write",
    "orchestrator-plan-checker": "read-only",
    "orchestrator-planner": "workspace-write",
    "orchestrator-project-researcher": "workspace-write",
    "orchestrator-research-synthesizer": "workspace-write",
    "orchestrator-roadmapper": "workspace-write",
    "orchestrator-verifier": "workspace-write",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install Codex Orchestrator assets from a local checkout."
    )
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--local", action="store_true", help="Install into ./ .codex")
    scope.add_argument("--global", dest="global_install", action="store_true", help="Install into $CODEX_HOME or ~/.codex")
    parser.add_argument("--uninstall", action="store_true", help="Remove managed Orchestrator assets from the target")
    return parser.parse_args()


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def detect_target(args: argparse.Namespace) -> Path:
    if args.local:
        return (Path.cwd() / ".codex").resolve()
    home = os.environ.get("CODEX_HOME")
    if home:
        return Path(home).expanduser().resolve()
    return Path.home().joinpath(".codex").resolve()


def load_package_version(root: Path) -> str:
    with root.joinpath("pyproject.toml").open("rb") as handle:
        pkg = tomllib.load(handle)
    return str(pkg.get("project", {}).get("version", "0.0.0"))


def replace_host_references(content: str) -> str:
    legacy_prefix = re.escape("/" + "orchestrator" + ":")
    content = re.sub(legacy_prefix + r"([a-z0-9-]+)", r"$oct-\1", content, flags=re.IGNORECASE)
    content = content.replace("CLAUDE.md", "AGENTS.md")
    content = content.replace("~/.claude/", "~/.codex/")
    content = content.replace("$HOME/.claude/", "$HOME/.codex/")
    content = content.replace("./.claude/", "./.codex/")
    return content


def skill_adapter_header(skill_name: str) -> str:
    return "\n".join(
        [
            "<codex_skill_adapter>",
            "## A. Skill Invocation",
            f"Use `${skill_name}` when invoking this workflow.",
            "Pass any free-form CLI payload via `{{Orchestrator_ARGS}}`.",
            "",
            "## B. AskUserQuestion",
            "Map `AskUserQuestion(...)` to `request_user_input`.",
            "Each question item should include `header`, `question`, and `options`.",
            "Each option should map to `{ label, description }`.",
            "",
            "## C. Task() → spawn_agent",
            "Map `Task(...)` to `spawn_agent(...)`.",
            "Map `subagent_type` to `agent_type`.",
            "Default `fork_context = true` unless the workflow says otherwise.",
            "</codex_skill_adapter>",
            "",
        ]
    )


def generate_skill(source_file: Path, target_dir: Path) -> None:
    skill_name = f"oct-{source_file.stem}"
    raw = source_file.read_text(encoding="utf-8")
    frontmatter, body = parse_frontmatter(raw)
    description = frontmatter.get("description", f"Orchestrator command {skill_name}")
    content = replace_host_references(body)
    yaml_frontmatter = "\n".join(
        [
            "---",
            f"name: {skill_name}",
            f"description: {json.dumps(description, ensure_ascii=False)}",
            "---",
            "",
        ]
    )
    output = yaml_frontmatter + skill_adapter_header(skill_name) + content
    skill_dir = target_dir / "skills" / skill_name
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_dir.joinpath("SKILL.md").write_text(output, encoding="utf-8")


def parse_frontmatter(content: str) -> tuple[dict[str, str], str]:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, content
    data: dict[str, str] = {}
    body_start = None
    for index in range(1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            body_start = index + 1
            break
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip()
    if body_start is None:
        return {}, content
    return data, "\n".join(lines[body_start:])


def quote_toml(value: str) -> str:
    return json.dumps(str(value))


def generate_agent_toml(agent_file: Path, target_dir: Path) -> None:
    raw = agent_file.read_text(encoding="utf-8")
    frontmatter, body = parse_frontmatter(raw)
    name = frontmatter.get("name", agent_file.stem)
    description = frontmatter.get("description", f"Orchestrator agent {name}")
    sandbox = CODEX_AGENT_SANDBOX.get(name, "read-only")
    normalized_body = replace_host_references(body.strip())
    normalized_body = normalized_body.replace("'''", "\\'\\'\\'")
    output = "\n".join(
        [
            f"name = {quote_toml(name)}",
            f"description = {quote_toml(description)}",
            f"sandbox_mode = {quote_toml(sandbox)}",
            "",
            "developer_instructions = '''",
            normalized_body,
            "'''",
            "",
        ]
    )
    target_dir.joinpath("agents").mkdir(parents=True, exist_ok=True)
    target_dir.joinpath("agents", f"{name}.toml").write_text(output, encoding="utf-8")


def generate_agent_block(target_dir: Path, agents_dir: Path) -> str:
    blocks = [Orchestrator_CODEX_MARKER]
    for file_path in sorted(agents_dir.glob("orchestrator-*.md")):
        raw = file_path.read_text(encoding="utf-8")
        frontmatter, _ = parse_frontmatter(raw)
        name = frontmatter.get("name", file_path.stem)
        description = frontmatter.get("description", f"Orchestrator agent {name}")
        config_path = (target_dir / "agents" / f"{name}.toml").as_posix()
        blocks.extend(
            [
                f"[agents.{name}]",
                f"description = {quote_toml(description)}",
                f"config_file = {quote_toml(config_path)}",
                "",
            ]
        )
    return "\n".join(blocks).rstrip()


def normalize_feature_table(config_text: str) -> tuple[str, str]:
    if not config_text.strip():
        return "[features]\ncodex_hooks = true\n", "added"

    pattern = re.compile(r"(?ms)^\[features\]\n(?P<body>.*?)(?=^\[|\Z)")
    match = pattern.search(config_text)
    if not match:
        suffix = "" if config_text.endswith("\n") else "\n"
        return config_text + suffix + "\n[features]\ncodex_hooks = true\n", "added"

    body = match.group("body")
    if re.search(r"^\s*codex_hooks\s*=\s*true(?:\s*#.*)?$", body, re.MULTILINE):
        return config_text, "preserve"

    if re.search(r"^\s*codex_hooks\s*=", body, re.MULTILINE):
        body = re.sub(r"^\s*codex_hooks\s*=.*$", "codex_hooks = true", body, count=1, flags=re.MULTILINE)
        start, end = match.span("body")
        return config_text[:start] + body + config_text[end:], "preserve"

    insertion = body
    if insertion and not insertion.endswith("\n"):
        insertion += "\n"
    insertion += "codex_hooks = true\n"
    start, end = match.span("body")
    return config_text[:start] + insertion + config_text[end:], "added"


def strip_managed_block(config_text: str) -> str:
    marker_index = config_text.find(Orchestrator_CODEX_MARKER)
    if marker_index == -1:
        return config_text
    return config_text[:marker_index].rstrip() + ("\n" if config_text[:marker_index].strip() else "")


def build_hooks_block(target_dir: Path, ownership: str) -> str:
    runtime_root = (target_dir / "orchestrator" / "python").as_posix()
    hook_cmd = (
        f"PYTHONPATH={shlex.quote(runtime_root)} "
        "python -m orchestrator.hooks.update_check"
    )
    return "\n".join(
        [
            "# Orchestrator Hooks",
            "[[hooks]]",
            'event = "SessionStart"',
            f"command = {quote_toml(hook_cmd)}",
            "",
            f"{Orchestrator_CODEX_HOOKS_OWNERSHIP_PREFIX}{ownership}",
        ]
    )


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def install_config(target_dir: Path, _agents_dir: Path) -> None:
    config_path = target_dir / "config.toml"
    existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    cleaned = strip_managed_block(existing)
    normalized, ownership = normalize_feature_table(cleaned)
    managed_block = "\n\n".join(
        [
            Orchestrator_CODEX_MARKER,
            build_hooks_block(target_dir, ownership),
        ]
    ).rstrip()
    if normalized.strip():
        merged = normalized.rstrip() + "\n\n" + managed_block + "\n"
    else:
        merged = managed_block + "\n"
    ensure_parent(config_path)
    config_path.write_text(merged, encoding="utf-8")


def remove_feature_key(config_text: str, ownership: str) -> str:
    if ownership != "added":
        return config_text
    pattern = re.compile(r"(?ms)^\[features\]\n(?P<body>.*?)(?=^\[|\Z)")
    match = pattern.search(config_text)
    if not match:
        return config_text
    body = match.group("body")
    lines = [line for line in body.splitlines() if not re.match(r"^\s*codex_hooks\s*=.*$", line)]
    filtered = [line for line in lines if line.strip()]
    if filtered:
        new_section = "[features]\n" + "\n".join(filtered) + "\n"
    else:
        new_section = ""
    start, end = match.span()
    replacement = new_section
    if replacement and end < len(config_text) and not replacement.endswith("\n\n"):
        replacement += "\n"
    return config_text[:start] + replacement + config_text[end:]


def uninstall_config(target_dir: Path) -> None:
    config_path = target_dir / "config.toml"
    if not config_path.exists():
        return
    config_text = config_path.read_text(encoding="utf-8")
    ownership_match = re.search(
        re.escape(Orchestrator_CODEX_HOOKS_OWNERSHIP_PREFIX) + r"([^\n\r]+)", config_text
    )
    ownership = ownership_match.group(1).strip() if ownership_match else "preserve"
    cleaned = strip_managed_block(config_text)
    cleaned = remove_feature_key(cleaned, ownership)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if cleaned:
        config_path.write_text(cleaned + "\n", encoding="utf-8")
    else:
        config_path.unlink(missing_ok=True)


def install_tree(source: Path, target: Path) -> None:
    shutil.copytree(source, target, dirs_exist_ok=True)


def install_runtime_package(root: Path, target_dir: Path) -> None:
    runtime_dst = target_dir / "orchestrator" / "python" / "orchestrator"
    runtime_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(root / "src" / "orchestrator", runtime_dst, dirs_exist_ok=True)


def install_version(root: Path, target_dir: Path, version: str) -> None:
    target = target_dir / "orchestrator" / "VERSION"
    ensure_parent(target)
    target.write_text(version + "\n", encoding="utf-8")


def install_assets(root: Path, target_dir: Path) -> None:
    install_tree(root / "orchestrator", target_dir / "orchestrator")
    install_runtime_package(root, target_dir)
    agents_dir = root / "agents"
    for command_file in sorted((root / "commands" / "orchestrator").glob("*.md")):
        generate_skill(command_file, target_dir)
    for agent_file in sorted(agents_dir.glob("orchestrator-*.md")):
        generate_agent_toml(agent_file, target_dir)
    install_config(target_dir, agents_dir)


def uninstall_assets(target_dir: Path) -> None:
    shutil.rmtree(target_dir / "orchestrator", ignore_errors=True)
    skills_dir = target_dir / "skills"
    if skills_dir.exists():
        for skill_dir in skills_dir.glob("oct-*"):
            shutil.rmtree(skill_dir, ignore_errors=True)
    agents_dir = target_dir / "agents"
    if agents_dir.exists():
        for toml_file in agents_dir.glob("orchestrator-*.toml"):
            toml_file.unlink(missing_ok=True)
    uninstall_config(target_dir)


def main() -> int:
    args = parse_args()
    root = repo_root()
    version = load_package_version(root)
    target_dir = detect_target(args)

    if args.uninstall:
        uninstall_assets(target_dir)
        print(f"Removed Orchestrator assets from {target_dir}")
        return 0

    target_dir.mkdir(parents=True, exist_ok=True)
    install_assets(root, target_dir)
    install_version(root, target_dir, version)
    print(f"Installed Orchestrator assets into {target_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
