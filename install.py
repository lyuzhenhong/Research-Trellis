#!/usr/bin/env python3
"""Install the allowlisted Research-Trellis overlay into a Trellis project."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


SUPPORTED_TRELLIS_VERSION = "0.6.17"
MANIFEST_NAME = "install-manifest.json"
BACKUP_DIR_NAME = ".research-trellis-backups"
ALLOWED_SOURCE_ROOTS = ("overlay/", "specs/research/core/")
AGENTS_START = b"<!-- RESEARCH-TRELLIS:START -->"
AGENTS_END = b"<!-- RESEARCH-TRELLIS:END -->"
TRELLIS_AGENTS_START = b"<!-- TRELLIS:START -->"
TRELLIS_AGENTS_END = b"<!-- TRELLIS:END -->"
PROTECTED_TARGETS = {
    ".trellis/config.yaml", ".trellis/.version", ".trellis/.developer",
    ".trellis/.runtime", ".trellis/.template-hashes.json",
}
PROTECTED_PREFIXES = (".trellis/tasks/", ".trellis/workspace/")


class InstallError(Exception):
    def __init__(self, message: str, exit_code: int = 2) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_relative(value: object, label: str) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise InstallError(f"Invalid {label} path in {MANIFEST_NAME}: {value!r}")
    path = Path(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise InstallError(f"Unsafe {label} path in {MANIFEST_NAME}: {value!r}")
    return path


def reject_symlink_components(root: Path, relative: Path, label: str) -> Path:
    current = root
    for index, part in enumerate(relative.parts):
        current = current / part
        if current.is_symlink():
            raise InstallError(f"Refusing symlink in {label} path: {current}")
        if index < len(relative.parts) - 1 and current.exists() and not current.is_dir():
            raise InstallError(f"Non-directory component in {label} path: {current}")
    return current


def read_manifest(repo_root: Path) -> list[dict[str, object]]:
    manifest_path = repo_root / MANIFEST_NAME
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise InstallError(f"Missing regular manifest file: {manifest_path}")
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallError(f"Cannot read {MANIFEST_NAME}: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("trellis_version") != SUPPORTED_TRELLIS_VERSION:
        raise InstallError(
            f"{MANIFEST_NAME} must declare trellis_version {SUPPORTED_TRELLIS_VERSION}"
        )
    entries = raw.get("files")
    if not isinstance(entries, list) or not entries:
        raise InstallError(f"{MANIFEST_NAME} must contain a non-empty files list")

    result: list[dict[str, object]] = []
    seen_destinations: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise InstallError(f"Invalid file entry in {MANIFEST_NAME}: {entry!r}")
        source = safe_relative(entry.get("source"), "source")
        destination = safe_relative(entry.get("destination"), "destination")
        source_string = source.as_posix()
        if not any(source_string.startswith(prefix) for prefix in ALLOWED_SOURCE_ROOTS):
            raise InstallError(f"Source is outside approved template roots: {source_string}")
        dest_string = destination.as_posix()
        if dest_string in PROTECTED_TARGETS or any(
                dest_string.startswith(prefix) for prefix in PROTECTED_PREFIXES):
            raise InstallError(f"The installer must not modify protected project state: {dest_string}")
        mode = entry.get("mode", "copy")
        if mode not in ("copy", "append-agents-block"):
            raise InstallError(f"Unsupported install mode for {destination.as_posix()}: {mode!r}")
        if destination.as_posix() == "AGENTS.md":
            if mode != "append-agents-block":
                raise InstallError("AGENTS.md may only be updated via append-agents-block mode")
        elif "AGENTS.md" in destination.parts:
            raise InstallError("The installer must not replace a managed AGENTS.md file")
        if mode == "append-agents-block" and destination.as_posix() != "AGENTS.md":
            raise InstallError("append-agents-block mode is restricted to project-root AGENTS.md")
        source_path = reject_symlink_components(repo_root, source, "template source")
        if not source_path.is_file():
            raise InstallError(f"Manifest source is not a regular file: {source_path}")

        baseline_hash = entry.get("upstream_sha256")
        if baseline_hash is not None:
            if (not isinstance(baseline_hash, str) or len(baseline_hash) != 64
                    or any(c not in "0123456789abcdef" for c in baseline_hash)):
                raise InstallError(f"Invalid upstream_sha256 for {destination.as_posix()}")
        if dest_string in seen_destinations:
            raise InstallError(f"Duplicate destination in {MANIFEST_NAME}: {dest_string}")
        seen_destinations.add(dest_string)
        if mode == "append-agents-block" and baseline_hash is not None:
            raise InstallError("upstream_sha256 is not supported for an appended AGENTS block")
        result.append({
            "source": source,
            "destination": destination,
            "upstream_sha256": baseline_hash,
            "source_path": source_path,
            "mode": mode,
        })
    return result


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=("Install the explicitly allowlisted Research-Trellis files into "
                     "an already initialized Trellis project."),
        epilog=("Only Trellis 0.6.17 is supported. Existing non-identical files are "
                "refused unless they match the manifest's pinned upstream hash or "
                "their exact destination is explicitly named by --replace."),
    )
    parser.add_argument("--dry-run", action="store_true", help="show planned changes without writing")
    parser.add_argument(
        "--replace", action="append", default=[], metavar="DEST_PATH",
        help="explicitly reviewed, path-scoped replacement of one allowlisted conflict (repeatable)",
    )
    parser.add_argument(
        "--skip", action="append", default=[], metavar="DEST_PATH",
        help="skip one allowlisted copy destination (repeatable)",
    )
    parser.add_argument("target", type=Path, help="existing Trellis project directory")
    return parser.parse_args(argv)


def check_target(target_arg: Path) -> Path:
    if not target_arg.exists() or not target_arg.is_dir():
        raise InstallError(f"Target directory does not exist or is not a directory: {target_arg}")
    target = target_arg.resolve(strict=True)
    trellis_dir = target / ".trellis"
    if not trellis_dir.is_dir() or trellis_dir.is_symlink():
        raise InstallError(f"Target is not initialized by Trellis (.trellis missing): {target}")
    version_file = trellis_dir / ".version"
    if version_file.is_symlink() or not version_file.is_file():
        raise InstallError(f"Target is missing a regular .trellis/.version file: {version_file}")
    version = version_file.read_text(encoding="utf-8").strip()
    if version != SUPPORTED_TRELLIS_VERSION:
        raise InstallError(
            f"Unsupported Trellis version {version!r}; this installer supports only "
            f"{SUPPORTED_TRELLIS_VERSION}. No files were changed."
        )
    config_file = trellis_dir / "config.yaml"
    context_file = trellis_dir / "scripts" / "get_context.py"
    if config_file.is_symlink() or not config_file.is_file():
        raise InstallError(f"Target is missing the official Trellis config: {config_file}")
    if context_file.is_symlink() or not context_file.is_file():
        raise InstallError(f"Target is missing the official Trellis context script: {context_file}")
    return target


def agents_payload(source_path: Path) -> bytes:
    body = source_path.read_bytes()
    if AGENTS_START in body or AGENTS_END in body:
        raise InstallError("AGENTS convention source must not contain installer markers")
    if body and not body.endswith(b"\n"):
        body += b"\n"
    return AGENTS_START + b"\n" + body + AGENTS_END + b"\n"


def validate_copy_paths(values: list[str], entries: list[dict[str, object]], option: str) -> set[str]:
    allowed = {entry["destination"].as_posix() for entry in entries
               if isinstance(entry.get("destination"), Path)
               and entry.get("mode") != "append-agents-block"}
    selected: set[str] = set()
    for value in values:
        path = safe_relative(value, "copy destination")
        normalized = path.as_posix()
        if normalized not in allowed:
            raise InstallError(f"{option} path is not an allowlisted copy destination: {normalized}")
        selected.add(normalized)
    return selected


def preflight(target: Path, repo_root: Path, entries: list[dict[str, object]],
              replace_paths: set[str]) -> list[dict[str, object]]:
    actions: list[dict[str, object]] = []
    backup_root = target / BACKUP_DIR_NAME
    if backup_root.is_symlink():
        raise InstallError(f"Refusing symlink backup location: {backup_root}")

    for entry in entries:
        destination = entry["destination"]
        source_path = entry["source_path"]
        assert isinstance(destination, Path) and isinstance(source_path, Path)
        dest_path = reject_symlink_components(target, destination, "target")
        if entry["mode"] == "append-agents-block":
            proposed = agents_payload(source_path)
            if not dest_path.exists():
                actions.append({**entry, "target_path": dest_path, "payload": proposed,
                                "backup_existing": False, "action": "append-agents-block"})
                continue
            if not dest_path.is_file():
                raise InstallError(f"Target path exists but is not a regular file: {dest_path}")
            original = dest_path.read_bytes()
            trellis_start_count = original.count(TRELLIS_AGENTS_START)
            trellis_end_count = original.count(TRELLIS_AGENTS_END)
            if trellis_start_count != trellis_end_count or trellis_start_count > 1:
                raise InstallError(
                    "AGENTS.md has malformed or duplicate TRELLIS managed markers; "
                    "repair it before installation. No files were changed.", exit_code=3)
            if trellis_start_count == 1:
                trellis_start = original.index(TRELLIS_AGENTS_START)
                trellis_end = original.index(TRELLIS_AGENTS_END)
                if trellis_end < trellis_start:
                    raise InstallError(
                        "AGENTS.md has reversed TRELLIS managed markers; repair it before "
                        "installation. No files were changed.", exit_code=3)
            count_start = original.count(AGENTS_START)
            count_end = original.count(AGENTS_END)
            if count_start == 1 and count_end == 1:
                start_index = original.index(AGENTS_START)
                end_index = original.index(AGENTS_END)
                if end_index < start_index:
                    raise InstallError("AGENTS.md has reversed RESEARCH-TRELLIS markers.", exit_code=3)
                if (trellis_start_count == 1 and start_index < trellis_end + len(TRELLIS_AGENTS_END)
                        and trellis_start < end_index + len(AGENTS_END)):
                    raise InstallError(
                        "The RESEARCH-TRELLIS and TRELLIS blocks overlap; "
                        "separate the blocks manually. No files were changed.", exit_code=3)
                existing_block = original[start_index:end_index + len(AGENTS_END)] + b"\n"
                if existing_block == proposed:
                    actions.append({**entry, "target_path": dest_path, "payload": proposed,
                                    "backup_existing": False, "action": "skip-identical"})
                    continue
                raise InstallError(
                    "The existing RESEARCH-TRELLIS AGENTS block is edited; review and reconcile "
                    "it manually before reinstalling. No files were changed.", exit_code=3)
            if count_start or count_end:
                raise InstallError(
                    "AGENTS.md contains partial or duplicate RESEARCH-TRELLIS markers; "
                    "manual repair is required. No files were changed.", exit_code=3)
            separator = b"" if not original else (b"" if original.endswith(b"\n") else b"\n")
            payload = original + separator + (b"\n" if original else b"") + proposed
            actions.append({**entry, "target_path": dest_path, "payload": payload,
                            "backup_existing": True, "action": "append-agents-block"})
            continue
        expected = sha256(source_path)
        if not dest_path.exists():
            actions.append({**entry, "target_path": dest_path, "source_sha256": expected,
                            "action": "install"})
            continue
        if not dest_path.is_file():
            raise InstallError(f"Target path exists but is not a regular file: {dest_path}")
        actual = sha256(dest_path)
        if actual == expected:
            actions.append({**entry, "target_path": dest_path, "source_sha256": expected,
                            "action": "skip-identical"})
            continue
        pinned = entry["upstream_sha256"]
        if pinned is not None and actual == pinned:
            actions.append({**entry, "target_path": dest_path, "source_sha256": expected,
                            "action": "replace-known-upstream"})
            continue
        if destination.as_posix() in replace_paths:
            actions.append({**entry, "target_path": dest_path, "source_sha256": expected,
                            "action": "replace-reviewed-conflict"})
            continue
        raise InstallError(
            f"Conflict at {dest_path}: existing SHA-256 {actual} differs from the "
            f"template {expected}. No files were changed. Review both files, then "
            "rerun with --replace <destination> only after reviewing the conflict.",
            exit_code=3,
        )
    return actions


def perform_install(target: Path, actions: list[dict[str, object]], dry_run: bool) -> None:
    changes = [a for a in actions if a["action"] in (
        "install", "replace-known-upstream", "replace-reviewed-conflict", "append-agents-block")]
    if dry_run:
        return
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_root = target / BACKUP_DIR_NAME / timestamp
    if any(a.get("backup_existing", a["action"] != "install") for a in changes):
        if backup_root.exists():
            raise InstallError(f"Backup destination already exists; refusing to reuse: {backup_root}")
        backup_root.mkdir(parents=True, exist_ok=False)

    for action in actions:
        kind = action["action"]
        if kind == "skip-identical":
            print(f"UNCHANGED {action['destination']}")
            continue
        destination = action["destination"]
        source_path = action["source_path"]
        target_path = action["target_path"]
        assert isinstance(destination, Path)
        assert isinstance(source_path, Path) and isinstance(target_path, Path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        # Re-check after parent creation so a concurrently inserted symlink cannot redirect writes.
        reject_symlink_components(target, destination, "target")
        if action.get("backup_existing", kind != "install"):
            backup_path = backup_root / destination
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target_path, backup_path)
            print(f"BACKUP {destination} -> {backup_path.relative_to(target)}")
        fd, temp_name = tempfile.mkstemp(prefix=".research-trellis-", dir=target_path.parent)
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            if kind == "append-agents-block":
                temp_path.write_bytes(action["payload"])
                shutil.copystat(target_path, temp_path, follow_symlinks=False) if target_path.exists() else None
            else:
                shutil.copy2(source_path, temp_path)
            os.replace(temp_path, target_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()
        print(f"{kind.upper()} {action['source']} -> {destination}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    script_path = Path(__file__).resolve(strict=True)
    repo_root = script_path.parent
    try:
        target = check_target(args.target)
        entries = read_manifest(repo_root)
        # The standalone Overlay installer must not create a Kiro platform in
        # projects initialized without --kiro. research-setup performs its own
        # exact platform selection; this filter is only for install.sh.
        if not (target / ".kiro/agents/trellis.json").is_file():
            entries = [entry for entry in entries
                       if ".kiro" not in entry["destination"].parts[:1]]
        # Antigravity-native agents/hooks are an opt-in overlay. The upstream
        # .agent/workflows/start.md is created by trellis init --antigravity.
        # Shared .agents/skills remain usable by other clients regardless.
        if not (target / ".agent/workflows/start.md").is_file():
            entries = [entry for entry in entries
                       if not (entry["destination"].as_posix().startswith(".agents/agents/")
                               or entry["destination"].as_posix() == ".agents/hooks.json"
                               or entry["destination"].as_posix().startswith(".agents/hooks/"))]
        replace_paths = validate_copy_paths(args.replace, entries, "--replace")
        skip_paths = validate_copy_paths(args.skip, entries, "--skip")
        if replace_paths & skip_paths:
            raise InstallError("A destination cannot use both --replace and --skip.")
        entries = [entry for entry in entries if entry["destination"].as_posix() not in skip_paths]
        actions = preflight(target, repo_root, entries, replace_paths)
        if args.dry_run:
            print(f"DRY RUN: target {target} (Trellis {SUPPORTED_TRELLIS_VERSION})")
        else:
            print(f"Installing Research-Trellis into {target} (Trellis {SUPPORTED_TRELLIS_VERSION})")
        for action in actions:
            print(f"{action['action'].upper():26} {action['destination']}")
        perform_install(target, actions, args.dry_run)
        if args.dry_run:
            print("Dry run complete; no files or directories were created.")
        else:
            print("Research-Trellis installation complete.")
        return 0
    except InstallError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"ERROR: filesystem operation failed: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
