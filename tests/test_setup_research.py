"""File safety tests plus opt-in tests against the actual Trellis and Skills CLIs."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import research_setup as setup
from install import BACKUP_DIR_NAME, InstallError
from research_setup_transaction import Plan, file_state


ROOT = Path(__file__).resolve().parents[1]


def snapshot(root: Path) -> dict:
    result = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[rel] = ("link", os.readlink(path))
        elif path.is_dir():
            result[rel] = ("dir",)
        else:
            result[rel] = ("file", hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mode)
    return result


def command(args, *, cwd=None, env=None, ok=True):
    result = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8")
    if ok and result.returncode:
        raise AssertionError(result.stdout)
    return result


class SetupFileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="research-setup-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.target = self.root / "project"
        self.target.mkdir()
        (self.target / "notes.md").write_text("Preserve all data\n")

    def settings(self, *args):
        namespace = setup.parse_args(["init", str(self.target), "--config", str(self.config()), *args])
        return setup.configuration(namespace)

    def config(self, **keys):
        path = self.root / "config.json"
        path.write_text(json.dumps(keys))
        return path

    def invoke(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = setup.main(["init", str(self.target), "--config", str(self.config()), *args])
        return code, out.getvalue()

    def test_six_platform_defaults_match_example_configuration(self):
        settings = self.settings()
        example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
        trellis = ["codex", "claude", "opencode", "droid", "kiro", "pi"]
        skills = ["codex", "claude-code", "opencode", "droid", "kiro-cli", "pi"]
        self.assertEqual(settings["trellis_agents"], trellis)
        self.assertEqual(settings["skills_agents"], skills)
        self.assertEqual(example["trellis_agents"], trellis)
        self.assertEqual(example["skills_agents"], skills)
        self.assertEqual(settings["skills_exclude"], ["trellis-*", "Archived/*"])
        self.assertEqual(set(settings["trellis_agents"]) & {"cursor", "devin", "kilo"}, set())

    def test_config_precedence_and_distinct_platform_ids(self):
        path = self.config(trellis_agents=["kiro"], skills_agents=["claude-code"],
                           developer="configured", skills_mode="symlink", skills_version="1.8.1",
                           skills_exclude=["private-*"])
        args = setup.parse_args(["init", str(self.target), "--config", str(path),
                                 "--developer", "override", "--skills-agents", "kiro-cli,devin,kiro-cli",
                                 "--skills-mode", "copy", "--skills-exclude", "Archived/*"])
        config = setup.configuration(args)
        self.assertEqual(config["trellis_agents"], ["kiro"])
        self.assertEqual(config["skills_agents"], ["kiro-cli", "devin"])
        self.assertEqual(config["developer"], "override")
        self.assertEqual(config["skills_mode"], "copy")
        self.assertEqual(config["skills_exclude"], ["Archived/*"])
        self.assertEqual(setup.TRELLIS["claude"].id, "claude-code")
        with self.assertRaisesRegex(InstallError, r"Invalid --trellis-agents.*kiro-cli"):
            self.settings("--trellis-agents", "kiro-cli")
        with self.assertRaisesRegex(InstallError, r"Invalid --skills-agents.*claude"):
            self.settings("--skills-agents", "claude")

    def test_add_agent_lists_do_not_inherit_the_other_side(self):
        path = self.config(trellis_agents=["codex"], skills_agents=["codex"])
        args = setup.parse_args(["add-agents", str(self.target), "--config", str(path), "--skills-agents", "kiro-cli"])
        settings = setup.configuration(args)
        self.assertEqual(settings["trellis_agents"], [])
        self.assertEqual(settings["skills_agents"], ["kiro-cli"])

    def test_node_version_is_checked_before_staging_and_respects_skills_selection(self):
        before = snapshot(self.target)
        for version, flags, expected in (
            ("v18.16.1", ("--skills-agents", "none"), "Trellis 0.6.17 requires Node.js >= 18.17.0"),
            ("v22.19.0", (), "skills@1.8.1 requires Node.js >= 22.20.0"),
            ("unrecognized", (), "Cannot determine a stable Node.js version"),
        ):
            with self.subTest(version=version), patch.object(setup, "make_stage") as make_stage:
                output = subprocess.CompletedProcess(["node", "--version"], 0, version + "\n", "")
                with patch.object(setup, "run", return_value=output) as run:
                    code, detail = self.invoke(*flags, "--dry-run")
                self.assertNotEqual(code, 0)
                self.assertIn(expected, detail)
                self.assertIn(version, detail)
                run.assert_called_once_with(["node", "--version"], setup.ROOT)
                make_stage.assert_not_called()
                self.assertEqual(snapshot(self.target), before)
        for version, flags in (("v18.17.0", ("--skills-agents", "none")), ("v22.20.0", ())):
            with self.subTest(version=version):
                output = subprocess.CompletedProcess(["node", "--version"], 0, version + "\n", "")
                with patch.object(setup, "run", return_value=output):
                    setup.check_node(self.settings(*flags))

    def test_gitignore_warns_for_effective_exceptions_and_repeats_without_changes(self):
        ignore = self.target / ".gitignore"
        original = (b"# Local policy\r\n!.env\r\n!/.env.staging\r\n!.env.lab-*\r\n"
                    b"!.env.local\r\n.env.local\r\n!/.research-trellis-backups/")
        ignore.write_bytes(original)
        (self.target / ".env.lab-example").write_text("fixture\n")
        before = snapshot(self.target)
        stage = setup.make_stage(self.root, "first")
        plan = Plan(self.target)
        setup.stage_ignore(plan, stage, add_defaults=True)
        warnings = io.StringIO()
        with redirect_stderr(warnings):
            setup.verify_ignores(self.target, stage)
        expected = {".env", ".env.staging", ".env.lab-example", ".research-trellis-backups/"}
        self.assertEqual({line.split("'")[1] for line in warnings.getvalue().splitlines()}, expected)
        self.assertTrue((stage / ".gitignore").read_bytes().endswith(original))
        self.assertEqual(snapshot(self.target), before)
        for rel in ("notes.md", "references/paper.pdf", "results/output.dat", ".env.example"):
            result = command(["git", "check-ignore", "--quiet", "--no-index", "--", rel],
                             cwd=stage, ok=False)
            self.assertEqual(result.returncode, 1)

        plan.apply(None)
        after = snapshot(self.target)
        repeat = Plan(self.target)
        stage = setup.make_stage(self.root, "repeat")
        setup.stage_ignore(repeat, stage, add_defaults=True)
        second = io.StringIO()
        with redirect_stderr(second):
            setup.verify_ignores(self.target, stage)
        self.assertEqual(second.getvalue(), warnings.getvalue())
        self.assertIsNone(repeat.apply(None))
        self.assertEqual(snapshot(self.target), after)

    def test_gitignore_check_uses_repo_excludes_and_reports_tracked_environment_files(self):
        command(["git", "init", "-q"], cwd=self.target)
        exclude = self.target / ".git/info/exclude"
        exclude.write_text(".env\n.env.*\n.research-trellis-backups/\n")
        (self.target / ".env").write_text("fixture\n")
        command(["git", "add", "--force", ".env"], cwd=self.target)
        before = snapshot(self.target)
        stage = setup.make_stage(self.root, "existing-git")
        plan = Plan(self.target)
        setup.stage_ignore(plan, stage, add_defaults=False)
        warnings = io.StringIO()
        with redirect_stderr(warnings):
            setup.verify_ignores(self.target, stage)
        self.assertIn("Git already tracks '.env'", warnings.getvalue())
        self.assertNotIn("Git does not ignore", warnings.getvalue())
        self.assertEqual(snapshot(self.target), before)

    def test_version_mismatch_and_cli_network_failure_leave_target_unmodified(self):
        before = snapshot(self.target)
        root = self.root / "skills/sample"
        root.mkdir(parents=True)
        (root / "SKILL.md").write_text("---\nname: sample\ndescription: a skill\n---\n")
        real_run = setup.run

        def mock_cli(cli, cwd, **options):
            if cli[:1] == ["trellis"]:
                return subprocess.CompletedProcess(cli, 0, "0.6.17\n", "")
            if cli[:1] == ["npx"]:
                return subprocess.CompletedProcess(cli, 0, "1.9.0\n", "")
            return real_run(cli, cwd, **options)

        with patch("research_setup.shutil.which", return_value="/bin/mock"), patch.object(setup, "run", mock_cli):
            code, output = self.invoke("--skills-source", str(root.parent))
        self.assertNotEqual(code, 0)
        self.assertIn("Version mismatch", output)
        self.assertEqual(snapshot(self.target), before)

        def network_failure(cli, cwd, **options):
            if cli[:1] == ["npx"]:
                if cli[-1] == "--version":
                    return subprocess.CompletedProcess(cli, 0, "1.8.1\n", "")
                self.assertNotEqual(cwd, self.target)
                raise InstallError("npx skills add failed: simulated network interruption")
            return mock_cli(cli, cwd, **options)

        with patch("research_setup.shutil.which", return_value="/bin/mock"), patch.object(setup, "run", network_failure):
            code, output = self.invoke("--skills-source", str(root.parent))
        self.assertNotEqual(code, 0)
        self.assertIn("network interruption", output)
        self.assertEqual(snapshot(self.target), before)

        (self.target / ".trellis").mkdir()
        (self.target / setup.VERSION).write_text("0.6.16\n")
        before = snapshot(self.target)
        code, output = self.invoke("--skills-agents", "none")
        self.assertNotEqual(code, 0)
        self.assertIn("Target Trellis version mismatch", output)
        self.assertEqual(snapshot(self.target), before)

    def test_transaction_rolls_back_files_directories_and_new_git(self):
        stage = setup.make_stage(self.root, "staged")
        (stage / "notes.md").write_text("new contents\n")
        (stage / "agent").write_text("new agent file\n")
        before = snapshot(self.target)
        plan = Plan(self.target)
        plan.put(Path("notes.md"), stage / "notes.md", replace=True)
        plan.put(Path(".agent/config"), stage / "agent")
        write_receipt = Plan.write_receipt

        def fail_after_writes(backup, receipt):
            if receipt["state"] == "complete":
                self.assertTrue((self.target / ".git").is_dir())
                self.assertEqual((self.target / "notes.md").read_text(), "new contents\n")
                raise OSError("simulated disk error")
            write_receipt(backup, receipt)

        with patch.object(Plan, "write_receipt", side_effect=fail_after_writes):
            with self.assertRaisesRegex(OSError, "simulated disk error"):
                plan.apply(stage / ".git")
        self.assertEqual(snapshot(self.target), before)

    def test_mid_write_failure_rolls_back_only_unedited_paths(self):
        other = self.target / "other.md"
        other.write_text("Another original\n")
        source = self.root / "candidate.md"
        source.write_text("Installed content\n")
        plan = Plan(self.target)
        for rel in ("notes.md", "other.md"):
            plan.put(Path(rel), source, replace=True)
        plan.put(Path("z-new/agent.md"), source)

        def fail_link(_source, _destination):
            (self.target / "notes.md").write_text("User edit during the interruption\n")
            raise OSError("simulated error during publication")

        with patch("research_setup_transaction.os.link", side_effect=fail_link):
            with self.assertRaisesRegex(InstallError, "Automatic rollback was incomplete"):
                plan.apply(None)
        self.assertEqual(other.read_text(), "Another original\n")
        self.assertEqual((self.target / "notes.md").read_text(), "User edit during the interruption\n")
        self.assertFalse((self.target / "z-new").exists())
        receipt, = (self.target / BACKUP_DIR_NAME).glob("setup-*/receipt.json")
        self.assertEqual(json.loads(receipt.read_text())["state"], "pending")
        self.assertEqual((receipt.parent / "original/notes.md").read_text(), "Preserve all data\n")

    def test_sigkill_leaves_a_receipt_with_fingerprints_for_manual_recovery(self):
        stage = setup.make_stage(self.root, "interrupted")
        (stage / "notes.md").write_text("New notes\n")
        child = """
