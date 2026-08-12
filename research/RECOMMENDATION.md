# Recommendation

`verified: 2026-08-10` · synthesises `00-constraints.md`, `01-market-data.md`, `02-tradezero.md`,
`04-product-surface.md`

**Summary.** Because the account is **cash and long-only**, the hardest problem in the brief —
recovering short/cover semantics from fill rows — simply does not arise, which collapses the
architecture from "live-capture-first daemon" to "nightly read-only sync into a local store."
The app is a **single-user local tool built entirely on broker data**, and it needs **no
market-data subscription to be useful**, so v1 costs $0/yr in data. The one genuinely unresolved
thing is not technical: we have only ever seen a *test* account, and the real account's volume
and behaviour are unmeasured.

---

## 1. What the constraints did to the design

Each answer removed work rather than adding it.

| Constraint | Effect |
|---|---|
| **Cash, long-only** | Kills the short/cover ambiguity, locate attribution, borrow carry, options multi-leg, and `SellShort`/`BuyToCover` handling. **FIFO round-trip matching from fills becomes sound.** |
| **Personal use, one user** | No redistribution licensing, no multi-tenancy, no auth, no professional-subscriber upgrade. The largest compliance risk in the brief evaporates. |
| **Real-time not required** | TradeZero's `/pnl` and `/positions` already give live account state. Market data is only for historical context around fills. |
| **One equity route (`SMART`)** | Route/execution-quality analysis has nothing to compare. Cut. |
| **365-day API history cap** | A CSV/statement import path is needed for anything older, independent of the API. |

## 2. Decision matrix — market data

Weighted for this universe: thin microcaps, historical review, non-professional
individual. Weights are the brief's — small-cap-specific criteria heaviest. Scores 0–3,
`?` = unverified and therefore not credited.

| Criterion (weight) | Massive Starter $29 | Massive Developer $79 | EODHD $29.99 | Alpaca free | Alpaca $99 | Databento |
|---|---|---|---|---|---|---|
| Consolidated SIP, not single-venue (**5**) | ? | ? | ? | **0** (IEX only) | 3 | 3 |
| Tick / trade-level granularity (**4**) | 0 | **3** | 0 | 0 | 1 | 3 |
| Delisted tickers retained (**4**) | ? | ? | **3** (stated) | ? | ? | ? |
| Corporate actions / adjustment (**4**) | 2 | 2 | 2 | 2 | 2 | ? |
| Extended hours (**3**) | ? | ? | **3** (from 2004) | 2 | 2 | 3 |
| History depth (**3**) | 2 (5y) | 3 (10y) | **3** (deep) | 2 (7y) | 2 (7y) | 3 |
| Non-pro individual licence (**3**) | 3 | 3 | 3 | 3 | 3 | 2 |
| Cost fit (**2**) | 3 | 2 | **3** | 3 | 1 | 1 |
| OTC coverage (**2**) | ? | ? | ? | ? | ? | ? |
| Halt / SSR data (**2**) | 0 | 0 | 0 | 0 | 0 | 1 |

Nothing scores well on row 1 with confidence, which is why §5 front-loads it. **Alpaca's free
tier scores a hard 0**: IEX is one venue, and on an illiquid name single-venue data is misleading
rather than merely thin. EODHD wins on the two criteria that are actually *stated* rather than
assumed (delisted, extended hours). Massive Developer wins on tick data.

## 3. Three stacks

| Tier | Stack | Modelled annual |
|---|---|---|
| **Minimum viable** *(start here)* | **No market-data provider.** TradeZero only: fills, cash transactions, `/pnl`, `/positions`. Delivers the full-cost reconciliation, round-trip journal, and long/short-agnostic review. | **$0** |
| **Serious** | Add **EODHD EOD+Intraday** ($29.99/mo) for daily and 1-minute bars with extended hours and delisted coverage — enough to chart fills in context and run historical scans. | **~$300–360** |
| **No-compromise** | **Massive Developer** ($79/mo, ~$758/yr annually) for tick-level trades and 10y history, ± **Databento** PAYG against $125 free credits for targeted deep pulls. | **~$758–900** |

The minimum tier is not a stripped-down version — it is the differentiated product. Everything
that makes this journal better than a spreadsheet comes from broker data.

