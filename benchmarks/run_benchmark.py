"""Run priorityjudge over the calibration set with N repeats.

Usage:
    python benchmarks/run_benchmark.py --repeats 3

Outputs are written under `benchmarks/runs/priorityjudge/<plan_id>/repeat-<i>.score.json`,
where <plan_id> is the directory name of the calibration plan.

This script needs GEMINI_API_KEY in the environment.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from priorityjudge.citer import verify_all
from priorityjudge.extractor import extract
from priorityjudge.llm import Session
from priorityjudge.scorers import score_all
from priorityjudge.synthesizer import synthesize

REPO = Path(__file__).resolve().parent.parent
CALIBRATION = REPO / "calibration"
RUNS = REPO / "benchmarks" / "runs" / "priorityjudge"


def _iter_plans() -> list[Path]:
    out: list[Path] = []
    for sub in ("synthetic", "real"):
        out.extend(sorted((CALIBRATION / sub).glob("*/plan.md")))
    return out


def _run_once(plan_path: Path, out_dir: Path, repeat: int) -> dict:
    plan_text = plan_path.read_text(encoding="utf-8")
    session = Session()
    extraction = extract(plan_text, session=session)
    scores = score_all(extraction, plan_text, session=session)
    verifications = verify_all(plan_text, scores)
    model = os.environ.get("PRIORITYJUDGE_MODEL", "gemini-3.1-pro-preview")
    card, _critique, _tightened = synthesize(
        plan_path,
        plan_text,
        extraction,
        scores,
        verifications,
        model=model,
        session=session,
        write=False,
    )

    payload = card.model_dump()
    payload["repeat"] = repeat
    payload["tokens"] = session.total_tokens()
    payload["elapsed_ms"] = session.total_ms()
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

    print(f"Benchmarking {len(plans)} plan(s) x {args.repeats} repeat(s).")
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
