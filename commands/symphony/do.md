---
name: symphony:do
description: Route freeform text to the right Symphony command automatically
argument-hint: "<description of what you want to do>"
allowed-tools:
  - Read
  - Bash
  - AskUserQuestion
---
<objective>
Analyze freeform natural language input and dispatch to the most appropriate Symphony command.

Acts as a smart dispatcher — never does the work itself. Matches intent to the best Symphony command using routing rules, confirms the match, then hands off.

Use when you know what you want but don't know which `$symphony-*` command to run.
</objective>

<execution_context>
@~/.codex/symphony/workflows/do.md
@~/.codex/symphony/references/ui-brand.md
</execution_context>

<context>
$ARGUMENTS
</context>

<process>
Execute the do workflow from @~/.codex/symphony/workflows/do.md end-to-end.
Route user intent to the best Symphony command and invoke it.
</process>
