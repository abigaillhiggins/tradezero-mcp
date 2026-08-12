# Spike — TradeZero

Read-only probes against a real account. Stdlib Python only, no install step.

```sh
cp .env.example .env      # then fill it in
set -a && . ./.env && set +a
python3 probe_account.py
```

## Getting an API key pair

The docs reference "the TradeZero Portal" without linking it. It is
**https://portal.tradezero.com/login** (`verified: 2026-08-10`).

**Live account:**

1. **Trade → Platform Selection** — enable the **API Trading** add-on toggle.
   Requires at least one platform bundle (ProBundle or FreeBundle) already selected.
2. **Agreements** — sign all, including the **API Trading Agreement**. It covers a
   "Customer Application (personal software you build to trade your own account)."
3. An **API Keys** tab appears in account settings.
4. **API Keys → API Key Management → Generate API Keys**.

**Paper account:** same URL, select the paper account, then **API Keys** /
**Enable API Trading** on the home screen — no platform bundle needed. Not useful for
this project: paper always returns `{ "orders": [] }`.

Three values display **once**: endpoint URL, public key, secret. Put the latter two
directly into `.env`. Regeneration is the only recovery, and there is only one active
pair per account — regenerating breaks any other tool using it.

TradeZero charges no separate execution fee for API use, and no add-on fee is
documented. The platform bundle itself may cost, depending which is selected.

No approval timeline is documented for the agreement.

## Why this is read-only by construction

TradeZero issues no scoped or read-only keys — the secret that reads history can
also place orders (`verified: 2026-08-10`). So `tz_client.py` enforces it instead:
it implements **only** GET, and every path is matched against a whitelist before a
socket is opened. `POST /order` and both `DELETE` routes are unreachable from here.
Do not add a write helper.

Rate limiting is paced client-side because a `429` returns an empty body with no
`Retry-After` and no `X-RateLimit-*` headers — there is nothing to read back.

Raw output lands in `out/`, gitignored, with account IDs scrubbed on write.

## Questions, and where each one stands

| # | Question | Status |
|---|---|---|
| 1 | Short entries vs long exits on fill rows | Docs answer it: **no** on fills (`side` is Buy/Sell only), **yes** per lifecycle via `positions/closed.side`. Spike verifies the join. |
| 2 | What timezone is `execTime`? | **Undocumented anywhere.** Only a live call answers it. Blocks schema design. → `probe_history.py` |
| 3 | Locate fees — `totalFees`, cash transactions, or neither? | Docs point to cash transactions (`cashType` = `"Locate Fees"`, `"Locate & Borrow Charge"`). Verify they are **not** double-counted in `totalFees`. |
| 4 | Real `429` behaviour | Documented precisely. Confirm the empty body live. |
| 5 | Does `symbol`+`tradeDate`+`side`+`qty`+`price` rebuild orders? | Docs confirm it cannot be sound. Measure how lossy on partial fills. |

`probe_account.py` additionally settles two things the docs leave open: whether the
account detail response exposes a **base currency** field (it documents none, which
matters for a Sydney trader on a USD account), and whether anything names the
**broker entity** — and it reports undocumented/missing fields so we notice drift.

## Not written yet

`probe_history.py` — question 2, then 5. Needs a date window with known real fills,
ideally a day with a partial fill and a short round-trip. Paper is useless here:
paper accounts always return `{ "orders": [] }`.
