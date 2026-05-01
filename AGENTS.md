# AGENTS.md

Guidance for any AI agent (Cursor, Codex, Claude Code, etc.) operating on this
repository.

## What this repo is

`priorityjudge` is a multi-pass agent that grades a plan/PRD on five rubric
dimensions, line-cites its evidence into the original document, and emits a
tightened rewrite. The entire scoring contract is encoded in
`src/priorityjudge/rubric.py`.

## How to make changes safely

- Treat `src/priorityjudge/rubric.py` as canonical. If you alter a dimension's
  name, key, weight, or `0-2000` cap, propagate the change to all prompts under
  `prompts/`, to `METRICS.md`, and to any sample outputs in `samples/`.
- Every LLM call must go through `src/priorityjudge/llm.py`. That wrapper is
  where retries, structured-output mode, and cost accounting live. The wrapper
  uses the `google-genai` SDK and reads `GEMINI_API_KEY` from the environment.
- All structured outputs are Pydantic models. Add new fields by extending the
  model in the relevant module, then update the synthesizer.
- Do not add comments that narrate the obvious. Comments earn their place by
  explaining intent, trade-offs, or constraints.

## Pipeline at a glance

```
plan.md
   │
   ▼
[extractor] ── structured_items.json
   │
   ▼
[scorers × 5] ── per_criterion_scores.json
   │
   ▼
[citer] ── verified_citations.json
   │
   ▼
[synthesizer]
   │
   ├── plan.score.json
   ├── plan.critique.md
   └── plan.tightened.md
```

## When in doubt

1. Read `PROBLEM.md` to understand why this agent exists.
2. Read `METRICS.md` to understand how the 1-10000 score is computed.
3. Read `BENCHMARK.md` to see how this agent compares to default Cursor's
   single-shot Claude.

## Hard rules

- Never log API keys, never template them into prompts, never write them to
  disk outside `.env` (which is gitignored).
- Never commit calibration files with the human rating in them as a single PR
  with the prompt that scores them — keep `expected.json` separate so
  reviewers can see we are not training on the test set.
- Determinism matters. `temperature=0` for all scoring calls. Any randomness in
  tests must be seeded.
