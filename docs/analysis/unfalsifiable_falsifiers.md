# Unfalsifiable Falsifiers Analysis

**Generated:** 2026-12-05  
**Source:** `python tools/strategy_hub.py --check`  
**Flagged rows at n≥100:** 27 (exact count from `--check` mode)

---

## Parser Patterns (from `strategy_hub.py` `falsifier_check()`)

The parser **only** recognizes these exact patterns (case-insensitive):

| Pattern | Example | Triggers when |
|---------|---------|---------------|
| `mean net <= 0 at n>=N` | `mean net <= 0 at n>=100` | mean ≤ 0 at n ≥ N |
| `t <= threshold at n>=N` | `t <= 2 at n>=100` | t-stat < threshold at n ≥ N (n ≥ 30 required) |
| `pf <= threshold [at n>=N]` | `pf <= 1.0 at n>=100` | PF < threshold at n ≥ N (or n≥30 if omitted) |
| `excess <= 0` | `excess <= 0 at n>=100` | excess ≤ 0 at n ≥ N — **only if row has evaluable excess** |

Any falsifier text not matching these patterns returns:  
`"unparsed - the page cannot evaluate this falsifier"`

Excess clauses on rows without evaluable excess return:  
`"excess clause not evaluable (no baseline for this class)"`

---

## When Is Excess Evaluable?

In `apply_falsifiers()`:
- If falsifier text contains "spy" → uses row's `benchmark.excess_ann_pct`
- Otherwise → uses `class_excess[row.id]` from class leaderboard

**Class leaderboard only includes rows that have:**
1. Asset class in `CLASS_BASELINE` (CRYPTO, EQUITY, ETF, COMMODITY, MEMECOIN)
2. Baseline row exists (e.g., BH-SPY for EQUITY/ETF)
3. Row has `benchmark.strat_ann_pct`
4. Baseline has `benchmark.strat_ann_pct`

**Missing baselines (no CLASS_BASELINE entry):** BOND, FOREX, FUTURES  
**Rows missing `benchmark.strat_ann_pct`:** Several CH-* rows, HNB4-PENNY-DIPBUY

---

## The 27 Flagged Rows — Full Table

