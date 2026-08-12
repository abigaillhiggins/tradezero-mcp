# TradeZero — integration design and confirmed behaviour

`verified: 2026-08-10` · all claims below read from `developer.tradezero.com` directly

**Summary.** The API is a complete trading-and-account surface with no market data, and it
is richer than the brief assumed: a **Closed Positions** endpoint added 2026-07-07 returns
an explicit `side: "Long" | "Short"` with cumulative realised P&L, which recovers the
short/cover semantics that the historical fill rows destroy. That single finding removes the
main argument for a live-capture-first architecture, but three of the highest-value journal
features — rejections, route, and same-day locate detail — remain live-capture-only, and the
only streaming mechanism is a beta the vendor explicitly warns will break. The recommended
shape is therefore a **REST polling capture daemon plus nightly backfill**, with the
WebSocket API deferred until it leaves beta.

---

## 1. Corrections to CLAUDE.md

The brief is mostly accurate. Four things need amending before any schema work.

| Brief says | Docs say (`verified: 2026-08-10`) | Consequence |
|---|---|---|
| §2.4 "Fill and order rows carry `route`" | Historical **fill** rows carry no `route`. Only live-order rows do. | Route/execution-quality analysis is a **live-capture-only** feature. It cannot be backfilled. |
| §2.3 "Paper IDs appear as `TZP…`, live as `TTE…`" | Paper is `TZP…`; live is documented as **opaque** — "use the server-issued `accountType` field instead of pattern-matching IDs". A `2TZ` number is shown for TradeZero America. `TTE…` does not appear in current docs. | Never pattern-match. Branch on `accountType` (`"Paper"` vs anything else). |
| §5 "Check whether TradeZero offers scoped or read-only keys, and use them if so" | **They do not exist.** "API keys inherit the account's full trading permissions and are not scoped per endpoint." OAuth is partner-only and "not part of the production customer API today", with no scopes documented. | Read-only must be enforced **by us**, architecturally. See §5. |
| §2.3 lists WS/REST field divergence (`account`, `userOrderId`, `cancelledQuantity`, `lastQty`) | The docs **contradict themselves**. `/docs/documentation/trading` asserts WebSocket uses those alternate keys; `/docs/websocket_api` documents the Portfolio `Order` message with `accountId`, `clientOrderId`, `canceledQuantity`, `lastQuantity` — the REST spelling. | Unresolved. The normaliser is still correct, but it must **accept both spellings** on every one of these fields rather than assuming either page is right. |

The brief's other hazards all hold, verbatim-confirmed: paper returns `{ "orders": [] }`,
`side` on fills is `"Buy"`/`"Sell"` only, `canceled: true` marks busted trades, `tradeId` is
the dedup key, R130 destroys the original rejection reason, rejections arrive as `HTTP 200`.

## 2. Endpoint surface — complete catalogue

Base `https://webapi.tradezero.com/v1/api`. Auth is `TZ-API-KEY-ID` + `TZ-API-SECRET-KEY`
headers on every request. **Reads** are safe; **writes** are forbidden by the operating rules.

**Read (all of these are in scope for the journal)**
```
GET  /accounts                                                  list accounts
GET  /account/{accountId}                                       balances, leverage, totalLocateCosts
GET  /accounts/{accountId}/pnl                                  live account value + per-position unrealized
GET  /accounts/{accountId}/positions                            open positions, side Long/Short, positionId
GET  /accounts/{accountId}/positions/closed                     ← NEW 2026-07-07, see §3
GET  /accounts/{accountId}/orders                               today's orders — route, openClose, orderStatus, text
GET  /accounts/{accountId}/order/{clientOrderId}                single order (added 2026-02-10)
GET  /accounts/{accountId}/orders/start-date/{startDate}         fills, max 1 week/request
GET  /accounts/{accountId}/orders-with-pagination/start-date/{d} fills, numberOfDays≤365, limit≤100
GET  /accounts/{accountId}/cash-transactions/start-date/{d}      numberOfDays≤365, limit≤10,000
GET  /accounts/{accountId}/locates/inventory                     current inventory
GET  /accounts/{accountId}/locates/history                       "for the trading day" only
GET  /accounts/{accountId}/is-easy-to-borrow/symbol/{symbol}
GET  /accounts/{accountId}/routes                                available routes — not in the brief
```

