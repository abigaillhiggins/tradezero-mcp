"""Ingest — TradeZero → SQLite, with the correctness rules baked in at the boundary.

Rules enforced here (see research/02-tradezero.md §9 and RECOMMENDATION.md §4):
  1. netProceeds is stored verbatim and is the only P&L truth. The per-fill
     `residual` column records net − (gross − fees − commission) so the
     unattributed cost component stays visible instead of vanishing.
  2. execTime is US Eastern and is the only intraday clock; tradeDate is
     date-only. We compose them in America/New_York, store UTC, and keep the
     original strings.
  3. tradeId is the primary key. Ingest is idempotent — re-syncing never
     duplicates.
  4. canceled fills are stored but flagged; every derived view excludes them.

Read-only by construction: this module can only reach the API through
tz_client, which implements GET and nothing else.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import sqlite3
from zoneinfo import ZoneInfo

import tz_client as tz

HERE = pathlib.Path(__file__).parent
DB_PATH = HERE / "journal.db"
ET = ZoneInfo("America/New_York")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fills(
  trade_id     INTEGER PRIMARY KEY,
  symbol       TEXT NOT NULL,
  side         TEXT NOT NULL,              -- Buy | Sell (raw; this account is long-only)
  qty          REAL NOT NULL,
  price        REAL NOT NULL,
  gross        REAL NOT NULL,              -- grossProceeds, signed
  net          REAL NOT NULL,              -- netProceeds, VERBATIM — the P&L truth
  commission   REAL NOT NULL,
  total_fees   REAL NOT NULL,
  residual     REAL NOT NULL,              -- net - (gross - fees - commission)
  currency     TEXT,
  trade_date   TEXT NOT NULL,              -- YYYY-MM-DD, US session date
  exec_time_et TEXT NOT NULL,              -- original HH:MM:SS string
  exec_utc     TEXT NOT NULL,              -- ISO 8601 UTC
  settle_date  TEXT,
  entry_date   TEXT,
  canceled     INTEGER NOT NULL DEFAULT 0, -- busted trade; excluded from all views
  mleg_id      INTEGER,
  spread_type  INTEGER,
  security_type TEXT,
  notes        TEXT,
  raw          TEXT NOT NULL               -- original row JSON, audit trail
);
CREATE TABLE IF NOT EXISTS cash(
  hash       TEXT PRIMARY KEY,             -- rows carry no id; content hash dedups
  cash_type  TEXT,
  currency   TEXT,
  deposit    REAL,
  withdraw   REAL,
  entry_date TEXT,
  note       TEXT,
  raw        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots(
  fetched_utc TEXT PRIMARY KEY,
  raw         TEXT NOT NULL                -- GET /account/{id} at sync time; daily self-check
);
CREATE TABLE IF NOT EXISTS diary_notes(
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  session_date TEXT NOT NULL,              -- US session date the note belongs to
  created_utc  TEXT NOT NULL,
  text         TEXT NOT NULL               -- local only; never sent anywhere
);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _load_env() -> None:
    """Populate TZ_* env vars from the nearest .env if not already set."""
    if os.environ.get("TZ_API_KEY_ID"):
        return
    for cand in (HERE / ".env", HERE.parent / "spikes" / "tradezero" / ".env"):
        if cand.exists():
            for line in cand.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    os.environ.setdefault(k.strip(), v.strip())
            return


def _account_id() -> str:
    acct = os.environ.get("TZ_ACCOUNT_ID")
    if acct:
        return acct
    listing = tz.get("/accounts")
    rows = listing.get("accounts", []) if isinstance(listing, dict) else []
    if not rows:
        raise SystemExit("no accounts returned for this key pair")
    return rows[0]["account"]


def _exec_utc(trade_date: str, exec_time: str) -> str:
    d = dt.date.fromisoformat(trade_date[:10])
    h, m, s = (int(x) for x in exec_time.split(":"))
    local = dt.datetime(d.year, d.month, d.day, h, m, s, tzinfo=ET)
    return local.astimezone(dt.timezone.utc).isoformat()


def sync(days: int = 365) -> dict:
    """Pull fills, cash, and an account snapshot. Returns counts. Idempotent."""
    _load_env()
    acct = _account_id()
    conn = connect()
    start = (dt.date.today() - dt.timedelta(days=days - 1)).isoformat()
    new_fills = new_cash = 0

    # --- fills (paginated, 1 req/s paced by the client) ---
    offset = 0
    while True:
        page = tz.get(
            f"/accounts/{acct}/orders-with-pagination/start-date/{start}",
            {"numberOfDays": days, "offset": offset, "limit": 100},
        )
        rows = page.get("tradingHistory", []) if isinstance(page, dict) else []
        for r in rows:
            gross, fees = r.get("grossProceeds", 0.0), r.get("totalFees", 0.0)
            comm, net = r.get("commission", 0.0), r.get("netProceeds", 0.0)
            cur = conn.execute(
                """INSERT OR IGNORE INTO fills
                   (trade_id,symbol,side,qty,price,gross,net,commission,total_fees,
                    residual,currency,trade_date,exec_time_et,exec_utc,settle_date,
                    entry_date,canceled,mleg_id,spread_type,security_type,notes,raw)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    r["tradeId"], r["symbol"], r["side"], r["qty"], r["price"],
                    gross, net, comm, fees,
                    round(net - (gross - fees - comm), 6),
                    r.get("currency"),
                    str(r["tradeDate"])[:10], r["execTime"],
                    _exec_utc(str(r["tradeDate"]), r["execTime"]),
                    r.get("settleDate"), r.get("entryDate"),
                    1 if r.get("canceled") else 0,
                    r.get("mLegId"), r.get("spreadType"), r.get("securityType"),
                    r.get("notes"), json.dumps(r),
                ),
            )
            new_fills += cur.rowcount
        if len(rows) < 100:
            break
        offset += 100

    # --- cash ledger ---
    page = tz.get(
        f"/accounts/{acct}/cash-transactions/start-date/{start}",
        {"numberOfDays": days, "offset": 0, "limit": 10000},
    )
    crows = page.get("cashHistory", []) if isinstance(page, dict) else []
    for r in crows:
        h = hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()
        cur = conn.execute(
            "INSERT OR IGNORE INTO cash VALUES (?,?,?,?,?,?,?,?)",
            (h, r.get("cashType"), r.get("currency"), r.get("deposit"),
             r.get("withdraw"), r.get("entryDate"), r.get("note"), json.dumps(r)),
        )
        new_cash += cur.rowcount

    # --- snapshot for the daily self-check ---
    snap = tz.get(f"/account/{acct}")
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    conn.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?)",
                 (now, json.dumps(tz.scrub(snap, [acct]))))
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('last_sync',?)", (now,))
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('window_days',?)", (str(days),))
    conn.commit()

    total_fills = conn.execute("SELECT COUNT(*) FROM fills").fetchone()[0]
    total_cash = conn.execute("SELECT COUNT(*) FROM cash").fetchone()[0]
    conn.close()
    return {
        "synced_at_utc": now, "window_days": days,
        "new_fills": new_fills, "new_cash_rows": new_cash,
        "total_fills": total_fills, "total_cash_rows": total_cash,
    }


if __name__ == "__main__":
    print(json.dumps(sync(), indent=2))
