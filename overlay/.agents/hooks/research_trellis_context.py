#!/usr/bin/env python3
"""Antigravity 2.0 hook: inject small, session-scoped Research-Trellis context.

Antigravity sends camelCase JSON on stdin and expects a JSON object on stdout.
No task transitions, model calls, or scientific file edits occur here.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

CONTEXT = Path(".trellis/scripts/get_context.py")
WORKFLOW = Path(".trellis/workflow.md")
MAX_CHARS = 4800


def project_root(payload: dict) -> Path | None:
    candidates = []
    if isinstance(payload.get("cwd"), str) and payload["cwd"]:
        candidates.append(payload["cwd"])
    paths = payload.get("workspacePaths")
    if isinstance(paths, list):
        candidates.extend(p for p in paths if isinstance(p, str) and p)
    for candidate in candidates:
        start = Path(candidate).expanduser().resolve()
        for directory in (start, *start.parents):
            if (directory / WORKFLOW).is_file() and (directory / CONTEXT).is_file():
                return directory
    return None


def query(root: Path, context_id: str, phase: bool) -> str | None:
    env = os.environ.copy()
    if context_id:
        env["TRELLIS_CONTEXT_ID"] = "antigravity-" + context_id
    cmd = [sys.executable, "-B", str(CONTEXT)]
    if phase:
        cmd += ["--mode", "phase"]
    try:
        done = subprocess.run(cmd, cwd=root, env=env, text=True, capture_output=True,
                              timeout=8, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return done.stdout.strip()[:MAX_CHARS]


def session_file(root: Path, context_id: str) -> Path | None:
    # Conversation identifiers are untrusted metadata; never use arbitrary paths.
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,120}", context_id):
        return None
    return root / ".trellis/.runtime/antigravity-hook-state" / (context_id + ".json")


def get_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def store_digest(path: Path | None, digest: str) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name("." + path.name + "." + str(os.getpid()) + ".tmp")
        temp.write_text(json.dumps({"phase_digest": digest}) + "\n", encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        # A cache write failure must not block a research conversation.
        return


def last_digest(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value.get("phase_digest") if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def injected(text: str) -> dict:
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


def handle(payload: dict, event: str) -> dict:
    root = project_root(payload)
    if root is None:
        return {}
    identity = payload.get("conversationId", "")
    identity = identity if isinstance(identity, str) and re.fullmatch(r"[A-Za-z0-9_-]{8,120}", identity) else ""
    cache = session_file(root, identity)
    phase = query(root, identity, phase=True)
    overview = query(root, identity, phase=False)
    # Track the live task identity/status as well as the Phase Index. A handoff
    # to a different client can change the active task without changing workflow.md.
    snapshot = (overview or "") + "\n" + (phase or "")
    if event == "session-start":
        if not overview and not phase:
            return {}
        store_digest(cache, get_digest(snapshot))
        text = ("Research-Trellis session (Antigravity). Read AGENTS.md and "
                ".trellis/spec/research/core/index.md. Research records belong to "
                "the existing research tree. If resuming, read handoff.md first. "
                "Do not create tasks, change physical assumptions, start expensive "
                "runs or archive without authorization. End of session != task completion.\n")
        if overview:
            text += "\n" + overview
        if phase:
            text += "\n" + phase
        return injected(text[:MAX_CHARS * 2])
    if event == "pre-invocation" and (overview or phase):
        digest = get_digest(snapshot)
        if last_digest(cache) == digest:
            return {}
        store_digest(cache, digest)
        text = ("Research-Trellis task/phase update (verify handoff before resuming; "
                "do not duplicate tasks or skip review):\n"
                + (overview or "") + "\n" + (phase or ""))
        return injected(text[:MAX_CHARS * 2])
    return {}


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            payload = {}
    except (OSError, ValueError):
        payload = {}
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    print(json.dumps(handle(payload, event), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
