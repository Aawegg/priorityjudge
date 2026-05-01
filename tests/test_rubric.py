"""Rubric integrity tests. These run without an API key."""

from priorityjudge.rubric import DIMENSIONS, TOTAL_CAP, by_key, keys


def test_total_cap_is_exactly_10000():
    assert TOTAL_CAP == 10000


def test_five_dimensions():
    assert len(DIMENSIONS) == 5


def test_keys_are_unique():
    ks = [d.key for d in DIMENSIONS]
    assert len(ks) == len(set(ks))


def test_by_key_round_trip():
    for d in DIMENSIONS:
        assert by_key(d.key) is d


def test_keys_helper_matches_dimensions():
    assert keys() == tuple(d.key for d in DIMENSIONS)


def test_each_dimension_has_indicators_and_anti_indicators():
    for d in DIMENSIONS:
        assert d.indicators, f"{d.key} has no indicators"
        assert d.anti_indicators, f"{d.key} has no anti-indicators"
        assert d.cap > 0
        assert d.question.endswith("?")
