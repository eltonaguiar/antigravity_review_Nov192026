# Slot 4 (etf_xsmom) weekly columns — R7 (2026-12-15)

What changed
- `tools/risk_product_ledger.py`: added the five slot-4 weekly diagnostic columns with a
  `--weekly` / `--write-weekly` CLI: `excess_vs_hold_ci95`, `dsr_on_excess_hold`,
  `dsr_on_excess_spy`, `bottom5_random8_sign` (top-8 vs bottom-5 trailing-252 sign check plus a
  10,000-draw random-8 null, seed 20261215), `sector_exposure_top8`, and a sector flag
  (any sector > 30% of the 8 sized holdings is flagged inside `promote_kill_status`).
- `docs/risk_product_spec_etf_xsmom.json`: added `weekly_columns` (definitions + 25-symbol
  sector map + 30% flag threshold). Claim, promotion_rule and kill_rule are unchanged.
- `docs/etf_xsmom_weekly_columns.json`: first output, from the 2026-12-14 first mark.

First mark numbers (n=1, computed from docs/risk_product_forward_etf_xsmom.jsonl)
- Holdings: USO, XLE, XOP, XLV, XLP, IYR, EEM, MDY (1/8 each); next out XLK.
- Sector exposure: ENERGY 37.5% (USO, XLE, XOP = 3/8 = 3x equal weight) -> FLAGGED (>30%
  threshold; flagged, not a gate trigger); Health care 12.5% XLV; Consumer staples 12.5% XLP;
  Real estate 12.5% IYR; International equity 12.5% EEM; US broad 12.5% MDY.
- excess_vs_hold_ci95: n=1: no CI yet (first CI at n>=2 weekly marks; kill review at n>=26).
- dsr_on_excess_hold: backtest OOS full-grid 0.137 (N trials 11); forward n=1 n/a.
- dsr_on_excess_spy: backtest OOS full-grid 0.051 (N trials 11); forward n=1 n/a.
- bottom5_random8_sign: top-8 trailing-252 mean +23.61% vs bottom-5 mean -10.90% (sign NOT
  reversed); random-8 mean +6.02% (p05 -1.76%, p95 +16.45%); share of 10,000 random-8 draws
  >= top-8 mean: 0.0%.
- promote_kill_status: NO PROMOTION (backtest gate FAIL: excess-vs-hold DSR 0.137,
  excess-vs-SPY DSR 0.051, alpha t=0.885, beta=0.8399) + the ENERGY FLAG sentence.

OVERALL Section 2 tracker
- The sheet's Section 2 header (row 15) already carries these five column names; row 16 holds the
  matching first-mark values and the ENERGY flag. No sheet cells were changed by this PR.

Verification
- `python tools/risk_product_ledger.py --weekly --write-weekly` -> exit 0.
- `EDGE_DATA=... python tests/test_risk_product_ledger.py` -> 8 checks, 0 failed
  (new check asserts Energy 3/8 = 37.5%, flag text, random-8 range, n=1 CI note, 25-sector map).
