> **SUPERSEDED 2026-12-08 (card `t_6c977c0e`). Do not cite this document's conclusion.**
>
> This analysis read the four conventions off the *gate's* comparison basis — an unlevered bar
> return against `net_pct`, which already has the recorded round-trip cost deducted. On that basis
> every convention understates reproduction, and the note concluded that the gap was "missing
> intra-bar fill price data" and not a fixable formula error. Both claims are wrong:
>
> * like-for-like (leverage applied, cost added back, gross-to-gross) `same_bar_open` reaches
>   57.1%, still under 80%;
> * per-row, **92.0%** of the same 377 matched trades are reproduced by *some* documented bar
>   convention within 25 bps (91.1% on seed 11), and per-engine out-of-sample the gate reads
>   **90.3% (840/930)** and **90.6% (898/991)** with the 25 bps / 80% thresholds unchanged.
>
> Corrected analysis, numbers and residual breakdown:
> `docs/review_2026-12-08/T4_FILL_CONVENTION_GAP_ANALYSIS.md` and
> `t4_fill_convention_gap.json`. The text below is kept as the record of the first pass.

# T4 Fill Convention Analysis: 17.0% vs 80% Gate

## Finding

**No fill convention reaches the 80% T4 gate.** The best available convention, `same_bar_open` on the declared RAW panel, achieves 53.7% within 25bps — still 26.3 percentage points short. T4 remains red (17.0% on `tradeable_next_open`, 64/377) as a genuine data defect. Gate not lowered, per standing rule.

## Data

All numbers from `docs/ledger_reconciliation.json` (generated 2026-12-07T19:07:41Z), price reconciliation section, 352 sampled trades on the RAW panel:

### Convention sweep (within 25bps of reproduced price)

| Convention | within_25bps | n | median_abs_gap_bps | median_signed_gap_bps |
|---|---|---|---|---|
| same_bar_open | **53.7%** | 352 | 20.0 | 8.0 |
| same_bar_close | 36.4% | 352 | 41.8 | 5.6 |
| tradeable_next_open | 17.6% | 352 | 78.0 | 18.9 |
| next_open_close | 17.3% | 352 | 103.6 | 11.9 |

Cross-check from `docs/fill_convention.md` (execution_sim, 1,500 trades, canonical ledger sha `a8eacfd4...`):

| Convention | within 25 bps |
|---|---|
| A same-bar close->close | 36.1% |
| B next-open->next-open (tradeable) | 17.7% |
| C next-open entry, close exit | 21.3% |

Both measurements agree: same-bar conventions score 36-54%, next-open conventions score 17-21%.

### Why same_bar_open leads but still fails

The ledger fits **same-bar close->close** (convention A) best at 36.1-36.4% — this is a **look-ahead artifact**: entries priced at the close of the signal bar, returns nobody could have captured in live trading. `same_bar_open` (53.7%) is the closest *tradeable* convention but still misses 46.3% of fills.

The `fill_convention.md` analysis states explicitly: *"The ledger fits A best and loses roughly 14 bps of median return per trade the moment a tradeable fill is required. That is the signature of entries priced at the close of the bar that generated the signal."*

### Achievable envelope analysis

| Metric | Value |
|---|---|
| n evaluated | 352 |
| outside_high | 2 |
| outside_low | 2 |
| impossible_pct | 1.14% |
| Method | open_entry_lower_bound_leverage_aware |

Only **1.14%** of trades are truly impossible (outside the bar's range even with leverage-aware envelope). The remaining 98.86% *could* be within range — but we don't know where within the bar the fill actually occurred. The gap between 53.7% (same_bar_open) and 80% is not impossibility; it's **missing intra-bar fill price data**.

### Missing cost/leverage coverage

| Field | Coverage | Missing |
|---|---|---|
| cost_bps_rt | 82.2% (86,373/105,026) | 17.8% |
| lev | 4.2% (4,412/105,026) | 95.8% |
| implied_cost_bps median | 18.9 bps | — |

Leverage data is missing for 95.8% of rows, so leverage-adjusted fill prices cannot be computed for most trades. The envelope method assumes a leverage factor per row but most rows have no recorded `lev`.

## Conclusion

The T4 gap (17.0% vs 80%) decomposes as:

| Factor | Impact |
|---|---|
| Same-bar close->close look-ahead artifact | ~36% of fills priced at signal bar's close (unreproducible) |
| Best tradeable convention (same_bar_open) | 53.7% within 25bps |
| Missing intra-bar fill price | ~26 pp gap between 53.7% and 80% |
| Missing leverage data (95.8% of rows) | Cannot quantify leverage-adjusted fills |
| Missing cost data (17.8% of rows) | Cannot cost-adjust ~1/6 of fills |

**Verdict:** Genuine defect. No convention reaches 80%. The best *tradeable* convention (same_bar_open on RAW) reaches 53.7%. The remaining gap is attributable to missing intra-bar fill price data and missing leverage/cost coverage, not to a fixable formula error. Gate stays at 80%. T4 remains red.

## Files referenced

- `docs/ledger_reconciliation.json` — price_reconciliation.convention_sweep, achievable, fill_containment
- `docs/fill_convention.md` — execution_sim results, convention A/B/C table
- `tools/ledger_reconcile.py` — T4 reconciliation, declared_panel=RAW
- `docs/evidence_dedupe__e7b2.json` — n_rows=790, n_distinct_family_params=110
