"""Offline contract tests for the opt-in Antigravity research overlay."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import install
import research_setup as setup


ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "overlay/.agents/hooks/research_trellis_context.py"


class AntigravitySetupTests(unittest.TestCase):
    def test_platform_ids_and_manifest_selection(self):
        settings = setup.configuration(setup.parse_args([
            "init", ".", "--trellis-agents", "antigravity",
            "--skills-agents", "antigravity"
        ]))
        self.assertEqual(settings["trellis_agents"], ["antigravity"])
        self.assertEqual(settings["skills_agents"], ["antigravity"])
        self.assertEqual(setup.TRELLIS["antigravity"].id, "antigravity")
        self.assertEqual(setup.TRELLIS["antigravity"].registration,
                         ".agent/workflows/start.md")
        self.assertEqual(setup.SKILLS["antigravity"], Path(".agents/skills"))
        entries = install.read_manifest(ROOT)
        selected = setup.manifest_selection(entries, {"antigravity"}, True, True)
        paths = {x["destination"].as_posix() for x in selected}
        self.assertIn(".agents/agents/trellis-implement.md", paths)
        self.assertIn(".agents/agents/trellis-check.md", paths)
        self.assertIn(".agents/agents/trellis-research.md", paths)
        self.assertIn(".agents/hooks.json", paths)
        self.assertIn(".agents/hooks/research_trellis_context.py", paths)
        self.assertIn("AGENTS.md", paths)
        self.assertIn(".agents/skills/trellis-continue/SKILL.md", paths)
        self.assertNotIn(".kiro/agents/trellis.json", paths)
        added = setup.manifest_selection(entries, {"antigravity"}, False, False)
        add_paths = {x["destination"].as_posix() for x in added}
        self.assertIn(".agents/hooks.json", add_paths)
        self.assertIn(".agents/agents/trellis-research.md", add_paths)
        self.assertNotIn(".agents/skills/trellis-continue/SKILL.md", add_paths)

    def test_subagents_are_native_and_role_separated(self):
        for role in ("implement", "check", "research"):
            src = ROOT / f"overlay/.agents/agents/trellis-{role}.md"
            text = src.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\nname: trellis-" + role + "\n"))
            self.assertIn("subagent: true\n", text)
            self.assertIn("mainAgent: false\n", text)
            self.assertIn("Active task:", text)
            self.assertNotIn("provider: claude", text)
        research = (ROOT / "overlay/.agents/agents/trellis-research.md").read_text()
        self.assertIn("never write outside it", research)

    def test_hook_json_and_runtime_protocol(self):
        config = json.loads((ROOT / "overlay/.agents/hooks.json").read_text())
        hooks = config["research-trellis-context"]
        self.assertIn("SessionStart", hooks)
        self.assertIn("PreInvocation", hooks)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = root / ".trellis/workflow.md"
            workflow.parent.mkdir(parents=True)
            workflow.write_text("Example phase\n", encoding="utf-8")
            context = root / ".trellis/scripts/get_context.py"
            context.parent.mkdir(parents=True)
            context.write_text(
                "from pathlib import Path\nimport sys\n"
                "if '--mode' in sys.argv:\n"
                "    print('## Phase Index')\n"
                "    print(Path('.trellis/workflow.md').read_text())\n"
                "else:\n"
                "    p = Path('.trellis/current-task-for-test.txt')\n"
                "    print(p.read_text() if p.exists() else 'Current task: none')\n", encoding="utf-8")
            event = {"cwd": str(root), "workspacePaths": [str(root)],
                     "conversationId": "test-conversation-2026"}
            def fire(which):
                proc = subprocess.run(
                    [sys.executable, "-B", str(HOOK), which],
                    cwd=root, input=json.dumps(event), text=True,
                    capture_output=True, check=True, timeout=8
                )
                return json.loads(proc.stdout)
            start = fire("session-start")
            self.assertIn("Research-Trellis session", json.dumps(start))
            self.assertIn("Example phase", json.dumps(start))
            self.assertEqual(fire("pre-invocation"), {})
            workflow.write_text("Changed phase\n", encoding="utf-8")
            changed = fire("pre-invocation")
            self.assertIn("Changed phase", json.dumps(changed))
            self.assertEqual(fire("pre-invocation"), {})
            (root / ".trellis/current-task-for-test.txt").write_text(
                "Current task: changed after handoff", encoding="utf-8")
            task_changed = fire("pre-invocation")
            self.assertIn("changed after handoff", json.dumps(task_changed))
            self.assertEqual(fire("pre-invocation"), {})
            event["conversationId"] = "../bad"
            self.assertIn("Changed phase", json.dumps(fire("session-start")))

    def test_hook_no_workspace_is_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-B", str(HOOK), "session-start"],
                cwd=tmp, input=json.dumps({"cwd": tmp, "conversationId": "abc123456"}),
                text=True, capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout), {})


if __name__ == "__main__":
    unittest.main()
