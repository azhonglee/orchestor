# Instructions for Symphony

- Use the symphony skill when the user asks for Symphony or uses a `symphony-*` command.
- Treat `/symphony-...` or `symphony-...` as command invocations and load the matching file from `.github/skills/symphony-*`.
- When a command says to spawn a subagent, prefer a matching custom agent from `.github/agents`.
- Do not apply Symphony workflows unless the user explicitly asks for them.
- After completing any `symphony-*` command (or any deliverable it triggers: feature, bug fix, tests, docs, etc.), ALWAYS: (1) offer the user the next step by prompting via `ask_user`; repeat this feedback loop until the user explicitly indicates they are done.
