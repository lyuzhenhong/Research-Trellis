---
name: trellis-continue
description: "Resume work on a research task. Binds the session to the task, reads handoff.md first, checks what happened since, then picks the right workflow phase/step via get_context.py --mode phase. Use when coming back to an in-progress task, taking over from another agent, or after a session ended."
---

# Continue Current Task

Resume work on a task — pick up at the recorded breakpoint and the right phase/step in `.trellis/workflow.md`.

---

## Step 1: Load Current Context

Use the current client's platform ID (`codex`, `pi`, `omp` or `antigravity`) for `<client>` below. If the session hook supplies a `TRELLIS_CONTEXT_ID` prefix, use it on each Trellis command.

```bash
python3 ./.trellis/scripts/get_context.py
```

Confirms: current task, git state, recent commits, active tasks.

If the requested task is `in_progress` but not bound to this session, bind it below. For a `planning` task, stay in Phase 1; do not run `start` before approval.

```bash
python3 ./.trellis/scripts/task.py start <task>
```

For an `in_progress` task this only sets the session pointer. Never create a new task to replace an existing one.

## Step 2: Read the handoff and check the live state

If `<task>/handoff.md` exists, read it first, then the files it lists. Then check what changed since its timestamp:

- `git status` and `git log` since the handoff time
- running processes or jobs it names, and their logs; for a pending Orca worker, reconcile the recorded IDs and outputs per “Optional Orca dispatch” in `.trellis/workflow.md` before resuming
- newest output directories of the work package

Anything done after the handoff is recorded as Inferred until verified. Report to the user: done / unverified / next step.

## Step 3: Load the Phase Index

```bash
python3 ./.trellis/scripts/get_context.py --mode phase
```

## Step 4: Decide Where You Are

Route by `status` + artifacts + `handoff.md`. This replaces the user needing to remember the Trellis flow; it does not itself approve new execution beyond the authorized scope.

- `status=planning` + no `prd.md` → **1.1** (load `trellis-brainstorm`)
- `status=planning` + `prd.md` only → PRD-only is the default; a complex task (new/changed simulation code, long production runs, staged gates) returns to **1.1** for `design.md` + `implement.md`
- `status=planning` + artifacts complete but required context manifests missing or empty → **1.3** (including Antigravity and Orca dispatch)
- `status=planning` + required artifacts and context complete → **1.4** (ask for start review; run `task.py start` only after the user confirms)
- `status=in_progress` + `handoff.md` names a next step → continue that step in **2.1** (load `trellis-before-dev` first)
- `status=in_progress` + no handoff and nothing executed yet → **2.1**
- `status=in_progress` + a result was produced but not verified → **2.2** (`trellis-check`)
- `status=in_progress` + verified → **3.3** (write back to the research-tree, refresh `handoff.md`) → **3.4** (commit)
- `status=completed` (rare; usually archived immediately) → archive flow, only if the user confirms the research task is complete

Rules (full detail in `.trellis/workflow.md`):

1. Run steps **in order** within a phase — `[required]` steps must not be skipped
2. `[once]` steps are already done if the required output exists
3. You may go back to an earlier phase if discoveries require it
4. A new high-cost production run or a wider scope than `prd.md` authorizes needs the user's decision
5. Pausing or ending the session: refresh `handoff.md`, keep status `in_progress`; do not run `task.py finish`, archive or `finish-work`

## Step 5: Load the Specific Step

```bash
python3 ./.trellis/scripts/get_context.py --mode phase --step <X.X> --platform <client>
```

Follow the loaded instructions.

---

## Reference

Full workflow and detailed phase steps live in `.trellis/workflow.md`. This command is only an entry point — the canonical guidance is there.
