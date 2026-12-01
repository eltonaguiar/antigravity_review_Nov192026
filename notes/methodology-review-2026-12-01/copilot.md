# Methodology review — Copilot — 2026-12-01
Source: docs/NEXT_TESTS_2026-12-01.md (pre-registered). Status: declared test, no running process.

Test: canonical symbol normaliser + tradability gate.
Normalise `_`, `/`, `-` forms; raise on failure, never return an empty frame.
Reject a symbol when 24h trades or quote volume is below a declared floor, or change is degenerate.
Exclude stablecoin pairs by asset class.
Tests: BTC_USDT -> BTCUSDT; ETH_USDT -> ETHUSDT; MATICUSDT dead feed; POLUSDT successor; RLUSDUSDT stablecoin.
A lookup is successful only if more than a price is returned (tradability evidence).
No capital. Not a live pick.