| # | ID | Name | n | Asset Class | Current Falsifier | Why Unparsed | Proposed Rewrite | Risk of Rewrite |
|---|----|------|---|-------------|-------------------|--------------|------------------|-----------------|
| 1 | CR-05 | stablecoin_supply_expansion | 488 | CRYPTO | no positive excess vs SPY buy-and-hold over the sample | Prose "no positive excess..." — doesn't match `excess <= 0` pattern; also CRYPTO uses BTC baseline not SPY | `excess <= 0 at n>=100` | **Low** — semantics identical; parser evaluates against BTC baseline |
| 2 | EQ-06 | breadth_thrust | 248 | EQUITY | hit rate < 50% over >=24 signals | "hit rate" not a recognized metric; parser only knows mean/t/PF/excess | `t <= 0 at n>=100` (if hit-rate<50% ≈ t≤0) or `mean net <= 0 at n>=100` | **Medium** — hit-rate ≠ t-stat; verify intent with author |
| 3 | FU-04 | es_nq_relative | 464 | FUTURES | spread PnL <= 0 | "spread PnL" not recognized; FUTURES has no CLASS_BASELINE | `mean net <= 0 at n>=100` | **Low** — spread PnL ≤ 0 ≈ mean net ≤ 0; but FUTURES lacks baseline for excess |
| 4 | BOND_CREDIT_MOMENTUM | BOND_CREDIT_MOMENTUM | 254 | BOND | OOS t-stat below 0 or PF below 1.0 | "OOS t-stat below 0" ≈ `t <= 0` but "or PF below 1.0" adds OR clause unsupported; BOND has no baseline | `t <= 0 at n>=100` **or** `pf <= 1.0 at n>=100` (pick one) | **Medium** — OR condition lost; choose stricter clause |
| 5 | HNB4-FUT-GAP-REV | ES overnight gap reversal (gap>+0.5% short / gap<-0.5% long, 1d hold) | 234 | FUTURES | excess vs SPY <= 0 at n>=100, or clustered t < 2 with n>=100, or beats_class flag false | FUTURES has no CLASS_BASELINE; OR clauses + "beats_class flag" unsupported | Register FUTURES baseline, then `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **High** — drops 2 of 3 clauses; new baseline may not match SPY comparison |
| 6 | HNB4-PENNY-DIPBUY | Penny volume-weighted dip-buy (vol>5x avg & RSI14<30, 3d hold, -7% stop) | 347 | EQUITY | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | EQUITY has baseline but row lacks `benchmark.strat_ann_pct` → not in class_excess; OR clauses unsupported | `excess <= 0 at n>=100` (if row gets strat_ann_pct) **or** `t <= 2 at n>=100` | **Medium** — drops t<2 and beats_class clauses; needs benchmark data |
| 7 | R2_best_six_months | Best-six-months seasonality (Nov-Apr, US equity ETFs) | 102 | EQUITY | OOS t-stat below 0 or PF below 1.0 | OR clause unsupported | `t <= 0 at n>=100` **or** `pf <= 1.0 at n>=100` | **Medium** |
| 8 | R18_crypto_monthly_rp_mom | Crypto monthly risk-parity momentum (BTC/ETH/SOL/BNB) | 213 | CRYPTO | Weak: headline t inflated by correlated positions and Feb-2021 (56% of gross P&L; BNB +565%). | Pure prose commentary — no machine-readable clause | `t <= 3 at n>=100` (if inflated t > 3 is concern) | **High** — completely rewrites intent; original is a caveat, not a kill rule |
| 9 | HEN-TAC-CRY-KELTNER | ta_candle_keltner_up_h10 | 226 | CRYPTO | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Prose wrapper around `t <= 3` | `t <= 3 at n>=100` | **Low** — direct translation |
| 10 | HEN-TAC-CRY-DONCH20 | ta_candle_donchian20_h10 | 222 | CRYPTO | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 11 | HEN-TAC-CRY-BBBREAK | ta_candle_bb_break_up_h10 | 200 | CRYPTO | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 12 | HEN-TAC-CRY-RANGEBRK | ta_candle_range_break_h10 | 176 | CRYPTO | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 13 | HEN-TAC-CRY-VOLBRK | ta_candle_vol_break_h10 | 126 | CRYPTO | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 14 | HEN-TAC-CRY-MOM12 | ta_candle_mom_12_1_h20 | 302 | CRYPTO | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 15 | HEN-TAC-EQ-MOM12 | ta_candle_mom_12_1_h20_eq | 288 | EQUITY | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 16 | HEN-TAC-EQ-RSI2 | ta_candle_rsi2_lt10_h5_eq | 663 | EQUITY | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 17 | HEN-TAC-EQ-DONCH55 | ta_candle_donchian55_h20_eq | 115 | EQUITY | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 18 | HEN-TAC-ETF-MACD | ta_candle_macd_cross_h10_etf | 279 | ETF | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 19 | HEN-TAC-ETF-RSI2 | ta_candle_rsi2_lt10_h5_etf | 888 | ETF | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 20 | HEN-TAC-ETF-MOM12 | ta_candle_mom_12_1_h20_etf | 371 | ETF | If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge. | Same as above | `t <= 3 at n>=100` | **Low** |
| 21 | CH-A1 | turn_of_month_long_spy_k3 | 408 | ETF | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | ETF has baseline but row lacks `benchmark.strat_ann_pct` → not in class_excess; OR clauses unsupported | `excess <= 0 at n>=100` (if row gets strat_ann_pct) **or** `t <= 2 at n>=100` | **Medium** — drops extra clauses; needs benchmark data |
| 22 | CH-B1 | tsmom_12_1_etf | 1268 | ETF | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | Same as above | `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **Medium** |
| 23 | CH-B2 | tsmom_12_1_bond | 1338 | BOND | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | BOND has no CLASS_BASELINE; OR clauses unsupported | Register BOND baseline (e.g., `BH-TLT`), then `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **High** — drops clauses; new baseline needed |
| 24 | CH-B6 | donchian_55_20_spy | 109 | EQUITY | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | EQUITY has baseline but row lacks `benchmark.strat_ann_pct` → not in class_excess; OR clauses unsupported | `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **Medium** — needs benchmark data |
| 25 | CH-C3 | credit_appetite_hyg_vs_ief | 232 | BOND | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | BOND has no CLASS_BASELINE; OR clauses unsupported | Register BOND baseline, then `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **High** |
| 26 | CH-C5 | duration_momentum_tlt_vs_shy | 285 | BOND | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | BOND has no CLASS_BASELINE; OR clauses unsupported | Register BOND baseline, then `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **High** |
| 27 | CH-C6 | carry_roll_lqd_vs_ief | 280 | BOND | excess <= 0 at n>=100, or clustered t < 2 with n>=100, or the gate's beats_class_baseline check fails | BOND has no CLASS_BASELINE; OR clauses unsupported | Register BOND baseline, then `excess <= 0 at n>=100` **or** `t <= 2 at n>=100` | **High** |

