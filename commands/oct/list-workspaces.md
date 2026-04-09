---
name: oct:list-workspaces
description: List active Orchestrator workspaces and their status
allowed-tools:
  - Bash
  - Read
---
<objective>
Scan `~/orchestrator-workspaces/` for workspace directories containing `WORKSPACE.md` manifests. Display a summary table with name, path, repo count, strategy, and Orchestrator project status.
</objective>

<execution_context>
@~/.codex/orchestrator/workflows/list-workspaces.md
@~/.codex/orchestrator/references/ui-brand.md
</execution_context>

<process>
Execute the list-workspaces workflow from @~/.codex/orchestrator/workflows/list-workspaces.md end-to-end.
</process>
