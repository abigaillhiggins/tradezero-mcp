"""Read-only TradeZero API client.

TradeZero does not offer scoped or read-only API keys: the secret that reads your
trade history is the same secret that can place orders (verified 2026-08-10,
/docs/documentation/api-keys). Read-only is therefore enforced here, in code.

Two gates:
  1. This client can only issue GET. No other HTTP method is implemented.
  2. Every path is matched against ALLOWED_PATHS before the socket is opened.

Do not add a POST/DELETE helper to this file. If a spike needs one, that is a
conversation with the account owner first, not a code change.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://webapi.tradezero.com/v1/api"

# Read-only surface, verified 2026-08-10 against /docs/documentation/about-trading-api.
# Anchored full-match patterns. Anything not listed here is refused.
ALLOWED_PATHS = [
    r"/accounts",
    r"/account/[^/]+",
    r"/accounts/[^/]+/pnl",
    r"/accounts/[^/]+/positions",
    r"/accounts/[^/]+/positions/closed",
    r"/accounts/[^/]+/orders",
    r"/accounts/[^/]+/order/[^/]+",
    r"/accounts/[^/]+/orders/start-date/[^/]+",
    r"/accounts/[^/]+/orders-with-pagination/start-date/[^/]+",
    r"/accounts/[^/]+/cash-transactions/start-date/[^/]+",
    r"/accounts/[^/]+/locates/inventory",
    r"/accounts/[^/]+/locates/history",
    r"/accounts/[^/]+/is-easy-to-borrow/symbol/[^/]+",
    r"/accounts/[^/]+/routes",
]
_ALLOWED = [re.compile(f"^{p}$") for p in ALLOWED_PATHS]

# Documented limits (2026-08-10, /docs/documentation/rate-limits): token bucket per
# route. History endpoints are 1/s with burst 1. positions/pnl/closed are 3/s.
# A 429 returns an EMPTY body with no Retry-After and no X-RateLimit-* headers, so
# there is nothing to read back — we pace requests ourselves and back off blind.
_MIN_INTERVAL = {"history": 1.05, "default": 0.35}
_last_call: dict[str, float] = {}


class NotAllowed(Exception):
    """Raised when a path is outside the read-only whitelist."""


class TZError(Exception):
    """API returned a non-200. Never carries credentials."""


def _redact(text: str, secret: str | None) -> str:
    """Strip the secret from anything that might be printed or logged."""
    if secret and secret in text:
        text = text.replace(secret, "<TZ-API-SECRET-KEY:redacted>")
    return text


def _credentials() -> tuple[str, str]:
    key = os.environ.get("TZ_API_KEY_ID")
    secret = os.environ.get("TZ_API_SECRET_KEY")
    if not key or not secret:
        raise SystemExit(
            "Missing credentials. Copy .env.example to .env, fill it in, then:\n"
            "  set -a && . ./.env && set +a\n"
            "The secret grants full trading power — never commit .env."
        )
    return key, secret


def _bucket(path: str) -> str:
    return "history" if "start-date" in path else "default"


def get(path: str, params: dict | None = None, *, retries: int = 3) -> object:
    """GET a whitelisted path and return parsed JSON.

    Raises NotAllowed before any network call if the path is not read-only.
    """
    if not any(p.match(path) for p in _ALLOWED):
        raise NotAllowed(
            f"Refusing {path!r}: not in the read-only whitelist. "
            "This client cannot write. See the module docstring."
        )

    key, secret = _credentials()
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)

    bucket = _bucket(path)
    interval = _MIN_INTERVAL[bucket]
    elapsed = time.monotonic() - _last_call.get(bucket, 0.0)
    if elapsed < interval:
        time.sleep(interval - elapsed)

    req = urllib.request.Request(
        url,
        method="GET",  # the only method this client will ever send
        headers={
            "TZ-API-KEY-ID": key,
            "TZ-API-SECRET-KEY": secret,
            "Accept": "application/json",
        },
    )

    for attempt in range(retries):
        _last_call[bucket] = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")
            except Exception:
                pass
            if exc.code == 429 and attempt < retries - 1:
                # Empty body, no headers to consult. Docs say wait 1-2s.
                wait = 2.0 * (attempt + 1)
                print(f"  429 on {path} (body={body!r}) — waiting {wait:.1f}s")
                time.sleep(wait)
                continue
            raise TZError(
                _redact(f"HTTP {exc.code} on GET {path}: {body[:400]!r}", secret)
            ) from None
        except urllib.error.URLError as exc:
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise TZError(_redact(f"network error on GET {path}: {exc}", secret)) from None

    raise TZError(f"exhausted retries on GET {path}")


def scrub(obj: object, account_ids: list[str]) -> object:
    """Replace real account IDs with a placeholder before anything is written to disk.

    CLAUDE.md section 5: scrub account IDs from raw JSON dumps before committing.
    """
    blob = json.dumps(obj)
    for i, acct in enumerate(sorted(set(a for a in account_ids if a), key=len, reverse=True)):
        blob = blob.replace(acct, f"<ACCOUNT_{i}>")
    return json.loads(blob)
