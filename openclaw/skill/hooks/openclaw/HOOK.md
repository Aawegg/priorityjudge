---
name: priorityjudge
description: "Grade plans/PRDs on priority-definition quality with line-cited evidence and a tightened rewrite."
metadata: {"openclaw":{"emoji":"⚖️","events":["agent:message"]}}
---

# priorityjudge — OpenClaw skill

Lets any OpenClaw agent invoke `priorityjudge` from chat. The skill watches
agent messages for the `/priorityjudge <path-to-plan.md>` pattern, shells
out to the `priorityjudge` Python CLI, and returns the scorecard plus the
paths of the three written outputs (`*.score.json`, `*.critique.md`,
`*.tightened.md`) into the conversation.

## What it does

When an agent sees a message like:

```
/priorityjudge samples/sample_plan.md
```

the hook:

1. Extracts the path argument.
2. Resolves it relative to the current OpenClaw workspace.
3. Runs `priorityjudge score <path>` in a subprocess.
4. Posts the captured stdout (the scorecard table) back into the chat.

If the plan path doesn't exist, the model isn't installed, or
`GEMINI_API_KEY` is not in the environment, the handler returns a clear
error message instead of crashing the agent.

## Prerequisites

The HP / WSL machine running OpenClaw must have:

1. The `priorityjudge` Python CLI on `$PATH`. Install with:

   ```bash
   git clone https://github.com/Aawegg/priorityjudge ~/priorityjudge
   cd ~/priorityjudge
   python3 -m venv .venv && source .venv/bin/activate
   pip install -e .
   ```

2. `GEMINI_API_KEY` set in the WSL environment. Either export it in
   `~/.bashrc` or place a `.env` file at `~/priorityjudge/.env`.

3. This skill copied into your OpenClaw workspace:

   ```bash
   cp -r openclaw/skill ~/.openclaw/workspace/skills/priorityjudge
   openclaw hooks enable priorityjudge
   ```

## Configuration

Three optional environment variables, picked up from the OpenClaw process:

- `PRIORITYJUDGE_BIN` — full path to the CLI binary if not on `$PATH`
  (default: `priorityjudge`).
- `PRIORITYJUDGE_VENV` — full path to a virtualenv to source before
  invocation (default: `~/priorityjudge/.venv`).
- `PRIORITYJUDGE_TIMEOUT_MS` — kill the subprocess after this many
  milliseconds (default: `300000`, i.e. 5 minutes).
