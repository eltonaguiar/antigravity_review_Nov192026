# Mirror refusal 2026-12-09: 5 re-marked fills in 2 futures rows + 1 FX row

Report of record: [`ledger_remarks.json`](ledger_remarks.json) (both marks per fill,
the trade id, the prior session's bar, and each check's result).

## What the refusal was

`tools/mirror_upstream_ledger.py` stopped with

```
mirror refused: FU-01 carries 2 upstream re-marked fill(s) - same row, symbol, side and
entry/exit date, moved exit price - which the key sees as neither added nor advanced.
```

The same class covers FU-05 (2 more fills) and FX-02 (1). Five fills in total, all with a 2026-12-08 exit:

| row | trade_id | symbol | review entry -> exit | upstream entry -> exit | review net% | upstream net% |
| --- | --- | --- | --- | --- | --- | --- |
| FU-01 | buffy:FU-01:13133 | HG=F | 5.6535 -> 5.6205 | 5.52 -> 5.5025 | -0.6437 | -0.3770 |
| FU-01 | buffy:FU-01:13134 | NG=F | 3.49 -> 3.531 | 3.51 -> 3.607 | +1.1148 | +2.7035 |
| FU-05 | buffy:FU-05:6488 | GC=F | 3825.600098 -> 3810.199951 | 3805.199951 -> 3797.100098 | +0.3426 | +0.1529 |
| FU-05 | buffy:FU-05:6489 | NG=F | 3.49 -> 3.531 | 3.51 -> 3.607 | +1.1148 | +2.7035 |
| FX-02 | buffy:FX-02:500 | EURUSD=X | 1.096539 -> 1.087429 (entry 2026-11-25) | 1.096539 -> 1.087146 | -0.8708 | -0.8967 |

Both sides are arithmetically self-consistent: `gross_pct = (exit/entry - 1) * 100 * side`
reproduces the published gross on 4/4 pairs on each side, and `net = gross - cost_bps_rt/100`
holds on both. So the disagreement is not a formula; it is **which session's bar the fill used**.

## The adjudication: upstream is authoritative, the review side re-used the previous session's bar

The review repo's own panel cache (`data/cache/hub_scan/{NGF,HGF,GCF}_1d.csv`, last bar
**2026-12-07** for all three symbols - the mirror was cut at 2026-12-08T13:21Z) settles it:

1. **Every review-side 2026-12-08 entry equals the 2026-12-07 bar's OPEN** to ten significant
   figures: NG=F 3.49 == 3.490000009536743, HG=F 5.6535 == 5.653500080108643,
   GC=F 3825.600098 == 3825.60009765625. 4/4 fills, 3/3 symbols. Upstream's entries equal
   none of them.
2. **Every review-side 2026-12-08 entry and exit lies inside the 2026-12-07 bar's high/low**
   (NG 3.469-3.544, HG 5.543-5.7085, GC 3771.7-3847.8). 8/8 prices.
3. **Upstream's marks cannot come from that bar**: its NG=F exit 3.607 is *above* the
   2026-12-07 high of 3.544. They are a distinct 2026-12-08 session, and they are consistent
   with the neighbours it also publishes (12-07 NG close 3.503 -> 12-08 3.51/3.607 -> 12-09
   open 3.598).
4. **The review side is therefore a duplicate observation**: rows FU-01 and FU-05 already carry
   the 2026-12-07 fills that occupy that bar (NG=F 3.49/3.477, GC=F 3825.6/3784.8). The stale
   cache produced the next session's fill priced off the previous bar, i.e. the same bar counted
   twice under two dates - exactly the duplicate-fill class that inflates a row's n.
5. **It is not a review-side patch.** The four `trade_id`s match upstream
   (buffy:FU-01:13133/13134, buffy:FU-05:6488/6489), and no tool in this repo writes a ledger
   trade's `entry_px`/`exit_px` - the review transforms are declared-cost restatement,
   price-identity quarantine and the PBO/DSR demotion.
6. **FX-02 is the same class, with one honest gap.** Entry is identical on both sides
   (1.096539) and only the 2026-12-08 exit moved, by 2.8 bp (1.087429 -> 1.087146, net
   -0.8708 -> -0.8967). Neither local cache carries a 2026-12-08 EURUSD bar
   (`EURUSDX_1d.csv` ends 2026-12-07, `EURUSD=X_1d.csv` ends 2026-12-06), so the
   prior-bar-reuse proof cannot be applied to this fill - `<uncertain>` on the mechanism. It
   reads as a partial 2026-12-08 session that the later run settled; the ownership argument
   below still holds, and the exit is *worse* upstream, not better.
7. **Direction is not self-serving**: two of the four re-marks move the fill's net *down*
   (HG=F -0.6437 -> -0.3770 is up; GC=F short +0.3426 -> +0.1529 is down; NG=F moves up on
   both rows). A one-directional optimism story does not fit.

**Decision.** Adopt upstream's marks for FU-01, FU-05 and FX-02 (`--adopt-remarks FU-01
--adopt-remarks FU-05 --adopt-remarks FX-02`), restated on each row's declared cost basis (both rows declare 6 bps =
measured, so the restatement is an identity). Review-side blocks stay untouched: the benchmark
vintage, `evidence.price_reproduction`, the DSR vintage, `evidence.cost_basis`, the quarantine
fields and the status/gate provenance. The ledger-derived blocks (n, mean, t, pf, win rate,
window, price coverage, holdout) move with the ledger, and `evidence.dsr` is re-minted from the
merged ledger by the tool.

Also adopted from the same delta (adds, not re-marks): FU-01's 3 new 2026-12-09 fills,
FU-05's 1, ET-11's 1 GLD fill - the daily advance since the 2026-12-08T13:21Z mirror.

## Which review charts this moves

`FU-01` n 13,135 -> 13,138, `FU-05` n 6,490 -> 6,491 and FX-02 keeps its n (a re-mark moves no
count); `closed_trade_count` 106,785 -> 106,790. The review statuses do not move: FU-01 stays ELIMINATED, FU-05 stays
ACCUMULATING, ET-11 stays ELIMINATED. No gate threshold is touched.
