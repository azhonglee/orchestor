---
name: oct:do
description: Route freeform text to the right Orchestrator command automatically
argument-hint: "<description of what you want to do>"
allowed-tools:
  - Read
  - Bash
  - AskUserQuestion
---
<objective>
Analyze freeform natural language input and dispatch to the most appropriate Orchestrator command.

Acts as a smart dispatcher — never does the work itself. Matches intent to the best Orchestrator command using routing rules, confirms the match, then hands off.

Use when you know what you want but don't know which `$oct-*` command to run.
</objective>

<execution_context>
@~/.codex/orchestrator/workflows/do.md
@~/.codex/orchestrator/references/ui-brand.md
</execution_context>

<context>
$ARGUMENTS
</context>

<process>
Execute the do workflow from @~/.codex/orchestrator/workflows/do.md end-to-end.
Route user intent to the best Orchestrator command and invoke it.
</process>
