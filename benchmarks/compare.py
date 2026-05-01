"""Print a head-to-head scoreboard between priorityjudge and the baseline.

Reads `benchmarks/runs/priorityjudge/` and `benchmarks/runs/baseline_singleshot/`,
runs the same scoring metric over each, and prints one table.

Usage:
    python benchmarks/compare.py
"""

from __future__ import annotations

from pathlib import Path

from benchmarks.score import compute

REPO = Path(__file__).resolve().parent.parent
RUNS = REPO / "benchmarks" / "runs"

SYSTEMS = (
    ("priorityjudge", RUNS / "priorityjudge"),
    ("baseline (single-shot)", RUNS / "baseline_singleshot"),
)


def _row(name: str, run_dir: Path) -> tuple[str, str, str, str, str, str]:
    if not run_dir.is_dir():
        return (name, "-", "-", "-", "-", "no runs found")
    c = compute(run_dir)
    return (
        name,
        str(c.total()),
        f"{c.agreement:.4f}",
        f"{c.citation_precision:.4f}",
        f"{c.test_retest_stability:.4f}",
        f"{c.n_plans} plans x {c.n_repeats} repeats",
    )


def main() -> None:
    headers = ("system", "score / 10000", "agreement", "citations", "stability", "n")
    rows = [_row(name, path) for name, path in SYSTEMS]

    widths = [
        max(len(headers[i]), *(len(r[i]) for r in rows)) for i in range(len(headers))
    ]

    def fmt(cells: tuple[str, ...]) -> str:
        return "  ".join(c.ljust(widths[i]) for i, c in enumerate(cells))

    print(fmt(headers))
    print(fmt(tuple("-" * w for w in widths)))
    for r in rows:
        print(fmt(r))


if __name__ == "__main__":
    main()
