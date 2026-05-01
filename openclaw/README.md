# priorityjudge — OpenClaw integration

This folder contains the OpenClaw skill for `priorityjudge`. Drop it into
your OpenClaw workspace and any agent in your stack can grade plans by
typing `/priorityjudge <path>` in a chat.

The code is intentionally thin: the agent itself lives in this repo's
`src/priorityjudge/`, and the skill just adapts I/O.

## Install on the HP / WSL host

From a WSL shell on the machine running OpenClaw:

```bash
# 1. Clone the repo (anywhere; ~/priorityjudge is what the handler defaults to)
git clone https://github.com/Aawegg/priorityjudge ~/priorityjudge
cd ~/priorityjudge

# 2. Install the Python CLI
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 3. Set your Gemini key (either of these works)
echo "GEMINI_API_KEY=YOUR_KEY_HERE" > .env
# or, system-wide for OpenClaw:
echo 'export GEMINI_API_KEY=YOUR_KEY_HERE' >> ~/.bashrc

# 4. Drop the skill into OpenClaw's workspace
cp -r openclaw/skill ~/.openclaw/workspace/skills/priorityjudge

# 5. Enable the hook
openclaw hooks enable priorityjudge

# 6. Smoke test (still in the priorityjudge repo)
priorityjudge score samples/sample_plan.md
```

## Use it from chat

In any OpenClaw agent chat:

```
/priorityjudge calibration/synthetic/s04_strong/plan.md
```

The handler runs the full multi-pass pipeline and posts the scorecard
back into the conversation. The three artefacts (`*.score.json`,
`*.critique.md`, `*.tightened.md`) are written next to the plan file,
exactly as if you'd run the CLI directly.

## Run the overnight head-to-head from OpenClaw

Once the skill is enabled, ask any OpenClaw agent to:

> Run `python benchmarks/run_benchmark.py --repeats 3` then
> `python benchmarks/run_baseline.py --repeats 3` then
> `python benchmarks/compare.py` from `~/priorityjudge`. Capture the
> compare output, commit it to BENCHMARK.md under the head-to-head
> table, push.

That single message gives you a full architectural ablation and an
updated benchmark report by morning.

## Troubleshooting

- **`priorityjudge: GEMINI_API_KEY not set`** — the WSL process running
  OpenClaw can't see your key. Put it in `~/.bashrc` and restart the
  daemon, or set it inline before launching.
- **`priorityjudge: command not found`** — the venv isn't on the
  OpenClaw process's `$PATH`. Either set `PRIORITYJUDGE_BIN` to the full
  path (`~/priorityjudge/.venv/bin/priorityjudge`) or `PRIORITYJUDGE_VENV`
  so the handler sources it for you.
- **Plan path resolves wrong** — the handler resolves relative paths
  against the OpenClaw workspace root. Use absolute paths or paths
  rooted in your OpenClaw working directory.
