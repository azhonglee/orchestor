# Workstream Flag (`--ws`)

## Overview

The `--ws <name>` flag scopes Orchestrator operations to a specific workstream, enabling
parallel milestone work by multiple Codex instances on the same codebase.

## Resolution Priority

1. `--ws <name>` flag (explicit, highest priority)
2. `ORCHESTRATOR_WORKSTREAM` environment variable (per-instance)
3. `.planning/active-workstream` file (shared, last-writer-wins)
4. `null` — flat mode (no workstreams)

## Routing Propagation

All workflow routing commands include `${Orchestrator_WS}` which:
- Expands to `--ws <name>` when a workstream is active
- Expands to empty string in flat mode (backward compatible)

This ensures workstream scope chains automatically through the workflow:
`new-milestone → discuss-phase → plan-phase → execute-phase → transition`

## Directory Structure

```
.planning/
├── PROJECT.md          # Shared
├── config.json         # Shared
├── milestones/         # Shared
├── codebase/           # Shared
├── active-workstream   # Points to current ws
└── workstreams/
    ├── feature-a/      # Workstream A
    │   ├── STATE.md
    │   ├── ROADMAP.md
    │   ├── REQUIREMENTS.md
    │   └── phases/
    └── feature-b/      # Workstream B
        ├── STATE.md
        ├── ROADMAP.md
        ├── REQUIREMENTS.md
        └── phases/
```

## CLI Usage

```bash
# All orchestrator-tools commands accept --ws
python -m orchestrator state json --ws feature-a
python -m orchestrator find-phase 3 --ws feature-b

# Workstream CRUD
python -m orchestrator workstream create <name>
python -m orchestrator workstream list
python -m orchestrator workstream status <name>
python -m orchestrator workstream complete <name>
```
