# What we could make — product surface derived from the API

`verified: 2026-08-10` · every feature below is traced to a confirmed endpoint in `02-tradezero.md`

**Summary.** TradeZero exposes three things generic journals structurally cannot see: per-fill
commission and fees, a categorised cash ledger that itemises borrow and locate cost, and route
plus rejection data on live orders. The strongest product is therefore not "a nicer journal" —
it is **the only journal that tells a small-cap short seller what their trading actually cost**,
because the costs that decide short profitability sit in `cash-transactions`, which nothing
else reads. Ranked below by differentiation per unit of build effort, with dependencies stated
honestly: the top four need no market-data provider at all, which means Phase 1 is not a
blocker for a first useful version.

---

## Revised after the live spike — `2026-08-10`

The spike (`02-tradezero.md` §9) changed the ranking below. Read this before the tiers.

**The account is a cash account** — `marginType: "C"`, `leverage: 1.0`, `optLevel: 0`. It
cannot sell short, has no borrow, and returned **zero** cash-transaction rows in 365 days. So
**item 1, locate attribution, is currently moot**: the data does not exist to attribute, not
because the API withholds it but because there is no shorting. It stays in this document because
it is still the most differentiated thing available *if* a margin account is ever opened — but
it cannot be the headline feature today. Item 7 (options) is out for the same reason: no
approval.

**Item 2 is now the headline, and the spike vindicated it hard.** Across the sampled year the
account paid **several times its gross trading result in fees** — the year's outcome was
decided by costs, not by the trading. A tool whose first screen shows that is immediately,
concretely useful — and it needs no market data, no margin account, and no capture daemon.

**Item 5, route analysis, is dead.** `GET /routes` returns one equity route: `SMART`. There is
nothing to compare. Remove it from the roadmap rather than carrying it as a maybe.

**Item 4 is weakened.** `positions/closed` returned 0 lifecycles despite buys and sells
netting flat, so the `side`/`dayOvernight` fields likely only accrue from the endpoint's
2026-07-07 launch. Long/short and day/overnight splits are computable going forward, not
retroactively.

**One new must-do, from the fee finding.** `netProceeds` disagrees with
`grossProceeds − totalFees − commission` on every row, by ~$0.0002/share. The journal must use
`netProceeds` verbatim and never recompute, or it overstates P&L on every fill. This is a
correctness constraint on the schema, not a feature.

**Premise resolved — and it reopens most of the above.** The trader confirmed on `2026-08-10`
that this is a **test account** and real trading happens elsewhere. So the profile the spike
measured — cash, long-only, low-volume, one route — is **not** the target profile, and the
demotions above are provisional:

- If the real account is **margin with borrow**, locate attribution goes back to being the
  headline feature. It was moot on a cash test account, nothing more.
- If it exposes **more than one equity route**, route analysis is live again.
- Fill volume, and therefore how much the partial-fill join problem actually hurts, is unknown.

What survives regardless: the **`netProceeds` correctness rule**, the **timezone handling**, the
**lossy join** (worse at higher volume, not better), and the **full-cost reconciliation** as a
feature — the mechanism is sound even though the specific figures (withheld in the public repo)
are this test account's. Do not carry those numbers forward as motivating evidence.

**Blocking dependency:** `GET /accounts` returned one account for this key pair, so the real
account needs **its own key pair from its own login** before any of the above can be settled.

---

## Tier 1 — differentiated, needs no market data

### 1. Locate and borrow cost attribution
*Endpoints: `cash-transactions` (`cashType` = `"Locate Fees"`, `"Locate & Borrow Charge"`),
`locates/inventory`, `locates/history`, `/account/{id}.totalLocateCosts`, `positions/closed`*

The cash ledger separates locate fees from overnight borrow carry as distinct types, with a
365-day window and `limit` up to 10,000 — enough to reconstruct a year of borrow cost in a
handful of calls. Attribute that spend against the realised P&L of the short lifecycles it
financed, and you can answer questions no other tool can: which names cost more to borrow than
they returned, what overnight carry actually costs versus closing flat, whether locate spend on
names never shorted is pure waste (the `sold` / `toBeSold` / `unavailable` inventory fields make
that visible).

This is the single most defensible feature in the product and it is nearly free to compute.
The brief already identified it; the docs confirm the data is there and *where* it is.

Caveat: attribution from a daily cash row to a specific position is an allocation, not a fact.
Be honest in the UI about which numbers are exact and which are apportioned.

### 2. True cost of business — the full-cost reconciliation
*Endpoints: `cash-transactions` (all types), fills (`commission`, `totalFees`)*

Beyond borrow: `"Margin"` (daily margin interest), `"Software & Data"` (platform fees),
`"Dividend"`, `"General"`. Most journals show gross P&L, or net-of-commission at best. A view
that reconciles *gross trading result → commission → regulatory fees → borrow → margin interest
→ platform fees → what actually landed in the account* is genuinely clarifying, and for an
active trader the gap is usually much larger than expected.

