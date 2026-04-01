---
name: symphony:remove-workspace
description: Remove a Symphony workspace and clean up worktrees
argument-hint: "<workspace-name>"
allowed-tools:
  - Bash
  - Read
  - AskUserQuestion
---
<context>
**Arguments:**
- `<workspace-name>` (required) — Name of the workspace to remove
</context>

<objective>
Remove a workspace directory after confirmation. For worktree strategy, runs `git worktree remove` for each member repo first. Refuses if any repo has uncommitted changes.
</objective>

<execution_context>
@~/.codex/symphony/workflows/remove-workspace.md
@~/.codex/symphony/references/ui-brand.md
</execution_context>

<process>
Execute the remove-workspace workflow from @~/.codex/symphony/workflows/remove-workspace.md end-to-end.
</process>
