# PaperTrading Bot (Grok Bot + Cloud Agent)

Agent SDK project for the A-share paper trading sandbox.

- Phone: official **Grok Bot** app talks to the deployed agent  
- Runtime: **Cloud Agent** checkout of this git repo (ledger lives in the cloud)  
- Local Docker Bridge relay was removed

## Tools

| Tool | Purpose |
| --- | --- |
| `paper_status` | Phase readiness JSON |
| `paper_snapshot` | Cash / NAV / positions / report excerpt |
| `paper_daily_run` | One paper day (`smoke` optional) |
| `paper_render_brief` | NAV + position PNGs + markdown |
| `paper_set_init_cash` | Write `INIT_CASH` in `.env` |
| `paper_reset_ledger` | Destructive reset (needs `confirmed: true`) |

## Local checks

```bash
cd paper-trading-bot
npx --yes "@grok/agent-sdk@0.7.8" login
npx --yes "@grok/agent-sdk@0.7.8" validate --dir .
npx tsc --noEmit -p .
npx --yes "@grok/agent-sdk@0.7.8" tool call paper_status --dir .
```

## Sync local ledger → cloud

From repo root:

```bash
./scripts/sync_to_cloud_seed.sh
# upload cloud-seed.tar.gz into the cloud checkout and extract
```

## Deploy

Push this repo, then deploy Agent with `agentDir=paper-trading-bot`.  
Open the returned playground / Deployed Agents URL; connect the same agent in the phone Grok Bot app.

See also `../使用说明书.md` §8.1.
