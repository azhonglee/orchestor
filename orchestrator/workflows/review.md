<purpose>
Independent Codex peer review — invoke one or more fresh Codex sessions to review phase plans from the same project context. Results are combined into REVIEWS.md for the planner to incorporate via `--reviews`.
</purpose>

<process>

<step name="detect_codex">
Check that the Codex CLI is available on the system:

```bash
command -v codex >/dev/null 2>&1 && echo "codex:available" || echo "codex:missing"
```

Parse flags from `$ARGUMENTS`:
- `--count N` → run N independent Codex reviewers (default 2, max 3)

If Codex is unavailable:
```
Codex CLI not found.
Install Codex and run $oct-review again.
```

If `N` is missing, use 2.
If `N` is less than 1, use 1.
If `N` is greater than 3, cap at 3.

Exit if Codex is unavailable.
</step>

<step name="gather_context">
Collect phase artifacts for the review prompt:

```bash
INIT=$(python -m orchestrator init phase-op "${PHASE_ARG}")
if [[ "$INIT" == @file:* ]]; then INIT=$(cat "${INIT#@file:}"); fi
```

Read from init: `phase_dir`, `phase_number`, `padded_phase`.

Then read:
1. `.planning/PROJECT.md` (first 80 lines — project context)
2. Phase section from `.planning/ROADMAP.md`
3. All `*-PLAN.md` files in the phase directory
4. `*-CONTEXT.md` if present (user decisions)
5. `*-RESEARCH.md` if present (domain research)
6. `.planning/REQUIREMENTS.md` (requirements this phase addresses)
</step>

<step name="build_prompt">
Build a structured review prompt:

```markdown
# Peer Plan Review Request

You are reviewing implementation plans for a software project phase.
Provide structured feedback on plan quality, completeness, and risks.

## Project Context
{first 80 lines of PROJECT.md}

## Phase {N}: {phase name}
### Roadmap Section
{roadmap phase section}

### Requirements Addressed
{requirements for this phase}

### User Decisions (CONTEXT.md)
{context if present}

### Research Findings
{research if present}

### Plans to Review
{all PLAN.md contents}

## Review Instructions

Analyze each plan and provide:

1. **Summary** — One-paragraph assessment
2. **Strengths** — What's well-designed (bullet points)
3. **Concerns** — Potential issues, gaps, risks (bullet points with severity: HIGH/MEDIUM/LOW)
4. **Suggestions** — Specific improvements (bullet points)
5. **Risk Assessment** — Overall risk level (LOW/MEDIUM/HIGH) with justification

Focus on:
- Missing edge cases or error handling
- Dependency ordering issues
- Scope creep or over-engineering
- Security considerations
- Performance implications
- Whether the plans actually achieve the phase goals

Output your review in markdown format.
```

Write to a temp file: `/tmp/orchestrator-review-prompt-{phase}.md`
</step>

<step name="invoke_reviewers">
Run the requested number of isolated Codex review sessions in sequence:

```bash
for i in $(seq 1 "$REVIEWER_COUNT"); do
  codex exec --skip-git-repo-check "$(cat /tmp/orchestrator-review-prompt-{phase}.md)" \
    2>/dev/null > "/tmp/orchestrator-review-codex-${i}-{phase}.md"
done
```

If a session fails, log the error and continue with remaining sessions.

Display progress:
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 Orchestrator ► PEER REVIEW — Phase {N}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

◆ Reviewing with Codex session 1... done ✓
◆ Reviewing with Codex session 2... done ✓
```
</step>

<step name="write_reviews">
Combine all review responses into `{phase_dir}/{padded_phase}-REVIEWS.md`:

```markdown
---
phase: {N}
reviewers: [codex-1, codex-2]
reviewed_at: {ISO timestamp}
plans_reviewed: [{list of PLAN.md files}]
---

# Peer Plan Review — Phase {N}

## Codex Review 1

{codex review 1}

---

## Codex Review 2

{codex review 2}

---

## Consensus Summary

{synthesize common concerns across all reviewers}

### Agreed Strengths
{strengths mentioned by 2+ reviewers}

### Agreed Concerns
{concerns raised by 2+ reviewers — highest priority}

### Divergent Views
{where reviewers disagreed — worth investigating}
```

Commit:
```bash
python -m orchestrator commit "docs: peer review for phase {N}" --files {phase_dir}/{padded_phase}-REVIEWS.md
```
</step>

<step name="present_results">
Display summary:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 Orchestrator ► REVIEW COMPLETE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Phase {N} reviewed by {count} AI systems.
Phase {N} reviewed by {count} isolated Codex sessions.

Consensus concerns:
{top 3 shared concerns}

Full review: {padded_phase}-REVIEWS.md

To incorporate feedback into planning:
  $oct-plan-phase {N} --reviews
```

Clean up temp files.
</step>

</process>

<success_criteria>
- [ ] At least one isolated Codex session invoked successfully
- [ ] REVIEWS.md written with structured feedback
- [ ] Consensus summary synthesized from independent Codex reviews
- [ ] Temp files cleaned up
- [ ] User knows how to use feedback ($oct-plan-phase --reviews)
</success_criteria>
