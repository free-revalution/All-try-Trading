import { prompt, type ToolContext } from "@grok/agent-sdk";
import { defineTool } from "@grok/agent-sdk/tools";
import * as z from "zod/v4";
import { readOnlyChannelBlock } from "../lib/phone_access";
import { parseJsonStdout, runPaperCli } from "../lib/run_paper_cli";

export default defineTool({
  description: prompt`
    Delete or clear the paper ledger. DESTRUCTIVE.
    Only call when the user explicitly confirms reset (e.g. 确认重置).
  `,
  effect: "write",
  inputSchema: z.object({
    confirmed: z.boolean(),
    accountOnly: z.boolean().optional(),
  }),
  async execute({ confirmed, accountOnly }, ctx: ToolContext) {
    const blocked = readOnlyChannelBlock(ctx);
    if (blocked) return blocked;
    if (!confirmed) {
      return {
        ok: false,
        error: "refused: set confirmed=true only after explicit user confirmation",
      };
    }
    const args = ["reset-ledger", "--yes"];
    if (accountOnly) args.push("--account-only");
    const r = await runPaperCli(args, { timeoutMs: 30_000 });
    if (!r.ok) {
      return { ok: false, error: r.stderr || r.stdout, code: r.code };
    }
    return { ok: true, result: parseJsonStdout(r.stdout) };
  },
});
