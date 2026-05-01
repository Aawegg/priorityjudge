"""Compute the 1-10000 performance score for priorityjudge.

Final score is a weighted sum of three normalised components:

    final = 5000 * agreement_with_humans
          + 3000 * citation_precision
          + 2000 * test_retest_stability

Each component is in [0, 1]. The weights match METRICS.md and the README.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parent.parent
CALIBRATION = REPO / "calibration"
RUNS = REPO / "benchmarks" / "runs"

WEIGHT_AGREEMENT = 5000
WEIGHT_CITATIONS = 3000
WEIGHT_STABILITY = 2000


@dataclass
class Components:
    agreement: float  # [0, 1]
    citation_precision: float  # [0, 1]
    test_retest_stability: float  # [0, 1]
    n_plans: int
    n_repeats: int

    def total(self) -> int:
        raw = (
            WEIGHT_AGREEMENT * self.agreement
            + WEIGHT_CITATIONS * self.citation_precision
            + WEIGHT_STABILITY * self.test_retest_stability
        )
        return int(round(raw))


def _load_expected() -> dict[str, int]:
    """Map plan id -> human-rated total."""
    out: dict[str, int] = {}
    for sub in ("synthetic", "real"):
        for path in sorted((CALIBRATION / sub).glob("*/expected.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            out[data["id"]] = int(data["totals"]["total"])
    return out


def _load_runs(run_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Map plan id -> list of run cards (one per repeat)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(run_dir.glob("*/repeat-*.score.json")):
        plan_id = path.parent.name
        card = json.loads(path.read_text(encoding="utf-8"))
        out.setdefault(plan_id, []).append(card)
    return out


def _agreement(expected: dict[str, int], actual: dict[str, int]) -> float:
    """Spearman rho mapped from [-1, 1] to [0, 1]. Requires >= 2 plans."""
    common = sorted(set(expected) & set(actual))
    if len(common) < 2:
        return 0.0
    xs = [expected[k] for k in common]
    ys = [actual[k] for k in common]
    rho, _ = spearmanr(xs, ys)
    if rho is None or math.isnan(rho):
        return 0.0
    return (rho + 1) / 2


def _citation_precision(runs: dict[str, list[dict[str, Any]]]) -> float:
    """Mean citation_precision across all runs."""
    values = [card["citation_precision"] for cards in runs.values() for card in cards]
    return statistics.mean(values) if values else 0.0


def _test_retest_stability(runs: dict[str, list[dict[str, Any]]]) -> float:
    """1 - mean coefficient-of-variation of total scores per plan, clamped to [0, 1]."""
    cvs: list[float] = []
    for cards in runs.values():
        if len(cards) < 2:
            continue
        totals = [card["total"] for card in cards]
        mean = statistics.mean(totals)
        if mean == 0:
            continue
        stdev = statistics.stdev(totals)
        cvs.append(stdev / mean)
    if not cvs:
        return 1.0  # no repeats means we cannot punish or credit
    return max(0.0, 1.0 - statistics.mean(cvs))


def compute(run_dir: Path) -> Components:
    expected = _load_expected()
    runs = _load_runs(run_dir)
    actual_means: dict[str, int] = {
        pid: int(round(statistics.mean(c["total"] for c in cards)))
        for pid, cards in runs.items()
    }
    return Components(
        agreement=_agreement(expected, actual_means),
        citation_precision=_citation_precision(runs),
        test_retest_stability=_test_retest_stability(runs),
        n_plans=len(actual_means),
        n_repeats=max((len(c) for c in runs.values()), default=0),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs",
        type=Path,
        default=RUNS / "priorityjudge",
        help="Directory of benchmark runs (default: benchmarks/runs/priorityjudge)",
    )
    args = parser.parse_args()
    if not args.runs.is_dir():
        raise SystemExit(
            f"Run directory not found: {args.runs}\n"
            "Run benchmarks/run_benchmark.py first."
        )
    c = compute(args.runs)
    print(f"plans:               {c.n_plans}")
    print(f"repeats per plan:    {c.n_repeats}")
    print(f"agreement:           {c.agreement:.4f}")
    print(f"citation_precision:  {c.citation_precision:.4f}")
    print(f"retest_stability:    {c.test_retest_stability:.4f}")
    print()
    print(f"FINAL SCORE: {c.total()} / 10000")


if __name__ == "__main__":
    main()
