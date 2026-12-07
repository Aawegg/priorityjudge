"""Collect a repository's text files into a line-numbered context the LLM can cite.

Only git-tracked files are read (falls back to a filesystem walk for non-git
directories), so `.env`, build output and other ignored files never reach the
model. Files are packed in priority order until the character budget is spent;
everything else is still listed in the tree so the reviewer knows it exists.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CHAR_BUDGET = 400_000
MAX_FILE_BYTES = 120_000

SKIP_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
    "Gemfile.lock",
    "composer.lock",
    "go.sum",
    ".DS_Store",
}
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".tar",
    ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mov", ".mp3", ".wav", ".so", ".dylib",
    ".dll", ".exe", ".bin", ".pyc", ".class", ".jar", ".min.js", ".map", ".lock",
}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next",
             ".pytest_cache", ".ruff_cache", ".mypy_cache", ".priorityjudge", "target"}
SECRET_NAMES = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|id_rsa.*|credentials.*\.json)$")


@dataclass
class RepoFile:
    path: str  # posix path relative to repo root
    text: str

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines()


@dataclass
class RepoContext:
    root: Path
    files: dict[str, RepoFile] = field(default_factory=dict)  # included in the prompt
    omitted: list[str] = field(default_factory=list)  # tracked but over budget / too big
    head: str | None = None

    def tree(self) -> str:
        included = [f"  {p}" for p in sorted(self.files)]
        skipped = [f"  {p}  (not shown)" for p in sorted(self.omitted)]
        return "\n".join(included + skipped)

    def numbered(self) -> str:
        """Every included file, each line prefixed with its 1-indexed number."""
        blocks = []
        for path in sorted(self.files):
            body = "\n".join(f"{i + 1:5d}| {ln}" for i, ln in enumerate(self.files[path].lines))
            blocks.append(f"===== FILE: {path} =====\n{body}")
        return "\n\n".join(blocks)


def _git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return out.stdout


def is_git_repo(root: Path) -> bool:
    return (_git(root, "rev-parse", "--is-inside-work-tree") or "").strip() == "true"


def _candidate_paths(root: Path) -> list[str]:
    listed = _git(root, "ls-files", "-z")
    if listed is not None:
        return [p for p in listed.split("\0") if p]
    out = []
    for p in root.rglob("*"):
        if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            out.append(p.relative_to(root).as_posix())
    return out


def _skippable(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    if name in SKIP_NAMES or SECRET_NAMES.search(rel):
        return True
    if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
        return True
    return any(name.endswith(s) for s in SKIP_SUFFIXES)


def _rank(rel: str) -> tuple[int, int, str]:
    """Docs and config first, then source, then tests; shallow before deep."""
    lower = rel.lower()
    name = lower.rsplit("/", 1)[-1]
    if name.startswith("readme") or name in {"pyproject.toml", "package.json", "cargo.toml",
                                             "go.mod", "agents.md", "claude.md"}:
        tier = 0
    elif "test" in lower or "spec" in lower:
        tier = 2
    elif lower.endswith((".md", ".rst", ".txt")):
        tier = 3
    else:
        tier = 1
    return (tier, rel.count("/"), rel)


def read_text_file(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if len(raw) > MAX_FILE_BYTES or b"\0" in raw[:8192]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def collect(root: Path, char_budget: int = DEFAULT_CHAR_BUDGET) -> RepoContext:
    root = root.resolve()
    ctx = RepoContext(root=root)
    head = _git(root, "rev-parse", "HEAD")
    ctx.head = head.strip() if head else None
    spent = 0
    for rel in sorted(_candidate_paths(root), key=_rank):
        if _skippable(rel):
            continue
        text = read_text_file(root / rel)
        if text is None:
            ctx.omitted.append(rel)
            continue
        if spent + len(text) > char_budget:
            ctx.omitted.append(rel)
            continue
        ctx.files[rel] = RepoFile(rel, text)
        spent += len(text)
    return ctx


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_quote(
    files: dict[str, RepoFile], path: str, line_start: int, line_end: int, quote: str
) -> tuple[bool, str]:
    """Deterministic check that `quote` appears in `path` within the cited lines."""
    f = files.get(path)
    if f is None:
        return False, "file not in reviewed context"
    lines = f.lines
    if line_start < 1 or line_end < line_start or line_end > len(lines):
        return False, f"line range {line_start}-{line_end} invalid for {len(lines)}-line file"
    window = "\n".join(lines[line_start - 1 : line_end])
    needle = _normalize(quote)
    if not needle:
        return False, "empty quote"
    if needle in _normalize(window):
        return True, "ok"
    if needle in _normalize(f.text):
        return False, "quote in file but outside cited lines"
    return False, "quote not found in file"
