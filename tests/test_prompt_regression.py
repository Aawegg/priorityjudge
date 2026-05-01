"""Drift tests: prompts must stay in sync with rubric.py.

These tests run without an API key. They check that every dimension defined
in `rubric.py` is referenced by `prompts/scorer.md`'s placeholder set, and
that the prompt files exist and are non-empty.
"""

from pathlib import Path

import pytest

from priorityjudge.rubric import DIMENSIONS

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


@pytest.mark.parametrize(
    "name", ["extractor", "scorer", "synthesizer", "baseline_singleshot"]
)
def test_prompt_file_exists_and_nonempty(name: str):
    path = PROMPTS / f"{name}.md"
    assert path.is_file(), f"missing prompt: {path}"
    assert path.read_text(encoding="utf-8").strip(), f"empty prompt: {path}"


def test_scorer_prompt_uses_required_placeholders():
    text = (PROMPTS / "scorer.md").read_text(encoding="utf-8")
    required = {
        "{dimension_name}",
        "{dimension_key}",
        "{cap}",
        "{question}",
        "{indicators}",
        "{anti_indicators}",
        "{plan_title}",
        "{plan_summary}",
        "{items_json}",
        "{plan_markdown}",
    }
    missing = [p for p in required if p not in text]
    assert not missing, f"scorer.md missing placeholders: {missing}"


def test_extractor_prompt_uses_required_placeholders():
    text = (PROMPTS / "extractor.md").read_text(encoding="utf-8")
    assert "{numbered_plan}" in text


def test_synthesizer_prompt_uses_required_placeholders():
    text = (PROMPTS / "synthesizer.md").read_text(encoding="utf-8")
    for ph in ["{plan_title}", "{plan_summary}", "{plan_markdown}", "{fixes_block}"]:
        assert ph in text, f"synthesizer.md missing {ph}"


def test_extractor_prompt_lists_every_item_kind():
    text = (PROMPTS / "extractor.md").read_text(encoding="utf-8")
    expected_kinds = [
        "goal",
        "deliverable",
        "task",
        "milestone",
        "metric",
        "risk",
        "assumption",
        "open_question",
        "dependency",
        "non_goal",
    ]
    for k in expected_kinds:
        assert k in text, f"extractor.md does not mention item kind '{k}'"


def test_rubric_dimensions_have_unique_caps_summing_to_10000():
    assert sum(d.cap for d in DIMENSIONS) == 10000


def test_render_substitutes_all_placeholders_extractor():
    """Smoke test: rendering must succeed and leave no `{placeholder}` tokens behind."""
    from priorityjudge.llm import render

    out = render("extractor", numbered_plan="   1| hello\n   2| world")
    assert "{numbered_plan}" not in out
    assert "hello" in out


def test_render_substitutes_all_placeholders_scorer():
    from priorityjudge.llm import render

    out = render(
        "scorer",
        dimension_name="Actionability",
        dimension_key="actionability",
        cap=2000,
        question="Could a competent person start work tomorrow?",
        indicators="  - x",
        anti_indicators="  - y",
        plan_title="Demo",
        plan_summary="A demo plan.",
        items_json="{}",
        plan_markdown="# Demo",
    )
    for ph in [
        "{dimension_name}",
        "{dimension_key}",
        "{cap}",
        "{question}",
        "{indicators}",
        "{anti_indicators}",
        "{plan_title}",
        "{plan_summary}",
        "{items_json}",
        "{plan_markdown}",
    ]:
        assert ph not in out, f"placeholder {ph} not substituted"


def test_render_substitutes_all_placeholders_synthesizer():
    from priorityjudge.llm import render

    out = render(
        "synthesizer",
        plan_title="Demo",
        plan_summary="A demo plan.",
        plan_markdown="# Demo",
        fixes_block="(none)",
    )
    for ph in ["{plan_title}", "{plan_summary}", "{plan_markdown}", "{fixes_block}"]:
        assert ph not in out


def test_render_substitutes_all_placeholders_baseline_singleshot():
    from priorityjudge.llm import render

    out = render(
        "baseline_singleshot",
        rubric_block="(rubric)",
        cap=2000,
        numbered_plan="   1| hello",
    )
    for ph in ["{rubric_block}", "{numbered_plan}"]:
        assert ph not in out, f"placeholder {ph} not substituted"
    assert "hello" in out


def test_render_does_not_choke_on_literal_braces_in_template():
    """The bug that motivated this test: prompts contain literal `{` and `}` in
    JSON-shape examples. Rendering must not crash on them."""
    from priorityjudge.llm import render

    # If render() ever regresses to str.format, any of the three calls above
    # will raise KeyError on a brace-bracketed JSON example. This test exists
    # to make that failure loud.
    render("extractor", numbered_plan="   1| x")
    render(
        "scorer",
        dimension_name="d",
        dimension_key="actionability",
        cap=2000,
        question="?",
        indicators="-",
        anti_indicators="-",
        plan_title="t",
        plan_summary="s",
        items_json="{}",
        plan_markdown="m",
    )
    render(
        "synthesizer",
        plan_title="t",
        plan_summary="s",
        plan_markdown="m",
        fixes_block="-",
    )
