"""Tests for the deterministic citation verifier. No API key needed."""

from priorityjudge.citer import _normalize, verify_one
from priorityjudge.scorers import CitedEvidence

PLAN = """\
# Q3 Plan

## Goal
Improve onboarding conversion by 20%.

## Approach
- Shorten the form
- Add social login
"""


def _ev(quote: str, ls: int, le: int, polarity: str = "supports") -> CitedEvidence:
    return CitedEvidence(quote=quote, line_start=ls, line_end=le, polarity=polarity)


def test_verifies_exact_quote_within_range():
    v = verify_one(PLAN, _ev("Improve onboarding conversion by 20%.", 4, 4))
    assert v.verified
    assert v.reason == "ok"


def test_verifies_with_whitespace_tolerance():
    v = verify_one(PLAN, _ev("Improve   onboarding conversion by 20%.", 4, 4))
    assert v.verified


def test_rejects_quote_not_in_document():
    v = verify_one(PLAN, _ev("Reduce churn by 50%.", 1, 6))
    assert not v.verified
    assert "not found" in v.reason


def test_rejects_quote_outside_cited_range():
    # The quote exists in the document but on line 4, not line 1.
    v = verify_one(PLAN, _ev("Improve onboarding conversion by 20%.", 1, 1))
    assert not v.verified
    assert "not within cited line range" in v.reason


def test_rejects_out_of_bounds_lines():
    v = verify_one(PLAN, _ev("anything", 1, 9999))
    assert not v.verified


def test_rejects_inverted_range():
    v = verify_one(PLAN, _ev("Goal", 4, 2))
    assert not v.verified


def test_normalize_collapses_whitespace_and_lowercases():
    assert _normalize("  Hello   WORLD\nfoo  ") == "hello world foo"
