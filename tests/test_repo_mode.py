"""Repo mode, end to end, without an API key.

The LLM is replaced by scripted fakes; git worktrees, edit application, the
test gate, evidence verification and the owner report all run for real.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from priorityjudge.llm import render
from priorityjudge.repo import agents, report, review
from priorityjudge.repo.context import collect, verify_quote
from priorityjudge.repo.pipeline import RunOptions, run
from priorityjudge.repo.workspace import EditError, FileEdit, apply_edits

CALC = """def divide(a, b):
    return a / b


def mean(xs):
    return sum(xs) / len(xs)
"""

CHECK = """from calc import divide, mean
assert divide(6, 3) == 2
assert mean([1, 2, 3]) == 2
"""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture
def toy_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "toy"
    repo.mkdir()
    (repo / "calc.py").write_text(CALC)
    (repo / "check.py").write_text(CHECK)
    (repo / "README.md").write_text("# toy\n\nA calculator.\n")
    (repo / ".env").write_text("SECRET=do-not-read\n")
    (repo / ".gitignore").write_text(".env\n.priorityjudge/\n")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init")
    return repo


def _finding(fid: str, quote: str, line: int, priority: str = "P1") -> review.Finding:
    return review.Finding(
        id=fid,
        title=f"{fid}: mean crashes on empty list",
        category="bug",
        priority=priority,  # type: ignore[arg-type]
        priority_rationale="common call path",
        impact="ZeroDivisionError",
        effort="S",
        evidence=[review.CodeEvidence(path="calc.py", line_start=line, line_end=line, quote=quote)],
        fix_plan="return 0.0 for empty input",
        auto_fixable=True,
    )


GOOD_FIX = agents.FixProposal(
    can_fix=True,
    summary="Guard empty input.",
    edits=[FileEdit(
        path="calc.py",
        old_text="    return sum(xs) / len(xs)",
        new_text="    if not xs:\n        return 0.0\n    return sum(xs) / len(xs)",
    )],
)
BREAKING_FIX = agents.FixProposal(
    can_fix=True,
    summary="Oops.",
    edits=[FileEdit(path="calc.py", old_text="return a / b", new_text="return a * b")],
)


class FakeLLM:
    """Routes complete_json by schema; scripted responses are consumed in order."""

    def __init__(self, review_out, fixes, verdicts):
        self.review_out = review_out
        self.fixes = list(fixes)
        self.verdicts = list(verdicts)
        self.prompts: list[str] = []

    def __call__(self, prompt, schema, **kw):
        self.prompts.append(prompt)
        if schema is review.RepoReview:
            return self.review_out
        if schema is agents.FixProposal:
            return self.fixes.pop(0)
        if schema is agents.FixReview:
            verdict = self.verdicts.pop(0)
            return agents.FixReview(
                lens="correctness", verdict=verdict, resolves_finding=verdict == "approve",
                summary=f"{verdict} it", comments=[] if verdict == "approve" else ["handle x"],
            )
        raise AssertionError(schema)


@pytest.fixture
def fake(monkeypatch):
    def install(review_out, fixes, verdicts):
        f = FakeLLM(review_out, fixes, verdicts)
        monkeypatch.setattr(review, "complete_json", f)
        monkeypatch.setattr(agents, "complete_json", f)
        return f
    return install


def _opts(**kw) -> RunOptions:
    base = dict(workers=2, max_attempts=2, test_command=f"{sys.executable} check.py")
    base.update(kw)
    return RunOptions(**base)


def test_collect_skips_secrets_and_untracked(toy_repo: Path):
    (toy_repo / "scratch.py").write_text("untracked = True\n")
    ctx = collect(toy_repo)
    assert set(ctx.files) == {"calc.py", "check.py", "README.md", ".gitignore"}
    assert "do-not-read" not in ctx.numbered()
    assert "    5| def mean(xs):" in ctx.numbered()


def test_verify_quote(toy_repo: Path):
    files = collect(toy_repo).files
    assert verify_quote(files, "calc.py", 6, 6, "return sum(xs) / len(xs)") == (True, "ok")
    assert verify_quote(files, "calc.py", 1, 1, "return sum(xs)")[1] == "quote in file but outside cited lines"
    assert verify_quote(files, "calc.py", 1, 99, "x")[0] is False
    assert verify_quote(files, "nope.py", 1, 1, "x")[1] == "file not in reviewed context"


def test_apply_edits_is_all_or_nothing(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\nx = 1\n")
    with pytest.raises(EditError, match="exactly once"):
        apply_edits(tmp_path, [
            FileEdit(path="new.py", old_text="", new_text="y = 2\n"),
            FileEdit(path="a.py", old_text="x = 1", new_text="x = 2"),
        ])
    assert not (tmp_path / "new.py").exists()
    with pytest.raises(EditError, match="escapes"):
        apply_edits(tmp_path, [FileEdit(path="../evil.py", old_text="", new_text="")])
    with pytest.raises(EditError, match="git internals"):
        apply_edits(tmp_path, [FileEdit(path=".git/config", old_text="", new_text="")])
    assert apply_edits(tmp_path, [FileEdit(path="b/c.py", old_text="", new_text="z\n")]) == ["b/c.py"]


def test_full_run_approves_fix_on_branch_and_leaves_checkout_alone(toy_repo: Path, fake):
    good = _finding("F1", "return sum(xs) / len(xs)", 6)
    hallucinated = _finding("F2", "this line does not exist", 2, priority="P0")
    llm = fake(
        review.RepoReview(repo_summary="Tiny calculator.", strengths=["small"],
                          findings=[good, hallucinated]),
        fixes=[GOOD_FIX],
        verdicts=["approve", "approve"],
    )
    result = run(toy_repo, _opts())

    assert [v.finding.id for v in result.findings] == ["F2", "F1"]  # P0 ranks first
    assert [v.verified for v in result.findings] == [False, True]
    assert len(result.outcomes) == 1, "unverified findings must never reach a fixer"
    out = result.outcomes[0]
    assert out.status == "approved" and out.commit
    assert result.baseline_tests and result.baseline_tests.passed

    assert _git(toy_repo, "status", "--porcelain") == ""
    assert (toy_repo / "calc.py").read_text() == CALC
    branch_calc = _git(toy_repo, "show", f"{out.branch}:calc.py")
    assert "if not xs:" in branch_calc
    assert _git(toy_repo, "worktree", "list").count("\n") == 1, "worktrees must be cleaned up"

    reviewer_prompts = [p for p in llm.prompts if "independent code reviewer" in p]
    assert len(reviewer_prompts) == 2
    assert all("if not xs:" in p and "Guard empty input." not in p for p in reviewer_prompts)

    paths = report.write(result, toy_repo / ".priorityjudge" / result.run_id)
    md = paths["report"].read_text()
    assert f"git merge --no-ff {out.branch}" in md
    assert "UNVERIFIED" in md
    assert "f1-approved.patch" in {p.name for p in paths.values()}


def test_request_changes_triggers_retry_with_feedback(toy_repo: Path, fake):
    llm = fake(
        review.RepoReview(repo_summary="s", findings=[_finding("F1", "return sum(xs) / len(xs)", 6)]),
        fixes=[GOOD_FIX, GOOD_FIX],
        verdicts=["request_changes", "approve", "approve", "approve"],
    )
    out = run(toy_repo, _opts()).outcomes[0]
    assert out.status == "approved"
    assert len(out.attempts) == 2
    second_fixer_prompt = [p for p in llm.prompts if "You are a fixer agent" in p][1]
    assert "handle x" in second_fixer_prompt


def test_test_gate_blocks_approval_and_deletes_branch(toy_repo: Path, fake):
    fake(
        review.RepoReview(repo_summary="s", findings=[_finding("F1", "return a / b", 2)]),
        fixes=[BREAKING_FIX],
        verdicts=["approve", "approve"],
    )
    out = run(toy_repo, _opts(max_attempts=1)).outcomes[0]
    assert out.status == "exhausted"
    assert out.attempts[0].test_gate_passed is False
    assert out.branch == ""
    assert "priorityjudge/" not in _git(toy_repo, "branch")


def test_review_only_dispatches_no_fixers(toy_repo: Path, fake):
    llm = fake(
        review.RepoReview(repo_summary="s", findings=[_finding("F1", "return sum(xs) / len(xs)", 6)]),
        fixes=[], verdicts=[],
    )
    result = run(toy_repo, _opts(fix=False))
    assert result.outcomes == [] and len(llm.prompts) == 1
    assert "Your next steps" not in report.render_markdown(result)


@pytest.mark.parametrize(
    "name,vars_",
    [
        ("repo_reviewer", dict(repo_name="r", file_tree="t", numbered_files="f", focus="x", max_findings=5)),
        ("fixer", dict(finding_json="{}", file_tree="t", files_block="f", test_command="c", feedback="fb")),
        ("fix_reviewer", dict(lens="scope", lens_brief="b", finding_json="{}", diff="d",
                              test_result="t", baseline_result="b")),
    ],
)
def test_repo_prompts_render_without_leftover_placeholders(name, vars_):
    out = render(name, **vars_)
    for k in vars_:
        assert "{" + k + "}" not in out
