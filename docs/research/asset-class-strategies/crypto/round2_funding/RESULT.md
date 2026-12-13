# CRYPTO round 2, delta-neutral funding carry: NO-IMPROVEMENT (pre-registered N=7, 8h bars, 10 Binance USDT-M perps, 2020-09-14..2026-12-13)

Verdict: the pre-registered headline strategy (V3, train-selected funding threshold, walk-forward) FAILS. One fixed variant, V1
(always-on BTC+ETH), clears the literal numeric bar on notional returns but is a thin edge over cash (see caveats); it is flagged, not claimed.

OOS = 4 expanding folds (2022, 2023, 2024, 2025-26; ~4.95y). Sharpe = daily excess-over-DTB3, annualised sqrt(365). CI = block bootstrap (20d, 3000).
| OOS net | Sharpe ex-cash 1x | 95% CI | 2x cost | Ann ret (cash 4.06%) | MaxDD | Worst 30d | Folds + (excess) |
|---|---|---|---|---|---|---|---|
| WF V3 (headline) | -1.40 | [-4.28, 1.08] | -5.16 (CI [-7.69,-2.67]) | 3.18% | -2.14% | -0.64% | 2/4 |
| V1 BTC+ETH always-on | 4.01 | [1.77, 6.12] | 4.01 [1.77, 6.12] | 6.34% | -0.95% | -0.81% | 3/4 (+0.40,+2.84,+7.52,-0.03 pp) |
| V2 10-sym always-on | -0.68 | [-2.60, 1.28] | -0.68 | 2.76% | -7.05% | -5.27% | 1/4 |
| V4 top-3 monthly | 0.67 | [-0.72, 2.24] | -1.01 [-1.88, 0.12] | 4.75% | -1.42% | -1.12% | 2/4 |
| BTC buy-hold | 0.19 | - | - | 0.71% | -66.97% | -43.48% | - |

Selection: V3 threshold picked on train only: 0%, 10%, 0%, 0% for the four folds (train Sharpes 6-12, all in the 2020-21 high-funding regime,
so the choice carries little information). Fold excess return of WF V3: -2.03, +0.29, +5.85, -8.27 pp. DSR (N=7) for WF V3 = 0.0; V1 = 1.0 (V1's
DSR assumes an assumed cross-trial Sharpe spread; treat as indicative). Bonferroni alpha = 0.05/7 = 0.0071; V1's 95% CI is not a 99.3% CI.
V1 2x cost equals 1x because turnover is a single entry (constant weights, no drift rebalancing modelled), so the 2x test is nearly vacuous for V1.

Pass-bar check, V1 (not the pre-registered selected strategy): Sharpe>1 yes; CI excludes 0 yes; >=3/4 folds yes (the third positive fold is +0.40pp);
2x yes (vacuous); DD<=15% yes. WF V3 fails Sharpe, CI, folds, and 2x.

Funding regime dependence (mean annualised funding, BTC/ETH; V2 net return that year): 2020 21% (+3.5%), 2021 34% (+35.2%), 2022 2.5% (-6.0%),
2023 8.1% (+4.8%), 2024 12.4% (+10.8%), 2025 5.0% (+2.9%), 2026 2.8% (+0.9%). The 2021 mania carried most of the historical return; 2023-26 funding
is roughly 3-12%, comparable to or below T-bills (4.06% avg), so excess over cash is small to negative.
Negative funding: 13.2% of 8h periods negative for BTC/ETH (21.2% across all 10 symbols); longest trailing-7d-mean-negative stretch 35 days;
worst single BTC/ETH funding print -0.22% per 8h. V2 (alts) had worst 30d -5.27%, driven by alt basis/funding, not by funding alone.

Caveats / UNMODELLED
- Return is on spot notional. The perp leg needs margin; unlevered both legs doubles capital, and V1's 6.34% becomes ~3.2% on capital, below cash
  (4.06%). At ~3x perp leverage capital is ~1.33x notional and V1 excess is ~+0.7%/yr. The V1 "pass" therefore does not survive honest capital accounting.
- Not modelled: exchange/counterparty failure, liquidation on perp spikes (BTC +20% day), margin top-ups, withdrawal limits, funding-interval changes,
  spot/perp price mismatch beyond 8h closes, taxes. Basis P&L uses 8h closes of spot vs perp, not mark/index.
- Capacity: small-size only. Funding yield on BTC/ETH shrinks as carry size grows; no market-impact model beyond 5bp slippage per leg.
- Survivorship: 10 current large caps. Cost 20bp per unit turnover (4 legs x 10bp). Weights held constant, no drift rebalance cost.
- Purge/embargo: signals are <=30d trailing with no state across folds; no extra purge applied. Cash lagged 1 business day.
- Comparison to audit3 PF bars is not applicable (portfolio Sharpe vs signal-pick PF).

Files: HYPOTHESES.md, run.py (`python run.py --offline`), test_causality.py (6 passed; `python -m pytest -p no:seleniumbase`), results.json,
cached *_funding.csv / *_spot_8h.csv / *_perp_8h.csv (SHA-256 in results.json).
