---
name: trellis-start
description: "Initializes a Trellis-managed research session: loads developer identity, git status, current and active tasks, the workflow overview and the project research spec, then decides whether to resume a task from its handoff.md, plan a new task, or answer directly. Use at the beginning of a session, when resuming work, or when re-establishing project context."
---

# Start Session

Load or refresh the session context. Use the current client's platform ID (`codex`, `pi`, `omp` or `antigravity`) for `<client>` below. If the session hook supplies a `TRELLIS_CONTEXT_ID` prefix, use it on each Trellis command.

---

## Step 1: Current state
Identity, git status, current task, active tasks, journal location.

```bash
python3 ./.trellis/scripts/get_context.py
```

If this output includes a line beginning `Trellis update available:`, copy the full line verbatim when summarizing session context. Do not shorten operational command hints.

## Step 2: Workflow overview
Compact Phase Index, request triage rules, planning artifact contract, and the step-detail command.

```bash
python3 ./.trellis/scripts/get_context.py --mode phase
```

Full guide in `.trellis/workflow.md` (read on demand).

## Step 3: Research spec
Read the project research spec. Durable research content lives in the project's existing research workspace, which `research-tree-markdown` helps you discover and follow without imposing a fixed directory structure.

```bash
cat .trellis/spec/research/core/index.md
```

## Step 4: Decide next action
From Step 1 you know the current task and status.

- **User names a task to take over or continue** → check its status. Bind an `in_progress` task with `python3 ./.trellis/scripts/task.py start <task>`, then load `trellis-before-dev` (reads `handoff.md` first). For `planning`, stay in Phase 1 until approved.
- **Active task `planning` + no `prd.md`** → Phase 1.1. Load `trellis-brainstorm`.
- **Active task `planning` + `prd.md` exists** → stay in Phase 1. PRD-only is the default; complex tasks (new/changed simulation code, long production runs, staged gates) need `design.md` + `implement.md`. Ask for review before `task.py start`.
- **Active task `in_progress`** → load `trellis-before-dev`, read `handoff.md` if present, report done / unverified / next, then resume. Step detail if needed:
  ```bash
  python3 ./.trellis/scripts/get_context.py --mode phase --step 2.1 --platform <client>
  ```
- **No active task** → note edits, Q&A and small changes need no task; do them. For a multi-session work package, production run or derivation deliverable, ask whether to create a Trellis task. If one of the active tasks in Step 1 already covers the request, propose resuming it instead.

Pausing, switching agents or ending the session is not task completion: refresh `handoff.md` and keep the task `in_progress`.

---

## Skill routing (quick reference)

| User intent | Skill |
|---|---|
| New research work package / unclear scope | `trellis-brainstorm` |
| About to execute a step, or resuming a task | `trellis-before-dev` |
| Result produced / verify before reporting | `trellis-check` |
| Same failure fixed repeatedly | `trellis-break-loop` |
| Something learned that should persist | `trellis-update-spec` |
| Research task confirmed complete by the user | `trellis-finish-work` |

Full rules in `.trellis/workflow.md`.
