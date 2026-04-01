from io import StringIO
from pathlib import Path
import os
import subprocess
import sys

from symphony.cli import run_cli


ROOT = Path(__file__).resolve().parents[2]


def run_symphony(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    return subprocess.run(
        [sys.executable, "-m", "symphony", *args],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def test_module_help_exits_zero_and_lists_core_commands() -> None:
    result = run_symphony("--help")

    assert result.returncode == 0
    assert "usage: python -m symphony" in result.stdout
    assert "init" in result.stdout
    assert "state" in result.stdout
    assert "phase" in result.stdout
    assert "roadmap" in result.stdout
    assert "verify" in result.stdout
    assert "template" in result.stdout


def test_module_init_without_subcommand_prints_init_help() -> None:
    result = run_symphony("init")

    assert result.returncode == 0
    assert "usage: python -m symphony init <subcommand>" in result.stdout
    assert "execute-phase" in result.stdout
    assert "new-project" in result.stdout
    assert "new-workspace" in result.stdout
    assert result.stderr == ""


def test_module_state_get_matches_in_process_cli_on_temp_project(tmp_path: Path) -> None:
    planning_dir = tmp_path / ".planning"
    planning_dir.mkdir()
    (planning_dir / "STATE.md").write_text("Current Phase: 02\n", encoding="utf-8")

    argv = ["--cwd", str(tmp_path), "state", "get", "Current Phase", "--raw"]

    direct_stdout = StringIO()
    direct_stderr = StringIO()
    direct_exit = run_cli(argv, stdout=direct_stdout, stderr=direct_stderr, environ={})

    assert direct_exit == 0
    assert direct_stdout.getvalue() == "02"
    assert direct_stderr.getvalue() == ""

    result = run_symphony(*argv)

    assert result.returncode == 0
    assert result.stdout == direct_stdout.getvalue()
    assert result.stderr == direct_stderr.getvalue()


def test_module_no_args_prints_help_and_exits_zero() -> None:
    result = run_symphony()

    assert result.returncode == 0
    assert "usage: python -m symphony" in result.stdout


def test_module_rejects_unknown_command() -> None:
    result = run_symphony("does-not-exist")

    assert result.returncode != 0
