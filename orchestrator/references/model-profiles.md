# Model Profiles

Model profiles control which model tier each Orchestrator agent uses in Codex. This allows balancing quality vs token spend, or inheriting the currently selected session model.

## Profile Definitions

| Agent | `quality` | `balanced` | `budget` | `inherit` |
|-------|-----------|------------|----------|-----------|
| orchestrator-planner | opus | opus | sonnet | inherit |
| orchestrator-roadmapper | opus | sonnet | sonnet | inherit |
| orchestrator-executor | opus | sonnet | sonnet | inherit |
| orchestrator-phase-researcher | opus | sonnet | haiku | inherit |
| orchestrator-project-researcher | opus | sonnet | haiku | inherit |
| orchestrator-research-synthesizer | sonnet | sonnet | haiku | inherit |
| orchestrator-debugger | opus | sonnet | sonnet | inherit |
| orchestrator-codebase-mapper | sonnet | haiku | haiku | inherit |
| orchestrator-verifier | sonnet | sonnet | haiku | inherit |
| orchestrator-plan-checker | sonnet | sonnet | haiku | inherit |
| orchestrator-integration-checker | sonnet | sonnet | haiku | inherit |
| orchestrator-nyquist-auditor | sonnet | sonnet | haiku | inherit |

## Profile Philosophy

**quality** - Maximum reasoning power
- Opus for all decision-making agents
- Sonnet for read-only verification
- Use when: quota available, critical architecture work

**balanced** (default) - Smart allocation
- Opus only for planning (where architecture decisions happen)
- Sonnet for execution and research (follows explicit instructions)
- Sonnet for verification (needs reasoning, not just pattern matching)
- Use when: normal development, good balance of quality and cost

**budget** - Minimal Opus usage
- Sonnet for anything that writes code
- Haiku for research and verification
- Use when: conserving quota, high-volume work, less critical phases

**inherit** - Follow the current Codex session model
- All agents resolve to `inherit`
- Best when you switch models interactively in Codex
- Use when: you want Orchestrator to follow your currently selected Codex model

## Codex Model Resolution

When installed for Codex, the Orchestrator installer sets `resolve_model_ids: "omit"` in `~/.orchestrator/defaults.json`. This returns an empty model parameter for all agents, so each agent uses Codex's current default model. No manual setup is needed.

To assign different models to different agents, add `model_overrides` with model IDs Codex recognizes:

```json
{
  "resolve_model_ids": "omit",
  "model_overrides": {
    "orchestrator-planner": "o3",
    "orchestrator-executor": "o4-mini",
    "orchestrator-debugger": "o3",
    "orchestrator-codebase-mapper": "o4-mini"
  }
}
```

The same tiering logic applies: stronger models for planning and debugging, cheaper models for execution and mapping.

## Resolution Logic

Orchestrators resolve model before spawning:

```
1. Read .planning/config.json
2. Check model_overrides for agent-specific override
3. If no override, look up agent in profile table
4. Pass model parameter to Task call
```

## Per-Agent Overrides

Override specific agents without changing the entire profile:

```json
{
  "model_profile": "balanced",
  "model_overrides": {
    "orchestrator-executor": "opus",
    "orchestrator-planner": "haiku"
  }
}
```

Overrides take precedence over the profile. Valid values: `opus`, `sonnet`, `haiku`, `inherit`, or any fully-qualified model ID (e.g., `"o3"`, `"openai/o3"`, `"google/gemini-2.5-pro"`).

## Switching Profiles

Runtime: `$oct-set-profile <profile>`

Per-project default: Set in `.planning/config.json`:
```json
{
  "model_profile": "balanced"
}
```

## Design Rationale

**Why Opus for orchestrator-planner?**
Planning involves architecture decisions, goal decomposition, and task design. This is where model quality has the highest impact.

**Why Sonnet for orchestrator-executor?**
Executors follow explicit PLAN.md instructions. The plan already contains the reasoning; execution is implementation.

**Why Sonnet (not Haiku) for verifiers in balanced?**
Verification requires goal-backward reasoning - checking if code *delivers* what the phase promised, not just pattern matching. Sonnet handles this well; Haiku may miss subtle gaps.

**Why Haiku for orchestrator-codebase-mapper?**
Read-only exploration and pattern extraction. No reasoning required, just structured output from file contents.

**Why `inherit` profile?**
Codex lets you change the active model for the session. The `inherit` profile keeps all Orchestrator subagents aligned to that live selection.