**Write — never call.** `POST /accounts/{accountId}/order`, `DELETE .../orders/{id}`,
`DELETE /accounts/orders` (cancel-all), and the four locate mutations
(`POST locates/quote|accept|sell`, `DELETE locates/cancel/...`). Note the locate quote/accept
flow is a *write* that costs real money — it is not a read-only lookup.

One doc inconsistency: the endpoint catalogue still shows `DELETE .../orders/{orderId}` while
the 2026-01-14 changelog removed `orderId` entirely in favour of `clientOrderId`. Irrelevant
to us (we never cancel) but a signal the catalogue page lags the changelog.

## 3. Closed Positions — the significant find

`GET /v1/api/accounts/{accountId}/positions/closed`, added **2026-07-07**. Returns
`{ "closedPositions": [...] }`.

Fields: `accountId`, `positionId`, `symbol`, `tradedSymbol`, `rootSymbol` (always null),
`securityType`, **`side` — `"Long"` or `"Short"`**, `shares` (always 0), `sharesIn`,
`sharesOut`, `priceOpen`, `priceClose`, `priceAvg` (0 on multi-trip), **`realized`**,
`priceStrike`, `putCall`, `dayOvernight`, `marginRequirement`, `maintenanceRequirement`,
`createdDate`, `updatedDate`.

Why it matters: hazard 2.3 warned that a short entry and a long exit are indistinguishable on
historical fills and that this "may force a live-capture-first architecture." It doesn't.
Direction is recoverable **per position lifecycle** from `side`, and `positionId` is
documented as "the stable join key for `/pnl` and websockets" that also matches closed-position
records. So we can key the domain model on position lifecycles and attach fills to them.

Its limits, which matter as much as its existence:

- **No fees and no commissions.** `realized` is described as net, but no fee fields exist. Fee
  truth stays in the fill rows (`commission`, `totalFees`) and cash transactions. Do not add
  `realized` to fee data from elsewhere without checking for double-counting — that is spike
  question 3 restated at the position level.
- **No link to fills.** No `tradeId` array. Joining lifecycles to fills is still ours to solve,
  and still lossy.
- **No query parameters at all** — "the response is always the complete `closedPositions[]`
  array." Unknown query strings are ignored silently. Every call returns the account's entire
  closed history, so this grows unboundedly and must be fetched whole and diffed locally.
- Rate limit **3/s**, shared with `/positions` and `/pnl`.
- Options return **one record per leg**; aggregate on `tradedSymbol`, and `realized` already
  includes the ×100 multiplier.
- `priceAvg` is `0` on multi-trip lifecycles — a position scaled into and out of loses its
  entry average here. `priceOpen`/`priceClose` are quantity-weighted blends, so a scaled
  position's individual trips are not recoverable from this endpoint alone.

## 4. The five spike questions — status before touching a live account

| # | Question | Answerable from docs? |
|---|---|---|
| 1 | Short entries vs long exits on fill rows | **Largely resolved, differently than expected.** Not on fill rows — `side` is Buy/Sell only. But `positions/closed.side` gives Long/Short per lifecycle and live `/orders` gives `openClose` + `SellShort`. Spike should verify the join, not the existence. |
| 2 | What timezone is `execTime`? | **No. Undocumented everywhere.** Not on the trading page, not in the FAQs, not in the endpoint catalogue. Only a live account answers this. Highest-value unknown remaining. |
| 3 | Locate fees — `totalFees`, cash transactions, or neither? | **Docs strongly indicate cash transactions.** `totalFees` is "all non-commission fees (regulatory, exchange)". Cash transactions carries distinct `cashType` values **"Locate Fees"** and **"Locate & Borrow Charge"**, and `/account/{id}` exposes `totalLocateCosts` for the session. Verify live that locates are *not* also in `totalFees`. |
| 4 | Real rate-limit behaviour and what a `429` looks like | **Documented, unusually precisely.** Token bucket per route. History endpoints `1/s`, burst 1 (no parallel buffer). `429` body is **empty**, and there is **no `Retry-After`, `X-RateLimit-Limit`, `-Remaining`, or `-Reset`** header. Back off 1–2s. Verify the empty body live. |
| 5 | Does `symbol`+`tradeDate`+`side`+`qty`+`price` reconstruct orders? | **No — docs confirm it can't be sound.** Fills carry no `clientOrderId`/`orderStatus`. Needs live data to measure *how* lossy on partial fills. |

