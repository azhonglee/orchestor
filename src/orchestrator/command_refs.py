from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Mapping


_LEGACY_COMMAND_PREFIX = "/" + "orchestrator" + ":"
_COMMAND_REF_PATTERN = re.compile(
    re.escape(_LEGACY_COMMAND_PREFIX) + r"([a-z0-9-]+)",
    re.IGNORECASE,
)


def is_codex_environment(
    cwd: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> bool:
    env = os.environ if environ is None else environ

    configured = env.get("CODEX_HOME")
    if configured and _has_codex_install(Path(configured).expanduser()):
        return True

    if cwd is not None:
        current = Path(cwd).expanduser().resolve()
        for candidate in (current, *current.parents):
            if _has_codex_install(candidate / ".codex"):
                return True

    return _has_codex_install(Path.home() / ".codex")


def format_orchestrator_command(
    command: str,
    *args: object,
    cwd: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    del cwd, environ
    prefix = "$oct-"
    rendered_args = " ".join(str(arg) for arg in args if arg not in {None, ""})
    if rendered_args:
        return f"{prefix}{command} {rendered_args}"
    return f"{prefix}{command}"


def replace_command_references(
    text: str,
    *,
    cwd: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    del cwd, environ
    return _COMMAND_REF_PATTERN.sub(lambda match: f"$oct-{match.group(1)}", text)


def _has_codex_install(codex_home: Path) -> bool:
    return codex_home.joinpath("orchestrator", "VERSION").is_file()
