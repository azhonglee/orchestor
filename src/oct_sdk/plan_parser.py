from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .types import (
    MustHaveArtifact,
    MustHaveKeyLink,
    MustHaves,
    ParsedPlan,
    PlanFrontmatter,
    PlanTask,
)

_FRONTMATTER_RE = re.compile(r"(?:^|\n)\s*---\r?\n([\s\S]+?)\r?\n---")


def extract_frontmatter(content: str) -> dict[str, Any]:
    frontmatter: dict[str, Any] = {}
    matches = list(_FRONTMATTER_RE.finditer(content))
    if not matches:
        return frontmatter

    yaml = matches[-1].group(1)
    lines = yaml.splitlines()
    stack: list[dict[str, Any]] = [{"obj": frontmatter, "indent": -1}]

    for line in lines:
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        while len(stack) > 1 and indent <= int(stack[-1]["indent"]):
            stack.pop()

        if not line.strip().startswith("- "):
            current = stack[-1]["obj"]
            if not isinstance(current, dict):
                continue

            key_match = re.match(r"^(\s*)([a-zA-Z0-9_-]+):\s*(.*)", line)
            if not key_match:
                continue

            key = key_match.group(2)
            value = key_match.group(3).strip()

            if value == "" or value == "[":
                current[key] = [] if value == "[" else {}
                stack.append({"obj": current[key], "indent": indent})
            elif value.startswith("[") and value.endswith("]"):
                inner = value[1:-1].strip()
                current[key] = [
                    item.strip().strip("\"'")
                    for item in inner.split(",")
                    if item.strip()
                ]
            else:
                current[key] = _coerce_value(value.strip("\"'"))
            continue

        after_dash = line.strip()[2:]
        dash_match = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)", after_dash)
        if dash_match:
            item: Any = {
                dash_match.group(1): _coerce_value(dash_match.group(2).strip().strip("\"'"))
            }
        else:
            item = _coerce_value(after_dash.strip().strip("\"'"))

        if isinstance(stack[-1]["obj"], dict) and not stack[-1]["obj"]:
            parent = stack[-2]["obj"] if len(stack) > 1 else None
            if isinstance(parent, dict):
                for parent_key, parent_value in list(parent.items()):
                    if parent_value is stack[-1]["obj"]:
                        parent[parent_key] = [item]
                        stack[-1]["obj"] = parent[parent_key]
                        break
        elif isinstance(stack[-1]["obj"], list):
            stack[-1]["obj"].append(item)

        if dash_match and isinstance(item, dict):
            stack.append({"obj": item, "indent": indent})

    return frontmatter


def _coerce_value(value: str) -> Any:
    if value == "true":
        return True
    if value == "false":
        return False
    if re.fullmatch(r"[1-9]\d*|0", value):
        return int(value)
    if re.fullmatch(r"\d+\.\d+", value) and not value.startswith("0"):
        return float(value)
    return value


