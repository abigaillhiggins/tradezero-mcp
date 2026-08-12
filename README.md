# TradeZero MCP Server

[![ci](https://github.com/abigaillhiggins/tradezero-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/abigaillhiggins/tradezero-mcp/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A read-only [Model Context Protocol](https://modelcontextprotocol.io) server for
[TradeZero](https://tradezero.com) accounts. Connect it to Claude, Cursor, or any
MCP client and ask questions about your own trading in plain English:

> *"Sync my journal — how did this week go?"*
> *"What did that Monday trade actually cost me in fees?"*
> *"When was my last trade before that, and how did it end?"*
> *"Add a diary note to Tuesday's session."*

Your fills are pulled into a local SQLite journal, matched into round trips, and
served to the model as clean, correct data — while the server **structurally
cannot trade**.

## Why read-only is enforced in code

TradeZero API keys are **unscoped**: the same secret that reads your history can
place live orders. There are no read-only keys, no IP allowlist, no expiry
(verified 2026-08-10). Handing that to an AI agent as-is would be reckless, so
this server supplies the scoping TradeZero doesn't:

- The HTTP client implements **only GET**, against a whitelist of read paths.
  Order placement, cancellation, and locate endpoints have no transport in the
  process — a prompt-injected agent has nothing to call.
- Your API secret stays in the server's environment. Connected models never
  see it.
- No tool gives trading advice. The server serves records and arithmetic.

## Tools

| Tool | What it does |
|---|---|
| `sync_now(days)` | Pull latest fills, cash ledger, and account snapshot into the local journal. Idempotent; paced to TradeZero's 1 req/s limit. |
| `get_account_snapshot()` | Live balances, buying power, and session-to-date totals. |
| `get_open_positions()` | Live open positions. |
| `get_fills(start, end, symbol)` | Individual executions — verbatim net, fees, and each timestamp in ET, UTC, and your local time. |
| `get_round_trips(start, end, symbol)` | Completed trades, FIFO-matched, with hold times and allocated fees. |
| `get_stats(start, end)` | Win rate, average win/loss, expectancy per trade, hold-time stats, per-symbol breakdown. |
| `get_costs(start, end)` | Full cost reconciliation: gross → commission → fees → residual → net, plus the cash ledger by category. |
| `append_diary_note(date, text)` | Write a note against a session date. Stored locally only. |
| `get_diary_notes(start, end)` | Read notes back. |

## Quick start

**Prerequisites:** Python 3.11+, a TradeZero account with the API Trading add-on.
Generate keys at [portal.tradezero.com](https://portal.tradezero.com)
(Trade → Platform Selection → enable API Trading → sign the agreement →
API Keys → Generate). The secret is shown exactly once.

```sh
git clone https://github.com/abigaillhiggins/tradezero-mcp
cd tradezero-mcp/prototype
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

cp .env.example .env                        # add your keys — .env is gitignored
.venv/bin/python ingest.py                  # first sync into journal.db
```

### Claude Code

The repo ships `prototype/.mcp.json` — start Claude Code in `prototype/` and the
server connects automatically.

### Claude Desktop / other MCP clients

Add to `claude_desktop_config.json` (or your client's equivalent), with absolute
paths:

```json
{
  "mcpServers": {
    "tradezero-journal": {
      "command": "/path/to/tradezero-mcp/prototype/.venv/bin/python",
      "args": ["/path/to/tradezero-mcp/prototype/server.py"]
    }
  }
}
```

The server reads credentials from `prototype/.env`; you can pass
`TZ_API_KEY_ID` / `TZ_API_SECRET_KEY` / `TZ_ACCOUNT_ID` via the config's `env`
block instead if you prefer.

## Correctness rules baked in

These come from testing against a live account, and they're why the tools serve
a journal rather than raw API rows (full evidence in [`research/`](research/)):

- **`netProceeds` is taken verbatim, never recomputed.** On every fill sampled,
  `gross − fees − commission` disagreed with the broker's net by ~$0.0002/share —
  there is a cost component the fee fields don't carry. Recomputing overstates
  every trade.
- **`execTime` is US Eastern** and is the only intraday timestamp (`tradeDate`
  is date-only). Stored as UTC plus the original string.
- **The history API is a rolling 365-day window** — fills age out permanently.
  The journal never deletes; sync regularly.
- **`tradeId` is the dedup key** and is *not* chronological.
- Busted (`canceled`) fills are excluded from every number.
- Cash-ledger rows can appear late with backdated dates; content-hash dedup
  handles re-syncs.

**Limitation:** round trips are FIFO-matched, which is only sound for **cash,
long-only** accounts. TradeZero's historical fills don't distinguish a short
entry from a long exit, so if your account shorts, don't trust the trip
matching until that's handled (see
[`research/02-tradezero.md`](research/02-tradezero.md)).

## Repository layout

```
prototype/     the server: tz_client.py (GET-only client), ingest.py,
               journal.py, server.py, .mcp.json
research/      date-stamped findings on the TradeZero API — including
               behaviour the official docs get wrong
spikes/        runnable read-only probes used to establish the findings
```

## Contributing & security

The read-only invariant is tested (`prototype/test_readonly.py`) and enforced
in CI on every PR — see [`CONTRIBUTING.md`](CONTRIBUTING.md) for the ground
rules and [`SECURITY.md`](SECURITY.md) for the threat model and how to report
a way around the whitelist.

## License

MIT — see [`LICENSE`](LICENSE).

## Disclaimers

Not affiliated with or endorsed by TradeZero. Not investment advice — this
software records and reconciles; it does not evaluate strategies or recommend
trades. TradeZero operates different broker-dealers by jurisdiction; behaviour
was verified against one TradeZero Inc (Bahamas) cash account in 2026 — verify
against your own account and entity.
