"""TradeZero journal MCP server.

Read-only access to a TradeZero trading journal for AI agents.

Every network call goes through tz_client, which implements ONLY GET against a
whitelist of read paths — order placement, cancellation, and locate mutations
have no transport here and cannot be added as tools without writing a new
client on purpose. The broker credential lives in this process's environment
and is never exposed to a connected agent.

The tools speak the journal's vocabulary (round trips, costs, stats), not raw
API rows, so agents inherit the correctness rules instead of the API's traps:
netProceeds verbatim, US-Eastern execTime handled, busted fills excluded,
tradeId dedup. See research/02-tradezero.md and RECOMMENDATION.md §4.

This server serves records and arithmetic. It does not evaluate strategies or
recommend trades, and no tool should ever be added that does.
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

import ingest
import journal

mcp = MCPServer(
    name="tradezero-journal",
    version="0.1.0",
    instructions=(
        "Read-only trading journal over a TradeZero cash account (long-only, "
        "US equities). Dates are ISO YYYY-MM-DD and refer to the US session "
        "date. Monetary values are USD; 'net' is the broker's netProceeds "
        "taken verbatim and is the only P&L truth. Call sync_now first if "
        "data may be stale. This server cannot place, modify, or cancel "
        "orders, and does not give investment advice."
    ),
)


@mcp.tool()
def sync_now(days: int = 30) -> dict:
    """Pull the latest fills, cash-ledger rows, and an account snapshot from
    TradeZero into the local journal (idempotent; keyed on tradeId).
    `days` is the lookback window, max 365. Rate-limited internally to the
    broker's documented 1 request/second — a full-year sync takes a few
    seconds. Returns counts of new and total rows."""
    return ingest.sync(days=max(1, min(int(days), 365)))


@mcp.tool()
def get_account_snapshot() -> dict:
    """Live account state straight from the broker: balances, buying power,
    equity, and session-to-date totals (commissions, locate costs, realized).
    Session totals reset daily and are not historical — use get_costs for
    history."""
    import os
    import tz_client as tz
    ingest._load_env()
    acct = os.environ.get("TZ_ACCOUNT_ID") or ingest._account_id()
    snap = tz.get(f"/account/{acct}")
    return tz.scrub(snap, [acct]) if isinstance(snap, dict) else {"raw": snap}


@mcp.tool()
def get_open_positions() -> dict:
    """Live open positions from the broker (symbol, side, shares, average
    price, day/overnight). Empty when flat. Long-only account: side is
    always Long."""
    import os
    import tz_client as tz
    ingest._load_env()
    acct = os.environ.get("TZ_ACCOUNT_ID") or ingest._account_id()
    pos = tz.get(f"/accounts/{acct}/positions")
    return tz.scrub(pos, [acct]) if isinstance(pos, dict) else {"raw": pos}


@mcp.tool()
def get_fills(start: str | None = None, end: str | None = None,
              symbol: str | None = None, include_canceled: bool = False) -> list[dict]:
    """Individual executions from the journal. One row per fill with price,
    qty, verbatim net, fees, the unattributed residual, and the execution
    time in ET, UTC, and Sydney. Busted (canceled) fills are excluded unless
    include_canceled is true. Filter by ISO date range and/or symbol."""
    return journal.fills(start, end, symbol, include_canceled)


@mcp.tool()
def get_round_trips(start: str | None = None, end: str | None = None,
                    symbol: str | None = None) -> list[dict]:
    """Completed trades, FIFO-matched from fills (sound on this long-only
    cash account). Each trip has entry/exit price, hold duration in seconds,
    allocated fees, and net P&L summed from verbatim netProceeds. Any
    still-open lots are reported separately at the end of the list."""
    return journal.round_trips(start, end, symbol)


@mcp.tool()
def get_stats(start: str | None = None, end: str | None = None) -> dict:
    """Performance statistics over closed round trips: net, win rate, average
    win and loss, expectancy per trade, hold-time distribution, session
    count, and a per-symbol breakdown."""
    return journal.stats(start, end)


@mcp.tool()
def get_costs(start: str | None = None, end: str | None = None) -> dict:
    """The cost reconciliation: gross trading result, commission, regulatory
    and exchange fees, the unattributed per-share residual, and net after
    everything — plus the cash ledger by category (locate fees, borrow and
    margin interest would appear there; empty on a cash account)."""
    return journal.costs(start, end)


@mcp.tool()
def append_diary_note(session_date: str, text: str) -> dict:
    """Attach a written note to a session date (ISO YYYY-MM-DD, US session).
    Notes are stored in the local journal database only — they are never
    sent to the broker or anywhere else."""
    return journal.append_note(session_date, text)


@mcp.tool()
def get_diary_notes(start: str | None = None, end: str | None = None) -> list[dict]:
    """Read diary notes, optionally filtered by session-date range."""
    return journal.notes(start, end)


if __name__ == "__main__":
    mcp.run("stdio")
