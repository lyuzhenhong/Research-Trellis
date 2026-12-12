#!/usr/bin/env python3
"""Antigravity session/phase reminders for this installed project only."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def task_state(trellis: Path, key: str) -> tuple[str, str]:
    """Read only this conversation's Trellis 0.6.17 session and task status."""
    session = trellis / ".runtime/sessions" / f"{key}.json"
    if not session.exists():
        return "none", "no_task"
    try:
        data = json.loads(session.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            ref = data.get("current_task")
            if not ref:
                return "none", "no_task"
            if isinstance(ref, str) and re.fullmatch(r"\.trellis/tasks/[\w-][\w.-]*", ref):
                task = trellis.parent / ref / "task.json"
                if task.resolve().is_relative_to(trellis.resolve()):
                    meta = json.loads(task.read_text(encoding="utf-8"))
                    if isinstance(meta, dict) and meta.get("status") in ("planning", "in_progress", "completed"):
                        return ref, meta["status"]
    except (OSError, ValueError):
        pass
    return "unreadable", "task_error"


def handle(payload: dict, event: str) -> dict:
    # Never look for (or execute) another project's scripts via a payload path.
    root = Path(__file__).resolve().parents[2]
    paths = payload.get("workspacePaths") or [payload.get("cwd")]
    identity = payload.get("conversationId")
    if (event not in ("session-start", "pre-invocation")
            or not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,120}", identity)
            or not isinstance(paths, list) or not any(
                isinstance(p, str) and Path(p).is_absolute() and Path(p).resolve().is_relative_to(root)
                for p in paths)):
        return {}
    trellis = root / ".trellis"
    workflow = (trellis / "workflow.md").read_text(encoding="utf-8")
    key = "antigravity-" + identity
    task, status = task_state(trellis, key)
    block = re.search(rf"(?ms)^\[workflow-state:{status}\]\s*\n(.*?)^\[/workflow-state:{status}\]", workflow)
    guidance = block[1].strip() if block else "Read .trellis/workflow.md for the current step."
    # A hook subprocess cannot export variables into later run_command calls.
    text = (f"Research-Trellis session (Antigravity): {task} [{status}].\n"
            f"Prefix each Trellis shell command with TRELLIS_CONTEXT_ID={key} and use "
            "--platform antigravity for phase steps. Read handoff.md first on takeover. "
            "Dispatched workers follow the parent's Active task and role, not main-session routing.\n"
            + guidance[:4800])

    # PreInvocation fires before every model call. Git changes and other
    # sessions must not re-inject the project's history into this conversation.
    cache = trellis / ".runtime/antigravity-hook-state" / f"{identity}.sha256"
    digest = hashlib.sha256(text.encode()).hexdigest()
    if cache.resolve() == cache:
        try:
            if event == "pre-invocation" and cache.is_file() and cache.read_text(encoding="ascii") == digest:
                return {}
            cache.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as tmp:
                tmp.write(digest.encode("ascii"))
            os.replace(tmp.name, cache)
        except (OSError, ValueError):
            if event == "pre-invocation":
                return {}
    elif event == "pre-invocation":
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        event = sys.argv[1] if len(sys.argv) > 1 else ""
        response = handle(payload, event) if isinstance(payload, dict) else {}
    except (OSError, ValueError):
        response = {}
    print(json.dumps(response, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