from pathlib import Path
import os
import signal
import sys
from research_setup_transaction import Plan

target, stage = map(Path, sys.argv[1:])
write = Plan.write_receipt
def interrupt(backup, receipt):
    if receipt["state"] == "complete":
        os.kill(os.getpid(), signal.SIGKILL)
    write(backup, receipt)
Plan.write_receipt = staticmethod(interrupt)
plan = Plan(target)
plan.put(Path("notes.md"), stage / "notes.md", replace=True)
plan.put(Path("new/file.md"), stage / "notes.md")
plan.apply(stage / ".git")
"""
        result = command([sys.executable, "-B", "-c", child, str(self.target), str(stage)], cwd=ROOT, ok=False)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stdout)
        receipt, = (self.target / BACKUP_DIR_NAME).glob("setup-*/receipt.json")
        data = json.loads(receipt.read_text())
        self.assertEqual(data["state"], "pending")
        self.assertTrue(data["new_git"])
        self.assertIn("new", data["new_directories"])
        self.assertIsNone(data["files"]["new/file.md"]["before"])
        for rel, record in data["files"].items():
            self.assertEqual(asdict(file_state(self.target / rel)), record["after"])
        original = receipt.parent / "original/notes.md"
        self.assertEqual(asdict(file_state(original)), data["files"]["notes.md"]["before"])
        self.assertEqual(asdict(file_state(self.target / ".git/HEAD")), data["git_after"]["HEAD"])
        (self.target / "notes.md").write_text("User edit after SIGKILL\n")
        self.assertNotEqual(asdict(file_state(self.target / "notes.md")), data["files"]["notes.md"]["after"])

    def test_transaction_detects_changed_target_and_does_not_follow_symlinks(self):
        new_file = self.root / "planned.txt"
        new_file.write_text("candidate\n")
        plan = Plan(self.target)
        plan.put(Path("notes.md"), new_file, replace=True)
        (self.target / "notes.md").write_text("concurrent change\n")
        with self.assertRaisesRegex(InstallError, "changed during setup"):
            plan.apply(None)
        self.assertEqual((self.target / "notes.md").read_text(), "concurrent change\n")
        self.assertFalse((self.target / BACKUP_DIR_NAME).exists())
        (self.target / ".agent").symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(InstallError, "symlink"):
            Plan(self.target).put(Path(".agent/planned.txt"), new_file)

    def test_standalone_installer_selects_kiro_only_after_registration(self):
        import install
        with patch.object(install, "check_target", return_value=self.target), \
             patch.object(install, "preflight", return_value=[]) as preflight, \
             patch.object(install, "perform_install"):
            self.assertEqual(install.main(["--dry-run", str(self.target)]), 0)
            paths = {entry["destination"].as_posix() for entry in preflight.call_args.args[2]}
            self.assertNotIn(".kiro/agents/trellis.json", paths)
            self.assertFalse(any(p.startswith(".kiro/") for p in paths))
            self.assertFalse(any(p.startswith(".agents/agents/") for p in paths))
            self.assertFalse(any(p.startswith(".agents/hooks") for p in paths))
            antigravity = self.target / ".agent/workflows/start.md"
            antigravity.parent.mkdir(parents=True)
            antigravity.write_text("# Antigravity registration\n")
            self.assertEqual(install.main(["--dry-run", str(self.target)]), 0)
            paths = {entry["destination"].as_posix() for entry in preflight.call_args.args[2]}
            self.assertIn(".agents/agents/trellis-check.md", paths)
            self.assertIn(".agents/hooks.json", paths)
            agent = self.target / ".kiro/agents/trellis.json"
            agent.parent.mkdir(parents=True)
            agent.write_text("{}")
            self.assertEqual(install.main(["--dry-run", str(self.target)]), 0)
            paths = {entry["destination"].as_posix() for entry in preflight.call_args.args[2]}
            self.assertIn(".kiro/agents/trellis.json", paths)
            self.assertIn(".kiro/hooks/research-trellis.json", paths)

    def test_standalone_skip_is_limited_to_copy_destinations(self):
        trellis = self.target / ".trellis"
        (trellis / "scripts").mkdir(parents=True)
        (self.target / setup.VERSION).write_text("0.6.17")
        (trellis / "config.yaml").write_text("# local\n")
        (self.target / setup.CONTEXT).touch()
        path = self.target / setup.FALLBACK_SKILL
        path.parent.mkdir(parents=True)
        path.write_text("Personal skill\n")
        args = [str(ROOT / "install.sh"), str(self.target)]
        before = snapshot(self.target)
        for invalid in ("AGENTS.md", ".trellis/config.yaml", "../escape"):
            self.assertNotEqual(command([*args, "--skip", invalid], ok=False).returncode, 0)
        self.assertNotEqual(command([*args, "--skip", str(setup.FALLBACK_SKILL),
                                     "--replace", str(setup.FALLBACK_SKILL)], ok=False).returncode, 0)
        self.assertEqual(snapshot(self.target), before)
        command([*args, "--skip", str(setup.FALLBACK_SKILL)])
        self.assertEqual(path.read_text(), "Personal skill\n")

    def test_overlay_pin_reads_committed_payload_and_rejects_branch(self):
        source = setup.make_stage(self.root, "overlay-source")
        shutil.copytree(ROOT / "overlay", source / "overlay")
        shutil.copytree(ROOT / "specs", source / "specs")
        shutil.copy2(ROOT / "install-manifest.json", source)
        command(["git", "add", "--", "overlay", "specs", "install-manifest.json"], cwd=source)
        command(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-qm", "Fixture"], cwd=source)
        command(["git", "tag", "v-test"], cwd=source)
        (source / setup.FALLBACK_SKILL.parent.name).write_text("dirty checkout\n")
        work = self.root / "overlay-stage"
        work.mkdir()
        config = self.settings("--overlay-source", str(source), "--overlay-ref", "v-test")
        archived, revision = setup.overlay_source(config, work)
        self.assertEqual(revision, command(["git", "rev-parse", "HEAD"], cwd=source).stdout.strip())
        self.assertEqual(setup.overlay.read_manifest(archived)[0]["source_path"].read_bytes(),
                         setup.overlay.read_manifest(ROOT)[0]["source_path"].read_bytes())
        with self.assertRaisesRegex(InstallError, "unavailable"):
            setup.overlay_source(dict(config, overlay_ref="main"), work)


@unittest.skipUnless(os.environ.get("RESEARCH_SETUP_LIVE") == "1", "set RESEARCH_SETUP_LIVE=1 for real CLI tests")
class SetupCLIIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = command(["trellis", "--version"])
        if result.stdout.strip() != "0.6.17":
            raise AssertionError(result.stdout)
        result = command(["npx", "--yes", "skills@1.8.1", "--version"])
        if result.stdout.strip() != "1.8.1":
            raise AssertionError(result.stdout)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="research-setup-live-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.target = self.root / "project"
        self.target.mkdir()
        self.home = self.root / "home"
        self.skills = self.home / "skills"
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.root / "config"))
        # Keep npm's real cache when HOME is isolated for the personal source test.
        self.env.setdefault("npm_config_cache", str(Path.home() / ".npm"))
        self.skill("research-tree-markdown")
        self.skill("local-analysis")
        self.skill("trellis-conflict")
        self.skill("archived-example", self.skills / "Archived")

    def skill(self, name, base=None):
        path = (base or self.skills) / name
        (path / "scripts").mkdir(parents=True)
        (path / "references").mkdir()
        (path / "references/background.md").write_text(f"Complete {name} references\n")
        (path / "scripts/local.sh").write_text("#!/bin/sh\n# fixture, never executed\n")
        (path / "scripts/local.sh").chmod(0o755)
        (path / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Test skill\n---\n\nPersonal content\n")
        return path

    def invoke(self, *args, ok=True):
        return command([str(ROOT / "research-setup"), args[0], ".", "--developer", "Test.User", *args[1:]],
                       cwd=self.target, env=self.env, ok=ok)

    def active_platforms(self):
        result = command(["trellis", "platforms", "--json"], cwd=self.target, env=self.env)
        return {item["id"] for item in json.loads(result.stdout)["platforms"]}

    def test_fresh_dry_run_six_default_platforms_full_local_skills_and_repeat(self):
        paths = ("notes/derivation.md", "references/paper.pdf", "code/run.py", "Handoff.md", "results/out.dat")
        for rel in paths:
            file = self.target / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"\x01\x02\x00Research file " + rel.encode())
        (self.target / "AGENTS.md").write_bytes(b"Keep project instructions\r\n")
        (self.target / ".gitignore").write_bytes(b"# local policy\r\n!.env\r\n")
        (self.target / ".gitattributes").write_bytes(b"# local\n*.dat -text\n")
        before = snapshot(self.target)
        preview = self.invoke("init", "--dry-run")
        self.assertIn("DRY RUN", preview.stdout)
        self.assertIn("WARNING: Git does not ignore '.env'", preview.stdout)
        self.assertEqual(snapshot(self.target), before)

        result = self.invoke("init")
        self.assertIn("removed the unused task", result.stdout)
        self.assertIn("live Hook/Agent compatibility unverified", result.stdout)
        self.assertEqual(self.active_platforms(), {"codex", "claude-code", "opencode", "droid", "kiro", "pi"})
        self.assertIn("Skills 1.8.1: 2 selected | copy | codex, claude-code, opencode, droid, kiro-cli, pi",
                      result.stdout)
        for root in (".cursor", ".devin", ".kilocode", ".omp", ".agent", ".agents/hooks.json", ".agents/agents"):
            self.assertFalse((self.target / root).exists(), root)
        self.assertFalse((self.target / setup.BOOTSTRAP).exists())
        self.assertTrue((self.target / ".kiro/hooks/research-trellis.json").is_file())
        kiro_agent = json.loads((self.target / ".kiro/agents/trellis.json").read_text())
        self.assertNotIn("hooks", kiro_agent)
        self.assertIn("skill://.kiro/skills/**/SKILL.md", kiro_agent["resources"])
        for name in ("trellis-start", "trellis-continue"):
            skill = (self.target / f".kiro/skills/{name}/SKILL.md").read_text()
            self.assertIn("--platform kiro", skill)
            self.assertNotIn("--platform codex", skill)
        step = command(["python3", "-B", str(setup.CONTEXT), "--mode", "phase",
                        "--step", "2.1", "--platform", "kiro"], cwd=self.target)
        self.assertIn("The sub-agent reads `handoff.md`", step.stdout)
        self.assertFalse(json.loads((self.target / ".kiro/hooks/trellis-workflow-state.kiro.hook").read_text())["enabled"])
        self.assertTrue((self.target / ".trellis/spec/guides").is_dir())
        self.assertTrue((self.target / ".trellis/spec/backend").is_dir())
        self.assertTrue((self.target / ".gitignore").read_bytes().endswith(b"# local policy\r\n!.env\r\n"))
        self.assertTrue((self.target / ".gitattributes").read_bytes().endswith(b"# local\n*.dat -text\n"))
        self.assertTrue((self.target / "AGENTS.md").read_bytes().startswith(b"Keep project instructions\r\n"))
        self.assertEqual((self.target / "AGENTS.md").read_bytes().count(setup.overlay.AGENTS_START), 1)
        self.assertNotEqual(command(["git", "rev-parse", "--verify", "HEAD"], cwd=self.target, ok=False).returncode, 0)
        for root in (".agents/skills", ".claude/skills", ".kiro/skills"):
            for name in ("research-tree-markdown", "local-analysis"):
                self.assertEqual(snapshot(self.target / root / name), snapshot(self.skills / name))
            self.assertFalse((self.target / root / "trellis-conflict").exists())
            self.assertFalse((self.target / root / "archived-example").exists())
        lock = json.loads((self.target / setup.SKILLS_LOCK).read_text())
        self.assertEqual(set(lock["skills"]), {"local-analysis", "research-tree-markdown"})
        self.assertEqual((self.target / lock["skills"]["local-analysis"]["source"]).resolve(), self.skills)
        packages = command(["python3", "-B", str(setup.CONTEXT), "--mode", "packages"], cwd=self.target)
        self.assertIn("research", packages.stdout)
        installed = snapshot(self.target)
        self.assertEqual({path: installed[path] for path in paths}, {path: before[path] for path in paths})
        repeated = self.invoke("init")
        self.assertIn("Already up to date", repeated.stdout)
        self.assertIn("WARNING: Git does not ignore '.env'", repeated.stdout)
        self.assertEqual(snapshot(self.target), installed)

    def test_omp_native_install_and_optional_shared_skills(self):
        args = ("--trellis-agents", "omp", "--skills-agents", "omp")
        before = snapshot(self.target)
        self.invoke("init", "--dry-run", *args)
        self.assertEqual(snapshot(self.target), before)
        self.invoke("init", *args)
        self.assertEqual(self.active_platforms(), {"omp"})
        self.assertFalse((self.target / ".pi").exists())
        self.assertFalse((self.target / ".agents/hooks.json").exists())
        for skill in ("local-analysis", "research-tree-markdown"):
            self.assertEqual(snapshot(self.target / ".agents/skills" / skill), snapshot(self.skills / skill))
        self.assertTrue((self.target / ".omp/extensions/trellis/index.ts").is_file())
        for role in ("research", "implement", "check"):
            rel = Path(f".omp/agents/trellis-{role}.md")
            self.assertEqual((self.target / rel).read_bytes(), (ROOT / "overlay" / rel).read_bytes())
        self.assertIn("Already up to date", self.invoke("init", *args).stdout)

    def test_omp_conflict_and_add_preserve_existing_project(self):
        self.invoke("init", "--trellis-agents", "pi", "--skills-agents", "none")
        self.assertFalse((self.target / ".agents/hooks.json").exists())
        self.assertFalse((self.target / ".agents/agents").exists())
        note = self.target / ".trellis/tasks/current/handoff.md"
        note.parent.mkdir(parents=True)
        note.write_text("Keep this checkpoint\n")
        role = self.target / ".omp/agents/trellis-check.md"
        role.parent.mkdir(parents=True)
        role.write_text("Local review policy\n")
        before = snapshot(self.target)
        args = ("add-agents", "--trellis-agents", "omp", "--skills-agents", "omp", "--skills-mode", "symlink")
        result = self.invoke(*args, ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("trellis-check.md", result.stdout)
        self.assertEqual(snapshot(self.target), before)
        role.unlink()
        self.invoke(*args)
        self.assertEqual(self.active_platforms(), {"pi", "omp"})
        self.assertEqual(note.read_text(), "Keep this checkpoint\n")
        self.assertEqual(snapshot(self.target / ".agents/skills/local-analysis"),
                         snapshot(self.skills / "local-analysis"))
        self.assertIn("Already up to date", self.invoke(*args).stdout)

    def test_add_only_missing_platforms_preserves_modified_workflow_and_shares_skills(self):
        self.invoke("init", "--trellis-agents", "codex", "--skills-agents", "codex", "--skills-mode", "symlink")
        workflow = self.target / setup.WORKFLOW
        with workflow.open("a") as stream:
            stream.write("\nLocal research handoff procedure\n")
        for rel, contents in (
            ("Handoff.md", "Project research handoff\n"),
            (".trellis/tasks/11-12-research/task.json", '{"status": "in_progress"}\n'),
            (".trellis/tasks/11-12-research/handoff.md", "Active task handoff\n"),
            (".trellis/workspace/Test.User/journal-1.md", "Existing journal\n"),
        ):
            path = self.target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents)
        before = snapshot(self.target)
        hashes = json.loads((self.target / setup.TEMPLATE_HASHES).read_text())["hashes"]
        args = ("--trellis-agents", "cursor,kiro,pi,claude,opencode",
                "--skills-agents", "cursor,kiro-cli,pi,claude-code", "--skills-mode", "symlink")
        preview = self.invoke("add-agents", "--dry-run", *args)
        self.assertIn("packages and phase passed in the staged project", preview.stdout)
        self.assertEqual(snapshot(self.target), before)
        added = self.invoke("add-agents", *args)
        self.assertIn("packages and phase passed in the staged project", added.stdout)
        self.assertIn("codex: already registered", added.stdout)
        for platform in ("cursor", "kiro", "pi", "claude", "opencode"):
            self.assertIn(f"{platform}: newly registered", added.stdout)
        self.assertEqual(self.active_platforms(), {"codex", "cursor", "kiro", "pi", "claude-code", "opencode"})
        self.assertFalse((self.target / setup.BOOTSTRAP).exists())
        after = snapshot(self.target)
        for rel, state in before.items():
            if rel != str(setup.TEMPLATE_HASHES):
                self.assertEqual(after[rel], state, rel)
        merged = json.loads((self.target / setup.TEMPLATE_HASHES).read_text())["hashes"]
        self.assertEqual({key: merged[key] for key in hashes}, hashes)
        kiro = self.target / ".kiro/skills/local-analysis"
        self.assertTrue(kiro.is_symlink())
        self.assertEqual(kiro.resolve(), self.target / ".agents/skills/local-analysis")
        self.assertEqual((self.target / ".claude/hooks/inject-subagent-context.py").read_bytes(),
                         (ROOT / "overlay/.claude/hooks/inject-subagent-context.py").read_bytes())
        self.invoke("add-agents", *args)
        self.assertEqual(snapshot(self.target), after)

    def test_add_agents_rejects_invalid_staged_context_or_old_registration(self):
        self.invoke("init", "--trellis-agents", "codex", "--skills-agents", "none")
        (self.target / "Handoff.md").write_text("Keep this handoff\n")
        for rel, bad_content, diagnostic in (
            (setup.WORKFLOW, b"# Custom Workflow with no Phase Index\n", "Phase Index section not found"),
            (setup.RESEARCH_SPEC, b"", "Empty Research Spec"),
            (Path(".codex/hooks.json"), b"", "Missing or empty Trellis registration for codex"),
        ):
            with self.subTest(path=rel):
                path = self.target / rel
                original = path.read_bytes()
                path.write_bytes(bad_content)
                before = snapshot(self.target)
                result = self.invoke("add-agents", "--trellis-agents", "cursor", ok=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout)
                self.assertEqual(snapshot(self.target), before)
                self.assertEqual(self.active_platforms(), {"codex"})
                path.write_bytes(original)

    def test_existing_trellis_and_tasks_survive_conflict_and_reviewed_replace(self):
        command(["git", "init", "-q"], cwd=self.target)
        command(["trellis", "init", "--yes", "--no-monorepo", "--user", "Existing", "--claude", "--kiro"],
                cwd=self.target)
        bootstrap = self.target / setup.BOOTSTRAP
        (bootstrap / "handoff.md").write_bytes(b"Existing active task\n")
        (self.target / "Handoff.md").write_text("Keep the project handoff\n")
        (self.target / ".trellis/workspace/Existing/journal-1.md").write_text("User's journal\n")
        with (self.target / setup.CONFIG).open("a") as stream:
            stream.write("\n# Keep this project's configuration\n")
        path = ".trellis/workflow.md"
        (self.target / path).write_text("Existing workflow\n")
        canonical = self.target / ".agents/skills/research-tree-markdown"
        canonical.parent.mkdir(parents=True)
        shutil.copytree(self.skills / "research-tree-markdown", canonical)
        (canonical / "references/background.md").write_text("Keep the existing fuller reference\n")
        before = snapshot(self.target)
        args = ("--trellis-agents", "codex,claude,kiro", "--skills-agents", "claude-code")
        conflict = self.invoke("init", *args, ok=False)
        self.assertEqual(conflict.returncode, 3, conflict.stdout)
        self.assertIn(path, conflict.stdout)
        self.assertIn("SHA-256", conflict.stdout)
        self.assertEqual(snapshot(self.target), before)
        migrated = self.invoke("init", *args, "--replace", path)
        self.assertIn("packages and phase passed in the staged project", migrated.stdout)
        self.assertIn("kiro: already registered | 14/14 Overlay files verified", migrated.stdout)
        after = snapshot(self.target)
        for rel, state in before.items():
            if rel.startswith((".trellis/tasks/", ".trellis/workspace/", ".agents/", ".git/")):
                self.assertEqual(after[rel], state, rel)
        for rel in (".trellis/.developer", ".trellis/config.yaml", "Handoff.md"):
            self.assertEqual(after[rel], before[rel])
        self.assertEqual((self.target / setup.RESEARCH_SPEC).read_bytes(),
                         (ROOT / "specs/research/core/index.md").read_bytes())
        context = [sys.executable, "-B", str(setup.CONTEXT), "--mode"]
        packages = command(context + ["packages", "--json"], cwd=self.target)
        self.assertIn("research", json.loads(packages.stdout)["specLayers"])
        phase = command(context + ["phase"], cwd=self.target)
        self.assertTrue(phase.stdout.startswith("## Phase Index\n"))
        self.assertIn("Research workspace note:", phase.stdout)
        self.assertEqual(snapshot(self.target / ".claude/skills/research-tree-markdown"), snapshot(canonical))
        self.assertTrue(any(path.read_bytes() == b"Existing workflow\n" for path in
                            (self.target / BACKUP_DIR_NAME).glob("setup-*/original/.trellis/workflow.md")))

    def test_existing_trellis_migration_rejects_invalid_staged_context_without_writes(self):
        command(["git", "init", "-q"], cwd=self.target)
        command(["trellis", "init", "--yes", "--no-monorepo", "--user", "Existing", "--claude"], cwd=self.target)
        for rel, content, diagnostic in (
            (setup.WORKFLOW, b"# Custom Workflow without a Phase Index\n", "Phase Index section not found"),
            (setup.RESEARCH_SPEC, b"", "Empty Research Spec"),
        ):
            with self.subTest(path=rel):
                path = self.target / rel
                original = path.read_bytes() if path.is_file() else None
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                before = snapshot(self.target)
                result = self.invoke("init", "--trellis-agents", "claude", "--skills-agents", "none",
                                     "--skip", rel.as_posix(), ok=False)
                after = snapshot(self.target)
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(diagnostic, result.stdout)
                self.assertEqual(after, before)

    def test_trellis_and_skills_can_target_different_subsets(self):
        command(["git", "init", "-q"], cwd=self.root)
        git_before = snapshot(self.root / ".git")
        self.invoke("init", "--trellis-agents", "kiro", "--skills-agents", "claude-code")
        self.assertEqual(self.active_platforms(), {"kiro"})
        self.assertTrue((self.target / ".claude/skills/local-analysis/SKILL.md").is_file())
        self.assertFalse((self.target / ".claude/settings.json").exists())
        self.assertFalse((self.target / ".codex").exists())
        self.assertEqual(snapshot(self.root / ".git"), git_before)
        before = snapshot(self.target)
        self.invoke("add-agents", "--skills-agents", "devin")
        after = snapshot(self.target)
        self.assertEqual(set(after) - set(before) - {rel for rel in after if rel.startswith(BACKUP_DIR_NAME + "/")},
                         {".devin", ".devin/skills", *(rel for rel in after if rel.startswith(".devin/skills/"))})
        self.assertEqual({rel: after[rel] for rel in before}, before)
        self.assertEqual(self.active_platforms(), {"kiro"})

    def test_modified_bootstrap_candidate_is_retained(self):
        command(["git", "init", "-q"], cwd=self.target)
        command(["trellis", "init", "--yes", "--no-monorepo", "--user", "Test.User", "--codex"], cwd=self.target)
        prd = self.target / setup.BOOTSTRAP / "prd.md"
        with prd.open("a") as stream:
            stream.write("\nA user note on bootstrap progress\n")
        before = snapshot(self.target)
        self.assertIn("retained", setup.clean_bootstrap(self.target, "Test.User"))
        self.assertEqual(snapshot(self.target), before)

    def test_copy_to_additional_platforms_prefers_personal_source_over_stock_fallback(self):
        self.invoke("init", "--trellis-agents", "codex", "--skills-agents", "claude-code")
        fallback = self.target / setup.FALLBACK_SKILL
        original = fallback.read_bytes()
        self.assertEqual(original, (ROOT / "overlay" / setup.FALLBACK_SKILL).read_bytes())
        expected = snapshot(self.skills / "research-tree-markdown")
        self.invoke("add-agents", "--skills-agents", "kiro-cli")
        self.assertEqual(snapshot(self.target / ".kiro/skills/research-tree-markdown"), expected)
        self.assertEqual(fallback.read_bytes(), original)
        self.invoke("add-agents", "--skills-agents", "codex")
        self.assertEqual(snapshot(fallback.parent), expected)
        backups = (self.target / BACKUP_DIR_NAME).glob(f"setup-*/original/{setup.FALLBACK_SKILL}")
        self.assertTrue(any(path.read_bytes() == original for path in backups))

    def test_github_skills_source_records_the_checked_out_revision(self):
        source = setup.make_stage(self.root, "github-fixture")
        self.skill("github-skill", source / "skills")
        command(["git", "add", "skills"], cwd=source)
        command(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-qm", "Skills fixture"], cwd=source)
        commit = command(["git", "rev-parse", "HEAD"], cwd=source).stdout.strip()

        def clone(repo, destination):
            self.assertEqual(repo, "fixture/skills")
            command(["git", "clone", "--quiet", "--no-checkout", str(source), str(destination)])
            return destination

        with patch.dict(os.environ, self.env), patch.object(setup, "clone_github", side_effect=clone):
            with redirect_stdout(io.StringIO()):
                code = setup.main(["init", str(self.target), "--trellis-agents", "codex", "--skills-agents", "codex",
                                   "--skills-source", f"github:fixture/skills#{commit}"])
        self.assertEqual(code, 0)
        lock = json.loads((self.target / setup.SKILLS_LOCK).read_text())["skills"]["github-skill"]
        self.assertEqual(lock["sourceType"], "github")
        self.assertEqual(lock["source"], "fixture/skills")
        self.assertEqual(lock["ref"], commit)
        self.assertEqual(lock["skillPath"], "skills/github-skill/SKILL.md")
        self.assertEqual(snapshot(self.target / ".agents/skills/github-skill"), snapshot(source / "skills/github-skill"))
