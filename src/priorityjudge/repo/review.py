"""Stage 1 of repo mode: a prioritized code review with verified evidence.

The reviewer is a priority judge for code: it must rank what it finds and say
*why* each item sits where it does. Every finding carries file:line quotes that
are re-checked deterministically; findings whose evidence does not verify are
kept in the report but never handed to a fixer.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from priorityjudge.llm import Session, complete_json, render
from priorityjudge.repo.context import RepoContext, verify_quote

Priority = Literal["P0", "P1", "P2", "P3"]
Category = Literal[
    "bug", "security", "reliability", "performance", "test_gap", "maintainability", "docs"
]
Effort = Literal["S", "M", "L"]

PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
EFFORT_ORDER = {"S": 0, "M": 1, "L": 2}


class CodeEvidence(BaseModel):
    path: str = Field(description="Repo-relative posix path, exactly as shown in the FILE header")
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    quote: str = Field(description="Verbatim substring of those lines, without the line-number prefix")


class Finding(BaseModel):
    id: str = Field(description="Stable short id: F1, F2, ...")
    title: str = Field(description="<= 90 chars")
    category: Category
    priority: Priority
    priority_rationale: str = Field(description="Why this priority and not one higher or lower")
    impact: str = Field(description="What goes wrong, for whom, if this is left alone")
    effort: Effort
    evidence: list[CodeEvidence]
    fix_plan: str = Field(description="Concrete change that would resolve it")
    auto_fixable: bool = Field(
        description="True only if a self-contained code change in this repo resolves it "
        "without product decisions, credentials, or external systems"
    )


class RepoReview(BaseModel):
    repo_summary: str = Field(description="Two sentences: what the repo is and its overall health")
    strengths: list[str] = Field(default_factory=list)
    findings: list[Finding]


class VerifiedFinding(BaseModel):
    finding: Finding
    verified: bool
    evidence_checks: list[str]  # "ok" or failure reason, aligned with finding.evidence


def review_repo(
    ctx: RepoContext,
    *,
    focus: str = "",
    max_findings: int = 12,
    session: Session | None = None,
) -> RepoReview:
    prompt = render(
        "repo_reviewer",
        repo_name=ctx.root.name,
        file_tree=ctx.tree(),
        numbered_files=ctx.numbered(),
        focus=focus or "(none: review the whole repository)",
        max_findings=max_findings,
    )
    return complete_json(prompt, RepoReview, session=session, max_tokens=16000)  # type: ignore[return-value]


def verify_findings(ctx: RepoContext, review: RepoReview) -> list[VerifiedFinding]:
    """A finding is verified when it has evidence and every quote checks out."""
    out = []
    for f in review.findings:
        checks = [
            verify_quote(ctx.files, e.path, e.line_start, e.line_end, e.quote)[1]
            for e in f.evidence
        ]
        ok = bool(checks) and all(c == "ok" for c in checks)
        out.append(VerifiedFinding(finding=f, verified=ok, evidence_checks=checks))
    return rank(out)


def rank(findings: list[VerifiedFinding]) -> list[VerifiedFinding]:
    """Highest priority first; within a priority, cheapest fix first."""
    return sorted(
        findings,
        key=lambda v: (
            PRIORITY_ORDER[v.finding.priority],
            EFFORT_ORDER[v.finding.effort],
            v.finding.id,
        ),
    )


def select_for_fixing(
    findings: list[VerifiedFinding], *, min_priority: Priority, max_fixes: int
) -> list[VerifiedFinding]:
    cutoff = PRIORITY_ORDER[min_priority]
    eligible = [
        v for v in findings
        if v.verified and v.finding.auto_fixable and PRIORITY_ORDER[v.finding.priority] <= cutoff
    ]
    return eligible[:max_fixes]
