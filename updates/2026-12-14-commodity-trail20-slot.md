# COMMODITY forward slot 3: trailing-20d vol (parameter-free) registered; slot 2 untouched

**2026-12-14** · paper only · commit on `feat/commodity-trail20-slot`.

## What was done

- `tools/risk_product_ledger.py`: added slot `commodity_trail20` (COMMODITY, cap 1.5, target 0.20,
  floor 0.0, `vol_model = "trail20"`). The OLS slots gain an explicit `model: "ols"` field, and
  ledger rows / new specs record `vol_model`. `current_marks` branches on the model: for `trail20`
  the predicted vol is the 20-day trailing realised vol of daily returns annualised by sqrt(252)
  (zero fitted parameters, latest close used, mark as of the last available bar 2026-12-03).
- `docs/risk_product_spec_commodity_trail20.json` and
  `docs/risk_product_forward_commodity_trail20.jsonl` created by the tool (registration + first mark:
  GLD pred_vol 0.3113 → weight 0.3213; SLV pred_vol 0.558 → weight 0.1792). Slot 2's spec and
  ledger were not modified.
- `docs/PREREG_commodity_trail20_slot_20261214.md`: pre-registration written before any forward
  outcome exists.
- `tests/test_risk_product_ledger.py`: new check `trail20 slot is separate, parameter-free and
  bounded` (spec vol_model, params equal to slot 2, separate files, slot 2 claim unchanged, mark
  count 2). 6 checks, 0 failed.

## Why a new slot instead of editing slot 2

`append_mark` refuses to rewrite an existing spec; a registered claim is never edited. The naive
20-day scaler matched the 5-feature OLS on COMMODITY (Sharpe 0.712 vs 0.717) and beat it in FUTURES
(1.426 vs 1.288), so the simpler model gets its own forward clock. Slot 2 stays open and its ledger
keeps accumulating; the two slots compete on the same panels.

## Verified

- `python tests/test_risk_product_ledger.py` → 6 checks, 0 failed.
- `python tools/risk_product_ledger.py --slot commodity_trail20 --append` → appended 1 mark (2026-12-03).
- `python tools/risk_product_ledger.py --report` → 3 slots, 1 mark each; "need >=2 marks; nothing to
  measure yet (honest state)".

## Caveats

- Trail20 uses the last bar available (2026-12-03) while the OLS slots' frame trims the final ~15
  rows (mark 2026-11-18); the two clocks start on different dates by construction of the models.
- Bootstrap on the 2020-2026 panel: P(dominates) 0.402, drawdown-diff CI [-2.16, +20.21]pp — the
  sample drawdown edge is NOT bootstrap-significant for trail20; the registration is a forward test,
  not a proven result.
