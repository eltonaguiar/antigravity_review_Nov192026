# EQUITY_ETF forward slot 4 registered: cross-sectional momentum (top-8 of 25)

**2026-12-14** · paper only · branch `feat/etf-xsmom-forward-slot`.

## What changed

- `tools/risk_product_ledger.py`: new slot `etf_xsmom` (asset class EQUITY_ETF), model `xsmom`.
  It reuses the pre-registered IS champion from `docs/PREREG_etf_cs_momentum_20261214.md`:
  rank the frozen 25-ETF universe (`docs/etf_forward_universe.json`) by trailing 252-day
  adj-close return, long top 8 at 1/8 each, weekly rebalance, cost 5 bps one-way. New
  `xsmom_marks()` computes one mark per date from `data/etf_daily/`; row `params` records
  lookback/k/universe size and `model_fit_window` = "n/a (no fitted parameters)".
- Slot is isolated: its own spec `docs/risk_product_spec_etf_xsmom.json` and ledger
  `docs/risk_product_forward_etf_xsmom.jsonl`. Slots 1-3 untouched.
- `tests/test_risk_product_ledger.py`: new check `t_etf_xsmom_slot_marks_top8` (25 marks, exactly
  8 with gate_on, sized weights sum to 1, hold weights sum to 1, top-8 strictly by trailing
  return, idempotent append, distinct files); the cap-bound check now skips the xsmom slot.
  7 checks, 0 failed.
- First mark recorded 2026-12-14. Picks: USO (+87.1% 12m), XLE (+30.4%), XOP (+19.4%), XLV
  (+18.1%), XLP (+16.1%), IYR (+8.7%), EEM (+4.9%), MDY (+4.1%). Next name out: XLK (+4.06%).

## Why

The backtest PR (merge 28803eff) was the first candidate from this lane to pass its
pre-registered dominance rule (OOS 2019-2026: CAGR 13.82% vs 12.28% hold, maxDD -22.64% vs
-34.32%, Sharpe 0.85 vs 0.78; 2x cost 13.27% / -22.69% / 0.818). A candidate is not a promotion;
the forward marks decide. Promotion at n >= 60 weekly marks if forward CAGR > hold AND maxDD
shallower AND Sharpe > hold; kill if not.

## Verification

- `python tools/risk_product_ledger.py --slot etf_xsmom --append` -> appended 2026-12-14 (25 symbols)
- `python tests/test_risk_product_ledger.py` -> 7 checks, 0 failed
- Ledger row verified: asof 2026-12-14, vol_model xsmom, params k=8 lookback 252, 8 picks.

Note: previous slot marks for futures/commodity were regenerated in the test's temp dir only; the
committed ledgers of slots 1-3 are unchanged.
