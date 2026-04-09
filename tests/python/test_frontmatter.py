from pathlib import Path

from orchestrator.frontmatter import cmd_frontmatter_merge
from orchestrator.frontmatter import cmd_frontmatter_set
from orchestrator.frontmatter import extract_frontmatter
from orchestrator.frontmatter import parse_must_haves_block


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_extract_frontmatter_parses_scalar_fields() -> None:
    content = "---\nphase: 01\nname: Test\n---\nbody"

    assert extract_frontmatter(content) == {"phase": "01", "name": "Test"}


def test_extract_frontmatter_returns_empty_dict_when_missing() -> None:
    assert extract_frontmatter("phase: 01\nbody: text") == {}


def test_extract_frontmatter_returns_empty_dict_when_unterminated() -> None:
    content = "---\nphase: 01\nname: Test\nbody: text"

    assert extract_frontmatter(content) == {}


def test_extract_frontmatter_ignores_body_content_after_frontmatter() -> None:
    content = "---\nphase: 01\n---\nbody: keep:colons"

    assert extract_frontmatter(content) == {"phase": "01"}


def test_frontmatter_set_updates_values_and_raw_token(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    write_text(note_path, "---\nphase: 01\n---\nbody\n")

    json_text, raw_text = cmd_frontmatter_set(tmp_path, "note.md", "enabled", "true", raw=True)

    assert json_text is None
    assert raw_text == "true"
    assert "enabled: true" in note_path.read_text(encoding="utf-8")


def test_frontmatter_merge_updates_multiple_fields(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    write_text(note_path, "---\nphase: 01\n---\nbody\n")

    json_text, raw_text = cmd_frontmatter_merge(
        tmp_path,
        "note.md",
        '{"plan":"ship","count":3}',
        raw=True,
    )

    assert json_text is None
    assert raw_text == "true"
    content = note_path.read_text(encoding="utf-8")
    assert "plan: ship" in content
    assert "count: 3" in content


def test_parse_must_haves_block_supports_nested_artifacts_and_key_links() -> None:
    content = """---
must_haves:
  artifacts:
    - path: src/service.py
      contains: hello
  key_links:
    - from: src/service.py
      to: docs/linked.md
      pattern: hello
---

body
"""

    artifacts = parse_must_haves_block(content, "artifacts")
    key_links = parse_must_haves_block(content, "key_links")

    assert artifacts == [{"path": "src/service.py", "contains": "hello"}]
    assert key_links == [
        {
            "from": "src/service.py",
            "to": "docs/linked.md",
            "pattern": "hello",
        }
    ]
