---
name: trellis-before-dev
description: "Loads the research context of the current Trellis task before executing it: task artifacts, handoff.md, the project research spec, and the relevant research-tree documents. Use before running a derivation, literature study, numerical simulation or code change inside a task, after switching agents, or when the scope, physical assumptions or authorization limits need to be re-established."
---

# Load Research Context

Load what the task already knows before doing anything. The goal is to continue existing progress inside the authorized scope, not to start a software development process.

1. **Identify the task**:
   ```bash
   python3 ./.trellis/scripts/task.py current --source
   ```
   If no task is active and the user named one, run `python3 ./.trellis/scripts/task.py start <task>`. Do not create a new task to replace an existing one.

2. **Read the task directory** in this order:
   - `handoff.md` if present: last breakpoint, running jobs, next step, unverified items
   - `prd.md`: research goal, scope, authorization limits, acceptance criteria
   - `design.md` / `implement.md` if present: execution design, stage gates, ordered checklist
   - `research/` files that the above point to

3. **Read the project research spec**: `.trellis/spec/research/core/index.md`.

4. **Read the project documents the task links to**: relevant theory or methods notes, literature records, data/run records, and program documentation. Follow the project's existing organization; do not assume a particular directory or README section.

5. **Confirm before executing**, from the files rather than from memory:
   - the research question and what counts as done for this step
   - the physical model, assumptions, conventions and units in use
   - what the user has authorized (which runs, parameter ranges, resources) and what still needs a decision
   - which steps are already done, which results are only Provisional / Needs check, and what the next step is

6. **Check the live state** when resuming: `git status`, `git log` since the handoff time, running processes or jobs, and the newest output directories. If something happened after the last handoff, record it as Inferred before relying on it.

If the files answer these points, proceed directly; do not ask the user to restate them. Ask only when a physical assumption, scope boundary or authorization is genuinely undetermined. Starting a new high-cost production run or widening the authorized scope always needs the user's decision.
