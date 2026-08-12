# 00 — Constraints

`started: 2026-08-10` · **incomplete — items marked ASK need the trader's input**

Every later recommendation is scored against this file, so the gaps below are load-bearing.

## Inferred from the brief (confirm)

| Constraint | Value | Source |
|---|---|---|
| Trader location | Sydney, Australia | CLAUDE.md |
| Primary universe | US equities, $50M–$2B market cap | CLAUDE.md |
| Secondary universe | ASX | CLAUDE.md |
| Trading style | Active discretionary, many fills/week; not sub-ms algorithmic | CLAUDE.md |
| Broker | TradeZero — settled, not re-litigated | CLAUDE.md |
| Broker market data | **None.** TradeZero has no market-data endpoints on paper or live. A separate quote/bar provider is required. | `verified: 2026-08-10` |
| Order placement | Out of scope. Read-only. | CLAUDE.md operating rules |

## Established by research (2026-08-10)

| Constraint | Finding | Implication |
|---|---|---|
| API history depth | **365 days maximum** via the paginated endpoint | Multi-year history requires a statement/CSV import path |
| Paper account viability | Paper returns `{ "orders": [] }` — no history, ever | Development must run against **live, read-only**, plus synthetic fixtures |
| Key scoping | **No read-only or scoped keys exist.** No OAuth for non-partners. No IP allowlist, no TTL. | Read-only must be enforced in our own code via a path whitelist |
| Rate limits | History 1/s (burst 1); positions/pnl/closed 3/s. `429` has an empty body and **no** rate-limit headers | Serial fetching with 1–2s backoff; no parallelism on history |
| Streaming | WebSocket is beta; vendor says field names will change; no replay on reconnect | Poll REST instead; defer WebSocket |
| Non-backfillable data | Rejections, `route`, same-day locate detail | Capture daemon should start as early as possible |

## Answered by the trader (2026-08-10)

| Constraint | Value | Consequence |
|---|---|---|
| Licensing scope | **Personal use only** | Score providers on personal/individual pricing. Redistribution licensing is **not** triggered, which removes the largest cost risk in Phase 1 and the §5 compliance flag most likely to bite. Revisit immediately if other users are ever contemplated — a personal licence does not cover a product with users. |
| Latency requirement | **Undecided** — model the tiers | Phase 1 must price end-of-day, 15-min delayed, and real-time side by side rather than assuming one. |
| Main trading account | A **different TradeZero login** from the one probed on 2026-08-10. Needs its own key pair. | Multi-login support, or just point the tool at the real account. `GET /accounts` returns one row per key pair. |
| Account type | **Cash, long-only** | **Shorting, borrow, locates, and options are permanently out of scope** — not deferred. Removes the locate-attribution feature, the `SellShort`/`BuyToCover` reconstruction problem, and the options multi-leg work. Simplifies the domain model considerably: every lifecycle is a long round trip. |
| Symbol universe (observed) | A handful of thin, low-priced US microcaps (names withheld in the public repo; retained privately) | Use the trader's own traded names as the **provider spike test set** — real fills, thin enough to break providers that look fine on large caps. |

## ASK — needed before Phase 1 can be scored

1. **Monthly budget ceiling** for market data. Determines whether the Phase 1 shortlist is
   Alpaca/Finnhub-tier or Polygon/Databento-tier, and it changes the answer more than any
   other single input.
2. **Is ASX in scope for v1**, or US-only first? ASX data licensing is notably strict and
   separately priced.
3. **Latency**, once the tier costs are on the table (see above).
5. **Required history depth** for the journal — how far back does your trading go, and do you
   want it all in? Determines whether the CSV import path is v1 or later.
6. **Do you short?** Assumed yes, given the small-cap focus and the locate-cost emphasis. Confirm,
   because it decides whether locate attribution is the headline feature or a footnote.
7. **Do you trade options?** Decides whether multi-leg reassembly is in scope at all.
8. **Which TradeZero entity holds the account** — read from `GET /accounts` and the signed API
   Trading Agreement. Third-party sources suggest TradeZero Inc (Bahamas) for Australian
   residents, `UNVERIFIED`. Affects entitlements, account-ID format, and available routes.
9. **Professional vs non-professional subscriber status.** Definitions vary by exchange and the
   fee difference is large. Do not assume non-professional.
10. **Is the API Trading add-on already enabled** and are keys generated? Required before any
    live spike can run.
