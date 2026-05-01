"""Pass 3: citation verifier.

The scorers attach quotes with line ranges. We verify, deterministically and
without an LLM, that:
  1. The line range is within the document.
  2. The quoted substring actually appears within those lines.

Anything that fails verification is recorded as `verified=False` so the
synthesizer can either drop it or flag it. Citation precision is one of the
three components of the 1-10000 metric.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from priorityjudge.scorers import CitedEvidence, CriterionScore


@dataclass(frozen=True)
class VerifiedEvidence:
    evidence: CitedEvidence
    verified: bool
    reason: str  # "ok" if verified, otherwise a short failure reason


def _normalize(s: str) -> str:
    """Whitespace-tolerant matching: collapse runs of whitespace to one space."""
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_one(plan_markdown: str, ev: CitedEvidence) -> VerifiedEvidence:
    lines = plan_markdown.splitlines()
    n = len(lines)
    if ev.line_start < 1 or ev.line_end < 1:
        return VerifiedEvidence(ev, False, "non-positive line numbers")
    if ev.line_start > n or ev.line_end > n:
        return VerifiedEvidence(ev, False, f"line range {ev.line_start}-{ev.line_end} exceeds document length {n}")
    if ev.line_end < ev.line_start:
        return VerifiedEvidence(ev, False, "line_end before line_start")
    window = "\n".join(lines[ev.line_start - 1 : ev.line_end])
    if _normalize(ev.quote) in _normalize(window):
        return VerifiedEvidence(ev, True, "ok")
    if _normalize(ev.quote) in _normalize(plan_markdown):
        return VerifiedEvidence(ev, False, "quote present in document but not within cited line range")
    return VerifiedEvidence(ev, False, "quote not found in document")


def verify_score(plan_markdown: str, score: CriterionScore) -> list[VerifiedEvidence]:
    return [verify_one(plan_markdown, ev) for ev in score.evidence]


def verify_all(
    plan_markdown: str, scores: list[CriterionScore]
) -> dict[str, list[VerifiedEvidence]]:
    return {s.key: verify_score(plan_markdown, s) for s in scores}


def precision(verifications: dict[str, list[VerifiedEvidence]]) -> float:
    """Citation precision: fraction of cited evidence that verifies cleanly.

    Returns 1.0 when there are zero citations to score (vacuously true).
    """
    flat = [v for vs in verifications.values() for v in vs]
    if not flat:
        return 1.0
    return sum(1 for v in flat if v.verified) / len(flat)
