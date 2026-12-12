#!/usr/bin/env python3
"""Assemble Git, personal Skills, Trellis and the Research overlay off-project."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from dataclasses import dataclass
import fnmatch
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

import install as overlay
from install import InstallError, reject_symlink_components
from research_setup_transaction import Plan, copy_path, file_state, project_lock, tree


ROOT = Path(__file__).resolve().parent
TREL = Path(".trellis")
VERSION = TREL / ".version"
TEMPLATE_HASHES = TREL / ".template-hashes.json"
DEVELOPER = TREL / ".developer"
CONFIG = TREL / "config.yaml"
WORKFLOW = TREL / "workflow.md"
CONTEXT = TREL / "scripts/get_context.py"
SPEC = TREL / "spec"
RESEARCH_SPEC = SPEC / "research/core/index.md"
BOOTSTRAP = TREL / "tasks/00-bootstrap-guidelines"
# The official 0.6.17 fullstack PRD, with python3 as the Python command.
BOOTSTRAP_PRD_SHA256 = "986454123efd83151141ea4a3bfd2cdd8ab32858d46abf8ee2436ebc1ecc309a"
SKILLS_LOCK = Path("skills-lock.json")
CANONICAL_SKILLS = Path(".agents/skills")
PERSONAL_TREE = "research-tree-markdown"
FALLBACK_SKILL = CANONICAL_SKILLS / PERSONAL_TREE / "SKILL.md"
TREL_NODE_MINIMUM = (18, 17, 0)
DEFAULT_SKILLS_VERSION = "1.8.1"
SKILLS_NODE_MINIMUM = (22, 20, 0)
GITIGNORE = Path(".gitignore")
IGNORES = b""".DS_Store
.venv/
__pycache__/
*.pyc
.research-trellis-backups/
.env
.env.*
!.env.example
node_modules/
.pytest_cache/
.mypy_cache/
.ruff_cache/
"""


@dataclass(frozen=True)
class Platform:
    # Public Trellis flag -> official registry id, output roots, registration file.
    id: str
    roots: tuple[str, ...]
    registration: str


TRELLIS = {
    "codex": Platform("codex", (".codex", ".agents/skills"), ".codex/hooks.json"),
    "claude": Platform("claude-code", (".claude",), ".claude/settings.json"),
    "opencode": Platform("opencode", (".opencode",), ".opencode/plugins/session-start.js"),
    "cursor": Platform("cursor", (".cursor",), ".cursor/hooks.json"),
    "devin": Platform("devin", (".devin",), ".devin/workflows/trellis-start.md"),
    "droid": Platform("droid", (".factory",), ".factory/settings.json"),
    "kilo": Platform("kilo", (".kilocode",), ".kilocode/workflows/start.md"),
    "kiro": Platform("kiro", (".kiro",), ".kiro/agents/trellis.json"),
    # The legacy and current Antigravity discovery paths must agree.
    "antigravity": Platform("antigravity", (*overlay.ANTIGRAVITY_ROOTS, ".agents/skills"),
                            ".agent/workflows/start.md"),
    "omp": Platform("omp", (".omp", ".agents/skills/research-tree-markdown"), ".omp/extensions/trellis/index.ts"),
    "pi": Platform("pi", (".pi", ".agents/skills"), ".pi/extensions/trellis/index.ts"),
}
# Skills 1.8.1 project paths, including universal agents that share .agents/skills.
SKILLS = {
    "codex": CANONICAL_SKILLS,
    "claude-code": Path(".claude/skills"),
    "opencode": CANONICAL_SKILLS,
    "cursor": CANONICAL_SKILLS,
    "devin": Path(".devin/skills"),
    "droid": CANONICAL_SKILLS,
    "kilo": CANONICAL_SKILLS,
    "kiro-cli": Path(".kiro/skills"),
    "antigravity": CANONICAL_SKILLS,
    "omp": CANONICAL_SKILLS,
    "pi": CANONICAL_SKILLS,
}
OVERLAY_ROOTS = {
    "codex": (".codex",), "claude": (".claude",), "opencode": (".opencode",), "kiro": (".kiro",),
    "antigravity": overlay.ANTIGRAVITY_ROOTS,
    "omp": (".omp", FALLBACK_SKILL),
}
SHARED_TRELLIS = {"codex", "pi", "antigravity"}
GITHUB = re.compile(r"(?:github:|https://github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?(?:#([^\s]+))?", re.ASCII)
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
RELEASE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="research-setup", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, summary in (("init", "initialize or validate a research project"),
                          ("add-agents", "add platforms to an existing research project")):
        command = commands.add_parser(name, help=summary)
        command.add_argument("project", type=Path, nargs="?", default=Path("."))
        command.add_argument("--dry-run", action="store_true", help="assemble and verify without writing to the project")
        command.add_argument("--config", type=Path, help="override the global JSON config path")
        command.add_argument("--developer", help="Trellis developer name for first initialization")
        command.add_argument("--trellis-version", metavar="VERSION")
        command.add_argument("--overlay-source", metavar="BUNDLED|PATH|GITHUB")
        command.add_argument("--overlay-ref", metavar="BUNDLED|SHA|TAG")
        command.add_argument("--trellis-agents", metavar="AGENTS", help="comma-separated: " + ", ".join(TRELLIS))
        command.add_argument("--skills-agents", metavar="AGENTS", help="comma-separated or none: " + ", ".join(SKILLS))
        command.add_argument("--skills-source", metavar="PATH|GITHUB")
        command.add_argument("--skills-version", metavar="VERSION")
        command.add_argument("--skills-mode", choices=("copy", "symlink"))
        command.add_argument("--skills-exclude", action="append", metavar="GLOB",
                             help="replace configured exclusions with these name/path globs (repeatable)")
        command.add_argument("--replace", action="append", default=[], metavar="PATH",
                             help="authorize replacement of one reviewed Overlay copy destination")
        command.add_argument("--skip", action="append", default=[], metavar="PATH",
                             help="preserve one allowlisted Overlay copy destination")
    return parser.parse_args(argv)


def local_path(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(value))).resolve()


def json_object(path: Path) -> dict:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise InstallError(f"Cannot read JSON from {path}: {exc}") from exc
    if not isinstance(result, dict):
        raise InstallError(f"Expected a JSON object in {path}")
    return result


def configuration(args: argparse.Namespace) -> dict:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = args.config or config_home / "research-setup/config.json"
    settings = {
        "developer": None,
        "trellis_version": overlay.SUPPORTED_TRELLIS_VERSION,
        "overlay_source": "bundled",
        "overlay_ref": "bundled",
        "trellis_agents": ["codex", "claude", "opencode", "droid", "kiro", "pi"],
        "skills_agents": ["codex", "claude-code", "opencode", "droid", "kiro-cli", "pi"],
        "skills_source": "$HOME/skills",
        "skills_version": DEFAULT_SKILLS_VERSION,
        "skills_mode": "copy",
        "skills_exclude": ["trellis-*", "Archived/*"],
    }
    if args.config or path.exists() or path.is_symlink():
        supplied = json_object(path)
        unknown = set(supplied) - settings.keys()
        if unknown:
            raise InstallError(f"Unknown configuration keys in {path}: {', '.join(sorted(unknown))}")
        settings.update(supplied)
    settings.update({key: getattr(args, key) for key in settings if getattr(args, key) is not None})
    for key in ("developer", "trellis_version", "overlay_source", "overlay_ref",
                "skills_source", "skills_version", "skills_mode"):
        value = settings[key]
        if key == "developer" and value is None:
            settings[key] = re.sub(r"[^A-Za-z0-9_.-]", "_", getpass.getuser()).lstrip(".-") or "researcher"
        elif not isinstance(value, str) or not value:
            raise InstallError(f"{key} must be a non-empty string")
    if not NAME.fullmatch(settings["developer"]):
        raise InstallError("developer must use ASCII letters, digits, _, . or - and start with a letter, digit or _")
    if settings["trellis_version"] != overlay.SUPPORTED_TRELLIS_VERSION:
        raise InstallError(f"This setup release supports Trellis {overlay.SUPPORTED_TRELLIS_VERSION} only")
    if not RELEASE.fullmatch(settings["skills_version"]):
        raise InstallError("skills_version must pin an exact version, such as 1.8.1")
    if settings["skills_mode"] not in ("copy", "symlink"):
        raise InstallError("skills_mode must be copy or symlink")
    exclusions = settings["skills_exclude"]
    if not isinstance(exclusions, list) or any(not isinstance(glob, str) or not glob for glob in exclusions):
        raise InstallError("skills_exclude must be an array of non-empty globs")
    for key, mapping in (("trellis_agents", TRELLIS), ("skills_agents", SKILLS)):
        agents = settings[key]
        if isinstance(agents, str):
            agents = [] if agents in ("", "none") else [value.strip() for value in agents.split(",")]
        if not isinstance(agents, list) or any(not isinstance(value, str) for value in agents):
            raise InstallError(f"{key} must be an array or comma-separated list of platform IDs")
        unknown = set(agents) - mapping.keys()
        if unknown:
            raise InstallError(f"Invalid --{key.replace('_', '-')} platform(s) {', '.join(repr(v) for v in sorted(unknown))}. "
                               f"Supported IDs: {', '.join(mapping)}")
        settings[key] = list(dict.fromkeys(agents))
    if args.command == "add-agents":
        if args.trellis_agents is None:
            settings["trellis_agents"] = []
        if args.skills_agents is None:
            settings["skills_agents"] = []
        if not settings["trellis_agents"] and not settings["skills_agents"]:
            raise InstallError("add-agents requires --trellis-agents or --skills-agents")
    return settings


def run(command: list[str], cwd: Path, *, check: bool = True,
        input_text: str | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    # Run against the given project even when invoked from a Git hook/worktree.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_PREFIX",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG"):
        env.pop(key, None)
    env.update(DISABLE_TELEMETRY="1", GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1",
               PYTHONDONTWRITEBYTECODE="1", NO_COLOR="1")
    result = subprocess.run(command, cwd=cwd, env=env, input=input_text,
                            stdin=subprocess.DEVNULL if input_text is None else None,
                            text=True, encoding="utf-8", errors="replace", capture_output=True)
    if check and result.returncode:
        detail = (result.stderr + "\n" + result.stdout).strip()
        raise InstallError(f"{' '.join(command)} failed (exit {result.returncode})\n{detail}")
    return result


def check_node(settings: dict) -> None:
    output = run(["node", "--version"], ROOT).stdout.strip()
    version = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", output)
    if version is None:
        raise InstallError(f"Cannot determine a stable Node.js version from node --version: {output!r}")
    actual = tuple(map(int, version.groups()))
    requirements = [(f"Trellis {settings['trellis_version']}", TREL_NODE_MINIMUM)]
    if settings["skills_agents"] and settings["skills_version"] == DEFAULT_SKILLS_VERSION:
        requirements.append((f"skills@{DEFAULT_SKILLS_VERSION}", SKILLS_NODE_MINIMUM))
    for cli, minimum in requirements:
        if actual < minimum:
            required = ".".join(map(str, minimum))
            raise InstallError(f"{cli} requires Node.js >= {required}. Found {output} on PATH.")


def make_stage(work: Path, name: str) -> Path:
    stage = work / name
    stage.mkdir()
    run(["git", "init", "--quiet", "--template=", "--initial-branch=main"], stage)
    return stage


def has_project_git(target: Path) -> bool:
    git_path = target / ".git"
    if git_path.is_symlink():
        raise InstallError(f"Refusing a symlink Git directory at {git_path}")
    if git_path.exists():
        result = run(["git", "rev-parse", "--show-toplevel"], target, check=False)
        if result.returncode or Path(result.stdout.strip()).resolve() != target:
            raise InstallError(f"Invalid Git worktree at {target}")
        return True
    result = run(["git", "rev-parse", "--is-bare-repository"], target, check=False)
    if result.returncode == 0 and result.stdout.strip() == "true":
        raise InstallError(f"Choose a working directory outside the bare Git repository at {target}")
    return False


def trellis_cli(stage: Path, version: str) -> list[str]:
    if shutil.which("trellis"):
        installed = run(["trellis", "--version"], stage, check=False)
        if installed.returncode == 0 and installed.stdout.strip() == version:
            return ["trellis"]
    command = ["npx", "--yes", "--package", f"@mindfoldhq/trellis@{version}", "trellis"]
    verify_version(command, version, stage)
    return command


def verify_version(command: list[str], version: str, stage: Path) -> None:
    actual = run(command + ["--version"], stage).stdout.strip()
    if actual != version:
        raise InstallError(f"Version mismatch for {command[-1]}: expected {version}, got {actual!r}")


def regular(plan: Plan, rel: Path) -> Path | None:
    state = plan.observe(rel)
    if state is None:
        return None
    if state.kind != "file":
        raise InstallError(f"Refusing symlink at {plan.target / rel}", exit_code=3)
    return plan.target / rel


def clone_github(repo: str, dest: Path) -> Path:
    if not shutil.which("gh"):
        raise InstallError("Install gh and authenticate to use a GitHub source")
    if any(part in (".", "..") for part in repo.split("/")):
        raise InstallError(f"Invalid GitHub repository {repo!r}")
    run(["gh", "repo", "clone", repo, str(dest), "--no-upstream", "--", "--quiet", "--no-checkout"],
        dest.parent)
    return dest


def git_revision(repo: Path, ref: str) -> str:
    if re.fullmatch(r"[a-fA-F0-9]{40}", ref):
        commit = ref
    elif run(["git", "check-ref-format", f"refs/tags/{ref}"], repo, check=False).returncode == 0:
        commit = f"refs/tags/{ref}"
    else:
        raise InstallError(f"Invalid Git pin {ref!r}. Use a full commit SHA or a tag")
    result = run(["git", "rev-parse", "--verify", commit + "^{commit}"], repo, check=False)
    if result.returncode:
        raise InstallError(f"Git pin {ref!r} is unavailable in {repo}. Fetch the full commit or tag")
    return result.stdout.strip()


def overlay_source(settings: dict, work: Path) -> tuple[Path, str]:
    source, ref = settings["overlay_source"], settings["overlay_ref"]
    if source == ref == "bundled":
        return ROOT, "bundled"
    if ref == "bundled":
        raise InstallError("Set --overlay-ref to a full commit SHA or tag for an external Overlay source")
    remote = GITHUB.fullmatch(source)
    if remote:
        if remote[2]:
            raise InstallError("Set the Overlay pin with --overlay-ref")
        repo = clone_github(remote[1], work / "overlay-git")
    else:
        repo = ROOT if source == "bundled" else local_path(source)
        if not repo.is_dir():
            raise InstallError(f"Overlay checkout does not exist: {repo}")
    commit = git_revision(repo, ref)
    archive = work / "overlay.tar"
    run(["git", "archive", "--format=tar", f"--output={archive}", commit,
         "--", "overlay", "specs", overlay.MANIFEST_NAME], repo)
    dest = work / "overlay"
    dest.mkdir()
    with tarfile.open(archive) as package:
        for member in package:
            rel = overlay.safe_relative(member.name, "archive member")
            if not (member.isdir() or member.isfile()):
                raise InstallError(f"Unexpected Overlay archive member {rel}")
            package.extract(member, dest)
    return dest, commit


def read_hashes(path: Path) -> dict:
    document = json_object(path)
    hashes = document.get("hashes")
    if (document.get("__version") != 2 or not isinstance(hashes, dict)
            or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                   for value in hashes.values())):
        raise InstallError(f"Unsupported Trellis hash registry at {path}")
    return hashes


def registered(command: list[str], stage: Path) -> set[str]:
    result = run(command + ["platforms", "--json"], stage)
    try:
        return {item["id"] for item in json.loads(result.stdout)["platforms"]}
    except (TypeError, KeyError, ValueError) as exc:
        raise InstallError("Trellis platforms --json returned an unrecognized result") from exc


def beneath(path: Path, roots) -> bool:
    return any(Path(root) in (path, *path.parents) for root in roots)


def clean_bootstrap(stage: Path, developer: str) -> str:
    task = reject_symlink_components(stage, BOOTSTRAP, "staged bootstrap")
    if not task.exists():
        return "absent"
    # Only called in a newly generated stage. Also check the pinned CLI's exact
    # task shape and untouched checklist before discarding anything.
    files = {entry.name for entry in task.iterdir()}
    if files != {"task.json", "prd.md"} or any(
            path.is_symlink() or not path.is_file() for path in task.iterdir()):
        return "retained (unexpected generated files)"
    try:
        info = json_object(task / "task.json")
    except InstallError:
        return "retained (unexpected generated task metadata)"
    expected = {
        "id": BOOTSTRAP.name, "name": BOOTSTRAP.name, "title": "Bootstrap Guidelines",
        "description": "Fill in project development guidelines for AI agents",
        "status": "in_progress", "dev_type": "docs", "priority": "P1", "creator": developer,
        "assignee": developer, "scope": None, "package": None, "completedAt": None,
        "branch": None, "base_branch": None, "worktree_path": None, "commit": None,
        "pr_url": None, "subtasks": [], "children": [], "parent": None, "meta": {},
        "relatedFiles": [".trellis/spec/backend/", ".trellis/spec/frontend/"],
        "notes": "First-time setup task created by trellis init (fullstack project)",
    }
    prd = re.sub(rb"(?m)^(?:python3|python|py -3)(?= \./\.trellis/scripts/task\.py )", b"python3",
                 (task / "prd.md").read_bytes())
    created = info.get("createdAt")
    if (set(info) != set(expected) | {"createdAt"} or any(info[k] != v for k, v in expected.items())
            or not isinstance(created, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", created)
            or hashlib.sha256(prd).hexdigest() != BOOTSTRAP_PRD_SHA256
            or any((stage / path).exists() for path in (".trellis/.runtime", ".trellis/.current-task"))):
        return "retained (unexpected generated task state)"
    (task / "task.json").unlink()
    (task / "prd.md").unlink()
    task.rmdir()
    return "removed the unused task from this run"


def initialize_trellis(plan: Plan, stage: Path, cli: list[str], requested: list[str],
                       existing: bool, developer: str) -> tuple[set[str], set[str], list[Path], list[Path], str]:
    seed = set()
    previous_hashes = {}
    if existing:
        original = regular(plan, TEMPLATE_HASHES)
        if original:
            previous_hashes = read_hashes(original)
            copy_path(original, stage / TEMPLATE_HASHES)
        # 0.6.17 checks for a nonempty tasks directory before entering its
        # add-platform path. This scratch-only archive avoids copying tasks.
        (stage / ".trellis/tasks/archive").mkdir(parents=True)
        active = registered(cli, stage)
        add = {flag for flag in requested if TRELLIS[flag].id not in active}
        if not add:
            return active, add, [], [], "existing project tasks preserved"
        if add & SHARED_TRELLIS:
            for key in previous_hashes:
                rel = overlay.safe_relative(key, "Trellis template hash")
                if CANONICAL_SKILLS in rel.parents:
                    current = regular(plan, rel)
                    if current:
                        copy_path(current, stage / rel)
                        seed.add(rel)
        flags = ["--" + flag for flag in requested if flag in add]
        # --skip-existing and --user would change upstream re-init behavior.
        run(cli + ["init", "--yes", *flags], stage)
        bootstrap = "existing project tasks preserved"
    else:
        if not requested:
            raise InstallError("First Trellis initialization requires at least one --trellis-agents platform")
        for rel in (Path("AGENTS.md"), Path(".gitattributes")):
            current = regular(plan, rel)
            if current:
                copy_path(current, stage / rel)
        active, add = set(), set(requested)
        run(cli + ["init", "--yes", "--no-monorepo", "--user", developer,
                   *("--" + flag for flag in requested)], stage)
        overlay.check_target(stage)
        if not (stage / DEVELOPER).read_text(encoding="utf-8").startswith(f"name={developer}\n"):
            raise InstallError("Trellis did not initialize the requested developer")
        bootstrap = clean_bootstrap(stage, developer)
        if plan.directory(BOOTSTRAP).exists():
            bootstrap += "; pre-existing project task preserved"

    hashes = read_hashes(stage / TEMPLATE_HASHES)
    if any(hashes.get(key) != value for key, value in previous_hashes.items()):
        raise InstallError("Trellis changed an existing platform template hash")
    if existing and original:
        document = json_object(original)
        document["hashes"] = hashes
        (stage / TEMPLATE_HASHES).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    roots = {root for flag in add for root in TRELLIS[flag].roots}
    files, dirs = [], []
    for path in tree(stage):
        rel = path.relative_to(stage)
        if beneath(rel, (".git",)):
            continue
        if path.is_symlink():
            raise InstallError(f"Unexpected symlink from Trellis: {rel}")
        platform_path = beneath(rel, roots) or any(rel in Path(root).parents for root in roots)
        if existing and not platform_path and rel != TEMPLATE_HASHES:
            if path.is_dir() and beneath(rel, (".trellis",)):
                continue
            raise InstallError(f"Trellis 0.6.17 cannot safely add these platforms: it wrote {rel}")
        if not existing and not platform_path and not beneath(rel, (TREL, "AGENTS.md", ".gitattributes")):
            raise InstallError(f"Unexpected Trellis output: {rel}")
        # Antigravity installs shared research Skills outside upstream's hash
        # registry. Adding Codex/Pi later must not publish stock copies over them.
        if "antigravity" in active and CANONICAL_SKILLS in rel.parents:
            if path.is_file() and regular(plan, rel):
                continue
        if rel not in seed:
            (dirs if path.is_dir() else files).append(rel)
    return active, add, files, dirs, bootstrap


def manifest_selection(entries: list[dict], flags: set[str], core: bool, shared: bool) -> list[dict]:
    roots = {root for flag in flags for root in OVERLAY_ROOTS.get(flag, ())}
    if shared:
        roots.add(CANONICAL_SKILLS)
    if core:
        roots.update(("AGENTS.md", ".trellis/workflow.md", ".trellis/agents", ".trellis/spec/research"))
    return [entry for entry in entries if beneath(entry["destination"], roots)]


def stage_overlay(plan: Plan, stage: Path, repo: Path, selected: list[dict], args: argparse.Namespace,
                  personal_skill: bool) -> tuple[set[Path], set[Path]]:
    replacements = overlay.validate_copy_paths(args.replace, selected, "--replace")
    skips = overlay.validate_copy_paths(args.skip, selected, "--skip")
    if personal_skill and any(entry["destination"] == FALLBACK_SKILL for entry in selected):
        skips.add(FALLBACK_SKILL.as_posix())
    if skips & replacements:
        raise InstallError("A protected or skipped Overlay destination cannot also use --replace")
    entries = [entry for entry in selected if entry["destination"].as_posix() not in skips]
    for entry in entries:
        rel = entry["destination"]
        current = regular(plan, rel)
        if current:
            copy_path(current, stage / rel)
    try:
        actions = overlay.preflight(stage, repo, entries, replacements)
        with redirect_stdout(io.StringIO()):
            overlay.perform_install(stage, actions, dry_run=False)
    except InstallError as exc:
        raise InstallError(str(exc).replace(str(stage), str(plan.target)), exc.exit_code) from exc
    for entry in entries:
        rel = entry["destination"]
        plan.put(rel, stage / rel, replace=True)
    return {entry["destination"] for entry in entries}, {Path(path) for path in skips}


def stage_ignore(plan: Plan, stage: Path, *, add_defaults: bool) -> None:
    # Git skips a symlinked .gitignore in a working tree. An augmentation can
    # check that behavior without replacing the link.
    state = plan.observe(GITIGNORE)
    existing = regular(plan, GITIGNORE) if add_defaults or (state and state.kind == "file") else None
    original = existing.read_bytes() if existing else b""
    path = stage / GITIGNORE
    if existing:
        copy_path(existing, path)
    missing = [line for line in IGNORES.splitlines() if line not in original.splitlines()]
    if add_defaults and missing:
        # Existing exceptions keep their precedence and their original bytes.
        prefix = b"# Research workspace local files\n" + b"\n".join(missing) + b"\n"
        path.write_bytes(prefix + (b"\n" if original else b"") + original)
        plan.put(GITIGNORE, path, replace=True)


def verify_ignores(target: Path, stage: Path) -> None:
    backup_dir = f"{overlay.BACKUP_DIR_NAME}/"
    probes = {".env", ".env.local", ".env.production", ".env.test", backup_dir}
    probes.update(path.name + ("/" if path.is_dir() and not path.is_symlink() else "")
                  for path in target.glob(".env.*"))
    path = stage / GITIGNORE
    if path.is_file():
        for line in path.read_bytes().splitlines():
            # Check literal root exceptions even before the corresponding file exists.
            match = re.fullmatch(rb"!/?(\.env(?:\.[^*?\[\\/]+)?/?)", line.rstrip(b" "))
            if match:
                probes.add(os.fsdecode(match[1]))
    probes.difference_update((".env.example", ".env.example/"))
    command = ["git"]
    tracked = set()
    git = target / ".git"
    if git.exists() and not git.is_symlink():
        git_dir = run(["git", "rev-parse", "--absolute-git-dir"], target).stdout.strip()
        command += [f"--git-dir={git_dir}", f"--work-tree={stage}"]
        index = run(["git", "ls-files", "--cached", "-z", "--", ".env", ".env.*", backup_dir], target)
        tracked = {backup_dir if item.startswith(backup_dir) else item
                   for item in index.stdout.split("\0") if item and item != ".env.example"}
    result = run(command + ["check-ignore", "--no-index", "-z", "--stdin"], stage,
                 check=False, input_text="\0".join(sorted(probes)) + "\0")
    if result.returncode not in (0, 1):
        raise InstallError(f"Could not verify staged .gitignore rules with Git\n{result.stderr.strip()}")
    for item in sorted(probes - set(result.stdout.split("\0"))):
        print(f"WARNING: Git does not ignore {item!r} with the staged rules. "
              "Review .gitignore before staging environment files or backups.", file=sys.stderr)
    for item in sorted(tracked):
        print(f"WARNING: Git already tracks {item!r}. Ignore rules do not remove tracked files.", file=sys.stderr)


def skill_inventory(root: Path) -> dict:
    """Match the files Skills 1.8.1 copies, including scripts and references."""
    if root.is_symlink() or not root.is_dir():
        raise InstallError(f"Expected a real skill directory at {root}", exit_code=3)
    items = {}
    for path in sorted(root.iterdir()):
        if path.name == "metadata.json" or (
                path.is_dir() and path.name in {".git", "__pycache__", "__pypackages__"}):
            continue
        if path.is_symlink():
            raise InstallError(f"Expected regular skill files; review the symlink at {path}", exit_code=3)
        key = Path(path.name)
        if path.is_dir():
            items[key] = None
            items.update({key / sub: state for sub, state in skill_inventory(path).items()})
        else:
            state = file_state(path)
            items[key] = (state.value, state.mode & 0o111)
    return items


def discover_skills(root: Path, excludes: list[str]) -> dict[str, Path]:
    selected = {}
    for directory, dirs, files in os.walk(root):
        path = Path(directory)
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and name != "node_modules"
                         and not (path / name).is_symlink())
        if "SKILL.md" not in files:
            continue
        dirs.clear()
        relative = path.relative_to(root).as_posix()
        name = path.name
        if any(fnmatch.fnmatchcase(name, glob) or fnmatch.fnmatchcase(relative, glob) for glob in excludes):
            continue
        if not NAME.fullmatch(name) or name.casefold() in selected:
            raise InstallError(f"Invalid or duplicate skill directory name: {path}")
        selected[name.casefold()] = path
    if not selected:
        raise InstallError(f"No selected Skills found at {root}. Review skills_exclude or use --skills-agents none")
    return {path.name: path for path in selected.values()}


def lock_skills(document: dict, path: Path) -> dict:
    if (document.get("version") != 2 or not isinstance(document.get("skills"), dict)
            or any(not isinstance(entry, dict) for entry in document["skills"].values())):
        raise InstallError(f"Unsupported Skills lockfile at {path}; expected version 2")
    return document["skills"]


def merge_skills_lock(plan: Plan, stage: Path, generated: dict) -> None:
    current = regular(plan, SKILLS_LOCK)
    document = json_object(current) if current else {"version": 2, "skills": {}}
    existing = lock_skills(document, plan.target / SKILLS_LOCK)
    additions = {}
    for name, entry in generated.items():
        before = existing.get(name)
        if before is None:
            additions[name] = entry
        elif any(before.get(k) != entry.get(k) for k in set(entry) | {"installMode", "ref", "skillPath"}):
            raise InstallError(f"Conflict for {name!r} in {plan.target / SKILLS_LOCK}. "
                               "Review the source, skill contents and installation mode, "
                               "or exclude this skill to retain the current lock entry.", exit_code=3)
    if additions:
        existing.update(additions)
        output = stage / "merged-skills-lock.json"
        if current:
            copy_path(current, output)
        output.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        plan.put(SKILLS_LOCK, output, replace=True)


def skill_destinations(settings: dict) -> set[Path]:
    roots = {SKILLS[agent] for agent in settings["skills_agents"]}
    if roots and settings["skills_mode"] == "symlink":
        roots.add(CANONICAL_SKILLS)
    return roots


def stage_skills(plan: Plan, work: Path, settings: dict) -> tuple[int, list[Path]]:
    agents = settings["skills_agents"]
    if not agents:
        return 0, []
    stage = make_stage(work, "skills")
    source = settings["skills_source"]
    remote = GITHUB.fullmatch(source)
    commit = None
    if remote:
        checkout = work / "personal-repository"
        checkout.mkdir()
        root = clone_github(remote[1], checkout / remote[1].split("/")[-1])
        commit = git_revision(root, remote[2]) if remote[2] else run(["git", "rev-parse", "HEAD"], root).stdout.strip()
        run(["git", "checkout", "--detach", "--quiet", commit], root)
    else:
        root = local_path(source)
    if not root.is_dir():
        raise InstallError(f"Skills source directory does not exist: {root}")
    skills = discover_skills(root, settings["skills_exclude"])
    inventories = {name: skill_inventory(path) for name, path in skills.items()}
    cli = ["npx", "--yes", "--engine-strict", f"skills@{settings['skills_version']}"]
    verify_version(cli, settings["skills_version"], stage)
    mode = settings["skills_mode"]
    # Skills 1.8.1 has no OMP id. Its universal target is also read by OMP.
    cli_agents = dict.fromkeys("universal" if agent == "omp" else agent for agent in agents)
    run(cli + ["add", str(root), "--agent", *cli_agents, "--skill", *skills, "--yes",
               *(["--copy"] if mode == "copy" else [])], stage)
    generated = lock_skills(json_object(stage / SKILLS_LOCK), stage / SKILLS_LOCK)
    if set(generated) != set(skills):
        raise InstallError("Skills CLI did not lock exactly the selected skills. Check that each skill's "
                           "frontmatter name matches its directory")
    roots = skill_destinations(settings)
    preserved = []
    fallback = overlay.sha256(ROOT / "overlay" / FALLBACK_SKILL)
    for name, source_dir in skills.items():
        canonical = CANONICAL_SKILLS / name
        expected = inventories[name]
        current_canonical = regular(plan, canonical / "SKILL.md") if name == PERSONAL_TREE else None
        current_files = skill_inventory(current_canonical.parent) if current_canonical else {}
        stock_fallback = (set(current_files) == {Path("SKILL.md")}
                          and current_files[Path("SKILL.md")][0] == fallback)
        keep_canonical = current_canonical and not stock_fallback and current_files != expected
        if keep_canonical:
            preserved.append(canonical)
            del generated[name]
        else:
            entry = generated[name]
            computed_hash = entry.get("computedHash")
            if (entry.get("sourceType") != "local" or not isinstance(computed_hash, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", computed_hash)):
                raise InstallError(f"Unexpected Skills lock entry for {name}")
            if remote:
                entry.update(source=remote[1], sourceType="github",
                             sourceUrl=f"https://github.com/{remote[1]}.git", ref=commit,
                             skillPath=(source_dir / "SKILL.md").relative_to(root).as_posix())
            else:
                entry["source"] = os.path.relpath(root, plan.target)
        for dest in sorted(roots):
            rel = dest / name
            installed = stage / rel
            symlink = dest != CANONICAL_SKILLS and mode == "symlink"
            if symlink:
                link = os.path.relpath(stage / canonical, installed.parent)
                if not installed.is_symlink() or os.readlink(installed) != link:
                    raise InstallError(f"Skills CLI did not create the expected relative link at {rel}")
            elif skill_inventory(installed) != expected:
                raise InstallError(f"Skills CLI changed or omitted files under {rel}. Review the source and mode")
            if rel == canonical and keep_canonical:
                continue
            if name == PERSONAL_TREE and dest != CANONICAL_SKILLS:
                prior = plan.path(rel)
                if prior.is_symlink():
                    if os.readlink(prior) != os.path.relpath(canonical, rel.parent):
                        raise InstallError(f"Review the existing symlink at {prior}", exit_code=3)
                    plan.observe(rel)
                    if not symlink:
                        preserved.append(rel)
                    continue
                if regular(plan, rel / "SKILL.md"):
                    if symlink or skill_inventory(prior) != expected:
                        preserved.append(rel)
                    continue
            if symlink:
                plan.put(rel, installed)
                continue
            if keep_canonical:
                # Use the existing full personal copy for new mirrors.
                installed = current_canonical.parent
            plan.require_directory(rel)
            for item, state in skill_inventory(installed).items():
                if state is None:
                    plan.require_directory(rel / item)
                else:
                    if keep_canonical:
                        original = canonical / item
                        regular(plan, original)
                    plan.put(rel / item, installed / item, executable=True,
                             replace=stock_fallback and rel == canonical and item == Path("SKILL.md"))

    if generated:
        merge_skills_lock(plan, stage, generated)
    return len(skills), preserved


def native_files(plan: Plan, stage: Path, files: list[Path], dirs: list[Path], handled: set[Path],
                 skipped: set[Path], existing: bool) -> None:
    for rel in dirs:
        plan.require_directory(rel)
    for rel in files:
        if rel in handled:
            continue
        current = regular(plan, rel)
        if current and (rel in skipped or beneath(rel, (TREL / "spec", TREL / "workspace",
                                                         TREL / "tasks", TREL / "config.yaml",
                                                         TREL / ".gitignore", DEVELOPER))):
            continue
        if rel == Path(".gitattributes") and current:
            before, after = current.read_bytes(), (stage / rel).read_bytes()
            if not after.startswith(before):
                raise InstallError(f"Trellis did not preserve the existing bytes at {current}", exit_code=3)
            if after != before:
                # Let existing Git attribute rules keep their precedence.
                (stage / rel).write_bytes(after[len(before):].lstrip(b"\n") + b"\n" + before)
            plan.put(rel, stage / rel, replace=True)
        else:
            plan.put(rel, stage / rel, replace=existing and rel == TEMPLATE_HASHES)


def verify_additions(plan: Plan, settings: dict, active: set[str], added: set[str]) -> None:
    roots = skill_destinations(settings) | {Path(root) for flag in added for root in TRELLIS[flag].roots}
    active_roots = {Path(root) for platform in TRELLIS.values() if platform.id in active for root in platform.roots}
    registry = regular(plan, TEMPLATE_HASHES)
    old_templates = read_hashes(registry) if registry else {}
    for rel in plan.changes:
        if rel in (TEMPLATE_HASHES, SKILLS_LOCK):
            continue
        replaces_platform_file = (plan.observed[rel] is not None and beneath(rel, active_roots)
                                  and rel != FALLBACK_SKILL)
        if not beneath(rel, roots) or rel.as_posix() in old_templates or replaces_platform_file:
            raise InstallError(f"add-agents would change a protected path: {plan.target / rel}", exit_code=3)
    parents = {parent for root in roots for parent in root.parents}
    for rel in plan.missing_directories():
        if not beneath(rel, roots) and rel not in parents:
            raise InstallError(f"add-agents would create a directory outside the platform paths: {rel}", exit_code=3)


def effective_file(plan: Plan, rel: Path) -> Path | None:
    change = plan.changes.get(rel)
    if change is not None:
        source, state = change
        return source if state.kind == "file" else None
    return regular(plan, rel)


def verify_project(plan: Plan, stage: Path, cli: list[str], flags: set[str],
                   active: set[str], added: set[str]) -> None:
    if registered(cli, stage) != active | {TRELLIS[flag].id for flag in added}:
        raise InstallError("The staged Trellis registry does not match the existing and requested platforms")
    for flag in sorted(flags):
        rel = Path(TRELLIS[flag].registration)
        source = effective_file(plan, rel)
        if source is None or source.stat().st_size == 0:
            raise InstallError(f"Missing or empty Trellis registration for {flag}: {plan.target / rel}. "
                               "Repair the upstream platform configuration before retrying", exit_code=3)


def verify_context(plan: Plan, stage: Path, cli: list[str], *, fresh: bool) -> None:
    if not fresh:
        # Use the pinned upstream parser. Only project context inputs are copied
        # from the target. Its scripts, tasks and workspace are left alone.
        runtime = make_stage(stage.parent, "context-runtime")
        run(cli + ["init", "--yes", "--no-monorepo", "--codex"], runtime)
        shutil.copytree(runtime / CONTEXT.parent, stage / CONTEXT.parent)
        spec = plan.directory(SPEC)
        if spec.is_dir():
            for layer in spec.iterdir():
                if layer.is_dir():
                    (stage / SPEC / layer.name).mkdir(parents=True, exist_ok=True)
                    if not layer.is_symlink():
                        for sublayer in layer.iterdir():
                            if sublayer.is_dir():
                                (stage / SPEC / layer.name / sublayer.name).mkdir(exist_ok=True)
    for rel in (CONFIG, WORKFLOW, RESEARCH_SPEC):
        source = effective_file(plan, rel)
        if source is None:
            raise InstallError(f"Missing context input after assembly: {plan.target / rel}")
        if source != stage / rel:
            copy_path(source, stage / rel)
    if not (stage / RESEARCH_SPEC).read_text(encoding="utf-8").strip():
        raise InstallError(f"Empty Research Spec: {plan.target / RESEARCH_SPEC}")

    context = [sys.executable, "-B", str(CONTEXT), "--mode"]
    packages = run(context + ["packages", "--json"], stage)
    try:
        package_info = json.loads(packages.stdout)
        visible = (package_info["mode"] == "single-repo" and "research" in package_info["specLayers"]
                   or package_info["mode"] == "monorepo" and bool(package_info["packages"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise InstallError("Trellis runtime returned invalid packages context in the staged project") from exc
    if not visible:
        raise InstallError("Trellis runtime did not discover Spec layers or packages in the staged project")
    phase = run(context + ["phase"], stage).stdout.strip()
    heading, _, body = phase.partition("\n")
    if heading != "## Phase Index" or not body.strip():
        raise InstallError("Trellis runtime did not parse a populated Phase Index in the staged project")


def report(args: argparse.Namespace, plan: Plan, settings: dict, entries: list[dict], revision: str,
           active: set[str], added: set[str], handled: set[Path], skipped: set[Path], bootstrap: str,
           skill_count: int, preserved: list[Path], git_dir: Path | None, backup: Path | None,
           *, fresh: bool) -> None:
    state = "DRY RUN" if args.dry_run else "Installed" if backup else "Already up to date"
    count = len(plan.changes)
    replaced = [rel for rel in sorted(plan.changes) if plan.observed[rel] is not None]
    print(f"{state} {plan.target}")
    print(f"Git: {'initialize independent repository' if git_dir else 'unchanged'}")
    print(f"Trellis {settings['trellis_version']} | Overlay {revision}")
    if fresh:
        print(f"Developer: {settings['developer']}")
    print(f"Bootstrap: {bootstrap}")
    print("Context: packages and phase passed in the staged project")
    core = [entry["destination"] for entry in entries if entry["destination"] == Path("AGENTS.md")
            or beneath(entry["destination"], (TREL,))]
    if core:
        print(f"Project Overlay: {sum(rel in handled for rel in core)}/{len(core)} files verified")
    for flag, platform in TRELLIS.items():
        if platform.id not in active and flag not in added:
            continue
        selected = manifest_selection(entries, {flag}, core=False, shared=flag in SHARED_TRELLIS)
        if selected:
            matched = sum(entry["destination"] in handled for entry in selected)
            scope = "shared Overlay" if flag == "pi" else "Overlay"
            coverage = f"{matched}/{len(selected)} {scope} files verified"
        elif flag in OVERLAY_ROOTS or flag in SHARED_TRELLIS:
            coverage = "existing Overlay paths preserved" if flag not in added else "shared paths preserved"
        else:
            coverage = "upstream platform files"
        print(f"  {flag}: {'newly registered' if flag in added else 'already registered'} | "
              f"{coverage} | live Hook/Agent compatibility unverified")
    if skill_count:
        print(f"Skills {settings['skills_version']}: {skill_count} selected | {settings['skills_mode']} | "
              + ", ".join(settings["skills_agents"]))
    for rel in preserved:
        print(f"  Kept existing personal Skill at {rel}")
    for rel in sorted(skipped):
        print(f"  Skipped Overlay destination {rel}")
    print(f"File changes: {count - len(replaced)} new, {len(replaced)} updated")
    if args.dry_run and replaced:
        print("Updates: " + ", ".join(str(rel) for rel in replaced))
    if backup:
        print(f"Recovery receipt: {backup / 'receipt.json'}")


def setup(args: argparse.Namespace, settings: dict, target: Path, work: Path) -> None:
    plan = Plan(target)
    version_file = regular(plan, VERSION)
    if version_file and version_file.read_text(encoding="utf-8").strip() != settings["trellis_version"]:
        raise InstallError(f"Target Trellis version mismatch at {version_file}; expected {settings['trellis_version']}")
    context = regular(plan, CONTEXT)
    config = regular(plan, CONFIG)
    if context and not version_file:
        raise InstallError("Existing Trellis runtime has no version file. Verify the upstream version first")
    existing = bool(version_file and context and config)
    if args.command == "add-agents" and (not existing or not regular(plan, RESEARCH_SPEC)):
        raise InstallError("add-agents requires an initialized Research-Trellis project. Run init first")
    if not existing:
        identity = regular(plan, DEVELOPER)
        if identity:
            names = re.findall(r"^name=(.+)$", identity.read_text(encoding="utf-8"), re.M)
            if len(names) != 1 or not NAME.fullmatch(names[0]):
                raise InstallError(f"Cannot confirm the existing developer name in {identity}", exit_code=3)
            settings = dict(settings, developer=names[0])
    needs_git = args.command == "init" and not has_project_git(target)
    stage = make_stage(work, "project")
    cli = trellis_cli(stage, settings["trellis_version"])
    skill_count, preserved = stage_skills(plan, work, settings)
    active, added, files, dirs, bootstrap = initialize_trellis(
        plan, stage, cli, settings["trellis_agents"], existing, settings["developer"])
    init = args.command == "init"
    flags = set(settings["trellis_agents"]) if init else added
    shared = bool(flags & SHARED_TRELLIS) and (init or active.isdisjoint(SHARED_TRELLIS))
    repo, revision, entries = ROOT, "existing paths preserved", []
    if init or shared or flags.intersection(OVERLAY_ROOTS):
        repo, revision = overlay_source(settings, work)
        manifest = overlay.read_manifest(repo)
        if revision == "bundled":
            checksums = [overlay.sha256(repo / overlay.MANIFEST_NAME),
                         *(overlay.sha256(entry["source_path"]) for entry in manifest)]
            revision += "@sha256:" + hashlib.sha256("\n".join(checksums).encode("ascii")).hexdigest()
        entries = manifest_selection(manifest, flags, init, shared)
    personal = False
    if any(entry["destination"] == FALLBACK_SKILL for entry in entries):
        personal = FALLBACK_SKILL in plan.changes or regular(plan, FALLBACK_SKILL) is not None
    handled, skipped = stage_overlay(plan, stage, repo, entries, args, personal)
    native_files(plan, stage, files, dirs, handled, skipped, existing)
    stage_ignore(plan, stage, add_defaults=init)
    verify_ignores(target, stage)
    verify_flags = flags
    if not init:
        verify_additions(plan, settings, active, added)
        verify_flags = added | {flag for flag, platform in TRELLIS.items() if platform.id in active}
    verify_project(plan, stage, cli, verify_flags, active, added)
    verify_context(plan, stage, cli, fresh=not existing)
    git_dir = stage / ".git" if needs_git else None
    backup = None if args.dry_run else plan.apply(git_dir)
    report(args, plan, settings, entries, revision, active, added, handled, skipped, bootstrap,
           skill_count, preserved, git_dir, backup, fresh=not existing)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(sys.argv[1:] if argv is None else argv)
        settings = configuration(args)
        target = args.project.resolve(strict=True)
        if not target.is_dir() or target in (Path.home().resolve(), target.parent):
            raise InstallError(f"Choose an existing research project directory: {target}")
        for executable in ("git", "node", "npx"):
            if not shutil.which(executable):
                raise InstallError(f"Missing dependency: {executable}")
        check_node(settings)
        with project_lock(target), tempfile.TemporaryDirectory(prefix="research-setup-") as temp:
            setup(args, settings, target, Path(temp))
        return 0
    except InstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 4
    except KeyboardInterrupt:
        print("Setup interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
