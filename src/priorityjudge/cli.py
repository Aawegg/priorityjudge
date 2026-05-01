"""CLI entrypoint: `priorityjudge score path/to/plan.md`."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from priorityjudge.citer import verify_all
from priorityjudge.extractor import extract
from priorityjudge.llm import Session
from priorityjudge.rubric import DIMENSIONS
from priorityjudge.scorers import score_all
from priorityjudge.synthesizer import synthesize

console = Console()


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging.")
def main(verbose: bool) -> None:
    """priorityjudge — grade plans/PRDs on priority-definition quality."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@main.command()
@click.argument("plan", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--no-write",
    is_flag=True,
    help="Print the score to stdout but do not write output files.",
)
def score(plan: Path, no_write: bool) -> None:
    """Score a single plan and write .score.json / .critique.md / .tightened.md next to it."""
    plan_text = plan.read_text(encoding="utf-8")
    session = Session()

    with console.status("[bold]Pass 1: extracting structured items..."):
        extraction = extract(plan_text, session=session)
    console.print(f"[green]extracted[/green] {len(extraction.items)} items")

    with console.status("[bold]Pass 2: scoring 5 dimensions..."):
        scores = score_all(extraction, plan_text, session=session)

    with console.status("[bold]Pass 3: verifying citations..."):
        verifications = verify_all(plan_text, scores)

    with console.status("[bold]Pass 4: synthesizing critique and rewrite..."):
        model = os.environ.get("PRIORITYJUDGE_MODEL", "gemini-3.1-pro-preview")
        card, _critique, _tight = synthesize(
            plan,
            plan_text,
            extraction,
            scores,
            verifications,
            model=model,
            session=session,
            write=not no_write,
        )

    table = Table(title=f"priorityjudge — {extraction.title}", show_lines=False)
    table.add_column("Dimension")
    table.add_column("Score", justify="right")
    table.add_column("Verdict")
    for s in card.per_dimension:
        dim_name = next(d.name for d in DIMENSIONS if d.key == s.key)
        table.add_row(dim_name, f"{s.score} / {s.cap}", s.one_line_verdict)
    table.add_section()
    table.add_row("[bold]TOTAL", f"[bold]{card.total} / {card.cap}", "")
    console.print(table)
    console.print(
        f"citation_precision={card.citation_precision:.1%}  "
        f"tokens={session.total_tokens()}  "
        f"elapsed={session.total_ms() / 1000:.1f}s"
    )
    if not no_write:
        console.print(f"[dim]wrote[/dim] {plan.with_suffix(plan.suffix + '.score.json')}")
        console.print(f"[dim]wrote[/dim] {plan.with_suffix(plan.suffix + '.critique.md')}")
        console.print(f"[dim]wrote[/dim] {plan.with_suffix(plan.suffix + '.tightened.md')}")


@main.command(name="rubric")
def show_rubric() -> None:
    """Print the canonical rubric."""
    table = Table(title="priorityjudge rubric (0-10000)")
    table.add_column("Key")
    table.add_column("Name")
    table.add_column("Cap", justify="right")
    table.add_column("Question")
    for d in DIMENSIONS:
        table.add_row(d.key, d.name, str(d.cap), d.question)
    console.print(table)


if __name__ == "__main__":
    main()
    sys.exit(0)
