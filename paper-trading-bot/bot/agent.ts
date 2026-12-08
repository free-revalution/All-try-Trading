import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineAgent } from "@grok/agent-sdk";

const botDir = path.dirname(fileURLToPath(import.meta.url));
const paperRoot = path.resolve(botDir, "../..");

export default defineAgent({
  name: "PaperTrading",
  description:
    "A-share/ETF paper trading assistant. Runs status, daily-run, snapshot, charts, and ledger reset on the cloud checkout.",
  model: {
    id: "grok-4.7",
    params: [
      { id: "reasoning_effort", value: "high" },
      { id: "fast", value: "true" },
    ],
  },
  // Cloud / local sessions work inside the trading repo checkout.
  local: {
    workspaceDir: paperRoot,
  },
  // First tool call may `pip install -r docker/requirements-smoke.txt` into .venv.
  hosting: {
    egressDomains: [
      "pypi.org",
      "files.pythonhosted.org",
      "pypi.python.org",
    ],
  },
});
