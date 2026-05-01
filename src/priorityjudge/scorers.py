"""Pass 2: per-criterion scorers.

One scorer per rubric dimension. Each scorer sees the full extraction plus
the dimension's definition and returns a 0-2000 score with cited evidence.
Independence is the point: it forces rubric adherence and surfaces internal
disagreement, both of which a single-shot judge model loses.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from priorityjudge.extractor import Extraction
from priorityjudge.llm import Session, complete_json, render
from priorityjudge.rubric import DIMENSIONS, Dimension, RubricKey


class CitedEvidence(BaseModel):
    """A single piece of evidence backing a sub-score."""

    quote: str = Field(description="Verbatim substring from the original plan")
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    polarity: str = Field(description="'supports' or 'contradicts' the sub-score")

    @field_validator("polarity")
    @classmethod
    def check_polarity(cls, v: str) -> str:
        if v not in {"supports", "contradicts"}:
            raise ValueError("polarity must be 'supports' or 'contradicts'")
        return v


class CriterionScore(BaseModel):
    key: RubricKey
    score: int = Field(ge=0, description="Points awarded, 0..cap")
    cap: int = Field(ge=1, description="Maximum points for this dimension")
    one_line_verdict: str = Field(description="<= 200 chars, plain prose")
    evidence: list[CitedEvidence] = Field(default_factory=list)
    fix_suggestions: list[str] = Field(
        default_factory=list,
        description="Concrete edits the author could make to raise the score",
    )

    @field_validator("score")
    @classmethod
    def cap_score(cls, v: int, info) -> int:  # type: ignore[no-untyped-def]
        cap = info.data.get("cap")
        if cap is not None and v > cap:
            raise ValueError(f"score {v} exceeds cap {cap}")
        return v


def score_one(
    dimension: Dimension,
    extraction: Extraction,
    plan_markdown: str,
    session: Session | None = None,
) -> CriterionScore:
    indicators = "\n".join(f"  - {x}" for x in dimension.indicators)
    anti = "\n".join(f"  - {x}" for x in dimension.anti_indicators)
    prompt = render(
        "scorer",
        dimension_name=dimension.name,
        dimension_key=dimension.key,
        cap=dimension.cap,
        question=dimension.question,
        indicators=indicators,
        anti_indicators=anti,
        plan_title=extraction.title,
        plan_summary=extraction.summary,
        items_json=extraction.model_dump_json(indent=2),
        plan_markdown=plan_markdown,
    )
    raw = complete_json(prompt, CriterionScore, session=session)
    score = raw if isinstance(raw, CriterionScore) else CriterionScore.model_validate(raw)
    if score.key != dimension.key:
        raise ValueError(
            f"Scorer returned key={score.key} but expected {dimension.key}; "
            "prompt template is likely out of sync with rubric.py"
        )
    if score.cap != dimension.cap:
        raise ValueError(
            f"Scorer returned cap={score.cap} but rubric says {dimension.cap}; "
            "prompt template is likely out of sync with rubric.py"
        )
    return score


def score_all(
    extraction: Extraction,
    plan_markdown: str,
    session: Session | None = None,
) -> list[CriterionScore]:
    """Score all 5 dimensions sequentially. Order matches DIMENSIONS."""
    return [score_one(d, extraction, plan_markdown, session) for d in DIMENSIONS]
