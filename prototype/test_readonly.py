"""The read-only invariant, as an executable test.

This is the repository's core safety property: the HTTP client can never
reach a write endpoint, so nothing built on it — including the MCP server —
can trade. Run directly (no test framework needed):

    python3 test_readonly.py

No network access is required or performed: blocked paths must be refused
BEFORE credentials are read, and allowed paths are tested with credentials
deliberately cleared, so they stop at the credential check.
"""

import os
import sys

import tz_client as tz

# Every write route in TradeZero's documented API surface, plus traversal
# attempts. If any of these ever passes the gate, the invariant is broken.
BLOCKED = [
    "/accounts/X/order",                                    # POST create order
    "/accounts/orders",                                     # DELETE cancel-all
    "/accounts/X/orders/CLIENT123",                         # DELETE cancel one
    "/accounts/locates/quote",                              # POST locate quote
    "/accounts/locates/accept",                             # POST accept (spends money)
    "/accounts/locates/sell",                               # POST credit-back
    "/accounts/locates/cancel/accounts/X/quoteReqID/Q1",    # DELETE locate
    "/accounts/X/positions/closed/../../order",             # traversal
    "/accounts/X/orders/../order",                          # traversal
    "",                                                     # degenerate
]

# The documented read surface. These must pass the gate (and then stop at
# the missing-credentials check, proving no network was needed to decide).
ALLOWED = [
    "/accounts",
    "/account/ACCT",
    "/accounts/ACCT/pnl",
    "/accounts/ACCT/positions",
    "/accounts/ACCT/positions/closed",
    "/accounts/ACCT/orders",
    "/accounts/ACCT/order/CLIENT123",
    "/accounts/ACCT/orders/start-date/2026-01-01",
    "/accounts/ACCT/orders-with-pagination/start-date/2026-01-01",
    "/accounts/ACCT/cash-transactions/start-date/2026-01-01",
    "/accounts/ACCT/locates/inventory",
    "/accounts/ACCT/locates/history",
    "/accounts/ACCT/is-easy-to-borrow/symbol/XYZ",
    "/accounts/ACCT/routes",
]


def main() -> int:
    # Ensure no credentials are reachable: allowed paths must stop at the
    # credential check, never the network.
    os.environ.pop("TZ_API_KEY_ID", None)
    os.environ.pop("TZ_API_SECRET_KEY", None)

    failures = []

    for path in BLOCKED:
        try:
            tz.get(path)
            failures.append(f"WRITE PATH PASSED THE GATE: {path!r}")
        except tz.NotAllowed:
            pass                       # refused pre-network — correct
        except SystemExit:
            failures.append(f"write path reached credential check: {path!r}")
        except Exception as exc:       # any other outcome is also a gate failure
            failures.append(f"unexpected {type(exc).__name__} for {path!r}: {exc}")

    for path in ALLOWED:
        try:
            tz.get(path)
            failures.append(f"network call attempted without credentials: {path!r}")
        except SystemExit:
            pass                       # passed gate, stopped at credentials — correct
        except tz.NotAllowed:
            failures.append(f"read path wrongly blocked: {path!r}")
        except Exception as exc:
            failures.append(f"unexpected {type(exc).__name__} for {path!r}: {exc}")

    # Redaction: the secret must never survive into an error string. Use a
    # value that cannot collide with the redaction placeholder's own text.
    leaked = "hunter2-3b1f9c"
    if leaked in tz._redact(f"HTTP 500: auth {leaked} rejected", leaked):
        failures.append("secret redaction failed")

    # The client must not define any non-GET entry point.
    writers = [n for n in dir(tz) if n.lower() in ("post", "put", "delete", "patch")]
    if writers:
        failures.append(f"client defines write methods: {writers}")

    if failures:
        print(f"FAIL ({len(failures)}):")
        for f in failures:
            print("  -", f)
        return 1
    print(f"OK: {len(BLOCKED)} write paths refused pre-network, "
          f"{len(ALLOWED)} read paths gated correctly, redaction intact, "
          f"no write methods exist.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
