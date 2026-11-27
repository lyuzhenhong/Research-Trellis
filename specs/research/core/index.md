# Research Core Guidelines

These guidelines describe how Trellis tasks relate to the project's own research records. They support theoretical work, literature research, data analysis, numerical computation, and research software. The project may keep any existing folder and document conventions; this spec does not prescribe `Phase_X/` or another fixed research-tree layout.

## Principles

1. **Traceable claims.** Record enough context to connect a conclusion to its derivation, source, command, configuration, data, output, or code revision.
2. **Use the project's research workspace.** Put durable scientific content—assumptions, derivations, literature notes, run facts, results, interpretation, code, and relevant program constraints—in the existing project documents and directories. Do not move research records into Trellis task folders just to satisfy a template. Task folders primarily hold scope, acceptance criteria, authorization limits, task-specific research notes when useful, and the current `handoff.md`.
3. **Label evidence honestly.** Distinguish established results from inference, preliminary evidence, and work that remains to be checked. A successful test or completed run is not by itself a scientific conclusion. Set criteria before interpreting results and do not change them to favor an expected outcome.
4. **Preserve provenance and history.** Record relevant versions, parameters, seeds, commands, data provenance, and failures. Do not rewrite old logs or metadata to make a later result appear compatible.
5. **Checkpoint handoffs.** After a result-bearing derivation, analysis, or run finishes or fails; before a long run; and before pausing or handing off, update the appropriate project research record first, then overwrite the task's `handoff.md` with the current execution state.
6. **Resume rather than duplicate.** When taking over, inspect the task handoff and repository state first. Preserve earlier evidence labels and continue from the recorded breakpoint. Pausing, switching agents, or ending a session is not task completion; keep the task `in_progress` unless the user confirms completion.
7. **Proportionate verification.** Run checks required by the task acceptance criteria and relevant project documentation. Do not impose generic lint, type-check, unit-test, or software-release gates when they are not appropriate to the requested research.

## Task Handoff

Keep `.trellis/tasks/<task>/handoff.md` a concise, overwriteable snapshot (roughly 60 lines or fewer). Put durable numerical tables, derivations, and run history in the project research workspace; the handoff links to them rather than duplicating them.

Recommended contents:

1. Updated timestamp, platform/model if relevant, branch and commit.
2. Current task goal and authorization boundary, linked to `prd.md`.
3. Completed work with evidence labels and links to project records.
4. Current breakpoint, running process/job identifiers, logs, and partially written files.
5. Ordered next steps, with the first one directly actionable.
6. Unverified items, known limitations, and decisions reserved for the user.

## Quality Check

- Check each acceptance criterion against concrete evidence; list anything unmet or unverified.
- Confirm result-bearing work is recorded in the project's research workspace with accurate evidence labels and provenance.
- Confirm the handoff reflects the current state when work is paused or passed to another agent.
- Run only relevant checks required by the task and project documentation; describe their scope and limits.
