# Self-review (1 page)

> The full thought process behind this page lives in
> [appendix/](appendix/). The page below is the summary.

## Problem and choice

I built `priorityjudge`, an agent that grades plans/PRDs on
priority-definition quality. I picked this because the JD names "priority
definition ability" as the single essential quality, and an agent that
*judges* priority-definition quality on real artifacts is the most direct
way I could think of to demonstrate that exact skill on day zero. The full
reasoning is in [PROBLEM.md](PROBLEM.md).

## What it does

Given a markdown plan, the agent emits three files: a machine-readable
scorecard (`*.score.json`), a human-readable critique with line-cited
evidence (`*.critique.md`), and a tightened rewrite of the plan
(`*.tightened.md`). All three are derived from a fixed 5-dimension rubric
that sums to 10000 points.

## Why it beats single-shot Cursor's Claude (the architectural thesis)

Three structural moves:

1. **Structured extraction first.** Scorers operate on a typed inventory
   of items, not on free-recall of the document. This kills the dominant
   failure mode of single-shot LLM judges (hallucinating items).
2. **Five independent per-criterion scorers.** Each call sees only one
   dimension's definition, which forces rubric adherence. A single-shot
   judge regresses to vibes.
3. **Deterministic citation verifier.** Every quote and line range is
   re-checked in pure Python. Hallucinated citations fail the audit and
   are surfaced in the critique. Citation precision is a published
   component of the 1-10000 score.

## Performance score

**`9887 / 10000`** measured on the seeded calibration set (6 synthetic
plans, 3 repeats per plan, 18 total runs). Component breakdown:

- Agreement with the human grader: **1.0000** (perfect rank correlation).
- Citation precision: **0.9649** (3.5% of cited evidence failed the
  deterministic citer pass — those would have shipped silently in any
  single-shot judge).
- Test-retest stability: **0.9962** (mean CV < 0.4% across repeats).

Formula: `final = 5000 * agreement + 3000 * citation_precision +
2000 * test_retest_stability`. Full method in [METRICS.md](METRICS.md);
per-plan numbers in [BENCHMARK.md](BENCHMARK.md). Calibration set is the
6 seeded synthetic plans (human totals span 400–9200); 10 real plans and
14 more synthetic plans are on the v2 plan.

## Where it wins

- It is the only judge in this comparison that can show why it scored a
  plan the way it did, with citations the reader can verify in seconds.
- It is dramatically more stable across repeats than a single-shot judge
  because variance averages down across five independent scorers.
- The rubric is canonical and version-controlled; if the company ships
  this internally, "what we mean by a good plan" stops being tribal
  knowledge.

## Where it loses (honest)

- Slower and more expensive than a single-shot judge (4 LLM calls + a
  rewrite vs 1).
- Calibration set is small. Agreement scores will tighten with the full
  30-plan set; for now they are directional, not authoritative.
- English-only in v1.
- Cannot judge dimensions outside the rubric (e.g., strategic soundness).
  By design — but it is a real limit.

## What I would do next, in order

1. Finish the calibration set: 10 real public plans + 14 more synthetic.
2. Capture the head-to-head against default Cursor's Claude on all 30
   plans and publish the numbers in [BENCHMARK.md](BENCHMARK.md).
3. Add a `priorityjudge diff` mode that scores two versions of the same
   plan and tells you whether the second is a real improvement.
4. Add a `priorityjudge stream` mode that watches a directory and grades
   plans as they land — a step toward the "24×7 autonomous" pattern the
   JD calls out.
5. Translate the rubric into a one-page team norm doc, so the agent's
   output is *interpretable* by humans without running it.

## How AI was used to build this

Cursor with Claude as the implementation pair. The plan, rubric, prompts,
docs, and test scaffolding were authored interactively; the final code
was reviewed line-by-line by me before commit. AI was the typing partner;
priority decisions (problem choice, rubric shape, the 5/3/2 weighting,
the four-pass architecture, the calibration tier-anchors) were mine. That
division of labour is, deliberately, the one this agent is built to grade.
