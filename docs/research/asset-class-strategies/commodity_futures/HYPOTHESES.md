# HYPOTHESES (pre-registered 2026-12-13, before any backtest was run)

Classes (reported separately):
- COMMODITY-ETF universe: GLD SLV USO UNG DBA DBB CPER PDBC (Yahoo adjclose, total-return-ish). Window = common history (PDBC starts 2014-11).
- FUTURES universe: CL=F GC=F SI=F NG=F HG=F ZC=F ZW=F ZS=F ES=F NQ=F ZN=F (Yahoo continuous front-month, roll-spliced, UNADJUSTED).
  Stooq was tried first: returns a JS-gated page (no CSV) -> 1 failure on gc.f; second try recorded in run.py fetch log; source dropped.
  Splice caveat: unadjusted splice leaves roll gaps as fake returns (carry/roll yield missing or mis-signed); CL negative price 2020-04 -> returns on days with price<=0 set to 0.
  Futures results are therefore weaker evidence than the ETF ones; the ETFs are the primary result.

Benchmark: equal-weight, monthly rebalanced buy-and-hold of the same universe, same window, same costs. Also report single index (GLD for ETF, ES=F for futures).
Costs: 5 bp per side on turnover (drift-aware), also 10 bp (2x). Cash earns 0. No financing/borrow cost on shorts (caveat).
Execution: signal at close t, return earned from t+1 close (weights shifted 1 day).

N = 16 variants (weights per asset 1/n unless stated; flat = cash):
 1-3  TSMOM long/flat, lookback 21, 63, 252 d: long if trailing return >0
 4-6  TSMOM long/short, same lookbacks (+-1/n)
 7-8  MA trend long/flat: price > SMA100, SMA200
 9-10 Cross-sectional momentum, lookback 63, 252: top half by trailing return, weight 1/(n/2), rebalanced first trading day of month
 11-12 Vol-targeted EW (de-lever only, leverage cap 1.0): target 10%, 15% annual vol, 60d realised vol of EW portfolio
 13-15 Donchian breakout long/flat, windows 55, 100, 200: enter on close>prior N-day high, exit on close<prior N/2-day low
 16   Inverse-vol weighted (60d), monthly rebalance, fully invested

Validation: expanding walk-forward. First 40% of dates = initial train; remaining 60% split into 5 equal test folds.
Per fold: choose the variant with best NET Sharpe on train data ending 21 trading days before test start (purge/embargo 21d >= max holding horizon of monthly rebalance).
Variants have no fitted parameters, so selection is the only fit. OOS stream = concatenated selected-variant test returns.
Decisions counted = rebalance/signal-change trades in OOS.

PASS BAR (all, vs EW benchmark over the OOS stream):
 a) Sharpe(OOS) - Sharpe(EW) block-bootstrap (block 21d, 2000 resamples, paired) 95% CI excludes 0 (lower>0); also report Bonferroni (alpha=0.05/16) CI
 b) net total return >= EW net return
 c) maxDD(strategy) <= maxDD(EW) + 5pp
 d) Sharpe excess > 0 and return >= EW at 2x costs
 e) positive excess return in >= 4 of 5 folds? Protocol says >=3 of 4+; use >=3 of 5
 f) >=100 independent decisions (else stated)
Deflated Sharpe (Bailey-Lopez de Prado) reported for the walk-forward OOS stream with N=16.
Peer stats (futures intrabar PF 1.2623 n=100, commodity PF 1.0498 n=251) are signal-pick PFs, indicative only, not comparable to portfolio Sharpe.
No variants will be added after results; if added N is incremented and disclosed.
