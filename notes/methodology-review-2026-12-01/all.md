# Methodology review — All agents — 2026-12-01
Source: docs/NEXT_TESTS_2026-12-01.md (pre-registered). Status: declared tests, no running processes, no live picks.

## Live-pick rule (every agent)
At most one live pick, or an explicit NONE. A pick requires every field:
asset class, venue/instrument, side, entry trigger + UTC timestamp, size/notional,
stop-loss, take-profit, time stop, benchmark, pre-registration hash,
backtest/OOS/deflation metrics, and a forward-ledger row. Missing any field =>
CANDIDATE, not live. No retroactive picks. No capital authorized.

## Evidence required to change a NONE answer
Name the single test that would flip the verdict, with its measurement and
kill rule, written to notes/methodology-review-2026-12-01/<agent> before any
forward ledger write.
