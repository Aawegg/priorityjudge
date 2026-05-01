"""Pass 4: synthesizer.

Takes the extraction, the per-criterion scores, and the citation verifications,
and writes the three deliverable files next to the input plan:

  - <plan>.score.json     -- machine-readable scorecard
  - <plan>.critique.md    -- human-readable critique with citations
  - <plan>.tightened.md   -- a rewrite that fixes the highest-ROI issues

The tightened rewrite is the only stage that calls the LLM here; the other
two outputs are deterministic functions of the upstream passes.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from priorityjudge.citer import VerifiedEvidence, precision
from priorityjudge.extractor import Extraction
from priorityjudge.llm import Session, complete_text, render
from priorityjudge.rubric import DIMENSIONS, TOTAL_CAP
from priorityjudge.scorers import CriterionScore


class ScoreCard(BaseModel):
    schema_version: str = "1.0"
    plan_path: str
    plan_title: str
    generated_at: str
    model: str
    total: int
    cap: int = TOTAL_CAP
    citation_precision: float
    per_dimension: list[CriterionScore]


def _build_scorecard(
    plan_path: Path,
    extraction: Extraction,
    scores: list[CriterionScore],
    verifications: dict[str, list[VerifiedEvidence]],
    model: str,
) -> ScoreCard:
    return ScoreCard(
        plan_path=str(plan_path),
        plan_title=extraction.title,
        generated_at=datetime.now(timezone.utc).isoformat(),
        model=model,
        total=sum(s.score for s in scores),
        citation_precision=round(precision(verifications), 4),
        per_dimension=scores,
    )


def _critique_markdown(
    card: ScoreCard,
    verifications: dict[str, list[VerifiedEvidence]],
) -> str:
    lines: list[str] = []
    lines.append(f"# Critique: {card.plan_title}")
    lines.append("")
    lines.append(f"**Total:** {card.total} / {card.cap}")
    lines.append(f"**Citation precision:** {card.citation_precision:.1%}")
    lines.append(f"**Model:** `{card.model}`  ")
    lines.append(f"**Generated:** {card.generated_at}")
    lines.append("")
    lines.append("## Scorecard")
    lines.append("")
    lines.append("| Dimension | Score | Verdict |")
    lines.append("|---|---:|---|")
    for s in card.per_dimension:
        dim_name = next(d.name for d in DIMENSIONS for _ in [0] if d.key == s.key)
        lines.append(f"| {dim_name} | {s.score} / {s.cap} | {s.one_line_verdict} |")
    lines.append("")
    for s in card.per_dimension:
        dim_name = next(d.name for d in DIMENSIONS if d.key == s.key)
        lines.append(f"## {dim_name} — {s.score} / {s.cap}")
        lines.append("")
        lines.append(s.one_line_verdict)
        lines.append("")
        ver = verifications.get(s.key, [])
        if ver:
            lines.append("### Evidence")
            lines.append("")
            for v in ver:
                ev = v.evidence
                marker = "[verified]" if v.verified else f"[unverified: {v.reason}]"
                tag = "+" if ev.polarity == "supports" else "-"
                lines.append(f"- {tag} L{ev.line_start}-{ev.line_end} {marker}")
                lines.append(f"  > {ev.quote}")
            lines.append("")
        if s.fix_suggestions:
            lines.append("### Suggested fixes")
            lines.append("")
            for fix in s.fix_suggestions:
                lines.append(f"- {fix}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _tightened_markdown(
    plan_markdown: str,
    extraction: Extraction,
    scores: list[CriterionScore],
    session: Session | None,
) -> str:
    fixes_block = "\n".join(
        f"### {next(d.name for d in DIMENSIONS if d.key == s.key)} (score: {s.score}/{s.cap})\n"
        + "\n".join(f"- {fix}" for fix in s.fix_suggestions)
        for s in scores
        if s.fix_suggestions
    )
    prompt = render(
        "synthesizer",
        plan_title=extraction.title,
        plan_summary=extraction.summary,
        plan_markdown=plan_markdown,
        fixes_block=fixes_block or "(no fix suggestions emitted)",
    )
    return complete_text(prompt, session=session)


def synthesize(
    plan_path: Path,
    plan_markdown: str,
    extraction: Extraction,
    scores: list[CriterionScore],
    verifications: dict[str, list[VerifiedEvidence]],
    *,
    model: str,
    session: Session | None = None,
    write: bool = True,
) -> tuple[ScoreCard, str, str]:
    card = _build_scorecard(plan_path, extraction, scores, verifications, model)
    critique = _critique_markdown(card, verifications)
    tightened = _tightened_markdown(plan_markdown, extraction, scores, session)

    if write:
        out_score = plan_path.with_suffix(plan_path.suffix + ".score.json")
        out_critique = plan_path.with_suffix(plan_path.suffix + ".critique.md")
        out_tight = plan_path.with_suffix(plan_path.suffix + ".tightened.md")
        out_score.write_text(
            json.dumps(card.model_dump(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        out_critique.write_text(critique, encoding="utf-8")
        out_tight.write_text(tightened, encoding="utf-8")

    return card, critique, tightened
