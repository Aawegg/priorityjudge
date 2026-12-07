"""Isolated git worktrees for fixer agents.

Each fixer works in its own worktree on its own branch, so parallel fixers can
never step on each other or on the owner's checkout. Git operations that touch
shared repository state (worktree add/remove, commit, branch delete) are
serialized behind one lock; test runs and LLM calls are not.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

_GIT_LOCK = threading.Lock()
TEST_OUTPUT_TAIL = 6000


class FileEdit(BaseModel):
    path: str = Field(description="Repo-relative posix path")
    old_text: str = Field(
        description="Exact text to replace; must occur exactly once in the file. "
        "Empty string means create a new file whose content is new_text."
    )
    new_text: str


class EditError(ValueError):
    pass


@dataclass
class TestResult:
    command: str
    exit_code: int
    output_tail: str
    timed_out: bool = False

    @property
    def passed(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check)


class Worktree:
    def __init__(self, repo: Path, branch: str, base: str = "HEAD"):
        self.repo = repo
        self.branch = branch
        self.base = base
        self.path = Path(tempfile.mkdtemp(prefix="pj-wt-")) / "wt"

    def __enter__(self) -> Worktree:
        with _GIT_LOCK:
            git(self.repo, "worktree", "add", "-q", "-b", self.branch, str(self.path), self.base)
        return self

    def __exit__(self, *exc: object) -> None:
        self.remove()

    def reset(self) -> None:
        """Throw away uncommitted edits so a retry starts from the base commit."""
        git(self.path, "reset", "-q", "--hard")
        git(self.path, "clean", "-qfd")

    def diff(self) -> str:
        git(self.path, "add", "-A")
        return git(self.path, "diff", "--cached", "--no-color").stdout

    def commit(self, message: str) -> str:
        git(self.path, "add", "-A")
        with _GIT_LOCK:
            res = git(self.path, "commit", "-q", "-m", message, check=False)
            if res.returncode != 0 and "user.email" in (res.stderr + res.stdout):
                git(
                    self.path,
                    "-c", "user.name=priorityjudge",
                    "-c", "user.email=priorityjudge@localhost",
                    "commit", "-q", "-m", message,
                )
            elif res.returncode != 0:
                raise RuntimeError(f"git commit failed: {res.stderr.strip()}")
        return git(self.path, "rev-parse", "HEAD").stdout.strip()

    def remove(self, delete_branch: bool = False) -> None:
        with _GIT_LOCK:
            git(self.repo, "worktree", "remove", "--force", str(self.path), check=False)
            if delete_branch:
                git(self.repo, "branch", "-D", self.branch, check=False)
        shutil.rmtree(self.path.parent, ignore_errors=True)


def _safe_target(root: Path, rel: str) -> Path:
    target = (root / rel).resolve()
    root = root.resolve()
    if root != target and root not in target.parents:
        raise EditError(f"path escapes the repository: {rel}")
    if ".git" in Path(rel).parts:
        raise EditError(f"refusing to edit git internals: {rel}")
    return target


def apply_edits(root: Path, edits: list[FileEdit]) -> list[str]:
    """Apply search/replace edits. All-or-nothing: validates every edit before writing."""
    staged: dict[Path, str] = {}
    for e in edits:
        target = _safe_target(root, e.path)
        if e.old_text == "":
            if target.exists() or target in staged:
                raise EditError(f"create requested but file exists: {e.path}")
            staged[target] = e.new_text
            continue
        if target in staged:
            current = staged[target]
        elif target.is_file():
            current = target.read_text(encoding="utf-8")
        else:
            raise EditError(f"file not found: {e.path}")
        count = current.count(e.old_text)
        if count != 1:
            raise EditError(f"old_text must match exactly once in {e.path}, matched {count} times")
        staged[target] = current.replace(e.old_text, e.new_text, 1)
    for target, text in staged.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return sorted({e.path for e in edits})


def run_tests(cwd: Path, command: str, timeout: int = 900) -> TestResult:
    try:
        res = subprocess.run(
            command, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") + (exc.stderr or "")
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return TestResult(command, -1, out[-TEST_OUTPUT_TAIL:], timed_out=True)
    out = res.stdout + res.stderr
    return TestResult(command, res.returncode, out[-TEST_OUTPUT_TAIL:])
