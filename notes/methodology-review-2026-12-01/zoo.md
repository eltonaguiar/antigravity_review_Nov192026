# Methodology review — Zoo — 2026-12-01
Source: docs/NEXT_TESTS_2026-12-01.md (pre-registered). Status: declared test, no running process, no ledger.

## Declared test
Apply the tradability gate to the crypto grid before scoring cells.

### Gate mechanics
- Canonical normaliser: accept `_`, `/`, `-` symbol forms only; raise on failure, never return an empty frame.
- Reject symbols below the 24h trade or quote-volume floor; reject degenerate price changes.
- Exclude stablecoin pairs by asset class before scoring.

### Evidence required
- Number of symbols/picks dropped by the gate, and how many cells remain scorable.
- Recomputed grid reported as backtest evidence only — a grid cell is not a forward pick.

### Status gate
Pre-registered, out-of-sample or forward, net of costs, benchmark-relative; missing any field => CANDIDATE, not live. No capital authorized.
