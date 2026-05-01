"""The 5-dimension rubric. This file is canonical.

Any change here MUST be propagated to:
  - prompts/extractor.md
  - prompts/scorer.md
  - prompts/synthesizer.md
  - METRICS.md
  - samples/sample_plan.score.json
  - BENCHMARK.md
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RubricKey = Literal[
    "actionability",
    "priority_clarity",
    "risk_coverage",
    "measurability",
    "dependency_awareness",
]


@dataclass(frozen=True)
class Dimension:
    key: RubricKey
    name: str
    cap: int  # max points for this dimension
    question: str  # the single question this dimension answers
    indicators: tuple[str, ...]  # what to look for in the plan
    anti_indicators: tuple[str, ...]  # what argues against a high score


DIMENSIONS: tuple[Dimension, ...] = (
    Dimension(
        key="actionability",
        name="Actionability",
        cap=2000,
        question="Could a competent person start work tomorrow from this plan alone?",
        indicators=(
            "concrete deliverables named",
            "owners or roles assigned",
            "time estimates or deadlines present",
            "first step is unambiguous",
            "scope boundaries are explicit",
        ),
        anti_indicators=(
            "items phrased as aspirations rather than work",
            "verbs like 'explore', 'consider', 'investigate' without a follow-up commitment",
            "no clear next action",
            "scope inferred but not stated",
        ),
    ),
    Dimension(
        key="priority_clarity",
        name="Priority Clarity",
        cap=2000,
        question="Is the order of work justified, with trade-offs named?",
        indicators=(
            "items are explicitly ranked or sequenced",
            "the 'why this first' rationale is stated",
            "trade-offs against alternatives are acknowledged",
            "lower-priority items are explicitly deferred, not deleted",
        ),
        anti_indicators=(
            "flat bullet list with no order signal",
            "everything tagged 'P0' or 'high'",
            "no rationale for sequencing",
            "competing approaches presented as equivalent",
        ),
    ),
    Dimension(
        key="risk_coverage",
        name="Risk Coverage",
        cap=2000,
        question="Are failure modes, unknowns, and assumptions surfaced?",
        indicators=(
            "explicit risks section or inline 'risk:' callouts",
            "assumptions are named and labelled as such",
            "open questions are listed",
            "mitigation or fallback for the top risks",
        ),
        anti_indicators=(
            "everything reads as if it will work",
            "no mention of what could go wrong",
            "assumptions are baked in silently",
            "external dependencies treated as guaranteed",
        ),
    ),
    Dimension(
        key="measurability",
        name="Measurability",
        cap=2000,
        question="Are success criteria observable and falsifiable?",
        indicators=(
            "numeric thresholds or pass/fail conditions",
            "named metrics with current and target values",
            "a clear way to tell 'we are done'",
            "out-of-scope conditions stated",
        ),
        anti_indicators=(
            "success defined as 'shipped' or 'launched' with no metric",
            "qualitative-only success criteria ('users will love it')",
            "vanity metrics without a target",
            "no way to falsify the plan",
        ),
    ),
    Dimension(
        key="dependency_awareness",
        name="Dependency Awareness",
        cap=2000,
        question="Are blockers, prerequisites, and sequencing constraints identified?",
        indicators=(
            "upstream blockers named",
            "prerequisite work or approvals listed",
            "downstream consumers acknowledged",
            "parallelizable vs serial work distinguished",
        ),
        anti_indicators=(
            "items presented as independent when they are not",
            "no mention of who or what must happen first",
            "external teams not consulted or named",
            "merge order or release order absent",
        ),
    ),
)

TOTAL_CAP: int = sum(d.cap for d in DIMENSIONS)
assert TOTAL_CAP == 10000, "Rubric caps must sum to exactly 10000."


def by_key(key: RubricKey) -> Dimension:
    for d in DIMENSIONS:
        if d.key == key:
            return d
    raise KeyError(f"Unknown rubric key: {key}")


def keys() -> tuple[RubricKey, ...]:
    return tuple(d.key for d in DIMENSIONS)
