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

class AntigravityLiveInstallTests(unittest.TestCase):
    """Real pinned Trellis CLI tests; run only when explicitly enabled."""

    @unittest.skipUnless(__import__("os").environ.get("RESEARCH_SETUP_LIVE") == "1",
                         "set RESEARCH_SETUP_LIVE=1 to test actual Trellis CLI installs")
    def test_fresh_antigravity_init_and_repeat(self):
        with tempfile.TemporaryDirectory(prefix="antigravity-live-") as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "research-note.md").write_text("Keep research evidence\n")
            cmd = [sys.executable, "-B", str(ROOT / "research_setup.py"),
                   "init", str(project), "--developer", "Researcher",
                   "--trellis-agents", "antigravity", "--skills-agents", "none"]
            before = (project / "research-note.md").read_bytes()
            preview = subprocess.run(cmd + ["--dry-run"], text=True, capture_output=True, timeout=150)
            self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
            self.assertFalse((project / ".trellis").exists())
            result = subprocess.run(cmd, text=True, capture_output=True, timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((project / "research-note.md").read_bytes(), before)
            self.assertTrue((project / ".agent/workflows/start.md").is_file())
            self.assertTrue((project / ".agents/hooks.json").is_file())
            for role in ("research", "implement", "check"):
                self.assertTrue((project / f".agents/agents/trellis-{role}.md").is_file())
            self.assertTrue((project / ".trellis/tasks").is_dir())
            self.assertTrue((project / ".trellis/workflow.md").is_file())
            repeat = subprocess.run(cmd, text=True, capture_output=True, timeout=150)
            self.assertEqual(repeat.returncode, 0, repeat.stdout + repeat.stderr)
            self.assertIn("Already up to date", repeat.stdout)

    @unittest.skipUnless(__import__("os").environ.get("RESEARCH_SETUP_LIVE") == "1",
                         "set RESEARCH_SETUP_LIVE=1 to test actual Trellis CLI installs")
    def test_add_antigravity_to_existing_codex_preserves_task_and_skills(self):
        with tempfile.TemporaryDirectory(prefix="antigravity-add-") as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            base = [sys.executable, "-B", str(ROOT / "research_setup.py")]
            init = base + ["init", str(project), "--developer", "Researcher",
                           "--trellis-agents", "codex", "--skills-agents", "none"]
            result = subprocess.run(init, text=True, capture_output=True, timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            task = project / ".trellis/tasks/test-task"
            task.mkdir(parents=True)
            (task / "handoff.md").write_text("Validated result and next step\n")
            before_handoff = (task / "handoff.md").read_bytes()
            shared = project / ".agents/skills/trellis-continue/SKILL.md"
            before_skill = shared.read_bytes()
            add = base + ["add-agents", str(project), "--developer", "Researcher",
                          "--trellis-agents", "antigravity", "--skills-agents", "none"]
            preview = subprocess.run(add + ["--dry-run"], text=True, capture_output=True, timeout=150)
            self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
            self.assertFalse((project / ".agent").exists())
            result = subprocess.run(add, text=True, capture_output=True, timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((task / "handoff.md").read_bytes(), before_handoff)
            self.assertEqual(shared.read_bytes(), before_skill)
            self.assertTrue((project / ".agents/hooks.json").is_file())
            self.assertTrue((project / ".agents/agents/trellis-check.md").is_file())
            self.assertTrue((project / ".agent/workflows/start.md").is_file())
            self.assertTrue((project / ".codex/agents/trellis-check.toml").is_file())
            repeat = subprocess.run(add, text=True, capture_output=True, timeout=150)
            self.assertEqual(repeat.returncode, 0, repeat.stdout + repeat.stderr)


if __name__ == "__main__":
    unittest.main()
