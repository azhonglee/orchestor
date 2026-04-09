# Orchestrator

Codex-only workflow scaffolding for spec-driven development. This repository keeps the original Orchestrator flow model and `.planning/` artifact contract, but removes the multi-runtime packaging and community distribution layers.

## What Stays

- `commands/orchestrator/*.md` as the command entry surface
- `orchestrator/workflows/*.md` as the orchestration layer
- `agents/*.md` for specialized subagents
- `src/orchestrator/` for state, phase, roadmap, config, verification, install, and hook runtime logic
- `.planning/` files and phase artifacts with their existing structure

## Local Use

Run the installer from this repository to wire the Codex prompts and Python runtime into your local Codex config, and install the `orchestrator` CLI into the `python3` interpreter that runs the script:

```bash
sh scripts/install.sh --local
```

For a home-directory install:

```bash
sh scripts/install.sh --global
```

The installer performs an editable install from this repository, so after it completes the same `python3` can run:

```bash
python -m orchestrator --help
```

Core validation:

```bash
pytest
python -m orchestrator --help
```

Direct CLI usage from the repository root:

```bash
python -m orchestrator <command> [args]
```

## Workflow

The primary lifecycle remains:

1. `$oct-new-project`
2. `$oct-discuss-phase`
3. `$oct-plan-phase`
4. `$oct-execute-phase`
5. `$oct-verify-work`

All project memory stays in `.planning/`. Existing `PROJECT.md`, `ROADMAP.md`, `STATE.md`, phase directories, `PLAN.md`, `SUMMARY.md`, `VALIDATION.md`, and `UAT.md` formats remain compatible.

## Documentation

- [docs/README.md](docs/README.md) for the internal documentation index
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the retained system model
- [docs/COMMANDS.md](docs/COMMANDS.md) for the supported command surface
- [docs/USER-GUIDE.md](docs/USER-GUIDE.md) for the Codex-only lifecycle walkthrough
