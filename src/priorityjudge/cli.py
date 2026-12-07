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


@main.command(name="repo")
@click.argument(
    "path", type=click.Path(exists=True, file_okay=False, path_type=Path), default="."
)
@click.option("--review-only", is_flag=True, help="Review and report; dispatch no fixers.")
@click.option("--max-fixes", default=3, show_default=True, help="Fixer agents to dispatch.")
@click.option(
    "--min-priority",
    type=click.Choice(["P0", "P1", "P2", "P3"]),
    default="P1",
    show_default=True,
    help="Only fix findings at this priority or higher.",
)
@click.option("--workers", default=3, show_default=True, help="Fixers running in parallel.")
@click.option("--attempts", default=2, show_default=True, help="Tries per fix before giving up.")
@click.option(
    "--test-cmd",
    default="",
    help="Shell command run in each fix's worktree; a regression blocks approval.",
)
@click.option("--focus", default="", help="Steer the review, e.g. 'security of the auth flow'.")
@click.option("--max-findings", default=12, show_default=True)
@click.option(
    "--out",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="Report directory. Default: <repo>/.priorityjudge/<run-id>/",
)
def repo_cmd(
    path: Path,
    review_only: bool,
    max_fixes: int,
    min_priority: str,
    workers: int,
    attempts: int,
    test_cmd: str,
    focus: str,
    max_findings: int,
    out: Path | None,
) -> None:
    """Review a repo, dispatch fixer agents, have reviewer agents check them, report to the owner.

    Fixers work in throwaway git worktrees. Approved fixes become commits on
    their own `priorityjudge/<run>-<finding>` branches; nothing is merged or
    pushed. The owner reads REPORT.md and decides.
    """
    from priorityjudge.llm import LLMError
    from priorityjudge.repo import report
    from priorityjudge.repo.pipeline import RunOptions, run

    opts = RunOptions(
        fix=not review_only,
        max_fixes=max_fixes,
        min_priority=min_priority,  # type: ignore[arg-type]
        workers=workers,
        max_attempts=attempts,
        test_command=test_cmd,
        focus=focus,
        max_findings=max_findings,
        on_event=lambda msg: console.print(f"[dim]·[/dim] {msg}"),
    )
    try:
        result = run(path, opts)
    except (ValueError, LLMError) as exc:
        raise click.ClickException(str(exc)) from exc
    out_dir = out or (path.resolve() / ".priorityjudge" / result.run_id)
    written = report.write(result, out_dir)

    table = Table(title=f"priorityjudge repo — {path.resolve().name}")
    table.add_column("#")
    table.add_column("Pri")
    table.add_column("Finding")
    table.add_column("Fix")
    by_id = {o.finding_id: o for o in result.outcomes}
    for v in result.findings:
        o = by_id.get(v.finding.id)
        fix = o.status if o else ("manual" if not v.finding.auto_fixable else "-")
        if not v.verified:
            fix = "unverified"
        table.add_row(v.finding.id, v.finding.priority, v.finding.title, fix)
    console.print(table)
    approved = [o for o in result.outcomes if o.status == "approved"]
    for o in approved:
        console.print(f"[green]approved[/green] {o.finding_id} on branch [bold]{o.branch}[/bold]")
    console.print(f"tokens={result.total_tokens}  elapsed={result.elapsed_s:.1f}s")
    console.print(f"[bold]owner report:[/bold] {written['report']}")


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
