# priorityjudge

> An APO-native agent that grades plans, PRDs, and roadmaps on
> **priority-definition quality** — with line-cited evidence and a tightened
> rewrite. Runs on Gemini, configured for Cursor.
>
> **Latest score on a 6-plan, 3-repeat calibration set: `9887 / 10000`**
> (perfect rank correlation with the human grader, 96.5% citation precision,
> 99.6% test-retest stability). See [BENCHMARK.md](BENCHMARK.md).

`priorityjudge` exists because the highest-leverage skill in the AI era is no
longer writing the plan — it's deciding *which* plan, in *what order*, and
*why*. Default Cursor's Claude can write a 50-item roadmap in one shot.
`priorityjudge` reads that roadmap and tells you, with citations, where it
stops being a plan and starts being a wishlist.

## What it does

Given any markdown plan, `priorityjudge` writes three files next to it:

| Output | Purpose |
|---|---|
| `<plan>.score.json` | Machine-readable scorecard, one entry per rubric dimension. |
| `<plan>.critique.md` | Human-readable critique with verified line-citations. |
| `<plan>.tightened.md` | Rewrite of the plan that fixes the highest-ROI issues. |

## The rubric

Five dimensions, each capped at 2000 points, summing to **10000**:

1. **Actionability** — could a competent person start work tomorrow?
2. **Priority Clarity** — is the order justified? Are trade-offs named?
3. **Risk Coverage** — are failure modes and assumptions surfaced?
4. **Measurability** — are success criteria observable and falsifiable?
5. **Dependency Awareness** — are blockers and sequencing constraints identified?

The full definitions live in [src/priorityjudge/rubric.py](src/priorityjudge/rubric.py)
and are the canonical source — every prompt under `prompts/` derives from
that file.

## How it works (the part that beats single-shot Cursor)

```
plan.md
   |
   v
[1] extractor       structured items + line ranges
   |
   v
[2] scorers x 5     one per rubric dimension, with cited evidence
   |
   v
[3] citer           deterministically verifies every quote
   |
   v
[4] synthesizer     scorecard + critique + tightened rewrite
```

- **Structured extraction first**: scorers operate on a fixed inventory of
  items, not on free-recall of the document. This is the single biggest
  defense against the "single-shot judge" failure mode where an LLM
  hallucinates items the plan never contained.
- **Five independent per-criterion scorers**: rubric adherence is forced
  because each call sees only one dimension's definition. A single-shot
  judge regresses to vibes; this can't.
- **Deterministic citation verifier**: every quote and line-range is
  re-checked in pure Python after the LLM returns. Hallucinated citations
  fail the audit, and citation precision is a published component of the
  1-10000 metric.

See [BENCHMARK.md](BENCHMARK.md) for calibration results on a 6-plan,
3-repeat synthetic set. The head-to-head against single-shot Gemini and
default Cursor's Claude is set up but not yet run.

## Quickstart

```bash
git clone https://github.com/Aawegg/priorityjudge
cd priorityjudge

python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# Open .env and paste your Gemini API key into GEMINI_API_KEY

priorityjudge rubric                   # print the canonical rubric
priorityjudge score samples/sample_plan.md
```

You should see a scorecard table, plus three new files next to
`samples/sample_plan.md`.

### Live UI demo (Gradio)

```bash
pip install -e ".[dev]" gradio
python demo_app.py
# opens http://127.0.0.1:7860
```

