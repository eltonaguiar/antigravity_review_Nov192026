# PREREG — EQUITY_ETF forward slot 4: cross-sectional momentum (top-8 of 25 by 12-month return)

**2026-12-14** · paper only · written BEFORE any forward outcome exists (the ledger has one mark,
today's, no return measured yet).

## What is registered

Slot `etf_xsmom` (`docs/risk_product_spec_etf_xsmom.json`), its own ledger
`docs/risk_product_forward_etf_xsmom.jsonl`. Slots 1-3 (futures, commodity, commodity_trail20) are
not edited.

Rule (identical to the IS champion of `docs/PREREG_etf_cs_momentum_20261214.md`):

- Universe (frozen, `docs/etf_forward_universe.json`): the 25 ETFs that passed the pre-registered
  liquidity screen (top 25 of 49 by median 2011-2018 dollar volume): SPY, IWM, QQQ, EEM, GLD, XLF,
  EFA, GDX, XLE, TLT, DIA, FXI, XLI, VWO, EWZ, IYR, XLV, MDY, XLU, XOP, XLY, XLK, USO, HYG, XLP.
- Signal: trailing 252-trading-day return of dividend-adjusted close (no fitted parameters).
- Portfolio: long the top 8 by that signal, equal weight 1/8 each, rest in cash at FRED DGS3MO;
  weekly rebalance (Monday close); cost 5 bps one-way on turnover.
- Mark: one row per calendar date (idempotent), per-symbol trail252_ret, sized_weight, hold_weight
  (1/25), gate_on, pred_vol_ann (20-day trailing for information only).

## Evidence that motivated registration (already known, not a new test)

IS 2011-01-01..2018-12-31 selected the champion among 11 pre-registered configs; single OOS look
2019-01-01..2026-12-14 at 5 bps one-way, cash at FRED T-bills:

- champion M_L252_k8 (this slot): OOS CAGR 13.82%, maxDD -22.64%, Sharpe 0.85
- equal-weight hold of the same 25: OOS CAGR 12.28%, maxDD -34.32%, Sharpe 0.78
- at 2x cost (10 bps one-way): 13.27% / -22.69% / 0.818 — still dominates
- IS: 0.62 Sharpe vs 0.47 hold; sign check (bottom-5) OOS +14.67% -> beta, not cross-section, is
  most of the OOS return; the claim is the drawdown reduction at a small return gain.

## Rules — FROZEN 2026-12-14 (EOD gate, written before any forward return exists)

Rules frozen as registered; the only permitted changes are to log marks. No tuning, no new
parameters, no universe edits.

PROMOTE only if ALL of:

1. forward return beats the equal-weight hold of the same 25 net of 5 bps one-way costs;
2. beta/bottom-5 cannot explain it: OLS of (slot - rf) on (hold - rf) gives an annualised alpha
   with t > 2, AND the top5-vs-bottom5 trailing-252d long-short spread has Sharpe > 0;
3. full-grid deflated Sharpe > 0.5 across the 11 pre-registered configs.

Evaluated at n >= 60 weekly marks.

KILL if forward excess-vs-hold 95% CI includes 0 after 2 quarters (>= 26 weekly marks), OR
forward max drawdown converges to hold (|slot DD - hold DD| <= 3pp), OR forward CAGR <= hold
CAGR at n >= 60 marks. One mark per calendar date; every row carries the code fingerprint.

## EOD 2026-12-14 measurement check (before any forward bar; `docs/etf_xsmom_gate_checks.json`)

- Beta-neutral test on the 2019-2026 OOS: alpha vs hold 3.04%/yr, t = 0.89; beta 0.84,
  R2 0.68 -> rule 2 NOT met. Beta matched excess (slot - 0.84*hold): CAGR 2.60%, Sharpe 0.315,
  maxDD -13.12%.
- Top5-vs-bottom5 trailing-252d spread OOS: CAGR 4.24%, Sharpe 0.29, maxDD -38.14% (top8/bottom8:
  2.43% / 0.222). Positive but weak; the bottom-5 leg still made money in a bull market.
- Full-grid DSR (N=11, OOS daily, skew -0.50, kurt 7.81): 0.8845 > 0.5 -> rule 3 met.
- Beats hold net of costs at 0/5/10/20 bps: CAGR 14.38 / 13.82 / 13.27 / 12.17%; turnover 9.74x
  one-way per year -> rule 1 met at the backtest level.
- Gate result: FAIL on rule 2. Candidate stays paper-only; no promotion, no capital.

## Limits stated up front

- Survivorship: today's liquid ETF list; closed funds absent.
- Long-only: captures equity beta; dominance vs hold, not absolute return, is the test.
- Drawdown difference is the main claim; the CAGR margin (1.5pp OOS) is small.
- The universe is frozen; a merger or delisting of one of the 25 would require a documented
  amendment rather than a silent replacement.

## 2026-12-15 02:45Z — KILOCODE round-3 rule: DSR gates must use EXCESS returns

The DSR in the section above (0.885) was computed on RAW daily returns, which credits market beta.
Recomputed on daily excess returns of each of the 11 pre-registered configs, N = 11 trials with
trial dispersion from the 11 configs' daily excess SRs (`docs/etf_xsmom_gate_checks.json`,
`dsr_excess`):

- Champion M_L252_k8 excess vs hold: mean CAGR 0.92%, daily SR 0.0089, **DSR 0.137**
- Champion M_L252_k8 excess vs SPY: mean CAGR -2.66%, daily SR -0.0089, **DSR 0.051**
- Best of the 11 on excess vs hold: M_L252_k5 DSR 0.277; on excess vs SPY: M_L252_k3 DSR 0.197.
  Every one of the 11 is below 0.5 on excess vs SPY; none reaches 0.5 on excess vs hold either.

Rule 3 is therefore FAIL as well: on excess returns the full-grid DSR is 0.137 (hold) / 0.051
(SPY), far below 0.5. Gate = FAIL on rules (b) and (c); NO PROMOTION stands.
