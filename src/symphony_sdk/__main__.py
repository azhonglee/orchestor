from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import TextIO

from . import __version__

USAGE = """usage: python -m symphony_sdk <command> [args] [options]
Commands:
  run <prompt>
  auto
  init [input]

Options:
  --project-dir <dir>
  --ws-port <port>
  --model <model>
  --max-budget <n>
  -h, --help
  -v, --version"""


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if not args or any(arg in {"-h", "--help"} for arg in args):
        stdout.write(USAGE + "\n")
        return 0

    if any(arg in {"-v", "--version"} for arg in args):
        stdout.write(f"symphony_sdk {__version__}\n")
        return 0

    command = args[0]
    if command not in {"run", "auto", "init"}:
        stderr.write(f"Error: unknown command: {command}\n")
        stderr.write(USAGE + "\n")
        return 1

    stderr.write(
        f"Error: '{command}' CLI execution is not implemented in this Python SDK slice yet.\n"
    )
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    return run_cli(argv, stdout=sys.stdout, stderr=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
