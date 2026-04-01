---
name: symphony:review
description: Request an isolated Codex peer review of phase plans
argument-hint: "--phase N"
allowed-tools:
  - Read
  - Write
  - Bash
  - Glob
  - Grep
---

<objective>
Invoke an isolated Codex review session to independently review phase plans.
Produces a structured REVIEWS.md that can be fed back into planning via
$symphony-plan-phase --reviews.

**Flow:** Verify Codex CLI → Build review prompt → Invoke Codex → Write REVIEWS.md
</objective>

<execution_context>
@~/.codex/symphony/workflows/review.md
</execution_context>

<context>
Phase number: extracted from $ARGUMENTS (required)

No extra flags are supported. The review always runs in a separate Codex session.
</context>

<process>
Execute the review workflow from @~/.codex/symphony/workflows/review.md end-to-end.
</process>
