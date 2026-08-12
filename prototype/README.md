# Journal store + MCP server

The journal's data layer and a read-only MCP server over it. Built 2026-08-12.
See the [repository README](../README.md) for setup and client configuration.

```
tz_client.py   read-only TradeZero HTTP client — GET only, whitelisted paths,
               client-side rate pacing, secret redaction (from the spike, tested)
ingest.py      TradeZero → SQLite with the correctness rules applied at the boundary
journal.py     derived views: FIFO round trips, stats, costs, diary notes
server.py      MCP server (stdio) exposing the journal to agents
journal.db     SQLite store (gitignored)
.mcp.json      Claude Code connection config
```

## Run

```sh
.venv/bin/python ingest.py      # sync from the broker (reads .env; falls back to
                                #   ../spikes/tradezero/.env)
.venv/bin/python server.py      # stdio MCP server (normally launched by the client
                                #   via .mcp.json — restart the Claude Code session
                                #   to pick it up)
```

## Tools exposed to agents

| Tool | What it returns |
|---|---|
| `sync_now(days)` | Pull latest fills/cash/snapshot into the store. Idempotent, internally paced to the broker's 1 req/s. |
| `get_account_snapshot()` | Live balances, buying power, session-to-date totals. |
| `get_open_positions()` | Live open positions (empty when flat). |
| `get_fills(start, end, symbol, include_canceled)` | Executions with verbatim net, fees, residual, and ET/UTC/Sydney times. |
| `get_round_trips(start, end, symbol)` | FIFO-matched completed trades with hold times and allocated fees. |
| `get_stats(start, end)` | Win rate, avg win/loss, expectancy, holds, per-symbol breakdown. |
| `get_costs(start, end)` | Gross → commission → fees → residual → net, plus the cash ledger by category. |
| `append_diary_note(session_date, text)` | Write a note into the local diary. Local only. |
| `get_diary_notes(start, end)` | Read notes back. |

## What agents cannot do through this server

Place, modify, or cancel orders; request or accept locates; see the API
credential. `tz_client.py` implements only GET against a whitelist — the write
endpoints have no transport in this process. This is the substitute for the
scoped API keys TradeZero doesn't offer, and it is enforced in code, not by
convention. No tool gives investment advice; the server serves records and
arithmetic.

## Correctness rules baked into ingest

1. `netProceeds` stored verbatim — the only P&L truth. The per-fill `residual`
   column keeps the broker's unattributed ~$0.0002/share cost visible.
2. `execTime` is US Eastern, the only intraday clock (`tradeDate` is
   date-only). Stored as UTC + original string; views add Sydney time.
3. `tradeId` is the primary key; ingest is idempotent. Ids are NOT
   chronological — never sort by them.
4. `canceled` (busted) fills flagged and excluded from every view.
5. Cash rows have no id and can appear late with backdated entry dates
   (observed: "Banking" rows backdated months that an identical query had
   not returned two days earlier) — content-hash dedup + overlapping
   re-syncs handle both.
6. The API's history window is a rolling 365 days: fills age out permanently
   (the oldest session here became unreachable within days of first capture —
   restored from the spike's raw dump). The store never deletes; sync
   regularly.
