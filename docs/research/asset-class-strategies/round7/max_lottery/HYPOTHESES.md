# R7-01 MAX lottery effect - HYPOTHESES (fixed before running, 2026-12-25)

Copied from ROUND7_PREREG.md (binding; nothing changed after seeing results):
- Data: equity_etf\cache\*.csv (38 US large caps, adjusted close).
- Rule: month-end t, hold next month EW the stocks in the LOWEST quintile (or tercile) of MAX_i(t) = max daily return over the past L trading days ending t; ranks use data up to t only; fully invested.
- Variants (6): L{21,63} x q{20%,33%} long-low-MAX (4); HIGH-MAX quintile L=21 reverse-reference (1); long-low/short-high 50/50 L=21 (1; 50bp/yr borrow on the short leg).
- Benchmark (decides): EW of the same 38 names, monthly rebalanced with 5bp costs; also EW daily-free.
- Costs 5bp per side on turnover (also 2x and 10bp). Program multiplicity N=268, Bonferroni two-sided z=3.7365.
- Kill rules (fire when WORSE): net Sharpe minus EW Sharpe < +0.10, OR bootstrap CI lower bound <= 0, OR positive excess in < 3/5 folds, OR 2x-cost net return < EW.

Implementation choices (before running):
- Month ends = last common trading day of each calendar month in the union calendar.
- A stock is eligible at t if it has a price at t and >= L daily returns before t.
- Weights are target weights; turnover = sum |w_new - w_old| (drift between rebalances ignored, applied equally to strategy and benchmark); first entry costs 5bp on the invested weight.
- Walk-forward: 5 expanding folds over the month sequence (edges 40/52/64/76/88%); the variant is chosen per fold by TRAIN net Sharpe; test months are concatenated for the reported OOS series.
- Short leg: borrow 50bp/yr charged daily on the short weight; proceeds earn T-bill; long leg financed at T-bill (no leverage).
- Sharpe diff = OOS net Sharpe(strategy) - OOS net Sharpe(EW benchmark over the same test months); z = diff / block-bootstrap SE (20-day blocks, 2000 resamples).
- DSR is reported at the study level N=6 and the program level N=268; only the program level can produce PASS.
