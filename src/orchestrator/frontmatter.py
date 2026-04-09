from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

__all__ = [
    "FRONTMATTER_SCHEMAS",
    "cmd_frontmatter_merge",
    "cmd_frontmatter_get",
    "cmd_frontmatter_set",
    "cmd_frontmatter_validate",
    "extract_frontmatter",
    "parse_must_haves_block",
    "reconstruct_frontmatter",
    "splice_frontmatter",
]

_FRONTMATTER_BLOCK_RE = re.compile(r"(?:^|\n)\s*---\r?\n([\s\S]+?)\r?\n---", re.MULTILINE)

FRONTMATTER_SCHEMAS: dict[str, dict[str, list[str]]] = {
    "plan": {"required": ["phase", "plan", "type", "wave", "depends_on", "files_modified", "autonomous", "must_haves"]},
    "summary": {"required": ["phase", "plan", "subsystem", "tags", "duration", "completed"]},
    "verification": {"required": ["phase", "verified", "status", "score"]},
}


def extract_frontmatter(content: str) -> dict[str, Any]:
    matches = list(_FRONTMATTER_BLOCK_RE.finditer(content))
    if not matches:
        return {}

    return _parse_frontmatter_block(matches[-1].group(1))


def reconstruct_frontmatter(obj: dict[str, Any]) -> str:
    lines: list[str] = []
    for key, value in obj.items():
        if value is None:
            continue
        lines.extend(_render_frontmatter_entry(key, value, indent=0))
    return "\n".join(lines)


def splice_frontmatter(content: str, new_obj: dict[str, Any]) -> str:
    yaml_str = reconstruct_frontmatter(new_obj)
    match = re.search(r"^---\r?\n[\s\S]+?\r?\n---", content)
    if match:
        return f"---\n{yaml_str}\n---" + content[match.end() :]
    return f"---\n{yaml_str}\n---\n\n{content}"


def parse_must_haves_block(content: str, block_name: str) -> list[Any]:
    match = list(_FRONTMATTER_BLOCK_RE.finditer(content))
    if not match:
        return []

    yaml = match[-1].group(1)
    lines = yaml.splitlines()

    must_haves_indent = None
    for line in lines:
        if line.strip() == "must_haves:":
            must_haves_indent = len(line) - len(line.lstrip(" "))
            break

    if must_haves_indent is None:
        frontmatter = extract_frontmatter(content)
        must_haves = frontmatter.get("must_haves")
        if not isinstance(must_haves, dict):
            return []
        block = must_haves.get(block_name)
        if block is None:
            return []
        if isinstance(block, list):
            return block
        if isinstance(block, dict):
            return [block]
        return [block]

    block_header = re.compile(rf"^(\s+){re.escape(block_name)}:\s*$")
    block_indent = None
    block_start = None
    for index, line in enumerate(lines):
        match = block_header.match(line)
        if not match:
            continue
        indent = len(match.group(1))
        if indent > must_haves_indent:
            block_indent = indent
            block_start = index
            break

    if block_indent is None or block_start is None:
        return []

    block_lines = lines[block_start + 1 :]
    items: list[Any] = []
    current: dict[str, Any] | None = None
    list_item_indent = None
    current_key = None
    current_key_indent = None

    for raw_line in block_lines:
        if not raw_line.strip():
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent <= block_indent:
            break

        trimmed = raw_line.strip()
        if trimmed.startswith("- "):
            if list_item_indent is None:
                list_item_indent = indent
            if indent != list_item_indent:
                continue

            if current is not None:
                items.append(current)
            current = {}
            current_key = None
            current_key_indent = None
            item_body = trimmed[2:].strip()
            if not item_body:
                current = {}
                continue
            if ":" not in item_body:
                items.append(_parse_block_scalar(item_body))
                current = None
                continue

            key, value = item_body.split(":", 1)
            current[key.strip()] = _parse_block_value(value.strip())
            current_key = key.strip()
            current_key_indent = indent
            continue

        if current is None:
            continue

        if current_key is not None and indent > (current_key_indent or indent):
            key, value = _split_block_assignment(trimmed)
            if key is not None:
                existing = current.get(current_key)
                if isinstance(existing, list):
                    if not existing or not isinstance(existing[-1], dict):
                        existing.append({})
                    target = existing[-1]
                    target[key] = _parse_block_value(value)
                    continue
                if isinstance(existing, dict):
                    existing[key] = _parse_block_value(value)
                    continue

        key, value = _split_block_assignment(trimmed)
        if key is None:
            continue
        current[key] = _parse_block_value(value)
        current_key = key
        current_key_indent = indent

    if current is not None:
        items.append(current)

    return items


