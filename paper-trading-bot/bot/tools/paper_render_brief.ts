import { prompt } from "@grok/agent-sdk";
import { defineTool } from "@grok/agent-sdk/tools";
import { parseJsonStdout, runPaperCli } from "../lib/run_paper_cli";

export default defineTool({
  description: prompt`
    Render NAV curve and position pie PNGs plus a markdown brief under artifacts/briefs/.
    Call after daily-run or when the user asks for charts / visualization.
  `,
  effect: "idempotent",
  async execute() {
    const r = await runPaperCli(["render-brief"], { timeoutMs: 120_000 });
    if (!r.ok) {
      return { ok: false, error: r.stderr || r.stdout, code: r.code };
    }
    return { ok: true, brief: parseJsonStdout(r.stdout) };
  },
});
