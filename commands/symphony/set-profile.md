---
name: symphony:set-profile
description: Switch model profile for Symphony agents (quality/balanced/budget/inherit)
argument-hint: <profile (quality|balanced|budget|inherit)>
model: haiku
allowed-tools:
  - Bash
---

Show the following output to the user verbatim, with no extra commentary:

!`node "$HOME/.codex/symphony/bin/symphony-tools.cjs" config-set-model-profile $ARGUMENTS --raw`