def _normalize_string_array(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def _normalize_artifacts(value: Any) -> list[MustHaveArtifact]:
    if not isinstance(value, list):
        return []

    artifacts: list[MustHaveArtifact] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        artifacts.append(
            MustHaveArtifact(
                path=str(item.get("path", "")),
                provides=str(item.get("provides", "")),
                min_lines=int(item["min_lines"]) if item.get("min_lines") is not None else None,
                exports=_normalize_string_array(item.get("exports")),
                contains=str(item["contains"]) if item.get("contains") is not None else None,
            )
        )
    return artifacts


def _normalize_key_links(value: Any) -> list[MustHaveKeyLink]:
    if not isinstance(value, list):
        return []

    key_links: list[MustHaveKeyLink] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        key_links.append(
            MustHaveKeyLink(
                from_=str(item.get("from", "")),
                to=str(item.get("to", "")),
                via=str(item.get("via", "")),
                pattern=str(item["pattern"]) if item.get("pattern") is not None else None,
            )
        )
    return key_links


def _parse_must_haves(raw: Any) -> MustHaves:
    if not isinstance(raw, dict):
        return MustHaves()
    return MustHaves(
        truths=_normalize_string_array(raw.get("truths")),
        artifacts=_normalize_artifacts(raw.get("artifacts")),
        key_links=_normalize_key_links(raw.get("key_links")),
    )


def _extract_element(task_body: str, tag_name: str) -> str:
    match = re.search(rf"<{tag_name}>([\s\S]*?)</{tag_name}>", task_body, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _extract_task_type(task_tag: str) -> str:
    match = re.search(r'type\s*=\s*["\']([^"\']+)["\']', task_tag)
    return match.group(1) if match else "auto"


def parse_tasks(content: str) -> list[PlanTask]:
    tasks: list[PlanTask] = []
    section_match = re.search(r"<tasks>([\s\S]*?)</tasks>", content, re.IGNORECASE)
    task_content = section_match.group(1) if section_match else content

    for match in re.finditer(r"<task\b([^>]*)>([\s\S]*?)</task>", task_content, re.IGNORECASE):
        attrs = match.group(1)
        body = match.group(2)
        acceptance_raw = _extract_element(body, "acceptance_criteria")

        tasks.append(
            PlanTask(
                type=_extract_task_type(attrs),
                name=_extract_element(body, "name"),
                files=_split_csv(_extract_element(body, "files")),
                read_first=_split_csv(_extract_element(body, "read_first")),
                action=_extract_element(body, "action"),
                verify=_extract_element(body, "verify"),
                acceptance_criteria=[
                    line[2:].strip()
                    for line in (entry.strip() for entry in acceptance_raw.splitlines())
                    if line.startswith("- ")
                ],
                done=_extract_element(body, "done"),
            )
        )

    return tasks


def _split_csv(value: str) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _extract_section(content: str, section_name: str) -> str:
    match = re.search(rf"<{section_name}>([\s\S]*?)</{section_name}>", content, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _extract_context_refs(content: str, section_name: str) -> list[str]:
    block = _extract_section(content, section_name)
    if not block:
        return []
    return [
        line[1:].strip()
        for line in (entry.strip() for entry in block.splitlines())
        if line.startswith("@")
    ]


def parse_plan(content: str) -> ParsedPlan:
    if not isinstance(content, str) or not content:
        return ParsedPlan(
            frontmatter=PlanFrontmatter(),
            objective="",
            execution_context=[],
            context_refs=[],
            tasks=[],
            raw=content or "",
        )

    raw_frontmatter = extract_frontmatter(content)
    frontmatter = PlanFrontmatter(
        phase=str(raw_frontmatter.get("phase", "")),
        plan=str(raw_frontmatter.get("plan", "")),
        type=str(raw_frontmatter.get("type", "execute")),
        wave=int(raw_frontmatter.get("wave", 1)),
        depends_on=_normalize_string_array(raw_frontmatter.get("depends_on")),
        files_modified=_normalize_string_array(raw_frontmatter.get("files_modified")),
        autonomous=raw_frontmatter.get("autonomous") is not False,
        requirements=_normalize_string_array(raw_frontmatter.get("requirements")),
        must_haves=_parse_must_haves(raw_frontmatter.get("must_haves")),
        extra={
            key: value
            for key, value in raw_frontmatter.items()
            if key
            not in {
                "phase",
                "plan",
                "type",
                "wave",
                "depends_on",
                "files_modified",
                "autonomous",
                "requirements",
                "must_haves",
            }
        },
    )

    return ParsedPlan(
        frontmatter=frontmatter,
        objective=_extract_section(content, "objective"),
        execution_context=_extract_context_refs(content, "execution_context"),
        context_refs=_extract_context_refs(content, "context"),
        tasks=parse_tasks(content),
        raw=content,
    )


def parse_plan_file(path: str | Path) -> ParsedPlan:
    return parse_plan(Path(path).read_text(encoding="utf-8"))
