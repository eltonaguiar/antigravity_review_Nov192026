# US ETF cross-sectional momentum (25 liquid ETFs): pre-registered, PASSES the dominance rule (candidate only)

**2026-12-14** · paper only · branch `feat/etf-cs-momentum`.

## What was done

- Fetched 49 candidate US ETFs daily bars via yfinance (`tools/fetch_etf_daily.py` ->
  `data/etf_daily/*.csv`, 2005-01-03..2026-12-14, close/adjclose/volume; all 49 listed on or
  before 2011-01-01).
- Universe (pre-registered): top 25 by median daily dollar volume over IS 2011-01-01..2018-12-31:
  SPY, IWM, QQQ, EEM, GLD, XLF, EFA, GDX, XLE, TLT, DIA, FXI, XLI, VWO, EWZ, IYR, XLV, MDY, XLU,
  XOP, XLY, XLK, USO, HYG, XLP.
- Pre-registered 11 configs: `docs/PREREG_etf_cs_momentum_20261214.md` — long-only top-k by
  trailing L-day adj-close return, weekly Monday rebalance, 5 bps one-way turnover cost, idle cash
  at FRED DGS3MO; L {60,120,252} x k {3,5,8}; trend-filter variant T_L252_k5; sign check
  bottom-5 by L=60. IS 2011-2018, single OOS look 2019-01-01..2026-12-14.
- Tool: `tools/etf_cs_momentum.py` -> `docs/etf_cs_momentum.json`.
- Bug fixed in both cross-sectional scripts: maxDD is stored negative, so "smaller drawdown" is
  `dd_champ > dd_bench` (numerically), not `<`. The crypto verdict (FAIL) does not change: its OOS
  CAGR of -28.43% already fails the benchmark test. ETF result below uses the corrected comparison.

## Results (net of 5 bps one-way; SR / CAGR / maxDD)

| config | IS 2011-2018 | OOS 2019-2026 |
|---|---|---|
| benchmark hold 25 equal weight | 0.47 / 5.60% / -21.91% | 0.78 / 12.28% / -34.32% |
| **M_L252_k8 (IS champion, SR 0.62)** | 0.62 / 6.92% / -22.20% | **0.85 / 13.82% / -22.64%** |
| M_L252_k5 | 0.42 / 4.81% / -25.68% | 0.90 / 17.08% / -20.60% |
| M_L120_k8 | 0.58 / 6.79% / -16.22% | 0.77 / 11.91% / -24.48% |
| T_L252_k5 trend filter | 0.39 / 4.32% / -25.68% | 0.86 / 15.81% / -20.69% |
| R_L60_k5 bottom-5 (sign check) | -0.05 / -3.11% / -46.97% | 0.68 / 14.67% / -51.21% |

Champion OOS by year: 2019 +25.1%, 2020 +21.7%, 2021 +18.2%, 2022 +1.1%, 2023 +6.2%, 2024 +9.2%,
2025 +27.0%, 2026 +4.2%. At 2x cost (10 bps one-way): OOS CAGR 13.27%, maxDD -22.69%, SR 0.818 —
still beats hold on CAGR and maxDD.

## Verdict

**PASSES the pre-registered dominance rule — candidate only, NOT proven.** On the single OOS look
the IS champion beats the equal-weight hold on all three axes (CAGR 13.82% vs 12.28%, maxDD -22.64%
vs -34.32%, Sharpe 0.85 vs 0.78) and still dominates at 2x cost. The margin is modest and the
drawdown improvement is the main claim. N = 11 pre-registered configs; the long-only family is
well known and the OOS window was a strong equity bull market (the sign check also made +14.7%
OOS, so beta dominates the cross-section). Promotion requires >= 60 forward paper marks on a
registered forward slot — no money-ready claim.

## Limits

- Candidate list is today's liquid ETFs -> survivorship bias (closed ETFs absent).
- 5 bps one-way cost assumes EOD execution at close with no market impact beyond spread.
- 2019-2026 OOS is one bull-market regime; momentum's failure modes (2022 style rotations) are
  only lightly sampled.
