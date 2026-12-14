# EQUITY reviewer notes (2026-12-14)
Baseline hold: CAGR 23.63%, maxDD -30.8%, Sharpe 1.092; docs best grid (cap1.5/t0.10/fl0.5):
13.45%/-16.8%/1.210, static blend 1.227, naive20d 1.204, 0 dominating.
Replication: vectorised per-symbol OLS at that config reproduces 13.45/-16.8/1.210 exactly; hold
reproduced exactly.
Finer per-symbol grids (200 configs each, OLS/EWMA94): max Sharpe 1.701/1.900 only at
target0.05/floor0 -- mostly rf cash (w*~0.11); matched static blends score 2.10/2.28, i.e. timing
SUBTRACTS value. 0/200 dominate hold in every per-symbol family (OLS, reduced OLS, trail20/60, EWMA,
OLS-trail blend).
At baseline cfg all per-symbol forecasts tie (trail60 1.218, OLS 1.210, EWMA 1.210, blend 1.208,
trail20 1.202) and all lose to static 1.227-1.228: per-symbol forecast choice is immaterial for
EQUITY.
Regime filter (halve exposure above IS 90th pct pred vol): PS baseline-cfg Sharpe 1.189/CAGR 9.93%
-- hurts. Portfolio smoothing (EWMA w, alpha .05/.2; 20d step) and portfolio regime halving also do
not help vs raw pt20.
Inverse-vol symbol weights: hold CAGR 6.79%/Sharpe 1.052 -- destroys CAGR. Cleaning junk tickers
(IDX_*, UVXY/VXX, BIL/SHY/TIP, DX-Y.NYB): cleaned hold 19.48%/-39.3%/0.815 -- worse; baseline hold
is flattered by VIX/bond-ETF diversifiers in the equal-weight mean.
NEW FAMILY THAT HELPS: portfolio-level trailing-20d vol targeting (one w for the book, one turnover
charge).
Winner (max Sharpe, target>=0.10, pt20 finer grid; OOS-selected): cap1.0/t0.1/fl0.25 -> CAGR 14.23%,
maxDD -15.1%, Sharpe 1.267; static blend 1.226 (w*=0.509) so timing adds +0.041; 2x cost Sharpe
1.218.
Dominating pt20 config (cap2.0/t0.2/fl0.75): CAGR 25.75%, maxDD -29.6%, Sharpe 1.116 -- dominates
hold on points, avg exposure ~1.26x, but bootstrap P(dominates hold)=0.46.
Winner does NOT dominate hold (CAGR << 23.63%). Bootstrap winner-vs-baseline-PS: P(CAGR
higher)=0.69, P(dominates)=0.48 -- noise. Halves: winner Sharpe 2020-22 1.061 vs baseline 0.952, but
2023+ 1.437 vs 1.616 -- inconsistent.
Caveats: (1) winner is an OOS grid maximum (200 configs x several families) -- selection bias; (2)
raw Sharpe at low target is rf-cash inflation, hence target>=0.10 restriction + static-blend checks;
(3) pt20 portfolio vol uses portfolio returns incl. junk tickers, same universe as hold; (4) inv-vol
candidate does not charge daily weight turnover; (5) cost stress doubles scalar turnover cost only,
leverage spread unchanged.
Verdict: prefer portfolio-level pt20 over per-symbol OLS for EQUITY sizing; do not claim dominance
over hold or a proven Sharpe edge.
