# The mirror refused its own refresh: 53 re-marked fills in 6 rows

Card: `t_03d98cce` (parent `t_ef799cc2`, the benchmark-window render fix).
Report of record: [`ledger_remarks.json`](ledger_remarks.json) - every pair, both
marks, the trade id that proves they are one trade.
Merge report: [`ledger_mirror_106785.json`](ledger_mirror_106785.json).

## What the refusal was

`tools/mirror_upstream_ledger.py --renders` stopped with

```
mirror refused: FU-01 carries ledger rows that differ outside the delta; merge it by hand
```

`FU-01` was only the first row it reached. After the merge tool learned to name
the class, the same refusal covered six rows and **53 fills**:

| row | fills re-marked | exit reason | evidence n before -> after | mean %/trade before -> after |
| --- | --- | --- | --- | --- |
| EQ-02 | 4 | STOP | 169 -> 169 | -0.8342 -> -0.8812 |
| EQ-04 | 14 | STOP | 218 -> 218 | +1.3945 -> +1.3423 |
| ET-11 | 13 | STOP | 401 -> 401 | -0.0580 -> -0.0788 |
| FU-01 | 3 | TIME | 13133 -> 13135 | -0.0735 -> -0.0739 |
| FU-05 | 1 | TIME | 6488 -> 6490 | +0.0832 -> +0.0835 |
| FX-10 | 18 | STOP | 1645 -> 1645 | -0.0356 -> -0.0387 |

A **re-mark** is one trade whose row, symbol, side, entry date and exit date are
unchanged while its entry or exit price - and the gross/net derived from it -
moved. The mirror's key is `(strategy_id, entry date, exit date)`, so such a
record is neither added, advanced nor dropped: three of the six rows (EQ-02,
EQ-04, ET-11) showed **no key delta at all** and the old tool could not see them.
The other three looked like a drop plus an add.

## The adjudication: upstream's later mark is authoritative

Five independent checks, all from the two published hubs and the two trade logs:

1. **Same records.** All 53 pairs carry the same `trade_id` on the review side and
   on upstream (`buffy:FU-01:13130` etc.) - 53/53, none missing, none different.
   These are not review-side rebuilt fills, which is the case the guard exists for.
2. **Both sides are internally consistent.** `gross_pct = (exit_px/entry_px - 1)`
   times the side sign reproduces the published `gross_pct` on 53/53 pairs, and
   `net_pct = gross_pct - cost_bps_rt/100` holds on both sides.
3. **The direction is not self-serving.** 52 of the 53 re-marks move the outcome
   against the strategy: every one of the 49 STOP fills was re-marked lower, and
   so were the 3 FU-01 TIME fills. The single favourable move is FU-05's *entry*
   re-mark (5.6535 -> 5.486 on HG=F). An optimistic upstream re-pricing would have
   moved these the other way.
4. **The mirror owns no price.** No tool in this repo writes a ledger trade's
   `entry_px`/`exit_px`. The review transforms are declared-cost restatement,
   price-identity quarantine and the PBO/DSR demotion; none of them produces a
   fill. A differing fill on this side is therefore an older upstream vintage.
5. **The staleness is structural, and provable.** `FU-01`'s three copies carry
   exit prices (CL 84.129997, GC 3791.399902, NG 3.528) that match **neither** the
   mirror's own declared source (`7d98eb112dc7`, which said 81.209999 / 3813.5 /
   3.501) nor current upstream (81.589996 / 3784.800049 / 3.477). The row was
   never re-adopted because nothing about its key moved, so it kept a vintage
   older than the commit the hub says it mirrors.

**Decision.** Adopt upstream's current marks for the six rows, restated on each
row's review cost basis (all six are at their declared basis, so the restatement
is an identity). Keep every review-side block: the benchmark vintage, the
price-reproduction verdict, the DSR vintage, the quarantine fields and the
status/gate provenance. The ledger-derived blocks (n, mean, t, pf, win rate,
window, holdout, distinct counts) move with the ledger, and `evidence.dsr` is
re-minted from the merged ledger, not carried stale.

## What changed in the tool

The guard stays fail-closed. `tools/mirror_upstream_ledger.py` now

* looks for re-marks on **every** row, not only on rows whose key multiset moved;
* pairs a re-mark only when the two sides are a clean 1:1 group on that identity,
  the only fields that move are `entry_px` / `exit_px` / `gross_pct` / `net_pct`,
  and at least one **price** moves (a `net_pct` rounding difference is not a fill);
* refuses with a named message by default, and adopts only the rows passed in
  `--adopt-remarks`;
* replaces the fill in place in the hub, in `docs/all_trades.json` and in
  `docs/trade_log.csv`, refusing if one artifact does not carry the same trades,
  so the three artifacts cannot publish three marks for one fill;
* records every adopted pair (identity, before, after) in the merge report.

Pinned by `tests/test_mirror_upstream_ledger_remarks.py` (12 tests): default
refusal, adjudicated adoption replaces once and never duplicates, lopsided groups
are not re-marks, a changed side/date is a different trade, `net_pct` rounding is
not a moved fill, and the reviewed `trade_id` survives the replacement.

## The key had to change too

The first run of this merge published **four byte-identical duplicate trades**
(EURUSD twice in FX-09 and FX-10, an HG=F twice in FU-01, a GC=F twice in FU-05)
and dropped FX-09's GBPUSD exit. Cause: `trade_key` was
`(strategy_id, entry date, exit date)`, and two same-day trades of one row both
advanced their exits - EURUSD 2026-12-07 -> 2026-12-08 and GBPUSD the same - so
the advanced-exit pairing matched EURUSD's new record to GBPUSD's old one. The key
now carries `symbol` and `side`, and the pairing positions moved with it
(`same_fields=(0,1,2,3)`, `moved_index=4`). Pinned by
`test_advanced_exits_do_not_swap_symbols` and `test_no_duplicate_records_after_a_mixed_merge`.

A side or symbol change - which the old key could not see either - is now a
dropped key plus an added key: upstream's record replaces the review one, the
count is unchanged, and it is never mistaken for a re-mark.
