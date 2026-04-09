# Contributing to Orchestrator

Orchestrator is now a Codex-only, Python-based workflow repository. The contribution guide needs to match that boundary: preserve the `.planning/` contract, keep command/workflow behavior aligned, and avoid reintroducing removed multi-runtime packaging paths.

## Getting Started

```bash
# Clone the repo
git clone https://github.com/orchestrator-build/orchestrator.git
cd orchestrator

# Use Python 3.12+
python3 --version

# Install the package for local development
python3 -m pip install -e .

# Install test dependency if needed
python3 -m pip install pytest

# Sanity checks
pytest
python3 -m orchestrator --help
```

## Project Boundaries

- **Python runtime only** — runtime code lives under `src/orchestrator/` and `src/oct_sdk/`
- **Markdown orchestration stays first-class** — `commands/orchestrator/*.md`, `orchestrator/workflows/*.md`, and `agents/*.md` define the user-facing workflow model
- **`.planning/` is a compatibility boundary** — do not change artifact names, directory layout, or semantics without an explicit migration plan
- **No multi-runtime revival** — do not add Node packaging, old `.cjs` command paths, or documentation for removed runtimes

## Development Workflow

1. Make the smallest change that fixes the problem.
2. Keep docs and runtime behavior in sync. If a command changes, check `docs/CLI-TOOLS.md`, `docs/COMMANDS.md`, `docs/USER-GUIDE.md`, and related workflow markdown.
3. Preserve existing workflow contracts unless the change is intentionally a contract update.
4. Prefer focused PRs. Separate refactors from behavior changes unless the refactor is required for the fix.

## Testing

The active test suite is `pytest` under `tests/python/`.

```bash
# Run the full suite
pytest

# Run a single test module
pytest tests/python/test_cli.py

# Run a single test
pytest tests/python/test_cli.py -k state_get
```

When adding or changing behavior:

- add or update tests in `tests/python/`
- prefer `tmp_path` and isolated filesystem fixtures over shared state
- test the public CLI contract with `python -m orchestrator ...` when the user-facing interface changes
- keep assertions explicit and behavior-focused

## Code Style

- **Python 3.12+** — match `pyproject.toml`
- **Type hints by default** — follow the current codebase style
- **Path handling with `pathlib.Path`** — avoid stringly-typed filesystem code
- **UTF-8 file IO** — pass `encoding="utf-8"` for text reads/writes
- **Keep modules small** — the runtime layer is the atomic operation boundary for workflow markdown

## File Map

```text
src/orchestrator/           Core CLI/runtime implementation
src/oct_sdk/       SDK-facing helpers and transports
commands/orchestrator/      Codex command entrypoints
orchestrator/workflows/     Workflow orchestration markdown
agents/                 Specialized agent contracts
tests/python/           Pytest suite
docs/                   Maintained English and localized documentation
scripts/install.*       Local/global installer entrypoints
```

## Pull Requests

- **One concern per PR** — keep review scope tight
- **No drive-by edits** — avoid unrelated formatting or mechanical rewrites
- **Update docs with behavior changes** — stale docs are regressions in this repo
- **Run verification before opening the PR** — at minimum `pytest` and `python3 -m orchestrator --help`

## Documentation Fixes

If you touch repository positioning, supported runtimes, install flow, or command semantics, verify that the top-level docs still describe the current Python/Codex-only state. Any reference to removed Node-era or multi-runtime behavior should be treated as a bug.
