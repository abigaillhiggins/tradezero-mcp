"""Spike 2 — history, timezone, and fee location.

Answers, against a real account:
  Q2  What timezone is `execTime` in?  (undocumented; blocks schema design)
  Q3  Do locate fees land in `totalFees`, in cash transactions, or neither?
  Q5  How lossy is the symbol+tradeDate+side+qty+price join on partial fills?
  plus: does this account have any history to journal at all, and do closed
  positions really carry side=Long/Short?

Reads only. Scrubbed JSON to out/.
"""

from __future__ import annotations

import collections
import datetime as dt
import json
import os
import pathlib

import tz_client as tz

OUT = pathlib.Path(__file__).parent / "out"
ACCT = os.environ.get("TZ_ACCOUNT_ID") or ""

# execTime is a bare HH:MM:SS with no offset. A US equities session is 09:30-16:00 ET.
# Whichever window the fills cluster in tells us the clock.
WINDOWS = {
    "ET (09:30-16:00 → execTime is Eastern)": (9.5, 16.0),
    "UTC (13:30-20:00 → execTime is UTC)": (13.5, 20.0),
    "Sydney (23:30-06:00 +1d → execTime is local AEST/AEDT)": (23.5, 30.0),
}


def dump(name: str, obj: object) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.json").write_text(
        json.dumps(tz.scrub(obj, [ACCT]), indent=2, sort_keys=True)
    )
    print(f"    wrote out/{name}.json")


def hours(hhmmss: str) -> float | None:
    try:
        h, m, s = (int(x) for x in hhmmss.split(":"))
        return h + m / 60 + s / 3600
    except Exception:
        return None


def main() -> None:
    today = dt.date.today()
    start = (today - dt.timedelta(days=364)).isoformat()

    print(f"\n== fills: last 365 days from {start} ==")
    fills: list[dict] = []
    offset = 0
    while True:
        page = tz.get(
            f"/accounts/{ACCT}/orders-with-pagination/start-date/{start}",
            {"numberOfDays": 365, "offset": offset, "limit": 100},
        )
        rows = page.get("tradingHistory", []) if isinstance(page, dict) else []
        fills.extend(r for r in rows if isinstance(r, dict))
        pg = page.get("pagination") if isinstance(page, dict) else None
        print(f"    offset={offset} rows={len(rows)} pagination={pg}")
        if offset == 0:
            dump("fills_page0", page)
        if len(rows) < 100 or offset > 2000:
            break
        offset += 100

    print(f"  {len(fills)} fill row(s) total")

    if fills:
        dump("fills_all", fills)
        sides = collections.Counter(f.get("side") for f in fills)
        print(f"  side values observed: {dict(sides)}")
        print(f"  canceled=true rows:   {sum(1 for f in fills if f.get('canceled'))}")
        print(f"  fee totals: commission={sum(f.get('commission', 0) for f in fills):.4f} "
              f"totalFees={sum(f.get('totalFees', 0) for f in fills):.4f}")

        print("\n  -- Q2: execTime timezone --")
        hs = [h for h in (hours(str(f.get("execTime", ""))) for f in fills) if h is not None]
        if hs:
            print(f"  execTime range {min(hs):.2f}h - {max(hs):.2f}h over {len(hs)} fills")
            for label, (lo, hi) in WINDOWS.items():
                inside = sum(1 for h in hs if lo <= (h if hi <= 24 else h + (24 if h < 12 else 0)) <= hi)
                print(f"    {inside:>4}/{len(hs)} inside  {label}")
            sample = fills[0]
            print(f"  sample: execTime={sample.get('execTime')!r} "
                  f"tradeDate={sample.get('tradeDate')!r} entryDate={sample.get('entryDate')!r}")

        print("\n  -- Q5: fill→order join collisions --")
        key = lambda f: (f.get("symbol"), str(f.get("tradeDate"))[:10],
                         f.get("side"), f.get("qty"), f.get("price"))
        groups = collections.Counter(key(f) for f in fills)
        dupes = {k: c for k, c in groups.items() if c > 1}
        print(f"  {len(groups)} distinct join keys for {len(fills)} fills; "
              f"{len(dupes)} key(s) collide")
        for k, c in list(dupes.items())[:5]:
            print(f"    x{c}  {k}")
    else:
        print("  no fills in the last 365 days — nothing to journal yet on this account")

    print("\n== closed positions ==")
    closed = tz.get(f"/accounts/{ACCT}/positions/closed")
    rows = closed.get("closedPositions", []) if isinstance(closed, dict) else []
    print(f"  {len(rows)} closed lifecycle(s)")
    if rows:
        dump("closed_positions", closed)
        print(f"  side values: {dict(collections.Counter(r.get('side') for r in rows))}")
        print(f"  dayOvernight: {dict(collections.Counter(r.get('dayOvernight') for r in rows))}")
        print(f"  realized sum: {sum(r.get('realized', 0) for r in rows):.2f}")

    print(f"\n== cash transactions: last 365 days ==  (Q3)")
    cash = tz.get(
        f"/accounts/{ACCT}/cash-transactions/start-date/{start}",
        {"numberOfDays": 365, "offset": 0, "limit": 10000},
    )
    crows = cash if isinstance(cash, list) else (
        cash.get("cashTransactions", cash.get("transactions", [])) if isinstance(cash, dict) else []
    )
    print(f"  {len(crows)} row(s); envelope keys="
          f"{list(cash)[:6] if isinstance(cash, dict) else 'bare list'}")
    if crows:
        dump("cash_transactions", cash)
        types = collections.Counter(r.get("cashType") for r in crows if isinstance(r, dict))
        print(f"  cashType values observed: {dict(types)}")
        for t in types:
            if t and "locate" in str(t).lower():
                tot = sum(r.get("withdraw", 0) for r in crows if r.get("cashType") == t)
                print(f"    {t!r}: total withdraw {tot:.4f}  ← locate cost lives HERE, not totalFees")

    print("\n== open positions / today's orders / routes ==")
    for name, path in [
        ("positions", f"/accounts/{ACCT}/positions"),
        ("orders_today", f"/accounts/{ACCT}/orders"),
        ("routes", f"/accounts/{ACCT}/routes"),
    ]:
        try:
            obj = tz.get(path)
            n = len(next((v for v in obj.values() if isinstance(v, list)), [])) \
                if isinstance(obj, dict) else (len(obj) if isinstance(obj, list) else "?")
            print(f"  {name}: {n} row(s)")
            dump(name, obj)
        except tz.TZError as exc:
            print(f"  {name}: {exc}")


if __name__ == "__main__":
    main()
