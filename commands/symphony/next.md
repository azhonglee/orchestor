---
name: symphony:next
description: Automatically advance to the next logical step in the Symphony workflow
allowed-tools:
  - Read
  - Bash
  - Grep
  - Glob
  - SlashCommand
---
<objective>
Detect the current project state and automatically invoke the next logical Symphony workflow step.
No arguments needed — reads STATE.md, ROADMAP.md, and phase directories to determine what comes next.

Designed for rapid multi-project workflows where remembering which phase/step you're on is overhead.
</objective>

<execution_context>
@~/.codex/symphony/workflows/next.md
</execution_context>

<process>
Execute the next workflow from @~/.codex/symphony/workflows/next.md end-to-end.
</process>
