# An MCP server over the TradeZero API

`verified: 2026-08-12`

**Summary.** No TradeZero MCP server exists that a search can find — this would be new.
Alpaca ships an **official** MCP server (v2, FastMCP + OpenAPI) that trades stocks, crypto,
and options in natural language, plus several community ones, so the pattern is established
at brokers. The decisive design fact for a TradeZero version is one we already verified:
**API keys are unscoped** — the same secret that reads fills places orders — so an MCP server
must be read-only *by construction*, and ours already is: `spikes/tradezero/tz_client.py` is
90% of the transport.

## What exists (2026-08-12)

| Server | Status |
|---|---|
| TradeZero | **None found.** No official, no community project surfaced. |
| Alpaca | **Official**: `alpacahq/alpaca-mcp-server` (GitHub, PyPI). v2 rewrite on FastMCP + OpenAPI. Trades equities/ETFs/crypto/multi-leg options, market data, portfolio, order placement, from Claude/ChatGPT/Cursor/CLIs. Plus community variants (`laukikk/alpaca-mcp`, others). |

Alpaca can afford write tools because its paper environment is a faithful sandbox. TradeZero's
is not (paper returns no history, locates reject), and the account here is live and real.

## Why write tools are off the table

An MCP tool is callable by any agent connected to it — including an agent mid-prompt-injection
from a web page it read. With TradeZero's unscoped keys, wrapping `POST /order` in an MCP tool
hands order placement on a live account to every model that connects. The CLAUDE.md operating
rules already forbid order placement outright; an MCP server doesn't change that, it just makes
the enforcement point explicit: **the server links against the whitelist client, which
implements only GET.** No write tool can exist because no write transport exists.

## The design: serve the journal, not the raw API

Raw endpoint pass-through would hand agents the same traps we spent the spike documenting
(recomputing P&L from gross−fees, misreading `execTime`, double-counting canceled fills).
The server should expose the *correct* layer — the SQLite journal — with the rules baked in:

**Tools (read-only, journal vocabulary):**
- `get_account_snapshot` — balances, buying power, session totals
- `get_round_trips(from, to, symbol?)` — FIFO-matched trips with net (verbatim), hold times, both clocks
- `get_fills(from, to, symbol?)` — normalised fills, UTC + original ET, canceled excluded by default
- `get_costs(period)` — the reconciliation: gross → fees → residual → net
- `get_stats(period)` — win rate, avg win/loss, expectancy, habits
- `get_cash_ledger(from, to)` — cashType rows (empty on this account today)
- `sync_now` — the one "action": trigger a pull, still GET-only, rate-limited internally
- `append_note(date, text)` — writes to the **local diary only**, never to the broker

The server owns pacing (1/s history), caching, and the dedup key, so agents can't trip the
rate limit or corrupt the store however carelessly they call.

**What it enables:** this assistant answering "how did I trade last week?" from live data;
a scheduled agent drafting the diary entry after each session; any MCP-capable tool reading
the journal without touching credentials — the secret stays in the server's env, never in
an agent's context.

## Flags

- **API Trading Agreement** covers a "Customer Application (personal software you build to
  trade your own account)." A personal MCP server fits. *Distributing* one publicly is a
  different question — check the agreement before open-sourcing anything.
- **No investment advice** (operating rules): the server serves records and arithmetic, not
  recommendations. What an agent does with them is the agent's prompt's problem, but no tool
  should be shaped as "what should I trade."
- The secret is still a full-power credential sitting in the server's environment. Same
  discipline as before: env only, never logged, rotate on suspicion.

## Effort

Small. FastMCP (Python) over `tz_client.py` + the SQLite store: the transport, whitelist,
pacing, and scrubbing already exist and are tested. The journal ingest (fills → SQLite → FIFO)
is the RECOMMENDATION.md build order's steps 2–3, which the MCP server would share with the app.

## Built — 2026-08-12

Lives in `prototype/`: `ingest.py` (TradeZero → SQLite), `journal.py` (FIFO trips, stats,
costs, notes), `server.py` (MCP SDK 2.0, `MCPServer`, stdio), `.mcp.json`. Nine tools as
designed. Verified end-to-end: live sync, stats reproduce the hand-computed figures, JSON-RPC
initialize/list/call round-trip. Two field findings from the first sync are recorded in
`prototype/README.md` rules 5–6: cash rows can appear late with backdated dates, and the
365-day window had already aged out the oldest session's fills within days of their first
capture (restored from the spike dump).
