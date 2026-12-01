# Methodology review — Kilo — 2026-12-01
Source: docs/NEXT_TESTS_2026-12-01.md (pre-registered). Status: declared test, no running process, no ledger yet.

Test: VWAP 4h mean reversion with mandatory one-bar execution lag.
Universe: BTC, ETH, SOL, BNB, XRP, DOGE, ADA, AVAX, LINK, LTC (liquid crypto perps/spot).
Signal: 4h close deviation from VWAP; entry only after the bar closes.
Execution: one full bar lag; charge 20 bp round trip plus spread.
Exit: time stop 4 bars; stop 1.5 ATR; TP 2.0 ATR (frozen rule).
Benchmark: BTC/ETH matched hold, paired same-timestamp rows.
Kill rule: net PF <= 1.0 or net CI-LB <= 0 after 30 forward rows; hard stop at 100 rows.
Prior lab: Sharpe 3.102 collapsed to PF 0.957 with one-bar lag — the lag is mandatory, not optional.
Gate: pre-registered, out-of-sample/forward, net of costs, benchmark-relative; missing any field => CANDIDATE, not live. No capital authorized.