## 4. What the app is

A **local, single-user desktop/web tool**. No cloud, no accounts, no multi-tenancy.

- **Store:** SQLite. Fills keyed on `tradeId` (the dedup key). Cash ledger rows separate.
  Round trips derived, not stored as truth.
- **Sync:** on-demand or daily. Serial requests, 1/s on history endpoints. No daemon required.
- **Core view:** where the money actually went — gross result → fees → net, per trade, per
  symbol, per month.
- **Round trips:** FIFO match of `Buy` → `Sell` per symbol. Sound because shorting is impossible.

### Non-negotiable correctness rules

These belong in the schema, not in a later bugfix:

1. **Use `netProceeds` verbatim. Never recompute from `grossProceeds − totalFees − commission`.**
   It disagreed on every fill sampled, by ~$0.0002/share — there is a cost component in neither
   `totalFees` nor `commission`. Recomputing overstates P&L on every fill.
2. **Timestamps:** `tradeDate` is date-only; `execTime` is the only intraday clock and is
   **US Eastern**. Compose, convert to UTC, store both plus the original string. A Sydney user
   reviewing US fills will otherwise see trades on the wrong day.
3. **`tradeId` is the primary key.** Two fills can share symbol, price and `execTime`.
4. **Filter `canceled: true`** from every count and every P&L figure — those are busted trades.
5. **Read-only is enforced in code**, not by convention. TradeZero has no scoped keys, so the
   client whitelists GET paths and implements no other method (`spikes/tradezero/tz_client.py`).

## 5. Build order — riskiest unknown first

1. **Get a key pair on the real account and re-run both probes.** `GET /accounts` returns one
   account per key pair, so the real login needs its own. This is the front-loaded risk: every
   scope decision below assumes a fill profile we have not measured. ~10 minutes once keys exist.
2. **Ingest.** Fills (paginated, 365d) + cash transactions into SQLite, keyed on `tradeId`,
   applying rules 1–4 above.
3. **Round-trip builder.** FIFO per symbol. Reconcile the daily `/account/{id}` snapshot
   (`totalCommissions`, `realized`) against the ledger as a self-check.
4. **The cost view.** Gross → fees → net. This is the product.
5. **CSV/statement import** for history older than 365 days, if the trader has any.
6. **Market data**, only if charting fills in context proves worth $300/yr. Test EODHD's free
   tier and Databento's $125 credits first.

### Deliberately cut

- **Live capture daemon.** Its only remaining justification was rejections — route analysis is
  dead (one route) and locates don't exist (cash account). For a low-volume long-only trader
  that is not worth standing up a persistent process. **Accepted cost:** rejection history is
  not backfillable, so it is lost until a daemon exists. Revisit if rejections turn out to be
  frequent on the real account.
- **WebSocket streams.** Beta, vendor warns field names will change, no replay on reconnect.
  Polling `/pnl` at 2–3s is sufficient and stable.
- **Locate attribution, borrow carry, options, route analysis, short/long split.**
- **Paper-account development.** Paper returns `{ "orders": [] }`. Use synthetic fixtures built
  from the real row schema now captured in `spikes/tradezero/out/`.

## 6. Open questions

**Blocking:**
- The real account's fill volume, symbol universe, and whether it is also cash/long-only. If it
  is margin and shorts, §1 reverses and locate attribution returns as the headline feature.
- Is Massive's US stocks feed full consolidated SIP? Only matters from step 6.

**Needs the trader:**
- Any trading history older than 365 days worth importing?
- Is ASX actually in v1 scope? (EODHD is custom-priced; Twelve Data needs $229 Pro, delayed only.)
- Non-professional subscriber attestation — the definition is recorded in `01-market-data.md` §4;
  the answer is the trader's to give, per provider.

**Requires vendor contact:**
- What is the undocumented per-share component inside `netProceeds`? (TradeZero)
- Does `positions/closed` populate for round trips closed after 2026-07-07? (observable, not asked)
- Finnhub's real pricing — page is unreadable.
- Databento's per-GB rate.

**Not resolved by any provider checked:** OTC/pink-sheet coverage, halt/LULD/SSR data,
adjusted-vs-unadjusted bar availability and how far adjustment factors reach back.