Question 2 is now the single thing that most needs a live call, and it is a correctness
concern for a Sydney-based user reading US-session fills — a wrong offset silently files
fills on the wrong trading day.

## 5. Security consequence of unscoped keys

`TZ-API-SECRET-KEY` grants full order-placement power and cannot be restricted. There is no
IP allowlist, no key TTL, no per-account scoping, and only one active pair per account. The
secret is shown once; losing it forces regeneration.

Since the platform won't enforce read-only, we should:

1. Route every call through one HTTP client that **whitelists the read paths in §2** and
   throws on any other method or path. Not a convention — a hard gate in code.
2. Keep the secret out of the repo (`.env`, gitignored before the first commit) and out of
   every log line and error message.
3. Scrub `accountId` from any raw JSON committed as a fixture.
4. Treat "one active pair per account" as an operational hazard: regenerating the secret to
   fix a leak **breaks every other tool** using that account.

## 6. Architecture implication

Three features cannot be backfilled at all, because the historical endpoints do not contain
the data: **rejections** (live `/orders` and `/order/{id}` only), **route** (live orders only),
and **same-day locate detail** (`/locates/history` covers "the trading day" only). If we want
them, capture has to be running while the trader trades. Data not captured is gone.

But the only push mechanism carries an explicit vendor warning: the WebSocket API is beta, and
"connection handshake, subscription commands, message shapes, and field names will change …
Do not ship production integrations that cannot absorb breaking schema updates on short
notice." It also has **no replay or backfill on reconnect** and the server **sends no keepalive
ping**, so any missed window is permanently lost data.

So: **poll REST, don't stream.** A daemon polling `/orders` (rejections, route, `openClose`),
`/locates/inventory` + `/locates/history`, and `/positions` on a few-second cadence gets the
same facts from stable endpoints within documented limits. Nightly, backfill fills, cash
transactions, and closed positions. Revisit WebSocket when the changelog says it left beta —
it would reduce latency and poll volume, nothing more, and it is not on the critical path.

## 7. Account detail — `GET /v1/api/account/{accountId}`

Singular `account`, and it returns a bare object rather than a wrapped array. Fields
(`verified: 2026-08-10`): `account`, `accountStatus`, `accountType`, `availableCash`, `bp`,
`equity`, `leverage`, `maintenanceDeficit`, `marginDeficit`, `marginRatio`,
`optContractsTraded`, `optLevel`, `optionCashTotalBalance`, `optionTradingLevel`,
`overnightBp`, `realized`, `sharesTraded`, `sodEquity`, `totalCommissions`,
`totalLocateCosts`, `usedLeverage`. The list endpoint is identical except it wraps in
`{ "accounts": [...] }` and spells `bp` as `buyingPower`.

Three things this tells us:

- **No currency field.** The docs describe cash values as being "in account currency" but
  expose no such field anywhere. For a Sydney-based trader this is not cosmetic — it decides
  whether the journal needs FX handling at all. Unresolved; see open questions.
- **No entity, jurisdiction, or PDT/day-trade fields.** The entity question cannot be answered
  from the API. It has to come from the signed agreement or a statement.
- **`totalCommissions`, `totalLocateCosts` and `realized` are session-to-date, not historical.**
  Useful as a *daily snapshot* — captured at the close each day, they give an independent check
  against the cash-transactions ledger, which is a cheap way to catch fee-attribution bugs.
  They are not a substitute for the ledger.

The OpenAPI reference page for this endpoint (`/docs/TradeZeroAPI/get-v-1-api-account-account-id`)
is a stub: method, path, and `200`/`500` only, with no field definitions. The prose docs are the
better source, which is worth knowing before relying on the generated reference for anything.

