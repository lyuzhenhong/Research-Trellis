---
name: trellis-brainstorm
description: "Plans a research Trellis task: creates the task, writes prd.md with the research question, scope, physical assumptions, authorization limits and acceptance criteria, asks only the decisions that project files cannot answer, and gets one approval before task.py start. Use when a multi-session research work package, production run or derivation deliverable needs a task, or when an existing task's goal or scope must be revised."
---

# Trellis Brainstorm (research planning)

## When a task is needed

Note edits, Q&A, short derivations, quick literature lookups and small changes do not need a Trellis task; do them directly. Plan a task only for multi-session work packages, production runs, or derivation deliverables, and only after the user agrees to create one.

If an existing task already covers the request, resume it (`trellis-continue`) instead of creating a new one.

## Evidence before questions

Before asking anything, inspect the project's existing research workspace: relevant notes, literature records, data and run logs, code documentation, task history, and `handoff.md` files. Follow local folder and filename conventions; do not require a roadmap, phase folder, or document with a particular name. Do not ask the user to confirm facts the files already state.

Ask the user only for decisions the files cannot settle: the research goal, which physical assumptions or model variant to use, scope boundaries, acceptable cost, and which runs are authorized. Ask one question per message, with your recommendation and the trade-off. Do not ask process questions ("should I look at X?"); just do it.

## Planning flow

1. Create the task if none exists:
   ```bash
   TASK_DIR=$(python3 ./.trellis/scripts/task.py create "<short title>" --description "<one-line summary>" --slug <slug>)
   ```
   Title and `--description` must be non-empty; the slug has no date prefix (`create` adds `MM-DD-`).
2. Write the current understanding into `prd.md` right away, then inspect the evidence above.
3. Record in `prd.md`:
   - research question and why it matters for the project
   - relevant project research documents and code locations
   - physical model, assumptions and conventions in use (link to where they are defined)
   - scope and explicit out-of-scope items
   - authorization limits: which runs, parameter ranges and resources are approved; what needs a new decision
   - acceptance criteria that can be checked (for example, a derivation reproduced, a literature claim sourced, an analysis completed, a run completed with named diagnostics, or a refinement comparison within a stated tolerance)
4. While an undetermined decision blocks planning, ask the single most important question and stop.
5. Complex tasks (consequential research-code changes, long calculations, staged gates) also need `design.md` (execution design and gates; link existing project materials instead of restating them) and `implement.md` (ordered checklist, validation commands, rollback points).
6. On sub-agent platforms, put real entries in `implement.jsonl` and `check.jsonl` before start: `.trellis/spec/research/core/index.md`, relevant project documents, and `handoff.md` if present.
7. Present a short planning summary (goal, scope, out of scope, assumptions, authorization limits, acceptance criteria, artifact status) and stop.
8. Run `task.py start` only after a later user message approves that summary. If the plan changes materially afterwards, show the change and get approval again.

## Keep it light

- Do not write product, UX, API, class-structure or dependency-graph designs for research tasks.
- Do not invent clarification questions when the request and files already settle everything; go straight to the summary.
- During execution, routine research steps inside the approved scope need no further confirmation. A new high-cost production run, a parameter or resource change, or a wider scope does.

## Before declaring planning ready

- `prd.md` states the research question, scope, assumptions, authorization limits and checkable acceptance criteria, without repeated or already-resolved open questions.
- Complex tasks have `design.md` and `implement.md`.
- Sub-agent-dispatch tasks have real entries in both JSONL files.
- The user approved the latest planning summary in a message after it was shown.
