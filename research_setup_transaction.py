"""Preflight and apply individual paths from a verified setup staging directory."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
import fcntl
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile

from install import BACKUP_DIR_NAME, InstallError, reject_symlink_components, sha256


@dataclass(frozen=True)
class FileState:
    kind: str
    value: str
    mode: int

    def same_content(self, other: FileState) -> bool:
        return (self.kind, self.value) == (other.kind, other.value)

    def describe(self) -> str:
        return f"SHA-256 {self.value}" if self.kind == "file" else f"symlink to {self.value!r}"


def file_state(path: Path) -> FileState | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode):
        return FileState("link", os.readlink(path), 0)
    if not stat.S_ISREG(info.st_mode):
        raise InstallError(f"Expected a regular file at {path}", exit_code=3)
    return FileState("file", sha256(path), stat.S_IMODE(info.st_mode))


def tree(root: Path):
    """Yield descendants without following symlinks."""
    for path in sorted(root.iterdir()):
        yield path
        if not path.is_symlink() and path.is_dir():
            yield from tree(path)


def copy_path(source: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        dest.symlink_to(os.readlink(source))
    else:
        shutil.copy2(source, dest)


@contextmanager
def project_lock(target: Path):
    fd = os.open(target, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise InstallError(f"Another research-setup invocation holds the lock for {target}") from exc
        yield
    finally:
        os.close(fd)


class Plan:
    def __init__(self, target: Path):
        self.target = target
        self.observed: dict[Path, FileState | None] = {}
        self.directories: set[Path] = set()
        self.changes: dict[Path, tuple[Path, FileState]] = {}

    def path(self, rel: Path) -> Path:
        reject_symlink_components(self.target, rel.parent, "project parent")
        parent = self.target / rel.parent
        if parent.exists() and not parent.is_dir():
            raise InstallError(f"Expected a directory at {parent}", exit_code=3)
        return self.target / rel

    def observe(self, rel: Path) -> FileState | None:
        if rel not in self.observed:
            self.observed[rel] = file_state(self.path(rel))
        return self.observed[rel]

    def directory(self, rel: Path) -> Path:
        path = reject_symlink_components(self.target, rel, "project directory")
        if path.exists() and not path.is_dir():
            raise InstallError(f"Expected a directory at {path}", exit_code=3)
        return path

    def require_directory(self, rel: Path) -> None:
        self.directory(rel)
        self.directories.update(parent for parent in (rel, *rel.parents) if parent != Path("."))

    def put(self, rel: Path, source: Path, *, replace: bool = False, executable: bool = False) -> None:
        after = file_state(source)
        if after is None:
            raise InstallError(f"Missing staged file {source}")
        if rel in self.changes:
            raise InstallError(f"Two setup steps would install {rel}", exit_code=3)
        before = self.observe(rel)
        if before is not None:
            if before.same_content(after) and (not executable or (before.mode ^ after.mode) & 0o111 == 0):
                return
            if not replace:
                raise InstallError(
                    f"Conflict at {self.target / rel}\n"
                    f"  project: {before.describe()}\n  staged:  {after.describe()}\n"
                    "Review the existing file and the source before reconciling the conflict.",
                    exit_code=3,
                )
        self.require_directory(rel.parent)
        self.changes[rel] = (source, after)

    def missing_directories(self) -> list[Path]:
        return sorted((rel for rel in self.directories if not self.directory(rel).exists()),
                      key=lambda rel: (len(rel.parts), rel))

    def recheck(self, rel: Path, expected: FileState | None) -> None:
        if file_state(self.path(rel)) != expected:
            raise InstallError(f"{self.target / rel} changed during setup. Review it and retry.", exit_code=3)

    def apply(self, git_dir: Path | None) -> Path | None:
        for rel, expected in self.observed.items():
            self.recheck(rel, expected)
        directories = self.missing_directories()
        if not self.changes and not directories and git_dir is None:
            return None

        root = self.directory(Path(BACKUP_DIR_NAME))
        new_root = not root.exists()
        root.mkdir(mode=0o700, exist_ok=True)
        self.directory(Path(BACKUP_DIR_NAME))
        backup = Path(tempfile.mkdtemp(prefix="setup-", dir=root))
        originals = backup / "original"
        prepared = backup / "staged"
        attempted: list[Path] = []
        created: list[Path] = []
        git_installed = False
        staged_git = prepared / ".git"
        git_after = None
        try:
            for rel, (source, after) in sorted(self.changes.items()):
                before = self.observed[rel]
                self.recheck(rel, before)
                if before is not None:
                    copy_path(self.target / rel, originals / rel)
                    if file_state(originals / rel) != before:
                        raise InstallError(f"Could not snapshot {rel}. Review it and retry.", exit_code=3)
                copy_path(source, prepared / rel)
                if file_state(prepared / rel) != after:
                    raise InstallError(f"Staged file changed during setup: {rel}", exit_code=3)
            if git_dir is not None:
                shutil.copytree(git_dir, staged_git)
                git_after = self.git_state(staged_git)

            receipt = {
                "state": "pending",
                "new_git": git_dir is not None,
                "new_directories": [str(rel) for rel in directories],
                "files": {
                    str(rel): {
                        "before": asdict(self.observed[rel]) if self.observed[rel] is not None else None,
                        "after": asdict(after),
                    } for rel, (_, after) in sorted(self.changes.items())
                },
            }
            if git_after is not None:
                receipt["git_after"] = {str(rel): asdict(state) if state is not None else None
                                        for rel, state in git_after.items()}
            self.write_receipt(backup, receipt)

            for rel in directories:
                path = self.directory(rel)
                path.mkdir()
                created.append(rel)
            for rel, (_, after) in sorted(self.changes.items()):
                before = self.observed[rel]
                self.recheck(rel, before)
                dest = self.target / rel
                attempted.append(rel)
                if before is not None:
                    os.replace(prepared / rel, dest)
                elif after.kind == "link":
                    dest.symlink_to(after.value)
                else:
                    os.link(prepared / rel, dest)
            for rel in attempted:
                self.recheck(rel, self.changes[rel][1])
            if git_dir is not None:
                dest = self.target / ".git"
                if os.path.lexists(dest):
                    raise InstallError(f"{dest} appeared during setup. Review it and retry.", exit_code=3)
                staged_git.rename(dest)
                git_installed = True
            receipt["state"] = "complete"
            self.write_receipt(backup, receipt)
        except BaseException as exc:
            failures = []
            if git_installed:
                try:
                    dest = self.directory(Path(".git"))
                    if self.git_state(dest) != git_after:
                        raise InstallError(f"{dest} changed after initialization")
                    dest.rename(staged_git)
                except (OSError, InstallError) as recovery:
                    failures.append(str(recovery))
            for rel in reversed(attempted):
                try:
                    dest = self.path(rel)
                    before = self.observed[rel]
                    if file_state(dest) == before:
                        continue
                    self.recheck(rel, self.changes[rel][1])
                    if before is None:
                        dest.unlink()
                    else:
                        original = originals / rel
                        if file_state(original) != before:
                            raise InstallError(f"Backup fingerprint no longer matches for {rel}")
                        os.replace(original, dest)
                except (OSError, InstallError) as recovery:
                    failures.append(str(recovery))
            for rel in reversed(created):
                try:
                    self.directory(rel).rmdir()
                except (OSError, InstallError) as recovery:
                    failures.append(str(recovery))
            if failures:
                raise InstallError(
                    f"Setup failed ({exc}). Automatic rollback was incomplete ({', '.join(failures)}). "
                    f"Review the recovery receipt and originals in {backup}."
                ) from exc
            shutil.rmtree(backup)
            if new_root and not any(root.iterdir()):
                root.rmdir()
            raise
        shutil.rmtree(prepared, ignore_errors=True)
        return backup

    @staticmethod
    def write_receipt(backup: Path, receipt: dict) -> None:
        pending = backup / "receipt.tmp"
        pending.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        pending.replace(backup / "receipt.json")

    @staticmethod
    def git_state(root: Path) -> dict:
        return {p.relative_to(root): None if p.is_dir() and not p.is_symlink() else file_state(p)
                for p in tree(root)}
