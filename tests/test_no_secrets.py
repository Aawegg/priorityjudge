"""Repo-wide guard against accidentally-committed secrets.

Runs without an API key. Scans tracked text files for common secret patterns.
Add new patterns here as needed.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# (name, regex). Keep regexes specific enough that .env.example does not trigger them.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Anthropic key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI key", re.compile(r"sk-[A-Za-z0-9]{32,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("Generic AWS key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

EXCLUDE_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
TEXT_SUFFIXES = {".py", ".md", ".mdc", ".toml", ".yml", ".yaml", ".json", ".txt", ".env", ".cfg", ".ini"}


def _iter_text_files() -> list[Path]:
    out: list[Path] = []
    for p in REPO_ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(part in EXCLUDE_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in TEXT_SUFFIXES and p.name not in {".gitignore", ".cursorrules"}:
            continue
        out.append(p)
    return out


def test_no_obvious_secrets_in_repo():
    failures: list[str] = []
    for path in _iter_text_files():
        if path.name == "test_no_secrets.py":
            continue  # patterns themselves live here
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pattern in PATTERNS:
            if pattern.search(content):
                failures.append(f"{path.relative_to(REPO_ROOT)}: matched {label}")
    assert not failures, "Possible secrets found:\n  " + "\n  ".join(failures)


def test_env_file_is_gitignored():
    """The safety property we actually want: `.env` must be in `.gitignore`.

    We deliberately do NOT scan `.env` content — a developer's local `.env`
    should contain a real key for the app to work, and echoing that key in a
    test failure (which can land in CI logs) would be a security own-goal.
    """
    gitignore = REPO_ROOT / ".gitignore"
    assert gitignore.is_file(), ".gitignore must exist"
    lines = {line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()}
    assert ".env" in lines, "'.env' must be listed in .gitignore"


def test_env_example_is_present_and_keyless():
    """`.env.example` is the only env file we ship, and it must contain no key."""
    example = REPO_ROOT / ".env.example"
    assert example.is_file(), ".env.example must exist for users to copy"
    content = example.read_text(encoding="utf-8")
    for _label, pattern in PATTERNS:
        if pattern.search(content):
            import pytest
            pytest.fail(".env.example must not contain any real-looking secret")
