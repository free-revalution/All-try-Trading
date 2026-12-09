import { prompt, type ToolContext } from "@grok/agent-sdk";
import { defineTool } from "@grok/agent-sdk/tools";
import * as z from "zod/v4";
import { readOnlyChannelBlock } from "../lib/phone_access";
import { runPaperCli } from "../lib/run_paper_cli";

export default defineTool({
  description: prompt`
    Run one paper trading day (PaperBroker daily-run).
    Use smoke=true for fixture quotes; otherwise needs Qlib data + predictions on the cloud checkout.
  `,
  effect: "write",
  inputSchema: z.object({
    date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
    smoke: z.boolean().optional(),
  }),
  async execute({ date, smoke }, ctx: ToolContext) {
    const blocked = readOnlyChannelBlock(ctx);
    if (blocked) return blocked;
    const args = ["daily-run"];
    if (date) args.push("--date", date);
    if (smoke) args.push("--smoke");
    const r = await runPaperCli(args, { timeoutMs: 600_000 });
    return {
      ok: r.ok,
      code: r.code,
      report_path: r.stdout.trim().split("\n").filter(Boolean).at(-1) ?? null,
      stdout: r.stdout.slice(0, 8000),
      stderr: r.stderr.slice(0, 4000),
    };
  },
});
