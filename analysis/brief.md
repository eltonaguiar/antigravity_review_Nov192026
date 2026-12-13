You are reviewing a quantitative research program. Be blunt and specific; I want holes, not encouragement.

SETUP: daily OHLC for 7 asset classes (EQUITY ~20 US names, ETF 4, CRYPTO 5, FOREX 5 pairs, FUTURES 9 contracts, COMMODITY 3, BOND 4). Fit window <=2019-12-31, prove window 2020-01-01..2026-11. Round-trip costs charged per class (EQUITY 10bps, FOREX 4bps, FUTURES/COMMODITY 6bps, CRYPTO 20bps, ETF/BOND 5bps) on every exposure change. Never refit on the prove window.

WHAT WE TESTED (9 families, 140 variants total): 20/50/60-day breakout, RSI(14) 50-70 long-only band entry, short-when-20d-vol-in-top-quintile, risk-parity hold (inverse vol), single-asset buy-and-hold, simple trend filters, plus volatility-targeted sizing (exposure = 0.15/predicted_vol capped at 1.0) and a dominance grid over exposure floor {0,0.4,0.6,0.8} x target vol {0.10,0.15,0.20}.

RESULTS WE TRUST (validated by independent recomputation):
1. Direction is a null in all 7 classes. Sign-prediction R2 is -0.86 to -1.00 (worse than predicting the mean). No directional family beat buy-and-hold out of sample.
2. Forward 10-day realised volatility is predictable: OOS R2 0.38 (CRYPTO/ETF) to 0.78 (EQUITY). BUT against a properly IS-fitted trailing-vol baseline (OLS on trailing vol at 5/20/60d), the extra features add only -0.9 to +1.6 R2 points, and on COMMODITY they subtract. So the predictability is vol clustering, not new information.
3. "Beats holding on Sharpe" was a trap. We added a paired t-test of (strategy daily return - benchmark daily return), t_vs_hold. It is NEGATIVE in all 7 classes (-0.19 EQUITY to -2.06 FUTURES). The strategies raise Sharpe by taking less risk and earning less return.
4. Dominance test (CAGR higher AND max drawdown smaller than holding, 12-point grid per class, 84 comparisons): ZERO dominating points in all 7 classes. Prices measured: ETF -38.1% -> -24.8% DD costs 14.16% -> 12.05% CAGR; CRYPTO -76.5% -> -66.8% costs 48.13% -> 41.18%; FUTURES -26.4% -> -21.6% costs 15.81% -> 12.71%. FOREX is noise, BOND has no positive CAGR to protect.
5. Best single result: FUTURES RSI(14) 50-70 long entry, OOS Sharpe 1.039 vs hold 0.913, CAGR 17.17% vs 15.81%, DD -26.0% vs -26.4%, but t_vs_hold = 0.49 (not significant) and the Bonferroni bar over 140 trials is 3.57.

GATES WE APPLY before anything is called proven: positive CAGR after cost; t_vs_hold >= global Bonferroni bar (3.57 at 140 trials) and >= class bar; Sharpe > hold; survives 2x cost; >=30 trades; plus a pre-registered forward ledger (frozen model, one mark per date, two variants, bar 2.5) for the drawdown claim.

QUESTIONS:
1. Given findings 1-4, is there a research direction we are structurally missing, or is "direction is unpredictable, vol is predictable, and de-risking is the only lever" simply the correct conclusion for daily bars? Name concrete methodologies worth testing.
2. What specific methodological errors would produce exactly this pattern (t_vs_hold negative everywhere, dominance empty) if our implementation were subtly wrong? Be concrete about what to check.
3. Critique the gate design: is Bonferroni over 140 variants the right correction for this search, and is "dominance" (CAGR up, DD down) the right criterion, or does it demand something markets never give?
4. If you had this data and 2 weeks, what 3 experiments would you run that could plausibly produce a dominance-beating result, and what would you predict their outcome to be?
5. Which of these claims is weakest, and what single measurement would falsify it?
