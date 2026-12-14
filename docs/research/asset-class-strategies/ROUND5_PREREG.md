# ROUND 5 PRE-REGISTRATION (fixed 2026-12-14, BEFORE any round-5 run)

WHY: after 4 rounds the only recurring, cross-lane signal is RISK REDUCTION, not return: our commodity low-vol (signs agree on 3 disjoint samples, de-risking), our bond/commodity T-bill-cash reruns
(drawdown 7.2% vs 19.1%), hermes' COMMODITY drawdown dominance (P(drawdown shallower)=0.921, CI includes 0; naive 20d vol scaler matches its 5-feature OLS), freebuff's equity vol-target 0.951 vs bar 0.904 (WEAK) and
antigravity's ETF vol-target (median D-A +0.0825, 9/11 positive). Question for round 5: is a FIXED, PARAMETER-FREE risk overlay better than simply HOLDING LESS (a matched-volatility static blend), on TIME-DISJOINT history
that includes 2000-2009 (never tested by us; all earlier studies start >= 2010 except long-bond/FX series)? This is a risk objective. It is NOT an alpha claim and cannot be promoted as one.

Same amendments as ROUND3_PREREG.md (1,3,5,7) and ROUND4_PREREG.md, PLUS:
- DATA: data_ohlcv\*_ohlcv.csv (Yahoo, fetched via BrowserOS neo; columns ts,open,high,low,close,volume,adjclose; start dates vary: SPY 1993, sector SPDRs 1998-12, QQQ/IWM 2000, EFA 2001, EEM 2003, TLT/IEF/SHY/LQD/AGG/TIP 2002-03,
  HYG 2007, GLD 2004, SLV 2006, DBC 2006, USO/UNG 2006-07, DBA/DBB 2007, VNQ 2004, FXE/FXY/FXA/FXB/FXC 2005-06, UUP 2007, BTC-USD 2014-09, ETH-USD 2017-11). Use adjclose for returns. Cash = T-bill: data_fred\DTB3.csv
  (daily, lag one business day; rates before 2004 absent -> start each study at max(first data date, 2004-01-02)). Do NOT fetch anything over HTTP; use local files only.
- RULES (exactly TWO fixed rules, no grid): 
  R_T  = Faber trend filter: hold each constituent at weight 1/n (EW) only when its adjclose > its 210-trading-day simple moving average at the previous close, else that slot is T-bill; signal at close t, earn from t+1; evaluate monthly.
  R_V  = volatility target: scale the EW portfolio's exposure by min(1, 15% / (annualised 20-day realised vol of the EW portfolio, lagged one day)); remainder T-bill; rebalance daily with cost on |change in exposure|.
- UNIVERSES (one per class): EQUITY = SPY,QQQ,IWM,EFA,EEM (+ 9 sector SPDRs as a second universe EQUITY_SECT); BOND = TLT,IEF,LQD,AGG,TIP (SHY as cash proxy NOT used: cash=T-bill); COMMODITY = GLD,SLV,DBC,USO,DBA,DBB(,UNG if available);
  FX = FXE,FXY,FXA,FXB,FXC (USD-quoted ETFs; long-only); CRYPTO = BTC-USD(+ETH-USD from 2017-11, EW) ; CROSS-ASSET = SPY,EFA,EEM,TLT,IEF,LQD,GLD,DBC,VNQ,FXE (10 ETFs).
- Trials: 2 rules x 6 universes (EQUITY, EQUITY_SECT, BOND, COMMODITY, FX, CRYPTO) = 12, plus CROSS-ASSET 2 rules x 2 weightings (EW, inverse-vol) = 4 -> 16 new. PROGRAM N = 226 + 16 = 242; Bonferroni two-sided z = 3.7108
  (per-trial alpha 0.0002066, recomputed). Each study = one fixed configuration, so nothing is selected on test data; if an agent finds a data problem it may only drop a constituent with a stated reason, not change a rule.
- BENCHMARKS (all reported): (B1) EW of the same universe, monthly-rebalanced WITH the class cost, T-bill cash (the old deciding bar, for continuity); (B2, DECIDES FOR THIS ROUND) MATCHED-VOL STATIC BLEND: constant weight w in B1 and (1-w) T-bill, w = the ratio of
  the overlay's realised volatility to B1's realised volatility over the TRAIN portion of each fold (expanding folds), applied to the test portion. A risk overlay is only worth having if it beats B2, i.e. if timing beats simply holding less.
- COSTS per side: equity/ETF/commodity/FX/bond-ETF 5bp (bond 3bp, FX 2bp, as protocol), crypto 20bp; also 2x. Costs on turnover of weights incl. the T-bill leg switch (no cost on cash).
- PERIODS: report separately (a) pre-2010 (start..2009-12-31) and (b) 2010-01-01..end, and (c) full. Disjoint (a)/(b) agreement is the test. Expanding folds as protocol inside (c); in (a) and (b) report simple whole-period metrics with 20-day block bootstrap (>=2000).
- TWO OBJECTIVES, both reported, labels fixed in advance:
  OBJ-S (strict, PROTOCOL bar): net Sharpe difference vs B2 with bootstrap CI and z; PASS only if the full-period z >= 3.7108 AND CI excludes 0 in BOTH (a) and (b) AND >=3/5 folds positive AND survives 2x cost. Protocol bar only = CANDIDATE-EXPLORATORY.
  OBJ-R (risk overlay): maxDD(overlay) vs maxDD(B2) and CAGR(overlay) vs CAGR(B2): label RISK-OVERLAY-CANDIDATE only if (1) in BOTH (a) and (b) the overlay's paired-bootstrap P(maxDD shallower than B2) >= 0.95, (2) overlay CAGR >= 0.95 x B2 CAGR in both,
  (3) survives 2x cost. RISK-OVERLAY-CANDIDATE is never promoted, never registered forward, and never called alpha; its use case is a drawdown-constrained investor.
- Report for every study: Sharpe, CAGR, maxDD, Calmar, turnover/yr, cost drag, fraction of time in market, worst 20-day return, skew, and the 2000-2002 and 2007-2009 bear-market drawdown separately where data exists (EQUITY/BOND/COMMODITY).
- Kill rules fire when WORSE: OBJ-S: Sharpe diff vs B2 < 0 in either period; OBJ-R: overlay maxDD deeper than B2 in either period.
- Causality tests: truncate-and-recompute for both rules; the SMA uses only data through t-1 close for the t decision; vol uses a one-day lag; cash accrual; cost charge; matched-blend weight uses train data only.

## Deliverables per agent (in the dir named; do not modify rounds 1-4): HYPOTHESES.md (copy the rules/universes above verbatim + implementation details BEFORE running), run.py (`--offline`), test_causality.py, results.json, RESULT.md (<=70 lines; per study: OBJ-S and OBJ-R verdicts,
Sharpe diff + CI + z vs B2 and B1, maxDD, P(dd shallower), (a)/(b)/(c) results). Honest verdicts; no tuning. Do not git commit/push.
