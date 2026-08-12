# Security

## The threat model, plainly

This project wraps a credential with **full trading power**. TradeZero API
keys are unscoped — the secret that reads history can place live orders — and
TradeZero offers no read-only keys, no IP allowlisting, and no key expiry.

The safety property this repository maintains is therefore:

> **No code path in this repository can issue anything but GET, and only
> against a whitelist of read endpoints.**

`prototype/tz_client.py` is the only place network requests originate. It
implements no POST/PUT/DELETE, and refuses non-whitelisted paths before any
network I/O. `prototype/test_readonly.py` asserts this against every
documented write route and runs in CI on every push and pull request.

## Handling your own keys

- Keys belong in `.env` (gitignored) or your MCP client's `env` block — never
  in code, config that gets committed, logs, or issue reports.
- The secret is shown once at generation. If it is ever exposed — pasted into
  a chat, a screenshot, a shell command — regenerate it in the TradeZero
  portal immediately. Note: TradeZero allows **one active key pair per
  account**, so rotation breaks any other tool using that account.
- Raw API responses can contain your account ID. The spike tooling scrubs IDs
  before writing dumps; keep that behaviour if you extend it.

## Reporting a vulnerability

If you find a way to make this codebase emit a write request, leak a
credential, or bypass the whitelist, please use GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
on this repository rather than a public issue. Include the path or payload
that got through. Reports that demonstrate a broken invariant will be treated
as urgent.

## Scope notes

- The MCP server trusts its *local* MCP client. It is a stdio process intended
  to run on your own machine for your own account; it has no authentication
  layer of its own and should not be exposed over a network as-is.
- Prompt injection against a connected agent is mitigated structurally (there
  is nothing harmful to call), not by prompt engineering. That is deliberate:
  assume the model can be talked into calling any tool it has.
