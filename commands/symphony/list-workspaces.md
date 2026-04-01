---
name: symphony:list-workspaces
description: List active Symphony workspaces and their status
allowed-tools:
  - Bash
  - Read
---
<objective>
Scan `~/symphony-workspaces/` for workspace directories containing `WORKSPACE.md` manifests. Display a summary table with name, path, repo count, strategy, and Symphony project status.
</objective>

<execution_context>
@~/.codex/symphony/workflows/list-workspaces.md
@~/.codex/symphony/references/ui-brand.md
</execution_context>

<process>
Execute the list-workspaces workflow from @~/.codex/symphony/workflows/list-workspaces.md end-to-end.
</process>
