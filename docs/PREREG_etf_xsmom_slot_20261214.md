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

## Rules

- Promotion at n >= 60 weekly marks: forward CAGR > hold CAGR AND forward maxDD shallower than
  hold AND forward Sharpe > hold (same dominance rule as the backtest PREREG).
- Kill at n >= 60 marks: forward CAGR <= hold CAGR or maxDD deeper than hold.
- One mark per calendar date; every row carries the code fingerprint (ledger + vol prediction
  tools).

## Limits stated up front

- Survivorship: today's liquid ETF list; closed funds absent.
- Long-only: captures equity beta; dominance vs hold, not absolute return, is the test.
- Drawdown difference is the main claim; the CAGR margin (1.5pp OOS) is small.
- The universe is frozen; a merger or delisting of one of the 25 would require a documented
  amendment rather than a silent replacement.
