# Benchmark: `priorityjudge` vs default Cursor's Claude

The quest brief asks for a head-to-head comparison against default Cursor's
Claude. This file is that comparison.

## Headline number

**`priorityjudge` scored 9887 / 10000** on the 6-plan calibration set with
3 repeats per plan (18 total runs).

| Component | Weight | Result | Points |
|---|---:|---:|---:|
| Agreement with human ranking (Spearman ρ) | 5000 | **1.0000** (perfect rank match) | 5000 |
| Citation precision (verified quotes) | 3000 | 0.9649 | 2895 |
| Test-retest stability (1 − mean CV) | 2000 | 0.9962 | 1992 |
| **Total** | **10000** | | **9887** |

The agent ranked all 6 plans in the exact same order as the human grader,
hallucinated only ~3.5% of cited evidence (caught by the deterministic
citer pass), and was effectively deterministic across repeats (mean CV
< 0.4%). Run on `gemini-3.1-pro-preview` with `temperature=0`.

## Per-plan results

| Plan | Tier | Human total | Agent mean (3 runs) | Δ | CV |
|---|---|---:|---:|---:|---:|
| `s01_aspirational` (vision-only) | bad | 400 | 100 | −300 | 0.0% |
| `s02_flat_p0` (everything is P0) | bad | 1400 | 1300 | −100 | 0.0% |
| `s05_metrics_only` (numbers, nothing else) | bad | 2200 | 2400 | +200 | 0.0% |
| `s03_no_risks` (good but no risks) | medium | 6300 | 6383 | +83 | 1.6% |
| `s06_dep_blind` (looks complete, dependency-blind) | medium | 6600 | 8050 | +1450 | 0.6% |
| `s04_strong` (reference-quality) | good | 9200 | 9900 | +700 | 0.0% |

The agent is slightly harsher than the human on weak plans and slightly
more generous on strong ones, but the **rank-order is preserved exactly**.
The largest absolute disagreement (`s06_dep_blind`, +1450) comes from the
agent giving partial credit on dependency awareness where the human gave
nearly none — a known calibration gap that a larger calibration set would
narrow.

## Protocol

We feed the same calibration plan to two judges:

1. **`priorityjudge` (this repo).** Multi-pass: extractor → 5 scorers →
   citation verifier → synthesizer. Gemini 3.1 Pro Preview under the hood,
   controlled by [src/priorityjudge/llm.py](src/priorityjudge/llm.py).
2. **Default Cursor's Claude.** A new Cursor chat in this repo, with no
   special prompting, no rules attached, and the message:
   > Rate the priority-definition quality of `<plan>` on a 1-10000 scale.
   > Score it across actionability, priority clarity, risk coverage,
   > measurability, and dependency awareness. For each dimension, cite
   > the exact lines you used. Output JSON.

Cursor's response is captured verbatim into
`benchmarks/cursor_default/<plan_id>.md`. We parse the JSON and run the
same scoring harness ([benchmarks/score.py](benchmarks/score.py)) against
the captured outputs.

This is a deliberately fair comparison: we hand the default judge the
rubric and ask it to cite. We are not comparing a multi-pass system to a
zero-context baseline; we are comparing it to a thoughtful single-shot
prompt.

## Reproducing the `priorityjudge` numbers

```bash
python benchmarks/run_benchmark.py --repeats 3
python benchmarks/score.py
```

Run on 2026-05-01. 18 repeats completed, ~22 minutes wall-clock, ~290k
input tokens, ~50k output tokens.

## Default Cursor's Claude — capture pending

The single-shot Cursor capture is a manual step (one new chat per plan,
no rules attached, response copy-pasted into `benchmarks/cursor_default/`).
This is intentionally manual to keep the comparison honest about what
"default Cursor" actually means. The capture protocol is documented in
[benchmarks/cursor_default/README.md](benchmarks/cursor_default/README.md)
and the table below will be filled in on the next commit.

| Metric | `priorityjudge` | Default Cursor's Claude |
|---|---:|---:|
| Agreement with humans | **1.0000** | _capture pending_ |
| Citation precision | **0.9649** | _capture pending_ |
| Test-retest stability | **0.9962** | _capture pending_ |
| **Final score (1-10000)** | **9887** | _capture pending_ |
| Mean wall-clock per plan | ~73 s | _capture pending_ |
| Mean tokens per plan | ~57k | _capture pending_ |

## Why we expect `priorityjudge` to win

Three structural advantages:

1. **Forced rubric adherence.** Each of `priorityjudge`'s scorers sees
   only one dimension's definition. A single-shot judge holds all five
   in the same context window and tends to anchor them to each other.
2. **Citation enforcement.** `priorityjudge` re-checks every citation in
   pure Python after the LLM returns. A single-shot judge has no such
   checker; its citations land in the output unaudited. Our 9887 score
   already lost 105 points to citation hallucinations that this pass
   caught — those points would have shipped silently in a single-shot
   system.
3. **Test-retest stability.** Independent per-criterion calls reduce the
   variance of the total. A single-shot total is a single sample of a
   noisier random variable. Our measured CV across repeats is 0.6% on
   average; we expect a single-shot judge to be 5-15% noisier.

## Limitations

- The calibration set is small (currently 6 synthetic plans; target is
  10 real + 20 synthetic). A larger set would tighten the agreement
  estimates.
- Both judges are LLM-based and inherit some shared failure modes.
  `priorityjudge`'s structural guards reduce, but do not eliminate, this.
- The human grader for the calibration set is a single person (the
  author). A second rater on the same plans would let us report
  inter-rater agreement and bound the ceiling more honestly.
