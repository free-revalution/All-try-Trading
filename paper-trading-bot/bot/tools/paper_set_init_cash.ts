import { prompt, type ToolContext } from "@grok/agent-sdk";
import { defineTool } from "@grok/agent-sdk/tools";
import * as z from "zod/v4";
import { readOnlyChannelBlock } from "../lib/phone_access";
import { parseJsonStdout, runPaperCli } from "../lib/run_paper_cli";

export default defineTool({
  description: prompt`
    Write INIT_CASH into the checkout .env. Does not reset the ledger by itself.
    After success, tell the user they must confirm paper_reset_ledger to start from the new cash.
  `,
  effect: "write",
  inputSchema: z.object({
    amount: z.number().positive(),
  }),
  async execute({ amount }, ctx: ToolContext) {
    const blocked = readOnlyChannelBlock(ctx);
    if (blocked) return blocked;
    const r = await runPaperCli(["set-init-cash", String(amount)], { timeoutMs: 30_000 });
    if (!r.ok) {
      return { ok: false, error: r.stderr || r.stdout, code: r.code };
    }
    return { ok: true, result: parseJsonStdout(r.stdout) };
  },
});
