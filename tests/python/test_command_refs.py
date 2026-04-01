from __future__ import annotations

from pathlib import Path

from symphony.command_refs import format_symphony_command
from symphony.command_refs import replace_command_references


def _legacy_text() -> str:
    legacy_prefix = "/" + "symphony" + ":"
    return f"Run {legacy_prefix}add-phase, then {legacy_prefix}plan-phase 2."


def test_format_symphony_command_uses_codex_style_when_codex_installed(
    tmp_path: Path, monkeypatch
) -> None:
    codex_home = tmp_path / "codex-home"
    (codex_home / "symphony").mkdir(parents=True)
    (codex_home / "symphony" / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    assert format_symphony_command("add-phase", "Add auth") == "$symphony-add-phase Add auth"
    assert replace_command_references(_legacy_text()) == "Run $symphony-add-phase, then $symphony-plan-phase 2."


def test_format_symphony_command_always_uses_codex_style(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    assert format_symphony_command("add-phase", "Add auth") == "$symphony-add-phase Add auth"
    assert replace_command_references(_legacy_text()) == "Run $symphony-add-phase, then $symphony-plan-phase 2."
