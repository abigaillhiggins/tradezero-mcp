# Phase 1 — Market data for low/mid-cap equities

`verified: 2026-08-10` · prices read from each provider's own pricing page unless marked

**Summary.** The most consequential finding is that **you probably don't need real-time data
at all**: TradeZero's own `/pnl` and `/positions` endpoints already supply live account state,
so a market-data provider is needed for *historical context around fills* — which makes
tick-level depth and delisted coverage matter far more than latency, and cuts the cost estimate
by roughly two-thirds. Second, **Polygon.io no longer exists under that name** — it rebranded to
Massive on 2025-10-30, which invalidates any pricing note written before then. Third, the single
criterion that decides quality on thin microcaps — consolidated SIP tape versus a single-venue
feed — is **not stated on most pricing pages**, so it is the one thing that must be confirmed in
the docs before committing money.

---

## 1. Deprecation check

Per the brief's instruction to verify current status before recommending:

| Provider | Status `2026-08-10` |
|---|---|
| **Polygon.io** | **Renamed to Massive**, effective 2025-10-30 16:00 ET. `polygon.io` 301-redirects to `massive.com`. `api.polygon.io` remains supported "for an extended period" alongside the new `api.massive.com`; existing keys and code keep working. A rename, not a shutdown — but treat pre-November-2025 pricing as stale. |
| IEX Cloud | Not evaluated — retired product per the brief's watchlist. Confirm before citing. |
| TD Ameritrade API | Folded into Schwab per the brief. Not evaluated. |
| Others below | Live and serving pricing pages as of `2026-08-10`. |

## 2. Verified pricing

All figures read from the provider's own pricing page on `2026-08-10`.

### Massive (formerly Polygon.io) — US Stocks, individual plans

| Plan | Monthly | Data | History | Calls | Notable |
|---|---|---|---|---|---|
| Basic | Free | End of day | 2 years | 5/min | Reference data, corporate actions |
| Starter | **$29** | 15-min delayed | 5 years | Unlimited | Minute aggregates, WebSockets, flat files |
| Developer | **$79** | 15-min delayed | 10 years | Unlimited | **Trades (tick-level)**, minute + second aggregates |
| Advanced | **$199** | Real-time | 20+ years | Unlimited | Quotes, full tick, financials |

"Save 20% with the annual plan." Every stock plan is marked **"Individual use only"** and
**"Non-pros only"** — see §4.

### Others

| Provider | Verified price | What you get |
|---|---|---|
| **Alpaca** | Free / **$99**/mo | Free tier is **IEX only** — a single venue. Paid ("Algo Trader Plus") is "All US Exchanges". Both quote 7+ years history and include extended hours and corporate actions. |
| **EODHD** | **$19.99**/mo EOD-only · **$29.99**/mo EOD+Intraday · **$99.99**/mo All-In-One (annual ≈20% less) | US 1-minute **from 2004, including premarket and afterhours**. **Delisted data included** on paid tiers. 100,000 requests/day. ASX is *not* in the standard table — business/custom pricing. |
| **Databento** | PAYG per GB · **$199**/mo Standard · $1,750 Plus · $4,500 Unlimited (annual contract on the top two) | $125 free credits, valid 6 months. Exchange fees passed through "with no upcharge" on upper tiers. Personal use on lower tiers; commercial and real-time distribution require higher tiers. Per-GB rate not disclosed on the pricing page. |
| **Twelve Data** | Free · **$79** Grow · **$229** Pro · **$999** Ultra (annual −17%) | Individual plans licence "personal, internal, and non-commercial purposes". **ASX only from Pro ($229), and delayed.** Intraday history depth not stated. |
| **Finnhub** | `UNVERIFIED` | Pricing page is JavaScript-rendered and could not be read. Third-party sources suggest a free tier (~60 calls/min, personal non-commercial) and paid from ~$49.99–$50/mo per market with add-ons. **Do not budget from these numbers** — confirm on the page directly. |

**Not yet evaluated:** Intrinio, Tradier, Alpha Vantage, Financial Modeling Prep, Nasdaq Data
Link, Marketstack. That is 6 of the brief's 12 candidates covered. The six above span the
realistic price range and the gap is unlikely to change the recommendation, but it is a gap.

## 3. The criterion that actually decides this

The brief is right that **consolidated SIP versus single-venue** is the biggest quality
differentiator for small caps, and it is largely absent from pricing pages.

**Confirmed:** Alpaca's free tier is **IEX only** — one venue. For a thin microcap name that means
a fraction of true volume and a distorted NBBO. Alpaca's own docs describe IEX as "limited
real-time coverage… representing only a portion of market volume" and claim 100% market volume
only for the combined/paid feed. **The free tier is unusable for this project's universe** — not
because it is free, but because single-venue data on illiquid names is actively misleading.

**Unresolved and blocking:** Massive's pricing page makes **no SIP-versus-single-venue
statement**. Polygon was historically a full-SIP provider, but that is recollection, not
verification, and the brief forbids recommending on that basis. **Confirm in the Massive docs
before any purchase.** Same gap for Twelve Data ("Real-time US stocks", venue unspecified) and
EODHD.

Other small-cap criteria, as far as the pricing pages go:

