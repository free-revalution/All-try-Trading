import { prompt } from "@grok/agent-sdk";
import { defineTool } from "@grok/agent-sdk/tools";
import * as z from "zod/v4";
import { parseJsonStdout, runPaperCli } from "../lib/run_paper_cli";

export default defineTool({
  description: prompt`
    Snapshot cash, NAV, positions, recent fills, and daily report excerpt.
    Prefer this when the user asks for holdings, cash, or the latest report.
  `,
  effect: "read",
  inputSchema: z.object({
    fills: z.number().int().min(1).max(100).optional(),
  }),
  async execute({ fills }) {
    const args = ["snapshot"];
    if (fills != null) args.push("--fills", String(fills));
    const r = await runPaperCli(args, { timeoutMs: 60_000 });
    if (!r.ok) {
      return { ok: false, error: r.stderr || r.stdout, code: r.code };
    }
    return { ok: true, snapshot: parseJsonStdout(r.stdout) };
  },
});
