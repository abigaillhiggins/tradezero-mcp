"""Spike 1 — account discovery.

Answers, against a real account:
  - What does GET /v1/api/accounts actually return, and what is the live ID format?
  - Does GET /v1/api/account/{accountId} expose a base CURRENCY field? The docs
    reference "account currency" but document no such field (verified 2026-08-10).
    A Sydney-based trader on a USD account needs this settled.
  - Is there any field naming the broker entity or jurisdiction?
  - Which fields come back that the docs do not document, and which documented
    fields are missing?

Reads only. Writes scrubbed JSON to out/ (gitignored).

  set -a && . ./.env && set +a
  python3 probe_account.py
"""

from __future__ import annotations

import json
import os
import pathlib

import tz_client as tz

OUT = pathlib.Path(__file__).parent / "out"

# Documented response fields for GET /account/{accountId}, verified 2026-08-10
# against /docs/documentation/accounts. Used to detect drift, not to validate.
DOCUMENTED_DETAIL_FIELDS = {
    "account", "accountStatus", "accountType", "availableCash", "bp", "equity",
    "leverage", "maintenanceDeficit", "marginDeficit", "marginRatio",
    "optContractsTraded", "optLevel", "optionCashTotalBalance",
    "optionTradingLevel", "overnightBp", "realized", "sharesTraded", "sodEquity",
    "totalCommissions", "totalLocateCosts", "usedLeverage",
}

# Fields we specifically want to know the answer about.
CURRENCY_HINTS = ("currency", "baseCurrency", "ccy", "denomination")
ENTITY_HINTS = ("entity", "jurisdiction", "broker", "region", "country", "firm")


def dump(name: str, obj: object, account_ids: list[str]) -> None:
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{name}.json"
    path.write_text(json.dumps(tz.scrub(obj, account_ids), indent=2, sort_keys=True))
    print(f"  wrote {path.relative_to(pathlib.Path.cwd())} (account IDs scrubbed)")


def main() -> None:
    print("\n== GET /accounts ==")
    listing = tz.get("/accounts")
    rows = listing.get("accounts", []) if isinstance(listing, dict) else []
    ids = [r.get("account", "") for r in rows if isinstance(r, dict)]
    dump("accounts", listing, ids)

    if not rows:
        print("  no accounts returned — check the key pair is for the right login")
        return

    print(f"  {len(rows)} account(s)")
    for row in rows:
        acct = row.get("account", "?")
        atype = row.get("accountType", "?")
        masked = f"{acct[:3]}{'*' * max(0, len(acct) - 3)}"
        live = "PAPER" if atype == "Paper" else "LIVE — reads only, never write"
        print(f"    {masked}  accountType={atype!r}  status={row.get('accountStatus')!r}  [{live}]")
        print(f"      id length={len(acct)}  prefix={acct[:3]!r}  "
              f"docs know TZP (paper) and 2TZ (TZ America)")

    # Prefer the env-supplied account, else the first returned. Never hardcode an ID.
    target = os.environ.get("TZ_ACCOUNT_ID") or ids[0]
    if target not in ids:
        print(f"\n  ! TZ_ACCOUNT_ID is not in the accounts list. Using it anyway as given.")
        print(f"    Always prefer the server-issued id from GET /accounts.")

    print(f"\n== GET /account/{{accountId}} ==")
    detail = tz.get(f"/account/{target}")
    dump("account_detail", detail, ids + [target])

    if not isinstance(detail, dict):
        print(f"  unexpected shape: {type(detail).__name__}")
        return

    keys = set(detail)
    extra = sorted(keys - DOCUMENTED_DETAIL_FIELDS)
    missing = sorted(DOCUMENTED_DETAIL_FIELDS - keys)
    print(f"  {len(keys)} fields returned")
    print(f"  undocumented fields present: {extra or 'none'}")
    print(f"  documented fields absent:    {missing or 'none'}")

    def hits(hints: tuple[str, ...]) -> list[str]:
        return [k for k in keys if any(h in k.lower() for h in hints)]

    cur, ent = hits(CURRENCY_HINTS), hits(ENTITY_HINTS)
    print(f"\n  currency field?  {cur or 'NO — base currency is not exposed here'}")
    if cur:
        print(f"    values: { {k: detail[k] for k in cur} }")
    print(f"  entity/jurisdiction field?  {ent or 'NO — must come from the signed agreement'}")

    print(f"\n  accountType={detail.get('accountType')!r}  "
          f"status={detail.get('accountStatus')!r}")
    print(f"  totalLocateCosts={detail.get('totalLocateCosts')}  "
          f"totalCommissions={detail.get('totalCommissions')}  "
          f"realized={detail.get('realized')}   (all session-to-date, not historical)")

    print("\n== next ==")
    print("  probe_history.py — the execTime timezone question, which blocks schema design")


if __name__ == "__main__":
    main()
