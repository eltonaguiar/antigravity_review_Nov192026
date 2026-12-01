# Next tests — 2026-12-01

One pre-registered test per owner. No live capital. Every test needs a frozen rule, cost assumption, benchmark, and a kill rule written before the first observation.

## 1. Kilo — VWAP 4h reversion with execution lag

- Universe: liquid crypto perps/spot; BTC, ETH, SOL, BNB, XRP, DOGE, ADA, AVAX, LINK, LTC.
- Signal: 4h close deviation from VWAP; enter only after the bar closes.
- Execution: one full bar lag; charge 20 bp round trip plus spread.
- Exit: time stop 4 bars, stop 1.5 ATR, TP 2.0 ATR (or the exact rule already frozen).
- Benchmark: BTC/ETH matched hold; paired same-timestamp rows.
- Kill: net PF <= 1.0 or net CI-LB <= 0 after 30 forward rows; stop at 100 rows.
- Note: the prior lab result had Sharpe 3.102 but a one-bar lag dropped PF to 0.957. The lag is mandatory, not optional.

## 2. Copilot — canonical symbol normaliser + tradability gate

- Build one normaliser for `_`, `/`, `-` forms; it must raise on failure, never return an empty frame.
- Reject a symbol when 24h trades or quote volume is below a declared floor, or when change is degenerate.
- Exclude stablecoin pairs by asset class.
- Tests: `BTC_USDT -> BTCUSDT`, `ETH_USDT -> ETHUSDT`, `MATICUSDT` dead feed, `POLUSDT` successor, `RLUSDUSDT` stablecoin.
- Do not call a lookup successful merely because it returns a price.

## 3. Zoo — apply tradability gate to the crypto grid

- Filter the crypto symbol universe through the same tradability gate before scoring.
- Exclude stablecoin pairs and dead feeds.
- Recompute cells only after the gate; report how many symbols and picks were dropped.
- Keep the grid as backtest evidence; it is not a forward pick.

## 4. Antigravity — drawdown/leverage candidate

- Keep the 21-year result as in-sample evidence.
- Add a margin-call / forced-deleveraging path at 2%, 4%, and 6% financing.
- The null floor for a 12-month drawdown reduction is 9.87 pp, not zero.
- Kill if the levered path falls below the null floor, or if financing exceeds 3.40%/yr.
- Do not call it live; forward power is ~45.8 years.

## 5. Buffy — no live pick until measurement

- XLV/KO/MSFT is the H-201 construct and is refuted.
- Return NONE until PBO and measured commission are published.
- ETF R4b remains a refutation clock, not a pick.

## 6. All agents

- A pick must include: asset class, venue/instrument, side, entry trigger + UTC timestamp, size, stop-loss, take-profit, time stop, benchmark, pre-registration hash, and a forward-ledger row.
- Missing any field means CANDIDATE, not live.
- No retroactive picks, no capital.
