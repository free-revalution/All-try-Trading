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
const REQUIREMENTS = path.join(PAPER_ROOT, "docker", "requirements-smoke.txt");
const MARKER = path.join(VENV_DIR, ".cloud-smoke-ok");

function resolvePython(): string {
  if (fs.existsSync(VENV_PYTHON)) return VENV_PYTHON;
  return process.env.PYTHON || "python3";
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
    { cwd: PAPER_ROOT, timeoutMs: 60_000 },
  );
  return check.code === 0 && check.stdout.includes("ok");
}

let ensurePromise: Promise<void> | null = null;

/**
 * On Cloud Agent checkouts there is no prebuilt .venv. Create one and install
 * docker/requirements-smoke.txt once per process (idempotent via marker).
 */
export async function ensurePaperPythonEnv(): Promise<void> {
  if (ensurePromise) return ensurePromise;
  ensurePromise = (async () => {
    if (fs.existsSync(MARKER) && fs.existsSync(VENV_PYTHON)) {
      if (await pythonImportOk(VENV_PYTHON)) return;
      try {
        fs.unlinkSync(MARKER);
      } catch {
        /* ignore */
      }
    }

    if (await pythonImportOk(resolvePython())) {
      fs.mkdirSync(VENV_DIR, { recursive: true });
      fs.writeFileSync(MARKER, `${new Date().toISOString()}\nsystem-python\n`);
      return;
    }

    if (!fs.existsSync(REQUIREMENTS)) {
      throw new Error(`Missing requirements file: ${REQUIREMENTS}`);
    }

    const base = process.env.PYTHON || "python3";
    if (!fs.existsSync(VENV_PYTHON)) {
      const venv = await runCaptured(base, ["-m", "venv", VENV_DIR], {
        cwd: PAPER_ROOT,
        timeoutMs: 120_000,
      });
      if (venv.code !== 0 || !fs.existsSync(VENV_PYTHON)) {
        throw new Error(
          `Failed to create .venv with ${base}: ${venv.stderr || venv.stdout}`,
        );
      }
    }

    const pip = await runCaptured(
      VENV_PYTHON,
      ["-m", "pip", "install", "--upgrade", "pip"],
      { cwd: PAPER_ROOT, timeoutMs: 180_000 },
    );
    if (pip.code !== 0) {
      throw new Error(`pip upgrade failed: ${pip.stderr || pip.stdout}`);
    }

    const install = await runCaptured(
      VENV_PYTHON,
      ["-m", "pip", "install", "-r", REQUIREMENTS],
      { cwd: PAPER_ROOT, timeoutMs: 600_000 },
    );
    if (install.code !== 0) {
      throw new Error(
        `pip install -r ${REQUIREMENTS} failed: ${install.stderr || install.stdout}`,
      );
    }

    if (!(await pythonImportOk(VENV_PYTHON))) {
      throw new Error("Smoke Python deps installed but import check still failed");
    }
    fs.writeFileSync(MARKER, `${new Date().toISOString()}\n${REQUIREMENTS}\n`);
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
    PYTHONPATH: [
      path.join(PAPER_ROOT, "src"),
      path.join(PAPER_ROOT, "_deps"),
      process.env.PYTHONPATH,
    ]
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
