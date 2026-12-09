import type { ToolContext } from "@grok/agent-sdk";

/**
 * Grok Bot reaches this agent over MCP (`ask` → channel `mcp`,
 * `call_tool` with no session → channel `direct`). Those callers may
 * read the book. Trades, cash changes, and resets stay on HTTP sessions
 * (playground / `session create`).
 */
const READ_ONLY_CHANNELS = new Set(["mcp", "direct"]);

export function readOnlyChannelBlock(
  ctx: ToolContext,
): { ok: false; error: string } | null {
  if (!READ_ONLY_CHANNELS.has(ctx.session.channelId)) return null;
  return {
    ok: false,
    error:
      "此连接只允许查询现金、净值和持仓。跑交易日、改本金或重置账本请在 Cloud Agent 的 HTTP 会话里做。",
  };
}