## 8. Open questions

- **`execTime` timezone.** Undocumented. Requires a live call. Blocks schema design.
- **Account base currency.** Not exposed by any documented endpoint. Determines whether FX is
  in scope. `probe_account.py` checks the live response for an undocumented currency field.
- **Which entity holds an Australian resident's account.** Third-party sources say non-US /
  non-Canada / non-Bahamas clients are onboarded under **TradeZero Inc (Bahamas)**, regulated
  by the Securities Commission of The Bahamas — `UNVERIFIED`, not found on TradeZero's own
  site, and one source conflicts. This determines entitlements and available routes and must be
  confirmed from the account itself via `GET /accounts` plus the signed agreement.
- **Is `realized` on closed positions net of commission and fees, or gross?** Determines
  whether we compute P&L ourselves from fills or trust theirs. Affects every number in the app.
- **Does `positions/closed` have a retention limit?** Undocumented, unpaginated, unfilterable.
  If it returns years, the payload could be large; if it truncates, we need the fill-based path.
- **Locate history retention.** "For the trading day" — is there any multi-day access, or is
  cash transactions the only historical record of borrow cost?
- **365-day cap** means multi-year history needs a statement/CSV import path regardless.
- **Does the WebSocket Portfolio `Order` message use REST or alternate field names?** The docs
  contradict each other (§1). Only a live connection settles it.

---

## 9. Live spike results — `2026-08-10`

Run against the live account, read-only, over a modest sample of real fills from the trailing
365 days. Raw JSON in `spikes/tradezero/out/` (gitignored, account IDs scrubbed). Exact fill
counts, symbols, and dollar figures are withheld in the public repository; the findings stand
without them and the raw evidence is retained privately.

### Resolved

**Q2 — `execTime` is US Eastern.** Every fill in the sample lands within the first minutes of
the US cash session, which rules out UTC (that clock would place them in premarket) and Sydney
local decisively. **Ingest rule: compose `tradeDate` + `execTime`,
interpret as America/New_York, convert to UTC, store both.**

A second finding makes this mandatory rather than cosmetic: **`tradeDate`, `entryDate` and
`settleDate` are all date-only**, serialised as `T00:00:00` with no offset. `execTime` is the
*only* source of intraday time on a fill. `settleDate` is `tradeDate` + 1 day, confirming T+1.

**Q5 — the documented join is empirically lossy.** Even a small live sample produced a
collision: two fills identical in symbol, session date, side, quantity, and price,
distinguishable only by `tradeId`. A measurable failure rate on light partial-fill activity;
on a heavily partial-filled book it will be far worse. The join cannot be the basis of an
order-level model.

**Entity — resolved from the API, contradicting §7.** `GET /account/{accountId}` returns two
undocumented fields, `firmEntity: "TZI"` and `firmId: 50`. `TZI` = **TradeZero Inc (Bahamas)**,
which confirms the previously `UNVERIFIED` third-party claim. The API *does* expose the entity;
the docs simply don't mention the field.

### New finding — `netProceeds` does not reconcile, on every row

`netProceeds` differs from `grossProceeds − totalFees − commission` on **every fill in the
sample**. The residual is always in the same direction (against the trader) and scales
linearly with quantity at roughly **$0.0002/share**. It is independent of `totalFees` — two
same-quantity fills in the same symbol carry `totalFees` an order of magnitude apart (`0.10`
vs `3.10`) yet show identical residuals. `commission` is `0.00` on every fill.

So **there is a real cost component in `netProceeds` that appears in neither `totalFees` nor
`commission`.** Consequence for the data model: **treat `netProceeds` as the source of truth and
never recompute P&L from gross minus fees** — doing so overstates results on every single fill.
Worth asking TradeZero to identify the component; my guess is a per-share regulatory or clearing
fee excluded from the `totalFees` rollup, but that is a guess and is labelled as one.

### Unresolved, and why

