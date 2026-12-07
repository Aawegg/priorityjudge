"""Orchestrates repo mode: review -> fixer agents -> review agents -> owner report."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from priorityjudge.llm import DEFAULT_MODEL, Session
from priorityjudge.repo import agents
from priorityjudge.repo.context import RepoContext, collect, is_git_repo
from priorityjudge.repo.review import (
    Priority,
    RepoReview,
    VerifiedFinding,
    review_repo,
    select_for_fixing,
    verify_findings,
)
from priorityjudge.repo.workspace import EditError, TestResult, Worktree, apply_edits, run_tests

logger = logging.getLogger(__name__)

FixStatus = Literal["approved", "rejected", "declined", "exhausted", "error"]


class TestSummary(BaseModel):
    command: str
    exit_code: int
    passed: bool
    timed_out: bool
    output_tail: str

    @classmethod
    def of(cls, t: TestResult | None) -> TestSummary | None:
        if t is None:
            return None
        return cls(command=t.command, exit_code=t.exit_code, passed=t.passed,
                   timed_out=t.timed_out, output_tail=t.output_tail)


class Attempt(BaseModel):
    n: int
    proposal_summary: str = ""
    test_notes: str = ""
    files_changed: list[str] = Field(default_factory=list)
    apply_error: str = ""
    diff: str = ""
    tests: TestSummary | None = None
    test_gate_passed: bool = True
    reviews: list[agents.FixReview] = Field(default_factory=list)


class FixOutcome(BaseModel):
    finding_id: str
    branch: str
    status: FixStatus
    commit: str | None = None
    detail: str = ""
    attempts: list[Attempt] = Field(default_factory=list)

    @property
    def final_diff(self) -> str:
        return self.attempts[-1].diff if self.attempts else ""


class RunResult(BaseModel):
    schema_version: str = "1.0"
    run_id: str
    repo: str
    head: str | None
    started_at: str
    model: str
    focus: str
    files_reviewed: int
    files_omitted: int
    review: RepoReview
    findings: list[VerifiedFinding]
    baseline_tests: TestSummary | None = None
    outcomes: list[FixOutcome] = Field(default_factory=list)
    fix_mode: bool
    total_tokens: int = 0
    elapsed_s: float = 0.0


@dataclass
class RunOptions:
    fix: bool = True
    max_fixes: int = 3
    min_priority: Priority = "P1"
    workers: int = 3
    max_attempts: int = 2
    test_command: str = ""
    focus: str = ""
    max_findings: int = 12
    branch_prefix: str = "priorityjudge"
    char_budget: int | None = None
    lenses: tuple[agents.Lens, ...] = agents.LENSES
    on_event: Callable[[str], None] = field(default=lambda msg: None)


def _gate(tests: TestResult | None, baseline: TestResult | None) -> tuple[bool, str]:
    """Deterministic merge gate. Reviewers cannot approve their way past failing tests."""
    if tests is None or tests.passed:
        return True, ""
    if baseline is not None and not baseline.passed:
        return True, "tests fail, but they also failed before the change (pre-existing)"
    return False, f"tests regressed: `{tests.command}` exited {tests.exit_code}"


def _feedback(attempt: Attempt, gate_reason: str) -> str:
    parts = []
    if attempt.apply_error:
        parts.append(f"Your edits could not be applied: {attempt.apply_error}")
    if gate_reason and not attempt.test_gate_passed:
        parts.append(f"{gate_reason}. Test output tail:\n{attempt.tests.output_tail if attempt.tests else ''}")
    for r in attempt.reviews:
        if r.verdict != "approve":
            parts.append(f"[{r.lens} reviewer: {r.verdict}] {r.summary}")
            parts.extend(f"  - {c}" for c in r.comments)
    if attempt.diff:
        parts.append(f"Your previous diff, for reference (it has been discarded):\n{attempt.diff}")
    return "\n".join(parts)


def fix_one(
    repo: Path,
    vf: VerifiedFinding,
    tree: str,
    branch: str,
    opts: RunOptions,
    baseline: TestResult | None,
    session: Session,
) -> FixOutcome:
    f = vf.finding
    outcome = FixOutcome(finding_id=f.id, branch=branch, status="exhausted")
    wt = Worktree(repo, branch)
    try:
        wt.__enter__()
    except Exception as exc:  # noqa: BLE001
        outcome.status, outcome.detail = "error", f"could not create worktree: {exc}"
        return outcome
    approved = False
    try:
        feedback = ""
        for n in range(1, opts.max_attempts + 1):
            if n > 1:
                wt.reset()
            opts.on_event(f"{f.id}: fixer attempt {n}")
            proposal = agents.propose_fix(
                f, wt.path, tree, feedback=feedback, test_command=opts.test_command, session=session
            )
            att = Attempt(n=n, proposal_summary=proposal.summary, test_notes=proposal.test_notes)
            outcome.attempts.append(att)
            if not proposal.can_fix:
                outcome.status, outcome.detail = "declined", proposal.blocker
                break
            try:
                att.files_changed = apply_edits(wt.path, proposal.edits)
            except EditError as exc:
                att.apply_error = str(exc)
                feedback = _feedback(att, "")
                continue
            att.diff = wt.diff()
            if not att.diff.strip():
                att.apply_error = "the edits produced no change"
                feedback = _feedback(att, "")
                continue
            tests = run_tests(wt.path, opts.test_command) if opts.test_command else None
            att.tests = TestSummary.of(tests)
            att.test_gate_passed, gate_reason = _gate(tests, baseline)
            opts.on_event(f"{f.id}: {len(opts.lenses)} reviewers checking attempt {n}")
            with ThreadPoolExecutor(max_workers=len(opts.lenses)) as pool:
                futs = [
                    pool.submit(agents.review_fix, lens, f, att.diff, tests, baseline, session=session)
                    for lens in opts.lenses
                ]
                att.reviews = [fut.result() for fut in futs]
            if att.test_gate_passed and all(r.verdict == "approve" for r in att.reviews):
                outcome.commit = wt.commit(
                    f"fix({f.category}): {f.title}\n\n{proposal.summary}\n\n"
                    f"priorityjudge finding {f.id} ({f.priority}). Approved by "
                    f"{', '.join(r.lens for r in att.reviews)} reviewers."
                )
                outcome.status, approved = "approved", True
                break
            if any(r.verdict == "reject" for r in att.reviews):
                outcome.status = "rejected"
                outcome.detail = "; ".join(r.summary for r in att.reviews if r.verdict == "reject")
                break
            feedback = _feedback(att, gate_reason)
        else:
            outcome.detail = f"not approved after {opts.max_attempts} attempts"
    except Exception as exc:  # noqa: BLE001 - one broken fixer must not sink the run
        logger.exception("fixer for %s crashed", f.id)
        outcome.status, outcome.detail = "error", str(exc)
    finally:
        wt.remove(delete_branch=not approved)
    if not approved:
        outcome.branch = ""
    opts.on_event(f"{f.id}: {outcome.status}")
    return outcome


def run(repo: Path, opts: RunOptions) -> RunResult:
    repo = repo.resolve()
    started = time.time()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    session = Session()

    opts.on_event("collecting repository context")
    ctx: RepoContext = collect(repo, opts.char_budget) if opts.char_budget else collect(repo)
    if not ctx.files:
        raise ValueError(f"no readable text files found in {repo}")

    opts.on_event(f"reviewing {len(ctx.files)} files")
    review = review_repo(ctx, focus=opts.focus, max_findings=opts.max_findings, session=session)
    findings = verify_findings(ctx, review)

    result = RunResult(
        run_id=run_id,
        repo=str(repo),
        head=ctx.head,
        started_at=datetime.now(timezone.utc).isoformat(),
        model=os.environ.get("PRIORITYJUDGE_MODEL", DEFAULT_MODEL),
        focus=opts.focus,
        files_reviewed=len(ctx.files),
        files_omitted=len(ctx.omitted),
        review=review,
        findings=findings,
        fix_mode=opts.fix,
    )

    if opts.fix:
        if not is_git_repo(repo):
            raise ValueError("fix mode needs a git repository (fixers work in git worktrees)")
        selected = select_for_fixing(findings, min_priority=opts.min_priority, max_fixes=opts.max_fixes)
        baseline = None
        if opts.test_command and selected:
            opts.on_event("running baseline tests on HEAD")
            with Worktree(repo, f"{opts.branch_prefix}/{run_id}-baseline") as wt:
                baseline = run_tests(wt.path, opts.test_command)
                wt.remove(delete_branch=True)
            result.baseline_tests = TestSummary.of(baseline)
        opts.on_event(f"dispatching {len(selected)} fixer agents")
        tree = ctx.tree()
        with ThreadPoolExecutor(max_workers=max(1, opts.workers)) as pool:
            futures = [
                pool.submit(
                    fix_one, repo, vf, tree,
                    f"{opts.branch_prefix}/{run_id}-{vf.finding.id.lower()}",
                    opts, baseline, session,
                )
                for vf in selected
            ]
            result.outcomes = [fut.result() for fut in futures]

    result.total_tokens = session.total_tokens()
    result.elapsed_s = round(time.time() - started, 1)
    return result
