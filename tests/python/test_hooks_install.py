from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys


def _load_install_module():
    repo_root = Path(__file__).resolve().parents[2]
    install_path = repo_root / "scripts" / "install.py"
    spec = importlib.util.spec_from_file_location("orchestrator_install", install_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_load_package_version_reads_pyproject() -> None:
    module = _load_install_module()
    version = module.load_package_version(Path(__file__).resolve().parents[2])
    assert version == "1.30.0"


def test_build_hooks_block_emits_python_command(tmp_path: Path) -> None:
    module = _load_install_module()

    block = module.build_hooks_block(tmp_path, "added")

    assert 'event = "SessionStart"' in block
    assert "python -m orchestrator.hooks.update_check" in block
    assert "PYTHONPATH=" in block
    assert "# Orchestrator codex_hooks ownership: added" in block


def test_install_assets_copies_python_runtime(tmp_path: Path) -> None:
    module = _load_install_module()
    repo_root = Path(__file__).resolve().parents[2]

    module.install_assets(repo_root, tmp_path)

    assert (tmp_path / "orchestrator" / "python" / "orchestrator" / "hooks" / "update_check.py").exists()
    assert (tmp_path / "orchestrator" / "python" / "orchestrator" / "cli.py").exists()


def test_generate_skill_emits_valid_frontmatter(tmp_path: Path) -> None:
    module = _load_install_module()
    repo_root = Path(__file__).resolve().parents[2]

    module.generate_skill(repo_root / "commands" / "oct" / "audit-uat.md", tmp_path)

    skill_path = tmp_path / "skills" / "oct-audit-uat" / "SKILL.md"
    content = skill_path.read_text(encoding="utf-8")

    assert content.startswith("---\nname: oct-audit-uat\n")
    assert 'description: "Cross-phase audit of all outstanding UAT and verification items"' in content
    assert "Use `$oct-audit-uat` when invoking this workflow." in content


def test_install_config_only_manages_hooks_block(tmp_path: Path) -> None:
    module = _load_install_module()
    repo_root = Path(__file__).resolve().parents[2]

    module.install_config(tmp_path, repo_root / "agents")

    config_text = (tmp_path / "config.toml").read_text(encoding="utf-8")

    assert "# Orchestrator Agent Configuration" in config_text
    assert "[agents." not in config_text
    assert 'event = "SessionStart"' in config_text


def test_python_module_entrypoint_runs_from_repo_root() -> None:
    repo_root = Path(__file__).resolve().parents[2]

    result = subprocess.run(
        [sys.executable, "-m", "orchestrator", "--help"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "usage: python -m orchestrator" in result.stdout


def test_install_shell_also_installs_editable_python_package(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log_path = tmp_path / "python3.log"
    fake_python = fake_bin / "python3"
    fake_python.write_text(
        "#!/usr/bin/env sh\n"
        "printf '%s\\n' \"---\" >> \"$FAKE_PYTHON_LOG\"\n"
        "for arg in \"$@\"; do\n"
        "  printf '%s\\n' \"$arg\" >> \"$FAKE_PYTHON_LOG\"\n"
        "done\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    result = subprocess.run(
        ["sh", str(repo_root / "scripts" / "install.sh"), "--local"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "PATH": str(fake_bin) + os.pathsep + os.environ.get("PATH", ""),
            "FAKE_PYTHON_LOG": str(log_path),
        },
    )

    assert result.returncode == 0
    calls = log_path.read_text(encoding="utf-8").split("---\n")
    recorded = [block.strip().splitlines() for block in calls if block.strip()]
    assert recorded == [
        [str(repo_root / "scripts" / "install.py"), "--local"],
        ["-m", "pip", "install", "-e", str(repo_root)],
    ]


def test_install_shell_does_not_uninstall_python_package(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log_path = tmp_path / "python3.log"
    fake_python = fake_bin / "python3"
    fake_python.write_text(
        "#!/usr/bin/env sh\n"
        "printf '%s\\n' \"---\" >> \"$FAKE_PYTHON_LOG\"\n"
        "for arg in \"$@\"; do\n"
        "  printf '%s\\n' \"$arg\" >> \"$FAKE_PYTHON_LOG\"\n"
        "done\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    result = subprocess.run(
        ["sh", str(repo_root / "scripts" / "install.sh"), "--local", "--uninstall"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "PATH": str(fake_bin) + os.pathsep + os.environ.get("PATH", ""),
            "FAKE_PYTHON_LOG": str(log_path),
        },
    )

    assert result.returncode == 0
    calls = log_path.read_text(encoding="utf-8").split("---\n")
    recorded = [block.strip().splitlines() for block in calls if block.strip()]
    assert recorded == [
        [str(repo_root / "scripts" / "install.py"), "--local", "--uninstall"],
    ]