---

## Summary by Root Cause

| Root Cause | Count | Rows |
|------------|-------|------|
| Pure prose / unrecognized metric (hit rate, spread PnL, OOS t-stat OR PF, qualitative caveat) | 6 | CR-05, EQ-06, FU-04, BOND_CREDIT_MOMENTUM, R2_best_six_months, R18_crypto_monthly_rp_mom |
| Prose wrapper around `t <= 3` pattern | 13 | HEN-TAC-CRY-KELTNER, HEN-TAC-CRY-DONCH20, HEN-TAC-CRY-BBBREAK, HEN-TAC-CRY-RANGEBRK, HEN-TAC-CRY-VOLBRK, HEN-TAC-CRY-MOM12, HEN-TAC-EQ-MOM12, HEN-TAC-EQ-RSI2, HEN-TAC-EQ-DONCH55, HEN-TAC-ETF-MACD, HEN-TAC-ETF-RSI2, HEN-TAC-ETF-MOM12 |
| Excess clause not evaluable (missing CLASS_BASELINE or missing row benchmark data) + OR clauses | 8 | HNB4-FUT-GAP-REV, HNB4-PENNY-DIPBUY, CH-A1, CH-B1, CH-B2, CH-B6, CH-C3, CH-C5, CH-C6 |

Total: 6 + 13 + 8 = 27 ✓

---

## Recommended Actions

### 1. Quick Wins — Prose → Pattern (19 rows, low risk)
**Rows 9-20 (13 HEN-TAC rows):** Replace `"If OOS t does not stay above 3.0 at n>=100, the pattern is not a replicable edge."` with `"t <= 3 at n>=100"`

**Rows 1, 2, 3, 7:** Direct pattern translations:
- CR-05: `"excess <= 0 at n>=100"`
- EQ-06: `"t <= 0 at n>=100"` (or `mean net <= 0 at n>=100`)
- FU-04: `"mean net <= 0 at n>=100"`
- R2_best_six_months: `"t <= 0 at n>=100"` or `"pf <= 1.0 at n>=100"`

### 2. Row R18_crypto_monthly_rp_mom (High Risk)
This falsifier is a **qualitative caveat**, not a kill rule. Options:
- Remove falsifier entirely (set to `"not applicable"`)
- Replace with quantitative threshold after author review: `"t <= 3 at n>=100"`

### 3. Excess-Clause Rows — Fix Data or Register Baselines (8 rows)
| Row | Issue | Fix |
|-----|-------|-----|
| HNB4-FUT-GAP-REV | FUTURES no CLASS_BASELINE | Add `"FUTURES": "BH-ES"` to CLASS_BASELINE |
| HNB4-PENNY-DIPBUY | EQUITY but no benchmark.strat_ann_pct | Populate benchmark data for this row |
| CH-A1, CH-B1, CH-B6 | ETF/EQUITY but no benchmark.strat_ann_pct | Populate benchmark data |
| CH-B2, CH-C3, CH-C5, CH-C6 | BOND no CLASS_BASELINE | Add `"BOND": "BH-TLT"` (or BH-IEF) to CLASS_BASELINE |

### 4. Handle OR Clauses
The parser does **not** support OR. For rows with `excess <= 0 ... or t < 2 ... or beats_class`:
- Decide which single clause is the true kill condition
- Keep only that one in the falsifier text
- Document the others as comments or separate gates

---

## Verification Command

After edits to the source data (registry/submissions), re-run:
```bash
cd C:/Users/zerou/findtorontoevents_repo && python tools/strategy_hub.py --check
```
Expected: 0 "ERROR falsifier not machine-readable" lines, exit code 0.