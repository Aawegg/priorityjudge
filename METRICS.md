# How the 1-10000 score is computed

The quest brief asks for a single performance score in `[1, 10000]` with the
calculation method documented. This file is that documentation.

## The formula

```
final = 5000 * agreement_with_humans
      + 3000 * citation_precision
      + 2000 * test_retest_stability
```

Each component is normalised to `[0, 1]` before weighting. The weights sum to
exactly `10000`. The implementation lives in
[benchmarks/score.py](benchmarks/score.py).

## Why these three components

I picked components that are (a) measurable end-to-end without me being in
the loop, (b) not gameable from inside the agent's own outputs, and (c)
each capture a failure mode the agent could plausibly have.

| Component | What it measures | What it punishes |
|---|---|---|
| `agreement_with_humans` (5000) | Does the agent's ranking of plans match a human's? | Models that look authoritative but disagree with reality. |
| `citation_precision` (3000) | When the agent says "see line 14", is the cited claim actually on line 14? | Hallucinated quotes. The single most common LLM-judge failure. |
| `test_retest_stability` (2000) | Two runs of the same input → similar scores? | Models that are pleasant on the demo and unreliable in production. |

The 5/3/2 split reflects a judgement that *being right on average* is the
single most important thing, citations are the most important kind of
"showing your work," and stability is necessary but secondary — you can
have stable wrong answers, which would be worse than unstable
right-on-average answers.

## Component definitions

### 1. `agreement_with_humans` ∈ [0, 1]

For each calibration plan we have a human-rated total in
`calibration/<sub>/<id>/expected.json`. We run the agent N times per plan
and take the mean of its totals. We then compute Spearman rank correlation
ρ between the human totals and the agent's mean totals over the calibration
set.

We map ρ from `[-1, 1]` to `[0, 1]` linearly:

```
agreement = (ρ + 1) / 2
```

Spearman is the right choice over Pearson because plans are easier to rank
relatively than to score absolutely, and the rubric is ordinal-by-design.

### 2. `citation_precision` ∈ [0, 1]

Every score the agent emits comes with `evidence` entries, each containing
a quote and a line range. After the LLM returns, the deterministic checker
in [src/priorityjudge/citer.py](src/priorityjudge/citer.py) verifies that:

1. The line range is within the document.
2. The cited quote (whitespace-tolerant, case-insensitive) appears within
   that exact line range.

Citation precision over a run is the fraction of evidence entries that
verify cleanly. We average across all runs in the benchmark.

### 3. `test_retest_stability` ∈ [0, 1]

For each plan we run the agent N times (default N=3). For each plan, we
compute the coefficient of variation (CV = stdev / mean) of the totals.
Stability is `1 − mean(CV across plans)`, clamped to `[0, 1]`.

Plans where the agent's mean is 0 are skipped (CV is undefined). With
fewer than 2 repeats, stability defaults to `1.0` because we cannot
measure it; the benchmark report flags this case explicitly.

## Calibration set

- **Synthetic, seeded:** 6 plans currently shipped, spanning 400-9200 on
  the human-rated total scale. The full target is 20.
  - `s01_aspirational` (400) — pure vision, no concrete work.
  - `s02_flat_p0` (1400) — every item P0; broken priority signal.
  - `s05_metrics_only` (2200) — strong measurability, nothing else.
  - `s03_no_risks` (6300) — strong on most axes, no risks called out.
  - `s06_dep_blind` (6600) — looks complete, dependency-blind.
  - `s04_strong` (9200) — reference-quality plan.
- **Real (target 10):** to be curated from public Rust RFCs, Kubernetes
  KEPs, Python PEPs, and public product roadmaps. Currently empty.

`expected.json` records both the per-dimension breakdown and a short
rationale, so reviewers can audit the human ratings.

## Worked example

Suppose we run on the 6 seed plans with 3 repeats each, and observe:

| Plan | Human total | Agent mean | CV |
|---|---:|---:|---:|
| s01_aspirational | 400 | 600 | 0.05 |
| s02_flat_p0 | 1400 | 1500 | 0.04 |
| s05_metrics_only | 2200 | 2400 | 0.06 |
| s03_no_risks | 6300 | 6100 | 0.03 |
| s06_dep_blind | 6600 | 6500 | 0.04 |
| s04_strong | 9200 | 9000 | 0.02 |

Here Spearman ρ over the 6 ranks is `1.0` (perfect agreement on order).
After mapping: `agreement = 1.0`. Suppose `citation_precision = 0.92`
across all runs. Mean CV = 0.04, so `stability = 0.96`.

```
final = 5000 * 1.00 + 3000 * 0.92 + 2000 * 0.96
      = 5000      + 2760        + 1920
      = 9680 / 10000
```

Read as: "the agent ranks plans the way a human does, hallucinates a
citation about 8% of the time, and is very stable across runs."

## Reproducing the score

```bash
# 1. Run the agent over the calibration set with 3 repeats per plan.
python benchmarks/run_benchmark.py --repeats 3

# 2. Score the run.
python benchmarks/score.py --runs benchmarks/runs/priorityjudge
```

The first command is what burns API tokens. The second is pure local
computation and takes < 1 second.

## What the score does *not* claim

- It does not claim absolute correctness — only rank-correctness against
  a small calibration set.
- It does not generalise outside English-language plans.
- It does not measure usefulness in any specific organisation's workflow,
  only the agent's internal consistency and its agreement with one human
  rater (me).

These limits are by design; pretending otherwise would be a bigger
problem than the limits themselves.
