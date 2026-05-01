# Loom script (5-7 minutes)

> Beat-by-beat outline for the proof-of-work video. The JD requires the UI
> *and* terminal logs to be visible; do not just talk over the camera.
> Aim for ~6 minutes total. Speak slowly enough that auto-captions transcribe
> cleanly.

## 0. Cold open (10s)

> "Hi, I'm <name>. This is `priorityjudge` — an agent that grades plans
> and PRDs on priority-definition quality. The whole demo is going to run
> on screen so you can see the logs."

Show: terminal in the project root. Cursor open on the right with the repo
file tree visible.

## 1. The thesis, on screen (30s)

Open `PROBLEM.md` in Cursor. Highlight the "Why this problem?" section
with the cursor as you say:

> "The JD names priority-definition ability as the single essential
> quality. Default Cursor's Claude is great at *writing* plans. This agent
> *grades* them. That's a different product, and it's the one the JD's
> rubric implies you need."

## 2. Show the rubric (30s)

In the terminal:

```bash
priorityjudge rubric
```

While the table prints:

> "Five dimensions, each capped at 2000 points, summing to 10000.
> Actionability, priority clarity, risk coverage, measurability,
> dependency awareness. The whole scoring contract lives in
> `src/priorityjudge/rubric.py` — single source of truth. Every prompt
> derives from this file."

Open `src/priorityjudge/rubric.py` briefly. Scroll to show the 5 dataclass
entries and the `assert TOTAL_CAP == 10000`.

## 3. Run on a sample plan (90s)

In the terminal:

```bash
cat samples/sample_plan.md
priorityjudge score samples/sample_plan.md
```

Narrate while the four passes run:

> "Pass one extracts a typed inventory of the plan. Pass two runs five
> independent scorers, one per rubric dimension. Pass three is a pure-
> Python verifier that checks every quote actually appears at the cited
> line range — that's the part that catches hallucinations. Pass four
> writes the scorecard, the critique, and a tightened rewrite."

When the table prints, pause. Read out the lowest-scoring dimension and
its verdict. Then:

```bash
ls samples/
cat samples/sample_plan.md.score.json | head -40
```

Show the JSON. Then open `samples/sample_plan.md.critique.md` in Cursor
and scroll through the citations. Click into one of the cited lines in
the original plan to show the line-range matches.

## 4. Show the architectural difference (60s)

Open Cursor chat (default Claude, no rules attached). Paste:

> "Rate the priority-definition quality of `samples/sample_plan.md` on
> a 1-10000 scale across actionability, priority clarity, risk coverage,
> measurability, and dependency awareness. Cite the lines you used.
> Output JSON."

Wait for response. Compare:

> "Notice — default Cursor gives me a number, but its citations aren't
> verified. If it hallucinates a quote, nothing flags it. `priorityjudge`
> rejects unverified citations and surfaces them in the critique. That's
> the structural advantage."

## 5. Show the metric (45s)

Open `METRICS.md`. Highlight the formula:

> "5000 points for agreement with human ranking, 3000 for citation
> precision, 2000 for test-retest stability. Each component is in
> zero-to-one before weighting. The implementation is here..."

Open `benchmarks/score.py`. Scroll past the `_agreement`,
`_citation_precision`, `_test_retest_stability` functions.

## 6. Run the benchmark (60s — only if API budget allows)

```bash
python benchmarks/run_benchmark.py --repeats 3
python benchmarks/score.py
```

Read out the final score. If you have already captured the default-Cursor
side, also show `benchmarks/cursor_default/` and the BENCHMARK.md table.

## 7. Tour the safety story (30s)

Show:

```bash
cat .gitignore | head -5
cat .env.example
python -m pytest -q tests/test_no_secrets.py
```

> "API keys live in environment variables. `.env` is gitignored.
> `tests/test_no_secrets.py` scans the repo for common key patterns and
> fails the build if any of them ship. There are no secrets in this repo."

## 8. Close (20s)

> "Source is at `<github URL>`. Self-review is in `SELF_REVIEW.md` —
> one page summary, full appendix linked. Thanks for watching."

End on the terminal showing the green test output.

## Recording tips

- Use a 1280x720 capture; smaller text is unreadable at Loom default sizes.
- Run a dry pass first — the LLM calls take long enough that filler
  silence kills the rhythm.
- If you mis-speak, don't restart. Just say "let me re-do that line" and
  edit the cut in Loom afterward.
- Captions: turn on Loom's auto-caption pass and *re-read* the result
  before sharing. Auto-caption mangles "priorityjudge" about 30% of the
  time; fix it by hand.
