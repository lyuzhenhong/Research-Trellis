---
name: trellis-finish-work
description: "Close a research task the user has confirmed complete: checks project research records and acceptance criteria, archives the task, and records the session journal. Use only when the user says the research task is finished; for a pause, an agent switch or the end of a session, refresh handoff.md instead and keep the task in_progress."
---

# Finish Work

Archive a research task and record the session journal. Commits are NOT done here — those happen in workflow Phase 3.4 before this command.

## Step 0: Is the research task really complete?

Proceed only if the user has confirmed that the research task is complete. Completing one calculation, committing code, a pause, switching agents or ending the session does not count.

If that confirmation is missing: refresh `handoff.md`, keep the task `in_progress`, record the journal entry only (Step 4, without archiving) if the user wants one, and stop.

Before archiving, check that:

- every `prd.md` acceptance criterion is met or explicitly reported as unmet, and the user accepted that state;
- results, run facts and evidence labels are written in the project's established research records;
- research documents or code that still depend on files inside the task directory are noted to the user (archiving moves the directory).

## Step 1: Survey current state

```bash
python3 ./.trellis/scripts/get_context.py --mode record
```

This prints:

- **My active tasks** — review whether any besides the current one are actually done and should be archived this round.
- **Git status** — quick visual on what's dirty.
- **Recent commits** — you'll need their hashes in Step 4 for `--commit`.

If `--mode record` surfaces other tasks that look done, ask once: "These N tasks look done — archive them too in this round? [y/N]". Default is no.

## Step 2: Sanity check — classify dirty paths

```bash
git status --porcelain
```

Filter out paths under `.trellis/workspace/` and `.trellis/tasks/` — those are managed by `add_session.py` and `task.py archive` auto-commits.

For each remaining dirty path, decide whether it belongs to **the current task** or to **other parallel work** (another terminal or agent working in the same repo):

- Paths referenced in the current task's `prd.md` / `handoff.md` / `implement.jsonl` / `check.jsonl`, or that you remember editing this session → current task
- Paths in unrelated areas you did not touch → other parallel work

Then route:

- **Any path looks like current-task work** — stop with:
  > "Working tree has uncommitted changes from this task: `<list>`. Return to workflow Phase 3.4 to commit them before running `finish-work`."
- **All remaining paths look unrelated** — report them once and continue:
  > "FYI, dirty files outside this task's scope — leaving them for the other window: `<list>`."
- **Genuinely unsure** — ask the user once: "Are `<list>` this task's work I forgot to commit, or another window's? (commit / ignore)"

Do NOT run `git commit` here.

## Step 3: Archive task(s)

```bash
python3 ./.trellis/scripts/task.py archive <task-name>
```

The current task (after Step 0 confirmation) plus any extra tasks the user confirmed in Step 1. Each archive produces a `chore(task): archive ...` commit via the script's auto-commit.

## Step 4: Record session journal

```bash
python3 ./.trellis/scripts/add_session.py \
  --title "Session Title" \
  --commit "hash1,hash2" \
  --summary "Brief summary"
```

Use the work-commit hashes from Phase 3.4 for `--commit`, not the archive commit hashes. This produces a `chore: record journal` commit.

Final git log order: `<work commits from 3.4>` → `chore(task): archive ...` (one or more) → `chore: record journal`.
