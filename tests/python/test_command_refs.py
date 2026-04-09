from __future__ import annotations

from pathlib import Path

from orchestrator.command_refs import format_orchestrator_command
from orchestrator.command_refs import replace_command_references


def _legacy_text() -> str:
    legacy_prefix = "/" + "orchestrator" + ":"
    return f"Run {legacy_prefix}add-phase, then {legacy_prefix}plan-phase 2."


def test_format_orchestrator_command_uses_codex_style_when_codex_installed(
    tmp_path: Path, monkeypatch
) -> None:
    codex_home = tmp_path / "codex-home"
    (codex_home / "orchestrator").mkdir(parents=True)
    (codex_home / "orchestrator" / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    assert format_orchestrator_command("add-phase", "Add auth") == "$oct-add-phase Add auth"
    assert replace_command_references(_legacy_text()) == "Run $oct-add-phase, then $oct-plan-phase 2."


def test_format_orchestrator_command_always_uses_codex_style(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    assert format_orchestrator_command("add-phase", "Add auth") == "$oct-add-phase Add auth"
    assert replace_command_references(_legacy_text()) == "Run $oct-add-phase, then $oct-plan-phase 2."
