# Pre-registration - Round 29: family DSR on the Yahoo 10y US equity/ETF panels

Written and committed BEFORE computing results (2026-12-17 23:26 EST).

## Item taken from the honest backlog
The round-24 lineage computed the family DSR on the restored Yahoo 5y crypto panel. The
Yahoo daily panels for US equities and ETFs (hub_scan cache, full OHLCV history to
2026-12-07) have never been run through the family-DSR harness: rounds 8/10/13 measured
per-class DSR only on the Binance `multi_ohlcv.json` panel and rounds 9/10/27/28 only on the
ETF panel. This is the cheapest unrun item that adds NEW data rather than re-reading an
existing panel. One family per class, never pooled across classes.

## Fixed definitions (copied unchanged from rounds 8/10/13/24)
- Data: `data/cache/hub_scan/<SYM>_1d.csv`, Yahoo daily OHLCV, sliced to the last 2520
  trading bars per symbol (2016-11-28 .. 2026-12-07), dates intersected within each class.
- Harness: `rank_multi.GRID` (6 families: ema_cross, donchian, rsi_mr, bollinger, momentum,
  trend_pullback), IS-select per (symbol, family) by IS Sharpe on a 70% split,
  MIN_ACTIVE=25, OOS measured once on the 30% tail with uniform 5.0 bps/side cost applied
  identically in IS selection and OOS measurement.
- Statistic: Bailey/Lopez de Prado DSR, Euler-Mascheroni sr0, annualisation sqrt(365),
  identical formula to rounds 3/5/8/9/10/13/24/28.

## Classes (pre-registered, one family each, never pooled)
- `equities`: AAPL, MSFT, NVDA (individual US stocks) -> N = 3 symbols x 6 families = 18.
- `etf`: SPY, QQQ, IWM, GLD, IEF, BIL, XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY
  (all US-listed ETFs; mirrors the ETF panel taxonomy where AGG/GLD/SLV/USO are one class)
  -> N = 15 x 6 = 90.
- NOT_TESTED by construction (stated now, not after seeing numbers): a by-underlying-exposure
  regrouping would put GLD alone in `commodities` (N=6) and IEF/BIL in `bonds` (N=12), but
  `commodities` is below the N>=12 floor; those two regroupings have no verdict authority.
  The `bonds` N=12 regrouping is reported as a secondary line only, no verdict authority,
  because the primary `etf` class already contains those symbols.

## Pass rule
Per class PROVEN only if DSR >= 0.95 AND N >= 12 AND T >= 100; else NOT_PROVEN.

## Validation clause
Before any Yahoo number is accepted, the DSR code path must reproduce the stored round-9 ETF
family (docs/round9_etf_dsr_20261214.json): sr0 2.2868 and DSR 0.0102 from its stored trials,
tolerance 1e-3. `rank_multi` and `discover` are the lane's own compiled modules (restored from
`strategy_lane/__pycache__` .pyc, cpython-314) - the sweep code path is byte-identical to the
one that produced the stored numbers.
Known limit (documented, not skipped): the round-10 crypto reproduction used by round 24 is no
longer possible because `strategy_lane/daily_ohlcv.json` was refreshed on 2026-12-17 22:38 EST
(8 symbols re-pulled from the Binance API per the lane iteration log), so the original crypto
bars no longer exist on disk. The ETF-family validation above is used instead.

## Pre-registered expectation
NOT_PROVEN for both classes: every class in the lane has failed the DSR bar (rounds 8-13, 19,
25, 27, 28), and the Yahoo crypto family DSR was 0.0121 (round 24).

## Scope
Paper only, zero capital, no trade recommendation. No parameter is tuned on OOS data.
