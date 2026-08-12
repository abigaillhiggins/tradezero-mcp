# Contributing

Contributions are welcome — bug reports, field observations from your own
TradeZero entity (behaviour differs by broker-dealer!), and code.

## The one hard rule

**This project is read-only by construction, and PRs that weaken that will be
declined.** Concretely:

- No POST/PUT/DELETE/PATCH anywhere. `tz_client.py` implements GET only.
- Additions to `ALLOWED_PATHS` must be documented **read** endpoints, cited
  against TradeZero's docs, and covered in `test_readonly.py`.
- No MCP tool may place, modify, or cancel orders, or touch locates —
  regardless of flags, confirmation prompts, or "paper mode" (TradeZero paper
  accounts don't faithfully sandbox anyway).
- No tool that recommends trades. Records and arithmetic only.

If your use case genuinely needs order placement, fork it — but read
`SECURITY.md` first for why this repo won't take it upstream.

## Dev setup

```sh
cd prototype
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python test_readonly.py     # must print OK
```

`tz_client.py`, `ingest.py`, and `journal.py` are deliberately
stdlib-only; keep them that way. The `mcp` package is the only runtime
dependency, used by `server.py`.

## Before you open a PR

1. `python test_readonly.py` passes.
2. `python -m py_compile *.py` is clean.
3. If you touched ingest or journal math, state which correctness rule from
   `prototype/README.md` your change interacts with, and why it's still safe.
   The rules exist because the naive implementation is *wrong* on real data
   (e.g. recomputing P&L from gross − fees overstates every fill).
4. New API behaviour claims need a `verified: YYYY-MM-DD` date and the
   TradeZero entity you observed it on — behaviour differs by jurisdiction.

## Reporting API behaviour differences

The research in `research/` was verified against one TradeZero Inc (Bahamas)
cash account. If your entity behaves differently (field names, account-ID
formats, fee structure, `execTime` timezone), open an issue with the raw
response — **scrub your account ID and never include your keys.**