**Q3 — locate fees: still unanswered, and probably unanswerable on this account.**
`cash-transactions` returned **0 rows** across 365 days (envelope is `{ "cashHistory": [...],
"pagination": {...} }` — note the key name, which no doc page states). There is no locate
activity to observe because this account cannot short: see below.

**`positions/closed` returned 0 lifecycles** despite a year of buys and sells that net flat, with
`positions` also empty. The Closed Positions endpoint was added 2026-07-07, so it most likely
only accrues lifecycles from launch forward and does not backfill. **This substantially weakens
§3.** The `side: "Long" | "Short"` field is real, but it appears to be unavailable for
historical activity, so it does *not* retroactively solve the short/cover problem for existing
history — only for trades made from now on. Confirm by checking whether a round trip closed
after 2026-07-07 appears.

### Account configuration — bears directly on the product

- `marginType: "C"`, `leverage: 1.0`, `overnightBp == equity`. Consistent with a **cash
  account**: no margin, no leverage. The `"C"` code is undocumented; `Cash` is inference from
  the corroborating leverage figures, not a quoted definition.
- `optLevel: 0` / `optionTradingLevel: 0` — **no options approval.**
- `GET /routes` returns exactly **three** routes: `SMART` (Stock), `SMARTO` (Option),
  `SMARTM` (Option/MLEG). **One equity route only.**
- A small number of fills across a handful of thin, low-priced tickers (names withheld in the
  public repo), all long round trips, `side` only `Buy`/`Sell`, zero `canceled` rows, all `USD`.
- Fees for the year exceeded the entire gross trading result **several times over**.

A cash account cannot sell short and has no borrow, which is why there are no locate rows. This
is a configuration fact, not a limitation of the API.

### Which of these generalize

The trader confirmed on `2026-08-10` that this is a **test account** and that real trading
happens on a different account. `GET /accounts` returned exactly one account for this key pair,
so the main account is under a **separate login with its own key pair** — and possibly a
different entity, which would change `firmEntity`, entitlements, and available routes.

**Properties of the API — carry over unchanged:**

- `execTime` is a bare `HH:MM:SS`; `tradeDate`/`entryDate`/`settleDate` are date-only. This is a
  serialisation convention, not an account setting.
- Fill rows carry no `route`, no `openClose`, no `clientOrderId`, no `orderStatus`.
- The `symbol`+`tradeDate`+`side`+`qty`+`price` join collides. Will be **worse** on a
  higher-volume account, not better.
- `cash-transactions` wraps in `cashHistory`; pagination shapes; rate-limit behaviour.
- `firmEntity` / `firmId` exist as undocumented fields (the *values* will differ).

**Account-shaped — must be re-run against the real account before anything is designed on them:**

- **`execTime` = Eastern.** The evidence was a sample of fills clustered in a narrow window at
  the open. That rules out UTC and Sydney, but a real account with fills spread across the
  session gives a far stronger confirmation. Re-verify; do not treat as closed.
- **The `netProceeds` residual.** ~$0.0002/share here, but the fee schedule may differ by entity,
  account type, or professional status. Re-measure before trusting the magnitude — though the
  *rule* (use `netProceeds`, never recompute) holds regardless.
- **One equity route.** `SMART` only. A margin or higher-tier account may expose more, so
  **route analysis is not necessarily dead** — it was dead on a cash test account. Retest.
- **No shorting, no locates, no options.** Cash account with `optLevel: 0`. The real account may
  well be margin with borrow, which would put locate attribution back as the headline feature.
- **`positions/closed` empty.** Retest on an account with round trips closed after 2026-07-07.
- Fill counts, fee totals, symbol universe, and P&L — all specific to this account.

The spike's durable output is therefore the **client and the method**, plus the API-convention
answers. The account-level conclusions in this section are provisional until re-run.

### Revised open questions

- What is the undocumented per-share component inside `netProceeds`? (blocks exact P&L)
- Does `positions/closed` populate for round trips closed **after** 2026-07-07?
- Is `marginType: "C"` confirmed as Cash, and what are the other codes?
- Base currency is still not exposed as a field, though every fill reports `currency: "USD"`.
  Treat per-fill `currency` as the reliable signal.
