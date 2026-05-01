"""Pass 1: structured extraction.

We pull the plan apart into a typed item list before any scoring happens.
This is the lever that beats single-shot Cursor: scorers operate on a fixed
inventory of items, not on free-form recall of the document.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from priorityjudge.llm import Session, complete_json, render

ItemKind = Literal[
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


class Item(BaseModel):
    """A single discrete unit extracted from the plan."""

    id: str = Field(description="Stable short id, e.g. 'I1', 'I2'")
    kind: ItemKind
    text: str = Field(description="Verbatim or near-verbatim quote from the plan")
    line_start: int = Field(ge=1, description="1-indexed start line in the source plan")
    line_end: int = Field(ge=1, description="1-indexed end line in the source plan")


class Extraction(BaseModel):
    title: str
    summary: str = Field(description="One-sentence summary of what the plan proposes")
    items: list[Item]


def number_lines(text: str) -> str:
    """Annotate each line with its 1-indexed number, for the LLM to cite."""
    return "\n".join(f"{i + 1:4d}| {line}" for i, line in enumerate(text.splitlines()))


def extract(plan_markdown: str, session: Session | None = None) -> Extraction:
    prompt = render("extractor", numbered_plan=number_lines(plan_markdown))
    return complete_json(prompt, Extraction, session=session)  # type: ignore[return-value]
