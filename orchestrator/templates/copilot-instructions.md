# Instructions for Orchestrator

- Use the orchestrator skill when the user asks for Orchestrator or uses a `oct-*` command.
- Treat `/oct-...` or `oct-...` as command invocations and load the matching file from `.github/skills/oct-*`.
- When a command says to spawn a subagent, prefer a matching custom agent from `.github/agents`.
- Do not apply Orchestrator workflows unless the user explicitly asks for them.
- After completing any `oct-*` command (or any deliverable it triggers: feature, bug fix, tests, docs, etc.), ALWAYS: (1) offer the user the next step by prompting via `ask_user`; repeat this feedback loop until the user explicitly indicates they are done.