The docs warn the category list is "observed categories, not a closed enum — new labels can
appear," so the ingest must bucket unknown `cashType` values into a visible "unclassified"
line rather than dropping them. A silently discarded fee type makes the reconciliation lie.

### 3. The rejection journal
*Endpoints: live `/orders`, `/order/{clientOrderId}`, R-codes from `/order-rejections`*

Rejections are `HTTP 200` with `orderStatus: "Rejected"` and the reason in `text`, and the
historical archive does not contain them. A capture daemon that records them builds a dataset
that exists nowhere else — including for the trader, who currently sees a rejection once and
forgets it.

Documented codes make this legible rather than a wall of strings: **R95** (opening long and
short in the same symbol simultaneously), **R78** (market order outside regular hours),
**R06** (limit outside the band), **R118** (stop on the wrong side of the quote), **R54**
(bad route), **R24** (missing stop price), **R114** (duplicate `clientOrderId`), **R145**
(negative price).

The insight isn't the error list — it's the pattern. Repeated R78s say someone is fighting the
premarket session; a cluster of R95s says position intent is getting confused; rejected shorts
on the same ticker say the borrow wasn't there when it was wanted. That is review material
about *behaviour*, which is what a journal is for.

Hard constraint: **never cancel a rejected order** — `DELETE` returns 200 and overwrites `text`
with R130, destroying the diagnostic. Read-only capture is safe and is all this needs.

### 4. Long vs short, day vs overnight performance split
*Endpoints: `positions/closed` (`side`, `dayOvernight`, `realized`, `sharesIn`/`sharesOut`)*

Almost free, given the Closed Positions endpoint. Two segmentations that traders consistently
want and rarely have: is the short book actually carrying the account, and do overnight holds
earn their risk? `dayOvernight` is a native field on both open and closed positions, so this
requires no inference at all.

## Tier 2 — strong, but gated

### 5. Route and execution-quality analysis
*Endpoints: live `/orders.route`, `/routes`*

Flagged in the brief as a differentiator, and it is — but **it cannot be backfilled**. Route is
absent from historical fill rows (a correction to CLAUDE.md §2.4). Value accrues only from the
day capture starts, which is an argument for starting capture early even before the UI exists.
Meaningful comparison also needs fill quality against a benchmark price, which means a market
data provider — so treat this as Phase-1-dependent for the *quality* judgement, though route
*mix* and fill rates are computable alone.

### 6. Live blotter
*Endpoints: `/pnl` (3/s), `/positions` (3/s), or the Portfolio + P&L WebSocket streams*

Table stakes for feel, low differentiation, and the streams are explicitly unstable beta.
Polling `/pnl` at 2–3s is enough for a review tool and avoids the beta entirely. Worth building
late, cheaply.

### 7. Options round-trip reassembly
*Endpoints: `mLegId` on fills, `positions/closed` one-record-per-leg, `spreadType`*

Real work: legs must be aggregated on `tradedSymbol`, `realized` already carries the ×100
multiplier, and multi-leg tickets join through `mLegId`. Build only if options are actually
traded — a question for `00-constraints.md`.

## Tier 3 — needs the Phase 1 market-data decision

Scanning and pattern detection over the tape, benchmark-relative execution quality, MFE/MAE
and drawdown-within-trade, and any chart at all. These are the features the brief's Phase 1
exists to enable, and none of them can start before a provider is chosen. Worth stating
plainly: **a genuinely useful v1 exists without them**, built entirely from broker data.

## What the data will not support

Say this out loud now to avoid designing toward it:

- **Per-fill direction.** Fills are `Buy`/`Sell` forever. Short/cover is knowable per *lifecycle*
  (`positions/closed.side`) and per *live order* (`openClose`), never per historical fill.
- **A sound fill→order foreign key.** No `clientOrderId` on fills. The documented
  `symbol`+`tradeDate`+`side`+`qty`+`price` join collides on partial fills at one price. Any
  order-level feature carries irreducible ambiguity on backfilled data.
- **Individual trips of a scaled position.** `priceAvg` is `0` on multi-trip lifecycles and
  `priceOpen`/`priceClose` are blended averages.
- **Multi-year history via the API.** 365-day cap. Deeper history needs a statement/CSV import.
- **Anything before capture starts**, for rejections, route, and same-day locate detail.

## Suggested build order

Front-loads the riskiest unknown, per the brief.

1. **Read-only client + the live spike.** Whitelisted GET paths, `.env` secrets. Answer the
   `execTime` timezone question first — it blocks the schema. Dump raw JSON to disk.
2. **Start the capture daemon early**, before any UI. Every day it isn't running is
   permanently lost rejection, route, and locate data.
3. **Backfill and the fee ledger** — fills, cash transactions, closed positions. Yields Tier 1
   items 1, 2 and 4 with no market data and no UI framework decisions.
4. **The blotter and review UI**, to the §4 design system.
5. **Phase 1 provider choice**, then Tier 3.

The dependency worth noticing: steps 1–3 deliver the differentiated product, and none of them
require resolving the market-data question. Phase 1 remains necessary for the scanner, but it
is not on the critical path to something the trader would use.
