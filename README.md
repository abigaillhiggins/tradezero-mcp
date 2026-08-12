# Axiom

A trading journal for TradeZero accounts — research, spikes, and a working
prototype: SQLite ingest, FIFO round-trip matching, and a **read-only MCP
server** that lets AI agents query the journal in natural language.

Built for one trader's cash account; published because the research answers
questions TradeZero's docs don't, and because (as far as we could find) no
TradeZero MCP server existed before this one.

## Why read-only is enforced in code

TradeZero API keys are **unscoped** — the same secret that reads your fill
history places live orders, and there are no read-only keys, no IP allowlist,
and no key expiry (verified 2026-08-10). Handing that to an AI agent through
an MCP server would be reckless, so this project substitutes its own scoping:

- `tz_client.py` implements **only GET**, against a whitelist of read paths.
  Order placement, cancellation, and locate mutations have no transport here.
- The MCP server links against that client. No connected agent can trade,
  and the credential never enters an agent's context.

## Layout

```
CLAUDE.md            the research agent's brief (operating rules, hazards, design system)
research/            verified findings, date-stamped, sources cited
  02-tradezero.md      what the API actually does — including what the docs get wrong
  05-mcp-server.md     the MCP server design and rationale
  RECOMMENDATION.md    decision matrix, stacks, build order
spikes/tradezero/    runnable read-only probes (answers the timezone, rate-limit,
                     and fee-reconciliation questions against a live account)
prototype/           the working piece: ingest → SQLite → journal views → MCP server
```

## Findings worth knowing (all verified against a live account)

- **`netProceeds` ≠ `gross − totalFees − commission`, on every fill.** There is
  an unattributed ~$0.0002/share cost inside the broker's net figure. Use
  `netProceeds` verbatim or your journal overstates every trade.
- **`execTime` is US Eastern** and is the *only* intraday timestamp —
  `tradeDate` is date-only. Undocumented; confirmed empirically.
- **The history API is a rolling 365-day window.** Fills age out permanently.
  Sync early, never delete.
- **`tradeId` is a key, not an order** — ids are not chronological.
- **Historical fills carry no `clientOrderId`, `route`, or short/cover
  semantics**, and the documented fill→order join collides on partial fills.
- **Cash-ledger rows can appear late, backdated**, and carry `cashType`
  values the docs don't list (e.g. `"Banking"`).
- Paper accounts return `{"orders": []}` forever — you cannot develop
  against paper.

Details, sources, and dates in `research/`.

## Run it against your own account

Requires Python 3.11+ and a TradeZero account with the API Trading add-on
(keys are generated at https://portal.tradezero.com — the secret is shown
exactly once).

```sh
cd prototype
python3 -m venv .venv && .venv/bin/pip install mcp
cp ../spikes/tradezero/.env.example .env   # then add your keys — .env is gitignored
.venv/bin/python ingest.py                 # sync fills/cash into journal.db
.venv/bin/python server.py                 # stdio MCP server
```

Claude Code picks the server up from `prototype/.mcp.json` automatically when
started in that directory. Tools exposed to agents: `sync_now`,
`get_account_snapshot`, `get_open_positions`, `get_fills`, `get_round_trips`,
`get_stats`, `get_costs`, `append_diary_note`, `get_diary_notes` — described
in `prototype/README.md`.

**Note:** round trips are FIFO-matched, which is only sound for cash,
long-only accounts. If your account shorts, fills alone cannot tell a short
entry from a long exit (see `research/02-tradezero.md`) — don't trust the
trip matching until that's handled.

## Safety and secrets

- Keys go in `.env` (gitignored) and nowhere else. The pre-commit reality
  check: `git status --ignored` should list `.env`, `out/`, and `*.db`.
- If a secret is ever exposed, regenerate it in the portal immediately —
  and note TradeZero allows only one active pair per account, so rotation
  breaks other tools using it.
- Raw API dumps are account-scrubbed before they leave the machine.

## License

MIT — see `LICENSE`.

## Disclaimers

Not affiliated with or endorsed by TradeZero. Not investment advice — this
software records and reconciles; it does not evaluate strategies or recommend
trades. Verify all API behaviour against your own account and entity;
TradeZero operates different broker-dealers by jurisdiction and behaviour was
verified against one TradeZero Inc (Bahamas) cash account in 2026.
