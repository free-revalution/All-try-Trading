import { prompt } from "@grok/agent-sdk";
import { defineTool } from "@grok/agent-sdk/tools";
import { parseJsonStdout, runPaperCli } from "../lib/run_paper_cli";

export default defineTool({
  description: prompt`
    Read paper-trading phase readiness JSON (data, ledger, live_trading flag).
    Use before trading or when the user asks for status.
  `,
  effect: "read",
  async execute() {
    const r = await runPaperCli(["status"], { timeoutMs: 60_000 });
    if (!r.ok) {
      return { ok: false, error: r.stderr || r.stdout, code: r.code };
    }
    return { ok: true, status: parseJsonStdout(r.stdout) };
  },
});
