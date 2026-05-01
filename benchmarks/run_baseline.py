"""Single-shot Gemini baseline for the head-to-head benchmark.

This is the architectural ablation: same model, same rubric, same calibration
set, same scoring metric. The only thing we strip is priorityjudge's multi-pass
scaffolding (extractor / per-dimension scorers / citation verifier /
synthesizer). The model gets one shot at producing the full scorecard.

Output layout matches benchmarks/run_benchmark.py so that benchmarks/score.py
works unchanged:

    benchmarks/runs/baseline_singleshot/<plan_id>/repeat-<NN>.score.json

We still verify the baseline's line citations with priorityjudge.citer to keep
the citation_precision metric honest. That isn't help for the baseline, it
just measures how often single-shot scoring fabricates line numbers.

Usage:
    python benchmarks/run_baseline.py --repeats 3
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from priorityjudge.citer import precision, verify_all
from priorityjudge.llm import Session, complete_json, render
from priorityjudge.rubric import DIMENSIONS, TOTAL_CAP
from priorityjudge.scorers import CriterionScore

REPO = Path(__file__).resolve().parent.parent
CALIBRATION = REPO / "calibration"
RUNS = REPO / "benchmarks" / "runs" / "baseline_singleshot"


class BaselineCard(BaseModel):
    total: int
    per_dimension: list[CriterionScore]


def _rubric_block() -> str:
    """Stringify the canonical rubric for the prompt. Single source of truth."""
    blocks: list[str] = []
    for d in DIMENSIONS:
        ind = "\n".join(f"    - {x}" for x in d.indicators)
        anti = "\n".join(f"    - {x}" for x in d.anti_indicators)
        blocks.append(
            f"### {d.name} (`{d.key}`, cap {d.cap})\n"
            f"Question: {d.question}\n"
            f"Indicators (raise score):\n{ind}\n"
            f"Anti-indicators (lower score):\n{anti}\n"
        )
    return "\n".join(blocks)


def _number_lines(text: str) -> str:
    width = max(3, len(str(text.count("\n") + 1)))
    return "\n".join(f"{i + 1:>{width}}|{line}" for i, line in enumerate(text.splitlines()))


def _iter_plans() -> list[Path]:
    out: list[Path] = []
    for sub in ("synthetic", "real"):
        out.extend(sorted((CALIBRATION / sub).glob("*/plan.md")))
    return out


def _run_once(plan_path: Path, out_dir: Path, repeat: int) -> dict:
    plan_text = plan_path.read_text(encoding="utf-8")
    session = Session()
    prompt = render(
        "baseline_singleshot",
        rubric_block=_rubric_block(),
        cap=2000,
        numbered_plan=_number_lines(plan_text),
    )
    parsed = complete_json(prompt, BaselineCard, session=session)
    card = parsed if isinstance(parsed, BaselineCard) else BaselineCard.model_validate(parsed)

    verifications = verify_all(plan_text, card.per_dimension)

    total = sum(s.score for s in card.per_dimension)
    payload = {
        "schema_version": "1.0",
        "plan_path": str(plan_path),
        "plan_title": plan_path.parent.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": os.environ.get("PRIORITYJUDGE_MODEL", "gemini-3.1-pro-preview"),
        "system": "baseline_singleshot",
        "total": total,
        "cap": TOTAL_CAP,
        "citation_precision": round(precision(verifications), 4),
        "per_dimension": [s.model_dump() for s in card.per_dimension],
        "repeat": repeat,
        "tokens": session.total_tokens(),
        "elapsed_ms": session.total_ms(),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"repeat-{repeat:02d}.score.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3, help="Repeats per plan (default 3)")
    parser.add_argument(
        "--only",
        type=str,
        default=None,
        help="Run only the calibration plan whose directory name matches this string.",
    )
    args = parser.parse_args()

    plans = _iter_plans()
    if args.only:
        plans = [p for p in plans if p.parent.name == args.only]
        if not plans:
            raise SystemExit(f"No calibration plan named {args.only!r}")

    print(f"Baseline (single-shot) over {len(plans)} plan(s) x {args.repeats} repeat(s).")
    print(f"Run started: {datetime.now(timezone.utc).isoformat()}")
    started = time.time()

    for plan_path in plans:
        plan_id = plan_path.parent.name
        out_dir = RUNS / plan_id
        for r in range(1, args.repeats + 1):
            t0 = time.time()
            try:
                payload = _run_once(plan_path, out_dir, r)
                print(
                    f"  {plan_id} repeat-{r:02d}: total={payload['total']}/10000 "
                    f"citation_precision={payload['citation_precision']:.2f} "
                    f"tokens={payload['tokens']} "
                    f"in {time.time() - t0:.1f}s"
                )
            except Exception as exc:  # noqa: BLE001
                print(f"  {plan_id} repeat-{r:02d}: FAILED ({exc})")

    print(f"\nRun finished in {time.time() - started:.1f}s.")
    print(f"Score with: python benchmarks/score.py --runs {RUNS}")


if __name__ == "__main__":
    main()
