"""Fixer and reviewer agents.

A fixer sees one finding plus the files it touches and returns search/replace
edits. Reviewers never see the fixer's reasoning, only the finding, the diff,
and the test result: they judge the work, not the story about the work. Each
reviewer gets one lens so their verdicts are independent rather than echoes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from priorityjudge.llm import Session, complete_json, render
from priorityjudge.repo.context import read_text_file
from priorityjudge.repo.review import Finding
from priorityjudge.repo.workspace import FileEdit, TestResult

Lens = Literal["correctness", "scope"]
LENSES: tuple[Lens, ...] = ("correctness", "scope")
LENS_BRIEFS: dict[str, str] = {
    "correctness": (
        "Does the change actually resolve the finding? Look for logic errors, unhandled "
        "edge cases, broken call sites, wrong types, and missing or weak tests for the fix."
    ),
    "scope": (
        "Is the change minimal and safe to merge? Look for edits unrelated to the finding, "
        "behaviour changes nobody asked for, removed functionality, new dependencies, "
        "secrets, or anything that makes the codebase harder to maintain."
    ),
}
FIXER_FILE_BUDGET = 120_000


class FixProposal(BaseModel):
    can_fix: bool = Field(description="False if the finding cannot be fixed safely from code alone")
    blocker: str = Field(default="", description="Why not, when can_fix is false")
    summary: str = Field(description="One paragraph: what the change does and why it resolves the finding")
    edits: list[FileEdit] = Field(default_factory=list)
    test_notes: str = Field(default="", description="Tests added or how the fix was made verifiable")


class FixReview(BaseModel):
    lens: Lens
    verdict: Literal["approve", "request_changes", "reject"]
    resolves_finding: bool
    summary: str = Field(description="<= 300 chars")
    comments: list[str] = Field(
        default_factory=list,
        description="Specific, actionable problems with file and line where possible",
    )


def _related_paths(finding: Finding, worktree: Path) -> list[str]:
    paths: list[str] = []
    for e in finding.evidence:
        if e.path not in paths:
            paths.append(e.path)
    # Pull in obvious test companions so the fixer can extend them.
    for p in list(paths):
        stem = Path(p).stem
        for cand in worktree.rglob(f"test_{stem}.*"):
            rel = cand.relative_to(worktree).as_posix()
            if rel not in paths and ".git" not in cand.parts:
                paths.append(rel)
    return paths


def _files_block(worktree: Path, paths: list[str]) -> str:
    blocks, spent = [], 0
    for rel in paths:
        text = read_text_file(worktree / rel)
        if text is None or spent + len(text) > FIXER_FILE_BUDGET:
            continue
        spent += len(text)
        blocks.append(f"===== FILE: {rel} =====\n{text}")
    return "\n\n".join(blocks) or "(no readable files)"


def propose_fix(
    finding: Finding,
    worktree: Path,
    file_tree: str,
    *,
    feedback: str = "",
    test_command: str = "",
    session: Session | None = None,
) -> FixProposal:
    prompt = render(
        "fixer",
        finding_json=finding.model_dump_json(indent=2),
        file_tree=file_tree,
        files_block=_files_block(worktree, _related_paths(finding, worktree)),
        test_command=test_command or "(none configured)",
        feedback=feedback or "(first attempt: no reviewer feedback yet)",
    )
    return complete_json(prompt, FixProposal, session=session, max_tokens=16000)  # type: ignore[return-value]


def review_fix(
    lens: Lens,
    finding: Finding,
    diff: str,
    tests: TestResult | None,
    baseline: TestResult | None,
    *,
    session: Session | None = None,
) -> FixReview:
    def fmt(t: TestResult | None) -> str:
        if t is None:
            return "(not run)"
        status = "TIMED OUT" if t.timed_out else f"exit {t.exit_code}"
        return f"$ {t.command}\n{status}\n{t.output_tail}"

    prompt = render(
        "fix_reviewer",
        lens=lens,
        lens_brief=LENS_BRIEFS[lens],
        finding_json=finding.model_dump_json(indent=2),
        diff=diff or "(empty diff)",
        test_result=fmt(tests),
        baseline_result=fmt(baseline),
    )
    review = complete_json(prompt, FixReview, session=session, max_tokens=8000)
    review.lens = lens  # type: ignore[union-attr]
    return review  # type: ignore[return-value]
