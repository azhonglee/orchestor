#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required to run the local Orchestrator installer." >&2
  exit 1
fi

if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
  cat <<'EOF'
Usage: scripts/install.sh [--local | --global] [--uninstall]

Local-only installer for Codex Orchestrator assets and Python CLI.

  --local      Install into ./.codex relative to the current working directory
  --global     Install into $CODEX_HOME or ~/.codex
  --uninstall  Remove managed Orchestrator assets from the selected target
EOF
  exit 0
fi

python3 "$SCRIPT_DIR/install.py" "$@"

if [ "${1:-}" != "--uninstall" ] && [ "${2:-}" != "--uninstall" ]; then
  python3 -m pip install -e "$REPO_ROOT"
fi
