# Sources

All URLs accessed **2026-08-10** unless noted. `VERIFIED` = read from the provider's own
documentation. `UNVERIFIED` = third-party only, per the operating rules.

## TradeZero — official documentation (VERIFIED)

| URL | Used for |
|---|---|
| https://developer.tradezero.com/docs/changelog | Closed Positions added 2026-07-07; `orderId` removed 2026-01-14; multi-leg options + WebSocket added 2026-03-03; locates split 2025-12-11; `GET /order/{clientOrderId}` added 2026-02-10 |
| https://developer.tradezero.com/docs/documentation | Base URL, section map, no market-data endpoints |
| https://developer.tradezero.com/docs/documentation/about-trading-api | Full production endpoint catalogue; `/routes` endpoint; timezone not specified |
| https://developer.tradezero.com/docs/documentation/trading | Fill row schema; `side` is Buy/Sell only; no `route`/`openClose`/`clientOrderId` on fills; 1-week vs 365-day windows; live `/orders` schema |
| https://developer.tradezero.com/docs/documentation/closed-positions | `side` Long/Short, `realized`, `positionId`, no query params, no fees, 3/s limit |
| https://developer.tradezero.com/docs/documentation/positions | Open positions schema; `positionId` as stable join key; unrealized lives on `/pnl` |
| https://developer.tradezero.com/docs/documentation/cash | `cashType` categories incl. "Locate Fees" and "Locate & Borrow Charge"; `numberOfDays` ≤365, `limit` ≤10,000 |
| https://developer.tradezero.com/docs/documentation/locates | Locate endpoints and record fields; `locatePrice`; history is "for the trading day" |
| https://developer.tradezero.com/docs/documentation/rate-limits | Token bucket per route; history 1/s burst 1; `429` empty body, no rate-limit headers |
| https://developer.tradezero.com/docs/documentation/api-keys | Header names; **no scoped or read-only keys**; one active pair; secret shown once |
| https://developer.tradezero.com/docs/documentation/oauth-vs-api-keys | OAuth not in the production customer API; partner-only; no scopes |
| https://developer.tradezero.com/docs/documentation/account-types | Paper `TZP…`, live opaque, use `accountType`; no market data on either; paper locates rejected |
| https://developer.tradezero.com/docs/documentation/trading-api-faqs | Verbatim: paper accounts "always return `{ "orders": [] }`"; history archive is one week |
| https://developer.tradezero.com/docs/documentation/order-rejections | R-code list; R130 overwrites `text`; `clientOrderId` may be rewritten with `INVALID` suffix |
| https://developer.tradezero.com/docs/websocket_api | `wss://webapi.tradezero.com/stream`; auth handshake; Portfolio/P&L streams; **beta, field names will change**; no replay; no server keepalive |

Not yet read: `/docs/documentation/options`, `/docs/websocket_api/pnl`,
`/docs/websocket_api/portfolio`, `/docs/TradeZeroAPI/tradezero-developer-api` (OpenAPI spec),
`/recipes`. The OpenAPI spec is the highest-value remaining read — it would settle the
REST-vs-WebSocket field-name contradiction and confirm exact types.

## TradeZero entity / jurisdiction (UNVERIFIED)

Searched 2026-08-10 for which entity serves an Australian resident. Third-party sources
(brokerchooser.com, brokerage-review.com, daytrading.com) indicate non-US / non-Canada /
non-Bahamas clients are onboarded under **TradeZero Inc (Bahamas)**, regulated by the
Securities Commission of The Bahamas, and that Australian residents are eligible. One source
conflicts on eligibility. **Not confirmed on tradezero.com.** Confirm from the account itself
(`GET /accounts`) and the signed API Trading Agreement before recording in `00-constraints.md`.

- https://brokerchooser.com/broker-reviews/tradezero-review/tradezero-australia
- https://www.brokerage-review.com/online-broker-reviews/tradezero-international.aspx
- https://tradezero.com/support/questions/are-accounts-accepted-from-the-us-tradezero-international

## Market data providers (VERIFIED — read from the provider's own pages, 2026-08-10)

| URL | Used for |
|---|---|
| https://massive.com/pricing | Massive (ex-Polygon) US Stocks tiers: Basic free / Starter $29 / Developer $79 / Advanced $199; "Individual use only", "Non-pros only"; 20% annual discount. **SIP vs single-venue not stated.** |
| https://massive.com/blog/understanding-professional-status | Non-professional vs professional definitions; the "outside the US performing equivalent functions" clause; individual plans restricted to non-pros |
| https://databento.com/pricing | PAYG per GB + $199 / $1,750 / $4,500 tiers; $125 free credits for 6 months; exchange fees passed through with no upcharge; per-GB rate not disclosed |
| https://alpaca.markets/data | Free tier is **IEX only**; Algo Trader Plus $99/mo = "All US Exchanges"; 7+ years history; extended hours and corporate actions on both |
| https://docs.alpaca.markets/docs/about-market-data-api | IEX described as "limited real-time coverage… only a portion of market volume"; 100% volume claimed only for the combined feed |
| https://eodhd.com/pricing | $19.99 EOD / $29.99 EOD+Intraday / $99.99 All-In-One; US 1-min from 2004 incl. pre/post; **delisted data included**; 100k req/day; ASX is business/custom priced |
| https://twelvedata.com/pricing | Free / $79 Grow / $229 Pro / $999 Ultra; **ASX only from Pro and delayed**; individual plans licensed "personal, internal, and non-commercial" |

**Polygon.io → Massive rename**, effective 2025-10-30 16:00 ET. `polygon.io` 301s to
`massive.com`; `api.polygon.io` supported in parallel with `api.massive.com`; keys unchanged.

- https://massive.com/blog/polygon-is-now-massive
- https://www.einpresswire.com/article/863823068/polygon-io-is-now-massive

## UNVERIFIED

**Finnhub pricing.** `finnhub.io/pricing` is JavaScript-rendered and returned only the page
title on two attempts. Third-party figures (free ~60 calls/min personal-only; paid from
~$49.99–$50/mo per market plus add-ons; enterprise ~$3,500/mo) come from aggregator sites and
**must not be budgeted from**.

- https://apicostcalc.com/finnhub.html
- https://tradingbrokers.com/finnhub-review/

## Not yet evaluated

Intrinio, Tradier, Alpha Vantage, Financial Modeling Prep, Nasdaq Data Link, Marketstack —
6 of the brief's 12 Phase 1 candidates remain uncovered. Also unread: direct ASX licensing terms.
