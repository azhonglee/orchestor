<purpose>
Reinstall Orchestrator from the current repository checkout into the active Codex config directory. This workflow assumes you're running from a local checkout that already contains the desired version.
</purpose>

<required_reading>
Read all files referenced by the invoking prompt's execution_context before starting.
</required_reading>

<process>

<step name="get_installed_version">
Detect whether Orchestrator is installed locally or globally in Codex config directories and validate install integrity.

```bash
LOCAL_VERSION_FILE="./.codex/orchestrator/VERSION"
LOCAL_MARKER_FILE="./.codex/orchestrator/workflows/update.md"
GLOBAL_VERSION_FILE="$HOME/.codex/orchestrator/VERSION"
GLOBAL_MARKER_FILE="$HOME/.codex/orchestrator/workflows/update.md"

LOCAL_DIR="$(cd ./.codex 2>/dev/null && pwd || true)"
GLOBAL_DIR="$(cd "$HOME/.codex" 2>/dev/null && pwd || true)"

IS_LOCAL=false
if [ -f "$LOCAL_VERSION_FILE" ] && [ -f "$LOCAL_MARKER_FILE" ] && grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+' "$LOCAL_VERSION_FILE"; then
  if [ -z "$GLOBAL_DIR" ] || [ "$LOCAL_DIR" != "$GLOBAL_DIR" ]; then
    IS_LOCAL=true
  fi
fi

if [ "$IS_LOCAL" = true ]; then
  INSTALLED_VERSION="$(cat "$LOCAL_VERSION_FILE")"
  INSTALL_SCOPE="LOCAL"
elif [ -f "$GLOBAL_VERSION_FILE" ] && [ -f "$GLOBAL_MARKER_FILE" ] && grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+' "$GLOBAL_VERSION_FILE"; then
  INSTALLED_VERSION="$(cat "$GLOBAL_VERSION_FILE")"
  INSTALL_SCOPE="GLOBAL"
elif [ -f "$LOCAL_MARKER_FILE" ]; then
  INSTALLED_VERSION="0.0.0"
  INSTALL_SCOPE="LOCAL"
elif [ -f "$GLOBAL_MARKER_FILE" ]; then
  INSTALLED_VERSION="0.0.0"
  INSTALL_SCOPE="GLOBAL"
else
  INSTALLED_VERSION="0.0.0"
  INSTALL_SCOPE="UNKNOWN"
fi

echo "$INSTALLED_VERSION"
echo "$INSTALL_SCOPE"
```

Parse output:
- Line 1 = installed version (`0.0.0` means unknown version)
- Line 2 = install scope (`LOCAL`, `GLOBAL`, or `UNKNOWN`)
- If scope is `UNKNOWN`, proceed to install using Codex global fallback.

If VERSION is missing:

```
## Orchestrator Update

**Installed version:** Unknown

Your installation does not include version tracking.

Running fresh install...
```

Proceed to install step.
</step>

<step name="check_checkout_version">
Read the source checkout version from the repository package metadata:

```bash
python3 - <<'PY'
import json
from pathlib import Path

pkg_path = Path.cwd() / "package.json"
if not pkg_path.exists():
    raise SystemExit(1)

pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
print(pkg.get("version", "0.0.0"))
PY
```

If this command fails:

```
Couldn't determine the checkout version.

Run this workflow from the root of a Orchestrator checkout, then reinstall with:
- `sh scripts/install.sh --local`
- `sh scripts/install.sh --global`
```

Exit.
</step>

<step name="compare_versions">
Compare installed vs checkout.

If installed equals latest:

```
## Orchestrator Update

**Installed:** X.Y.Z
**Checkout:** X.Y.Z

You're already on the checkout version.
```

Exit.

If installed is newer than latest:

```
## Orchestrator Update

**Installed:** X.Y.Z
**Checkout:** A.B.C

Your installed copy is newer than the current checkout.
```

Exit.
</step>

<step name="show_changes_and_confirm">
If an update is available, fetch and show changelog entries before updating.

Display:

```text
## Orchestrator Update Available

**Installed:** 1.5.10
**Latest:** 1.5.15

### Reinstall Source
────────────────────────────────────────────────────────────
Local checkout version: {checkout version}
────────────────────────────────────────────────────────────

⚠️  **Note:** The installer performs a clean install of Orchestrator folders:
- `commands/orchestrator/` will be wiped and replaced
- `orchestrator/` will be wiped and replaced
- `agents/orchestrator-*` files will be replaced

Paths are relative to the detected Codex install location:
- global: `~/.codex/`
- local: `./.codex/`

Your custom files in other locations are preserved:
- Custom commands not in `commands/orchestrator/` ✓
- Custom agents not prefixed with `orchestrator-` ✓
- Custom hooks ✓
- Your `AGENTS.md` files ✓

If you've modified installed Orchestrator files directly, reinstalling from this checkout will overwrite them.
```

Ask whether to proceed.
If the user cancels, exit.
</step>

<step name="run_update">
Run the reinstall using the scope detected in step 1.

If LOCAL:

```bash
python3 scripts/install.py --local
```

If GLOBAL:

```bash
python3 scripts/install.py --global
```

If UNKNOWN:

```bash
python3 scripts/install.py --global
```

If installation fails, show the error and exit.

Clear the Codex update cache so stale indicators disappear:

```bash
rm -f "./.codex/cache/orchestrator-update-check.json"
rm -f "$HOME/.codex/cache/orchestrator-update-check.json"
```
</step>

<step name="display_result">
Format completion message:

```text
╔═══════════════════════════════════════════════════════════╗
║  Orchestrator Reinstalled: v1.5.10 → v1.5.15                     ║
╚═══════════════════════════════════════════════════════════╝

⚠️  Restart Codex to pick up the new commands.

Use `git log` in this checkout if you need the exact changes between versions.
```
</step>
</process>

<success_criteria>
- [ ] Installed version read correctly
- [ ] Checkout version read from the local repository
- [ ] Update skipped if already current
- [ ] Reinstall source displayed before update
- [ ] Clean install warning shown
- [ ] User confirmation obtained
- [ ] Reinstall executed successfully
- [ ] Restart reminder shown
</success_criteria>
