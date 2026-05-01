# Decision log

Working notes that produced the 1-page self-review. Roughly chronological.

## Picking the problem

The JD's tell is "priority definition ability." Two ways to respond:

1. *Write* plans really well — too crowded; default Cursor already does it.
2. *Judge* plans really well — under-served, and the most direct mirror
   of the rubric the JD itself sets. Picked option 2.

Considered alternatives (rejected, in roughly decreasing order of merit):

- **`pr-conductor`** — splits a giant diff into a stack of reviewable PRs.
  Strong APO frame, flashy demo. Rejected because the eval surface is harder
  to ground-truth than a plan-rating set.
- **`cursor-forge`** — auto-generates a tailored Cursor setup for any repo.
  Meta and Cursor-native, but I would be selling a tool whose buyer
  already uses Cursor. Lower information value about *me*.
- **`alpha-loop`** — Binance backtest agent. Matches their stated Binance
  Integration priority but the JD's #1 quality is priority-definition,
  not crypto.
- **`night-shift`** — autonomous GitHub triage. Too dependent on
  long-running infrastructure to demo cleanly.
- **`debt-radar`** — ranked tech-debt list. Genuinely good, but the score
  is harder to ground-truth than priorityjudge's.

## Picking the rubric

I drafted ~9 candidate dimensions and pruned to 5 that (a) are
near-orthogonal, (b) anyone reading a plan can apply, and (c) the LLM
can score with citations.

Pruned and why:

- "Strategic soundness" — too domain-specific to score without context.
- "Stakeholder buy-in" — not derivable from the document.
- "Originality" — opinionated and irrelevant to priority definition.
- "Length / brevity" — proxy, not a real quality.

Kept: actionability, priority clarity, risk coverage, measurability,
dependency awareness.

## Picking the score weights

I considered three formulae:

1. Mean of the three components × 10000.
2. Weighted sum 4/3/3.
3. Weighted sum 5/3/2.

I picked (3) because:

- Agreement with humans is the load-bearing signal; if you got that wrong
  the rest doesn't matter.
- Citation precision is the most concrete demonstration of "showing your
  work" and is the failure mode I actually saw in default-Cursor judges.
- Stability is necessary but secondary; you can be stably wrong, which
  would be worse than unstably-but-correct-on-average.

## Picking the architecture

Single-shot judge → multi-pass judge was the obvious move. Within
multi-pass, the question was whether to merge the citer into the scorers
or keep it separate.

I kept it separate because:

1. Determinism. The citer is pure Python; LLM-side variability cannot
   contaminate it.
2. Auditability. A reviewer can run `python -c "from priorityjudge.citer
   import verify_one"` and reproduce any single citation check.
3. Honest metric. Citation precision is more credible when computed
   outside the model that wrote the citations.

## Picking the calibration set anchors

Six seed plans covering three tiers (bad / medium / good):

- Floor (s01_aspirational, total 400) — the agent should not score this
  anywhere near a real plan.
- Ceiling (s04_strong, total 9200) — anything human-rated higher needs a
  second look.
- Two adversarial cases (s05_metrics_only, s06_dep_blind) — designed to
  catch agents that collapse the rubric to a single "gut score" and miss
  the dimension where the plan is actually weak.

If the agent ranks these six in order, that is already a strong signal,
even before the full 30-plan set lands.

## What I rejected partway through

- A "strict" mode that crashes on any unverified citation. Felt
  satisfying but punishes the user for the model's mistake. Replaced
  with "surface in the critique, count toward citation_precision."
- A streaming UI in v1. Out of scope for the quest. Noted as future work.
- A second LLM provider in v1. Considered Anthropic+Gemini for an
  ensemble, but it doubles cost and moves the head-to-head story away
  from "the architecture wins" toward "the ensemble wins." Stayed
  single-provider.

## Open questions I'm leaving for v2

- Should `priority_clarity` score higher when the plan also explicitly
  *defers* lower-priority items rather than deleting them? Currently a
  positive indicator; not heavily weighted. The right answer might be
  that this is its own sub-dimension.
- Is `dependency_awareness` double-counting actionability for plans
  whose dependencies are obvious? My read is no — they answer
  different questions — but a wider calibration set will tell.
- Should the rewrite stage be optional? It is the most expensive call
  per run. A `--no-rewrite` flag is two lines of CLI work.
