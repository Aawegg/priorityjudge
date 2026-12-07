"""The owner report: what was found, what was fixed, who approved it, what is left.

Written for the repo owner, who did not watch the run. It leads with decisions
they need to make (branches to merge), then the ranked findings, then the
per-fix audit trail. Everything here is a deterministic function of RunResult.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from priorityjudge.repo.pipeline import FixOutcome, RunResult

STATUS_LABEL = {
    "approved": "Approved, ready to merge",
    "rejected": "Rejected by reviewer",
    "declined": "Fixer declined (needs a human)",
    "exhausted": "Not approved after retries",
    "error": "Errored",
}


def _cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def render_markdown(r: RunResult) -> str:
    by_id: dict[str, FixOutcome] = {o.finding_id: o for o in r.outcomes}
    pri = Counter(v.finding.priority for v in r.findings)
    approved = [o for o in r.outcomes if o.status == "approved"]
    out: list[str] = []
    a = out.append

    a(f"# priorityjudge report: {Path(r.repo).name}")
    a("")
    a(f"- **Repository:** `{r.repo}`")
    a(f"- **Reviewed commit:** `{(r.head or 'not a git repo')[:12]}`")
    a(f"- **Run:** `{r.run_id}` · model `{r.model}` · {r.total_tokens:,} tokens · {r.elapsed_s:.0f}s")
    a(f"- **Scope:** {r.files_reviewed} files reviewed"
      + (f", {r.files_omitted} not shown to the model (size budget)" if r.files_omitted else ""))
    if r.focus:
        a(f"- **Focus:** {r.focus}")
    a("")
    a("## Summary")
    a("")
    a(r.review.repo_summary)
    a("")
    counts = " · ".join(f"{p}: {pri.get(p, 0)}" for p in ("P0", "P1", "P2", "P3"))
    a(f"**{len(r.findings)} findings** ({counts}). "
      f"{sum(1 for v in r.findings if not v.verified)} had evidence that failed verification.")
    if r.fix_mode:
        a(f"**{len(r.outcomes)} fixes attempted, {len(approved)} approved** by every reviewer "
          "and the test gate.")
    a("")

    if r.fix_mode:
        a("## Your next steps")
        a("")
        if approved:
            a("Each approved fix is a commit on its own branch. Nothing was merged or pushed.")
            a("")
            for o in approved:
                f = next(v.finding for v in r.findings if v.finding.id == o.finding_id)
                a(f"- **{f.id} · {f.priority} · {f.title}**")
                a("  ```bash")
                a(f"  git diff HEAD...{o.branch}")
                a(f"  git merge --no-ff {o.branch}")
                a("  ```")
        else:
            a("No fix was approved this run. See the findings below for what needs a human.")
        needs_human = [
            v for v in r.findings
            if v.verified and v.finding.id not in {o.finding_id for o in approved}
            and v.finding.priority in ("P0", "P1")
        ]
        if needs_human:
            a("")
            a("High-priority findings still open:")
            a("")
            for v in needs_human:
                o = by_id.get(v.finding.id)
                why = STATUS_LABEL[o.status] if o else (
                    "not auto-fixable" if not v.finding.auto_fixable else "not attempted (fix limit)"
                )
                a(f"- {v.finding.id} · {v.finding.priority} · {v.finding.title} ({why})")
        a("")

    if r.baseline_tests is not None:
        b = r.baseline_tests
        a(f"**Baseline tests on HEAD:** `{b.command}` "
          f"{'passed' if b.passed else f'FAILED (exit {b.exit_code})'}")
        a("")

    a("## Findings, ranked")
    a("")
    a("| # | Pri | Category | Effort | Finding | Evidence | Fix status |")
    a("|---|---|---|---|---|---|---|")
    for v in r.findings:
        f = v.finding
        ev = ", ".join(f"`{e.path}:{e.line_start}`" for e in f.evidence[:3]) or "none"
        ver = "verified" if v.verified else "UNVERIFIED"
        o = by_id.get(f.id)
        status = STATUS_LABEL[o.status] if o else ("manual" if not f.auto_fixable else "not attempted")
        a(f"| {f.id} | {f.priority} | {f.category} | {f.effort} | {_cell(f.title)} | "
          f"{ev} ({ver}) | {status} |")
    a("")

    for v in r.findings:
        f = v.finding
        a(f"### {f.id} · {f.priority} · {f.title}")
        a("")
        a(f"**Why {f.priority}:** {f.priority_rationale}")
        a("")
        a(f"**Impact:** {f.impact}")
        a("")
        a(f"**Suggested fix:** {f.fix_plan}")
        a("")
        for e, check in zip(f.evidence, v.evidence_checks, strict=False):
            tag = "verified" if check == "ok" else f"unverified: {check}"
            a(f"- `{e.path}:{e.line_start}-{e.line_end}` [{tag}]")
            a("  ```")
            for ln in e.quote.splitlines()[:8]:
                a(f"  {ln}")
            a("  ```")
        o = by_id.get(f.id)
        if o:
            a("")
            a(f"**Fix: {STATUS_LABEL[o.status]}**"
              + (f" · branch `{o.branch}` · commit `{o.commit[:10]}`" if o.commit else "")
              + (f" · {o.detail}" if o.detail else ""))
            a("")
            for att in o.attempts:
                a(f"- Attempt {att.n}: {att.proposal_summary or '(no proposal)'}")
                if att.apply_error:
                    a(f"  - Edits failed to apply: {att.apply_error}")
                if att.tests:
                    t = att.tests
                    state = "passed" if t.passed else ("timed out" if t.timed_out else f"failed, exit {t.exit_code}")
                    a(f"  - Tests `{t.command}`: {state}"
                      + ("" if att.test_gate_passed else " (blocked merge)"))
                for rv in att.reviews:
                    a(f"  - {rv.lens} reviewer: **{rv.verdict}** — {rv.summary}")
                    for c in rv.comments:
                        a(f"    - {c}")
            if o.final_diff:
                a("")
                a("<details><summary>Final diff</summary>")
                a("")
                a("```diff")
                a(o.final_diff.rstrip())
                a("```")
                a("")
                a("</details>")
        a("")

    if r.review.strengths:
        a("## What is already good")
        a("")
        for s in r.review.strengths:
            a(f"- {s}")
        a("")
    return "\n".join(out).rstrip() + "\n"


def write(r: RunResult, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"report": out_dir / "REPORT.md", "json": out_dir / "report.json"}
    paths["report"].write_text(render_markdown(r), encoding="utf-8")
    paths["json"].write_text(
        json.dumps(r.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for o in r.outcomes:
        if o.final_diff:
            p = out_dir / f"{o.finding_id.lower()}-{o.status}.patch"
            p.write_text(o.final_diff, encoding="utf-8")
            paths[o.finding_id] = p
    return paths
