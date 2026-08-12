"""Journal — derived views over the SQLite store.

Everything here is computed from stored fills; nothing calls the network.
Round trips are FIFO-matched, which is *sound* on this account because it is
cash and long-only — a Buy always opens, a Sell always closes (00-constraints.md).
Canceled (busted) fills are excluded from every view.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
import statistics
from zoneinfo import ZoneInfo

import ingest

ET = ZoneInfo("America/New_York")
SYD = ZoneInfo("Australia/Sydney")


def _fills(conn: sqlite3.Connection, start: str | None, end: str | None,
           symbol: str | None, include_canceled: bool = False) -> list[sqlite3.Row]:
    q = "SELECT * FROM fills WHERE 1=1"
    args: list = []
    if not include_canceled:
        q += " AND canceled=0"
    if start:
        q += " AND trade_date >= ?"; args.append(start)
    if end:
        q += " AND trade_date <= ?"; args.append(end)
    if symbol:
        q += " AND symbol = ?"; args.append(symbol.upper())
    q += " ORDER BY exec_utc, trade_id"
    return conn.execute(q, args).fetchall()


def _syd(exec_utc: str) -> str:
    return (dt.datetime.fromisoformat(exec_utc)
            .astimezone(SYD).strftime("%Y-%m-%d %H:%M:%S"))


def fills(start=None, end=None, symbol=None, include_canceled=False) -> list[dict]:
    conn = ingest.connect()
    out = []
    for r in _fills(conn, start, end, symbol, include_canceled):
        out.append({
            "tradeId": r["trade_id"], "symbol": r["symbol"], "side": r["side"],
            "qty": r["qty"], "price": r["price"],
            "net": r["net"], "commission": r["commission"],
            "totalFees": r["total_fees"], "residual": r["residual"],
            "sessionDate": r["trade_date"],
            "execTimeET": r["exec_time_et"], "execUTC": r["exec_utc"],
            "execSydney": _syd(r["exec_utc"]),
            "canceled": bool(r["canceled"]),
        })
    conn.close()
    return out


def round_trips(start=None, end=None, symbol=None) -> list[dict]:
    """FIFO-match Buys to Sells per symbol. Net is summed verbatim netProceeds."""
    conn = ingest.connect()
    rows = _fills(conn, start, end, symbol)
    conn.close()
    lots: dict[str, list[dict]] = {}
    trips: list[dict] = []
    for r in rows:
        s = r["symbol"]
        if r["side"] == "Buy":
            lots.setdefault(s, []).append({
                "qty": r["qty"], "net": r["net"], "fees": r["total_fees"],
                "price": r["price"], "utc": r["exec_utc"],
            })
        else:
            remaining = r["qty"]
            while remaining > 0 and lots.get(s):
                lot = lots[s][0]
                take = min(remaining, lot["qty"])
                fl, fx = take / lot["qty"], take / r["qty"]
                opened = dt.datetime.fromisoformat(lot["utc"])
                closed = dt.datetime.fromisoformat(r["exec_utc"])
                trips.append({
                    "symbol": s, "qty": take,
                    "openedUTC": lot["utc"], "closedUTC": r["exec_utc"],
                    "openedSydney": _syd(lot["utc"]), "closedSydney": _syd(r["exec_utc"]),
                    "sessionDate": r["trade_date"],
                    "priceIn": lot["price"], "priceOut": r["price"],
                    "heldSeconds": int((closed - opened).total_seconds()),
                    "fees": round(lot["fees"] * fl + r["total_fees"] * fx, 4),
                    "net": round(lot["net"] * fl + r["net"] * fx, 4),
                })
                lot["qty"] -= take
                scale = 0 if lot["qty"] == 0 else (1 - fl)
                lot["net"] *= scale; lot["fees"] *= scale
                if lot["qty"] == 0:
                    lots[s].pop(0)
                remaining -= take
            if remaining > 0:
                # Should be impossible on a long-only account; surface, don't hide.
                trips.append({"symbol": s, "warning":
                              f"sell of {remaining} unmatched by any open lot",
                              "closedUTC": r["exec_utc"], "net": None})
    open_lots = {s: sum(l["qty"] for l in v) for s, v in lots.items() if v}
    if open_lots:
        trips.append({"openLots": open_lots,
                      "note": "still-open positions; not included in stats"})
    return trips


def stats(start=None, end=None) -> dict:
    trips = [t for t in round_trips(start, end) if t.get("net") is not None]
    if not trips:
        return {"trips": 0, "note": "no closed round trips in range"}
    nets = [t["net"] for t in trips]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n <= 0]
    holds = [t["heldSeconds"] for t in trips]
    per_symbol: dict[str, dict] = {}
    for t in trips:
        d = per_symbol.setdefault(t["symbol"], {"trips": 0, "wins": 0, "net": 0.0, "fees": 0.0})
        d["trips"] += 1; d["wins"] += int(t["net"] > 0)
        d["net"] = round(d["net"] + t["net"], 4)
        d["fees"] = round(d["fees"] + t["fees"], 4)
    return {
        "trips": len(trips),
        "net": round(sum(nets), 2),
        "winners": len(wins),
        "winRate": round(len(wins) / len(trips), 3),
        "avgWin": round(statistics.mean(wins), 2) if wins else None,
        "avgLoss": round(statistics.mean(losses), 2) if losses else None,
        "expectancyPerTrade": round(sum(nets) / len(trips), 2),
        "medianHoldSeconds": int(statistics.median(holds)),
        "longestHoldSeconds": max(holds),
        "sessions": len({t["sessionDate"] for t in trips}),
        "bySymbol": per_symbol,
    }


def costs(start=None, end=None) -> dict:
    conn = ingest.connect()
    rows = _fills(conn, start, end, None)
    cash = conn.execute("SELECT cash_type, COUNT(*) n, SUM(COALESCE(deposit,0)) dep,"
                        " SUM(COALESCE(withdraw,0)) wd FROM cash GROUP BY cash_type").fetchall()
    conn.close()
    gross = round(sum(r["gross"] for r in rows), 2)
    comm = round(sum(r["commission"] for r in rows), 2)
    fees = round(sum(r["total_fees"] for r in rows), 2)
    resid = round(sum(r["residual"] for r in rows), 2)
    net = round(sum(r["net"] for r in rows), 2)
    return {
        "fills": len(rows),
        "grossTradingResult": gross,
        "commission": comm,
        "regulatoryAndExchangeFees": fees,
        "unattributedResidual": resid,
        "residualNote": "cost inside netProceeds but absent from fee fields; "
                        "~$0.0002/share on every fill observed",
        "netAfterEverything": net,
        "cashLedger": [dict(r) for r in cash] or
                      "empty — locate fees, borrow and margin interest would appear "
                      "here; a cash long-only account has none",
    }


def append_note(session_date: str, text: str) -> dict:
    dt.date.fromisoformat(session_date)  # validate
    conn = ingest.connect()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    cur = conn.execute("INSERT INTO diary_notes(session_date, created_utc, text) VALUES (?,?,?)",
                       (session_date, now, text))
    conn.commit(); conn.close()
    return {"id": cur.lastrowid, "sessionDate": session_date, "createdUTC": now}


def notes(start=None, end=None) -> list[dict]:
    conn = ingest.connect()
    q, args = "SELECT * FROM diary_notes WHERE 1=1", []
    if start: q += " AND session_date >= ?"; args.append(start)
    if end:   q += " AND session_date <= ?"; args.append(end)
    rows = [dict(r) for r in conn.execute(q + " ORDER BY session_date, id", args)]
    conn.close()
    return rows