Or open this repo in [GitHub Codespaces](https://codespaces.new/Aawegg/priorityjudge) and run the same commands.

## Repo mode: review, fix, review the fixes, report to the owner

`priorityjudge repo` points the same "rank it, cite it, verify it" discipline
at a codebase, then acts on what it finds:

```
repo/
  |
  v
[1] reviewer        prioritized findings (P0-P3), each with file:line quotes
  |                 and a "why this priority" rationale
  v
[2] evidence check  deterministic: every quote must exist at its cited lines;
  |                 unverified findings are reported but never fixed
  v
[3] fixer agents    one per finding, in parallel, each in its own git worktree
  |                 and branch, emitting search/replace edits
  v
[4] review agents   two independent lenses (correctness, scope) see only the
  |                 diff and test results, never the fixer's reasoning;
  |                 plus a deterministic test gate (no regressions vs. HEAD)
  |                 request_changes -> the fixer retries with the comments
  v
[5] owner report    REPORT.md + report.json + one .patch per fix
```

```bash
# review only: ranked findings with verified evidence, no changes
priorityjudge repo path/to/repo --review-only

# full loop: fix up to 3 P0/P1 findings, gate on the test suite
priorityjudge repo path/to/repo --test-cmd "pytest -q"

# steer it
priorityjudge repo . --focus "security of the upload handler" --min-priority P2 --max-fixes 5
```

What the owner gets, in `<repo>/.priorityjudge/<run-id>/`:

- `REPORT.md`: summary, the branches ready to merge (with the exact
  `git diff` / `git merge` commands), every finding ranked with its evidence,
  and for each fix the full audit trail: attempts, test results, each
  reviewer's verdict and comments, and the final diff.
- `report.json`: the same, machine-readable.
- `fN-<status>.patch`: the final diff of every fix attempt.

Safety properties:

- Your checkout is never touched. Fixers work in throwaway worktrees.
- Approved fixes are commits on `priorityjudge/<run-id>-fN` branches. Nothing is
  merged or pushed; rejected fixes leave no branch behind.
- Only git-tracked text files are sent to the model; `.env`, keys and
  credential files are skipped by name.
- A reviewer cannot approve past a test regression: if `--test-cmd` passed on
  HEAD and fails after the fix, the fix is not approved.
- Edits are all-or-nothing and cannot escape the repo or touch `.git/`.

`--test-cmd` runs inside each worktree. If your package is installed in
editable mode, point the command at the worktree's sources (for example
`PYTHONPATH=src pytest -q`) so the tests exercise the fixed code.

## Repo layout

```
priorityjudge/
  README.md                  # you are here
  PROBLEM.md                 # why this problem, why #1
  METRICS.md                 # how the 1-10000 score is calculated
  BENCHMARK.md               # vs default Cursor's Claude
  SELF_REVIEW.md             # 1-page self-review (+ appendix/)
  AGENTS.md                  # behavior guidance for any AI agent on this repo
  .cursor/rules/             # tailored Cursor configuration
  src/priorityjudge/         # extractor, scorers, citer, synthesizer, llm, cli
  src/priorityjudge/repo/    # repo mode: context, review, agents, workspace, pipeline, report
  prompts/                   # versioned prompt templates
  calibration/               # 6 synthetic plans + expected.json (real plans: TODO)
  benchmarks/                # head-to-head harness and results
  tests/                     # rubric integrity, citer, prompt regression, no-secrets
  samples/                   # sample plan to demo on
  appendix/                  # full thought process behind the 1-page review
```

## Performance score (1-10000)

```
final = 5000 * agreement_with_humans
      + 3000 * citation_precision
      + 2000 * test_retest_stability
```

All three components are normalised to `[0, 1]` before weighting. See
[METRICS.md](METRICS.md) for the exact calculation, the calibration protocol,
and the latest measured score.

## Configuration

| Env var | Default | What it does |
|---|---|---|
| `GEMINI_API_KEY` | _(required)_ | Google AI Studio key. |
| `PRIORITYJUDGE_MODEL` | `gemini-3.1-pro-preview` | Override the model. |
| `PRIORITYJUDGE_MAX_TOKENS` | `4000` | Output token cap per call. |
| `PRIORITYJUDGE_THINKING_BUDGET` | `8192` | Extended-thinking budget for 3.x models. Set `0` to disable. |

## Cursor setup

The repo ships with `.cursor/rules/` and a top-level `.cursorrules` so any
Cursor session opened inside this folder picks up project conventions
automatically. See [AGENTS.md](AGENTS.md) for the behavior contract.

## Security

- API keys are read from environment variables only. `.env` is gitignored;
  `.env.example` is the only env file committed.
- `tests/test_no_secrets.py` scans the repo for common secret patterns and
  fails CI if any match.
- LLM calls never log key material and never template keys into prompts.

## License

MIT.
