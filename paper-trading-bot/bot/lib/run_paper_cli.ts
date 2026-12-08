import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const botDir = path.dirname(fileURLToPath(import.meta.url)); // bot/lib
export const PAPER_ROOT =
  process.env.PAPER_TRADING_ROOT?.trim() ||
  path.resolve(botDir, "../../.."); // a-share-paper-trading/

function resolvePython(): string {
  const venv = path.join(PAPER_ROOT, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return venv;
  return process.env.PYTHON || "python3";
}

export type CliResult = {
  ok: boolean;
  code: number | null;
  stdout: string;
  stderr: string;
  command: string[];
  cwd: string;
};

export async function runPaperCli(
  args: string[],
  opts?: { timeoutMs?: number; env?: Record<string, string> },
): Promise<CliResult> {
  const python = resolvePython();
  const command = [python, "-m", "app.main", ...args];
  const timeoutMs = opts?.timeoutMs ?? 600_000;
  const env = {
    ...process.env,
    ...opts?.env,
    PYTHONPATH: [path.join(PAPER_ROOT, "src"), path.join(PAPER_ROOT, "_deps"), process.env.PYTHONPATH]
      .filter(Boolean)
      .join(path.delimiter),
    LIVE_TRADING: "false",
  };

  return await new Promise((resolve) => {
    const child = spawn(command[0]!, command.slice(1), {
      cwd: PAPER_ROOT,
      env,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      child.kill("SIGTERM");
      stderr += `\n[timeout after ${timeoutMs}ms]`;
    }, timeoutMs);
    child.stdout.on("data", (b) => {
      stdout += String(b);
    });
    child.stderr.on("data", (b) => {
      stderr += String(b);
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({
        ok: code === 0,
        code,
        stdout,
        stderr,
        command,
        cwd: PAPER_ROOT,
      });
    });
  });
}

export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue };

export function parseJsonStdout(stdout: string): JsonValue {
  const text = stdout.trim();
  try {
    return JSON.parse(text) as JsonValue;
  } catch {
    const start = text.indexOf("{");
    const end = text.lastIndexOf("}");
    if (start >= 0 && end > start) {
      return JSON.parse(text.slice(start, end + 1)) as JsonValue;
    }
    throw new Error(`CLI did not return JSON. stdout head: ${text.slice(0, 400)}`);
  }
}
