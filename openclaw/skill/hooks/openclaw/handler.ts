/**
 * priorityjudge — OpenClaw skill handler.
 *
 * Watches agent:message events for `/priorityjudge <path>` and shells out
 * to the priorityjudge Python CLI. The handler is intentionally thin: the
 * agent itself lives in the upstream repo, and we only adapt I/O here.
 *
 * Repo: https://github.com/Aawegg/priorityjudge
 */

import { exec } from 'node:child_process';
import { existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { resolve } from 'node:path';
import { promisify } from 'node:util';

import type { HookHandler } from 'openclaw/hooks';

const execAsync = promisify(exec);

const COMMAND_PATTERN = /^\s*\/priorityjudge\s+(\S.*?)\s*$/m;

interface InvocationConfig {
  bin: string;
  venv: string;
  timeoutMs: number;
}

const DEFAULT_CONFIG: InvocationConfig = {
  bin: process.env.PRIORITYJUDGE_BIN ?? 'priorityjudge',
  venv: process.env.PRIORITYJUDGE_VENV ?? `${homedir()}/priorityjudge/.venv`,
  timeoutMs: Number(process.env.PRIORITYJUDGE_TIMEOUT_MS ?? 300_000),
};

function buildShellCommand(planPath: string, cfg: InvocationConfig): string {
  const venvActivate = `${cfg.venv}/bin/activate`;
  const escaped = planPath.replace(/'/g, `'\\''`);
  if (existsSync(venvActivate)) {
    return `source '${venvActivate}' && '${cfg.bin}' score '${escaped}'`;
  }
  return `'${cfg.bin}' score '${escaped}'`;
}

function resolvePlanPath(arg: string, workspaceRoot: string | undefined): string {
  if (arg.startsWith('/') || arg.startsWith('~')) {
    return arg.replace(/^~/, homedir());
  }
  const root = workspaceRoot ?? process.cwd();
  return resolve(root, arg);
}

async function runPriorityjudge(
  planPath: string,
  cfg: InvocationConfig,
): Promise<{ ok: boolean; stdout: string; stderr: string }> {
  if (!existsSync(planPath)) {
    return {
      ok: false,
      stdout: '',
      stderr: `priorityjudge: plan not found at ${planPath}`,
    };
  }
  if (!process.env.GEMINI_API_KEY) {
    return {
      ok: false,
      stdout: '',
      stderr: 'priorityjudge: GEMINI_API_KEY not set in WSL environment',
    };
  }
  const cmd = buildShellCommand(planPath, cfg);
  try {
    const { stdout, stderr } = await execAsync(cmd, {
      timeout: cfg.timeoutMs,
      shell: '/bin/bash',
      maxBuffer: 8 * 1024 * 1024,
    });
    return { ok: true, stdout: stdout.toString(), stderr: stderr.toString() };
  } catch (err: unknown) {
    const e = err as { stdout?: Buffer; stderr?: Buffer; message?: string };
    return {
      ok: false,
      stdout: e.stdout?.toString() ?? '',
      stderr: e.stderr?.toString() ?? e.message ?? 'unknown error',
    };
  }
}

function formatReply(planPath: string, result: { ok: boolean; stdout: string; stderr: string }): string {
  if (!result.ok) {
    return [
      '**priorityjudge failed.**',
      '',
      '```',
      result.stderr.trim() || result.stdout.trim() || '(no output)',
      '```',
    ].join('\n');
  }
  return [
    `**priorityjudge ran on \`${planPath}\`.**`,
    '',
    'Output written next to the plan:',
    `- \`${planPath}.score.json\``,
    `- \`${planPath}.critique.md\``,
    `- \`${planPath}.tightened.md\``,
    '',
    '```',
    result.stdout.trim(),
    '```',
  ].join('\n');
}

const handler: HookHandler = async (event) => {
  if (!event || typeof event !== 'object') return;
  if (event.type !== 'agent' || event.action !== 'message') return;
  if (!event.context || typeof event.context !== 'object') return;

  const text: string | undefined = event.context.messageText;
  if (typeof text !== 'string') return;

  const match = text.match(COMMAND_PATTERN);
  if (!match) return;

  const planArg = match[1];
  const workspaceRoot: string | undefined = event.context.workspaceRoot;
  const planPath = resolvePlanPath(planArg, workspaceRoot);

  const result = await runPriorityjudge(planPath, DEFAULT_CONFIG);

  if (typeof event.context.reply === 'function') {
    await event.context.reply(formatReply(planPath, result));
    return;
  }

  if (Array.isArray(event.context.bootstrapFiles)) {
    event.context.bootstrapFiles.push({
      path: 'PRIORITYJUDGE_OUTPUT.md',
      content: formatReply(planPath, result),
      virtual: true,
    });
  }
};

export default handler;
