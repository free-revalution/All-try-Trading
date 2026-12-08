import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const botDir = path.dirname(fileURLToPath(import.meta.url)); // bot/lib
export const PAPER_ROOT =
  process.env.PAPER_TRADING_ROOT?.trim() ||
  path.resolve(botDir, "../../.."); // a-share-paper-trading/

const VENV_DIR = path.join(PAPER_ROOT, ".venv");
const VENV_PYTHON = path.join(VENV_DIR, "bin", "python");
const DEPS_DIR = path.join(PAPER_ROOT, "_deps");
const REQUIREMENTS = path.join(PAPER_ROOT, "docker", "requirements-smoke.txt");
const MARKER = path.join(PAPER_ROOT, ".cloud-smoke-ok");

function resolvePython(): string {
  if (fs.existsSync(VENV_PYTHON)) return VENV_PYTHON;
  return process.env.PYTHON || "python3";
}

function pythonPathEnv(): string {
  return [path.join(PAPER_ROOT, "src"), DEPS_DIR, process.env.PYTHONPATH]
    .filter(Boolean)
    .join(path.delimiter);
}

function runCaptured(
  command: string,
  args: string[],
  opts: { cwd?: string; env?: NodeJS.ProcessEnv; timeoutMs?: number },
): Promise<{ code: number | null; stdout: string; stderr: string }> {
  const timeoutMs = opts.timeoutMs ?? 600_000;
  return new Promise((resolve) => {
    const child = spawn(command, args, {
      cwd: opts.cwd,
      env: opts.env ?? process.env,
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
      resolve({ code, stdout, stderr });
    });
  });
}

async function pythonImportOk(python: string): Promise<boolean> {
  const check = await runCaptured(
    python,
    ["-c", "import pandas, yaml, pyarrow, numpy; print('ok')"],
    {
      cwd: PAPER_ROOT,
      timeoutMs: 60_000,
      env: { ...process.env, PYTHONPATH: pythonPathEnv() },
    },
  );
  return check.code === 0 && check.stdout.includes("ok");
}

async function pipInstallRequirements(python: string): Promise<{
  code: number | null;
  stderr: string;
  stdout: string;
}> {
  await runCaptured(python, ["-m", "pip", "install", "--upgrade", "pip"], {
    cwd: PAPER_ROOT,
    timeoutMs: 180_000,
    env: { ...process.env, PYTHONPATH: pythonPathEnv() },
  });
  return runCaptured(python, ["-m", "pip", "install", "-r", REQUIREMENTS], {
    cwd: PAPER_ROOT,
    timeoutMs: 600_000,
    env: { ...process.env, PYTHONPATH: pythonPathEnv() },
  });
}

async function pipInstallIntoDeps(): Promise<void> {
  fs.mkdirSync(DEPS_DIR, { recursive: true });
  const base = process.env.PYTHON || "python3";
  // Prefer python -m pip -t; fall back to pip3 -t when ensurepip is missing.
  const viaModule = await runCaptured(
    base,
    ["-m", "pip", "install", "-r", REQUIREMENTS, "-t", DEPS_DIR],
    {
      cwd: PAPER_ROOT,
      timeoutMs: 600_000,
      env: { ...process.env, PYTHONPATH: pythonPathEnv() },
    },
  );
  if (viaModule.code === 0) return;

  const viaPip3 = await runCaptured(
    "pip3",
    ["install", "-r", REQUIREMENTS, "-t", DEPS_DIR],
    { cwd: PAPER_ROOT, timeoutMs: 600_000 },
  );
  if (viaPip3.code !== 0) {
    throw new Error(
      `Could not install smoke deps into _deps.\n` +
        `${viaModule.stderr || viaModule.stdout}\n---\n${viaPip3.stderr || viaPip3.stdout}`,
    );
  }
}

let ensurePromise: Promise<void> | null = null;

/**
 * Cloud images often lack `python3-venv` / ensurepip. Prefer an existing
 * importable env; otherwise install smoke deps into `_deps` (on PYTHONPATH).
 */
export async function ensurePaperPythonEnv(): Promise<void> {
  if (ensurePromise) return ensurePromise;
  ensurePromise = (async () => {
    if (fs.existsSync(MARKER) && (await pythonImportOk(resolvePython()))) {
      return;
    }
    if (await pythonImportOk(resolvePython())) {
      fs.writeFileSync(MARKER, `${new Date().toISOString()}\nready\n`);
      return;
    }
    if (!fs.existsSync(REQUIREMENTS)) {
      throw new Error(`Missing requirements file: ${REQUIREMENTS}`);
    }

    const base = process.env.PYTHON || "python3";

    if (!fs.existsSync(VENV_PYTHON)) {
      await runCaptured(base, ["-m", "venv", VENV_DIR], {
        cwd: PAPER_ROOT,
        timeoutMs: 120_000,
      });
    }

    if (fs.existsSync(VENV_PYTHON)) {
      const installed = await pipInstallRequirements(VENV_PYTHON);
      if (installed.code === 0 && (await pythonImportOk(VENV_PYTHON))) {
        fs.writeFileSync(MARKER, `${new Date().toISOString()}\nvenv\n`);
        return;
      }
    }

    await pipInstallIntoDeps();
    if (!(await pythonImportOk(base))) {
      throw new Error(
        "Smoke Python deps installed into _deps but import check still failed",
      );
    }
    fs.writeFileSync(MARKER, `${new Date().toISOString()}\n_deps\n`);
  })().catch((err) => {
    ensurePromise = null;
    throw err;
  });
  return ensurePromise;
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
  try {
    await ensurePaperPythonEnv();
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return {
      ok: false,
      code: 1,
      stdout: "",
      stderr: `ensurePaperPythonEnv: ${message}`,
      command: ["ensurePaperPythonEnv"],
      cwd: PAPER_ROOT,
    };
  }

  const python = resolvePython();
  const command = [python, "-m", "app.main", ...args];
  const timeoutMs = opts?.timeoutMs ?? 600_000;
  const env = {
    ...process.env,
    ...opts?.env,
    PYTHONPATH: pythonPathEnv(),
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