def cmd_frontmatter_set(
    cwd: str | Path,
    file_path: str,
    field: str,
    value: str | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not file_path or not field or value is None:
        return _marshal_json({"error": "file, field, and value required"}, raw)
    if "\0" in file_path:
        return _marshal_json({"error": "file path contains null bytes"}, raw)

    full_path = Path(file_path)
    if not full_path.is_absolute():
        full_path = Path(cwd) / full_path

    if not full_path.exists():
        return _marshal_json({"error": "File not found", "path": file_path}, raw)

    try:
        content = full_path.read_text(encoding="utf-8")
    except OSError:
        return _marshal_json({"error": "File not found", "path": file_path}, raw)

    fm = extract_frontmatter(content)
    fm[field] = _parse_json_or_string(value)
    full_path.write_text(splice_frontmatter(content, fm), encoding="utf-8")
    return _marshal_json({"updated": True, "field": field, "value": fm[field]}, raw, raw_value="true")


def cmd_frontmatter_merge(
    cwd: str | Path,
    file_path: str,
    data: str | None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not file_path or not data:
        return _marshal_json({"error": "file and data required"}, raw)

    full_path = Path(file_path)
    if not full_path.is_absolute():
        full_path = Path(cwd) / full_path

    if not full_path.exists():
        return _marshal_json({"error": "File not found", "path": file_path}, raw)

    try:
        merge_data = json.loads(data)
    except json.JSONDecodeError:
        return _marshal_json({"error": "Invalid JSON for --data"}, raw)

    if not isinstance(merge_data, dict):
        return _marshal_json({"error": "Invalid JSON for --data"}, raw)

    try:
        content = full_path.read_text(encoding="utf-8")
    except OSError:
        return _marshal_json({"error": "File not found", "path": file_path}, raw)

    fm = extract_frontmatter(content)
    fm.update(merge_data)
    full_path.write_text(splice_frontmatter(content, fm), encoding="utf-8")
    return _marshal_json({"merged": True, "fields": list(merge_data.keys())}, raw, raw_value="true")


def cmd_frontmatter_get(
    cwd: str | Path,
    file_path: str,
    field: str | None = None,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not file_path:
        return _marshal_json({"error": "file path required"}, raw)
    if "\0" in file_path:
        return _marshal_json({"error": "file path contains null bytes"}, raw)

    full_path = Path(file_path)
    if not full_path.is_absolute():
        full_path = Path(cwd) / full_path

    try:
        content = full_path.read_text(encoding="utf-8")
    except OSError:
        return _marshal_json({"error": "File not found", "path": file_path}, raw)

    fm = extract_frontmatter(content)
    if field:
        if field not in fm:
            return _marshal_json({"error": "Field not found", "field": field}, raw)
        value = fm[field]
        return _marshal_json({field: value}, raw, raw_value=json.dumps(value, ensure_ascii=False, separators=(",", ":")))

    return _marshal_json(fm, raw)


def cmd_frontmatter_validate(
    cwd: str | Path,
    file_path: str,
    schema_name: str,
    raw: bool = False,
) -> tuple[str | None, str | None]:
    if not file_path or not schema_name:
        return _marshal_json({"error": "file and schema required"}, raw)

    schema = FRONTMATTER_SCHEMAS.get(schema_name)
    if schema is None:
        available = ", ".join(FRONTMATTER_SCHEMAS)
        return _marshal_json({"error": f"Unknown schema: {schema_name}. Available: {available}"}, raw)

    full_path = Path(file_path)
    if not full_path.is_absolute():
        full_path = Path(cwd) / full_path

    try:
        content = full_path.read_text(encoding="utf-8")
    except OSError:
        return _marshal_json({"error": "File not found", "path": file_path}, raw)

    fm = extract_frontmatter(content)
    missing = [field for field in schema["required"] if fm.get(field) is None]
    present = [field for field in schema["required"] if fm.get(field) is not None]
    payload = {
        "valid": len(missing) == 0,
        "missing": missing,
        "present": present,
        "schema": schema_name,
    }
    return _marshal_json(payload, raw, raw_value="valid" if not missing else "invalid")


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


def _parse_frontmatter_block(block: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[dict[str, Any]] = [root]
    indent_stack: list[int] = [-1]

    lines = block.splitlines()
    index = 0
    while index < len(lines):
        raw_line = lines[index]
        if raw_line.strip() == "":
            index += 1
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        while len(stack) > 1 and indent <= indent_stack[-1]:
            stack.pop()
            indent_stack.pop()

        current = stack[-1]
        line = raw_line.strip()
        if ":" not in line:
            index += 1
            continue

        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            index += 1
            continue

        if value == "":
            next_indent = _next_nonempty_indent(lines, index + 1)
            if next_indent is None or next_indent <= indent:
                current[key] = {}
                index += 1
                continue
            current[key] = {}
            stack.append(current[key])
            indent_stack.append(indent)
            index += 1
            continue

        current[key] = _parse_frontmatter_value(value, nested=len(stack) > 1)
        index += 1

    return root


def _next_nonempty_indent(lines: list[str], start: int) -> int | None:
    for line in lines[start:]:
        if line.strip() == "":
            continue
        return len(line) - len(line.lstrip(" "))
    return None


def _parse_frontmatter_value(value: str, *, nested: bool) -> Any:
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item.strip()) for item in inner.split(",") if item.strip()]

    trimmed = _parse_scalar(value)
    if nested and isinstance(trimmed, str) and re.fullmatch(r"-?\d+", trimmed):
        return int(trimmed, 10)
    return trimmed


def _parse_scalar(value: str) -> Any:
    trimmed = value.strip().strip('"').strip("'")
    if trimmed == "true":
        return True
    if trimmed == "false":
        return False
    if trimmed == "null":
        return None
    return trimmed


def _parse_json_or_string(value: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def _split_block_assignment(line: str) -> tuple[str | None, str]:
    if ":" not in line:
        return None, ""
    key, value = line.split(":", 1)
    key = key.strip()
    if not key:
        return None, ""
    return key, value.strip()


def _parse_block_value(value: str) -> Any:
    if value == "":
        return {}
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_block_scalar(part.strip()) for part in inner.split(",") if part.strip()]
    return _parse_block_scalar(value)


def _parse_block_scalar(value: str) -> Any:
    if value.startswith('"') and value.endswith('"') and len(value) >= 2:
        value = value[1:-1]
    elif value.startswith("'") and value.endswith("'") and len(value) >= 2:
        value = value[1:-1]
    if value == "true":
        return True
    if value == "false":
        return False
    if value == "null":
        return None
    if re.fullmatch(r"-?\d+", value):
        return int(value, 10)
    return value


def _render_frontmatter_entry(key: str, value: Any, *, indent: int) -> list[str]:
    prefix = " " * indent
    if isinstance(value, list):
        if not value:
            return [f"{prefix}{key}: []"]
        if all(isinstance(item, (str, int, float, bool)) or item is None for item in value) and len(value) <= 3:
            inline = ", ".join(_render_inline_scalar(item) for item in value)
            return [f"{prefix}{key}: [{inline}]"]

        lines = [f"{prefix}{key}:"]
        for item in value:
            if isinstance(item, dict):
                lines.extend(_render_list_dict_item(item, indent=indent + 2))
            else:
                lines.append(f"{' ' * (indent + 2)}- {_render_inline_scalar(item)}")
        return lines

    if isinstance(value, dict):
        lines = [f"{prefix}{key}:"]
        for subkey, subvalue in value.items():
            if subvalue is None:
                continue
            lines.extend(_render_frontmatter_entry(subkey, subvalue, indent=indent + 2))
        return lines

    return [f"{prefix}{key}: {_render_inline_scalar(value)}"]


def _render_list_dict_item(item: dict[str, Any], *, indent: int) -> list[str]:
    lines: list[str] = []
    prefix = " " * indent
    first = True
    for key, value in item.items():
        if value is None:
            continue
        if first:
            if isinstance(value, (dict, list)):
                lines.append(f"{prefix}- {key}:")
                if isinstance(value, dict):
                    for subkey, subvalue in value.items():
                        if subvalue is None:
                            continue
                        lines.extend(_render_frontmatter_entry(subkey, subvalue, indent=indent + 4))
                else:
                    for subitem in value:
                        if isinstance(subitem, dict):
                            lines.extend(_render_list_dict_item(subitem, indent=indent + 4))
                        else:
                            lines.append(f"{' ' * (indent + 4)}- {_render_inline_scalar(subitem)}")
            else:
                lines.append(f"{prefix}- {key}: {_render_inline_scalar(value)}")
            first = False
            continue

        if isinstance(value, dict):
            lines.append(f"{' ' * (indent + 2)}{key}:")
            for subkey, subvalue in value.items():
                if subvalue is None:
                    continue
                lines.extend(_render_frontmatter_entry(subkey, subvalue, indent=indent + 4))
        elif isinstance(value, list):
            if not value:
                lines.append(f"{' ' * (indent + 2)}{key}: []")
            else:
                lines.append(f"{' ' * (indent + 2)}{key}:")
                for subitem in value:
                    lines.append(f"{' ' * (indent + 4)}- {_render_inline_scalar(subitem)}")
        else:
            lines.append(f"{' ' * (indent + 2)}{key}: {_render_inline_scalar(value)}")

    if not lines:
        return [f"{prefix}- {{}}"]
    return lines


def _render_inline_scalar(value: Any) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"

    text = str(value)
    if text == "":
        return '""'
    if re.search(r"[:#]", text) or text.startswith("[") or text.startswith("{") or text != text.strip():
        return json.dumps(text, ensure_ascii=False)
    return text