| Criterion | Best verified answer |
|---|---|
| Delisted / dead tickers | **EODHD explicitly includes delisted data** on paid tiers — the only provider that states it plainly. Decisive against survivorship bias. |
| Tick / trade-level granularity | **Massive Developer $79** (trades) and **Advanced $199** (trades + quotes). Databento by design. Minute bars hide the execution picture on illiquid names. |
| Extended hours | EODHD states premarket and afterhours in its 1-minute history from 2004. Alpaca includes extended hours. Massive does not state it on the pricing page. |
| History depth | Massive 2y→20y+ by tier; EODHD deep (Ford from Jun 1972); Alpaca 7+ years. |
| Corporate actions | Massive includes corporate actions even on free Basic. Alpaca states corporate actions on both tiers. Adjusted-vs-unadjusted availability unverified everywhere — **must check**, since reverse splits are endemic below $500M. |
| OTC / pink sheets | Not stated by any provider checked. Unresolved. |
| Halt data (LULD, T1/T12, SSR) | Not stated by any provider checked. Expect it to be absent at these tiers. |
| Float vs shares outstanding | Not assessed. |
| Ticker change / CIK-FIGI mapping | Not assessed. Matters — small caps re-ticker constantly. |

## 4. Professional vs non-professional — the flag, not the answer

Massive defines a **Non-Professional Subscriber** as a natural person using data exclusively for
personal, non-business purposes; entities (corporations, LLCs, trusts, partnerships) cannot
qualify. **Professional** status is triggered by registration with the SEC or CFTC, acting as an
investment adviser under §202(a)(11) of the Advisers Act, or employment by a bank or similar
exempt organisation. Notably: **individuals outside the US "performing equivalent functions" are
also classified as professionals.**

Two points that matter here:

- Building and using a personal trading journal is **not** listed as a professional trigger, and
  trading your own capital alone does not create professional status.
- Individual plans are "exclusively for Non-Professional Subscribers." Professionals must use
  Business plans, priced only via sales.

On the facts recorded in `00-constraints.md` — a private individual, own account, personal use,
not registered — non-professional appears correct, and the "outside the US" clause turns on
*performing equivalent functions*, not residency alone. **This is the trader's attestation to
make, not mine**, and it is a per-provider question since definitions vary by exchange.
Flagging, not resolving, per the brief.

## 5. What the journal actually needs

Worth stating before pricing anything, because it changes the answer:

**Real-time data is not required.** TradeZero already provides live account state —
`GET /pnl`, `GET /positions`, and the P&L WebSocket — with no market-data provider involved. A
live blotter is buildable on broker data alone. What a *journal* needs from a market-data
provider is **historical context around fills**: bars and trades surrounding each execution, for
review, MFE/MAE, and scanning.

That reorders the criteria. **Tick-level trade data and delisted coverage matter more than
latency.** 15-minute delayed data is entirely adequate for reviewing yesterday's fills, and on
a thin microcap a minute bar hides the execution picture the journal exists to show.

Consequence: the $199 real-time tiers are **not** the target. The $29–$99 band is.

## 6. Three stacks

| Tier | Stack | Modelled annual cost |
|---|---|---|
| **Minimum viable** | EODHD EOD+Intraday ($29.99/mo, $299.90/yr) — 1-min from 2004 with extended hours, delisted included, deep EOD history | **~$300/yr** |
| **Serious** *(recommended)* | Massive Developer ($79/mo, −20% annual ≈ $758/yr) — tick-level trades, 10y history, unlimited calls, 15-min delayed | **~$758/yr** |
| **No-compromise** | Massive Advanced ($199/mo, ≈$1,910/yr) real-time + full tick + quotes, optionally plus Databento PAYG against the $125 free credits for targeted deep pulls | **~$1,910/yr+** |

The serious tier is the recommendation on current evidence: tick data is the criterion that
actually matters for microcap review, and paying $120/yr more than the minimum tier to get it
is better value than paying $1,150/yr more for real-time you don't need. **Conditional on the
SIP question in §3 resolving in Massive's favour.** If it doesn't, EODHD + a targeted Databento
pull becomes the shape.

A genuinely cheap option worth trying first: **EODHD at $29.99 and Databento's $125 free
credits** cost about $30 to answer whether either is good enough, before committing to anything.

## 7. Open questions

- **Is Massive's US stocks feed full consolidated SIP?** Blocking. Docs, not the pricing page.
- **Adjusted vs unadjusted bars, and how far back adjustment factors go** — unverified at every
  provider. Reverse splits are endemic in this universe.
- **OTC / pink sheets coverage and pricing** — no provider checked states it.
- **Halt data** (LULD, T1/T12, SSR) — assume absent at these tiers until shown otherwise.
- **Finnhub's real pricing** — page unreadable; all figures currently `UNVERIFIED`.
- **ASX**, if it enters v1 scope: EODHD is business/custom priced, Twelve Data needs Pro ($229)
  and is *delayed only*. Direct ASX licensing is strict and separately priced. Unresolved.
- **Databento's per-GB rate** — not disclosed publicly.
- **Six candidates unevaluated** (§2).

## 8. Spike plan

Per the brief, every shortlisted provider gets a script that pulls one genuinely thin ticker.
Use the trader's **own traded symbols** from the TradeZero spike rather than invented ones
(names withheld in the public repo) — all thin, all real fills.

For each provider, record what actually came back:

1. Daily bars for one of them around a session with known real fills.
2. **1-minute bars for the minutes surrounding those fills**, where the TradeZero spike shows
   actual executions — does the provider's volume corroborate the fills, or show a fraction of
   them? This is the SIP-versus-single-venue test in practice, and it is worth more than any
   doc claim.
3. Tick/trade data for the same window, where the tier offers it.
4. Whether any of the traded symbols is missing, delisted, or re-tickered.
5. Split/reverse-split history, and whether unadjusted bars are available.

Item 2 is the whole exercise. A provider whose reported volume can't account for a fill you
verifiably made has failed the only test that matters.
