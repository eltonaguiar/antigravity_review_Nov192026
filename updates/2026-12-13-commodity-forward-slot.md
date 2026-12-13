# Forward ledger slot 2: COMMODITY, the one near-free configuration

**2026-12-13** · paper only.

The leverage frontier produced exactly one dominance result in the whole project: COMMODITY, cap
1.5, target vol 0.20. CAGR 14.20% vs 14.18% holding, max drawdown -33.8% vs -48.6%. The paired t on
the daily return difference was -0.34, so the honest reading is "same return, 15 points less
drawdown" — not "beats holding".

That is worth a forward slot, and it now has one. Registered separately, never editing the futures
registration:

- `docs/risk_product_spec_commodity.json` — claim, params (cap 1.5, target 0.20, floor 0.0), frozen
  model window `..2019-12-31`, bar |z| >= 2.5, promotion and kill rules.
- `docs/risk_product_forward_commodity.jsonl` — first mark 2026-11-18, symbols GLD and SLV.

Claim as registered: exposure `0.20/predicted_vol` capped at 1.5 reduces max drawdown by >= 25%
versus equal-weight buy-and-hold, while the daily return difference versus holding stays above
-0.10%/day. Kill rule: drawdown improvement below 10% at n >= 60.

## Why a new slot instead of editing the old one

The futures claim was registered on 2026-11-19 and its file is untouched. Overwriting a registered
claim with a better-performing one is the exact failure mode pre-registration exists to prevent, so
the tool refuses to rewrite an existing spec (`if not os.path.isfile(spec)`) and each slot owns its
own ledger. `tests/test_risk_product_ledger.py` asserts the isolation.

## Honest limits of this slot

- **Two instruments only** (GLD, SLV). USO is not in the panel set. A two-instrument equal-weight
  book is a very thin test of a class.
- The dominance result came from a grid search over 12 points per class; it is a selection, not a
  discovery. The forward mark series is what decides it.
- Cash yield at 4%/yr and leverage at rf+100bps are assumptions fixed in the frontier; the slot
  registers the configuration, not those rates.

## Files

- `tools/risk_product_ledger.py` — slot-based, 5 tests.
- `tests/test_risk_product_ledger.py` — idempotency, frozen window, slot isolation, bounded weights.
