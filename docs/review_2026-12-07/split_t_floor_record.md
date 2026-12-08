# The fixed IS/OOS split's trade-level t floor (and the stale copies)

Card: `t_277ff04e` (follow-up to `t_8edd4313` / PRs #25-#26, merged `ff4a256`).
Upstream mirror: PR
[#1578](https://github.com/eltonaguiar/findontorontoevents_antigravity.ca/pull/1578)
(stacked on #1575), commit `54657eba969` in `tools/strategy_hub.py`.
Report of record: [`split_t_floor.json`](split_t_floor.json).

## The defect

The entry-date cluster remint applied its 30-trade floor to `evidence.t_iid`
only. The page carries a SECOND trade-level t, in each row's `data-detail`
`split` block, minted by upstream `row_split()` with no floor. Measured on the
live page before this change:

```
T-ETF-01  oos.split: {"n": 2, "mean": -0.304, "t": -17.89}
```

Two marks that agree to four decimals: the ratio is arithmetic, not evidence -
the exact case the `t_iid` floor exists to stop, in a different block.

`row_split()` also read `entry_ts` alone. A ledger stamped `entry_date` or
`entry_utc` therefore fell entirely into one half:

```
R18_crypto_monthly_rp_mom   published IS n=213 / OOS n=0
                            ledger      IS n=12  / OOS n=201
HERMES-CRYPTO-ALT-CROSS-MOM published IS n=0   / OOS n=361 (all trades pre-2019)
```

so the "out-of-sample" t on those rows was computed over the in-sample trades.

## What moved

* `tools/cluster_mint.py` - `split_block()` / `_split_half()` /
  `_split_entry_day()`, vendored from upstream `row_split()` at PR #1578. Reads
  the same entry-day key family as `clustered_stats()`, and withholds a half's
  `t` when `n < 30`, recording `t_suppressed`.
* `tools/remint_hub_clusters.py` - re-mints the page's `split` payload from the
  row's own ledger, re-renders the visible IS/OOS cell ("t withheld: n<30"), and
  gates both in `--check`. Writes are still byte-confined per row.
* `docs/strategies.html` - **103** rows re-rendered (**90** of them carry a moved
  split payload); every other row and all non-row page text byte-identical.
  **232** rows carry a split block, **64** rows publish at least one half below
  the floor, **87** halves have their t withheld (76 print "t withheld" in the
  cell; the other 11 sit in the all-post-2019 branch, which prints no t at all).
  `-17.89` appears nowhere in the live page.
* **No status re-rank.** The split is descriptive; no row's status moved.

### Rebased on `b5591ac`: main had regressed the earlier remint

The PR was rebased on main's DSR reconciliation merge (`b5591ac`). That merge
had imported upstream's pre-fix cluster block into `docs/strategies_hub.json`:
**32** rows published `n_clusters=1`, **none** carried `distinct_entry_dates`,
**24** rows lost their clustered `t` (e.g. `FX_CARRY_LONG_HIGH_YIELD`), and
**36** rows republished a `t_iid` below the 30-trade floor (`CR-02`, n=13,
`t_iid=0.75`). The remint ran again as part of this change and restored all of
it: 237 rows regain `distinct_entry_dates`, 24 rows regain the clustered t, 36
rows re-withhold `t_iid`. The hub and summary are therefore **not**
byte-identical in this PR - they are identical to the remint that card
`t_8edd4313` merged, and differ from `b5591ac` only in those fields.

A follow-up card is needed on the reconciliation tool: it must refuse to write a
hub whose cluster block disagrees with the row's own ledger (see
"page rows predating their ledger" below for the other inherited defect).

### Four bond rows whose whole page row predates its ledger

`BD-02`, `BD-04`, `BD-08`, `BD-10` carry 85-143 trades in the merged hub but the
copied page still renders `n=0` / "no closed trades" (pre-existing on `b5591ac`;
verified against `origin/main`). This tool re-renders the t family only and will
not attach a t to a row whose page says n=0, so those four rows were skipped -
only while `page n == 0 and hub n > 0` - and reported in
`split_t_floor.json:page_rows_predating_ledger`.

**Closed by card `t_c54dd679`.** The four whole rows are now re-rendered from the
hub with upstream's own renderer (`WHOLE_ROW_RERENDER.md`,
`whole_row_rerender.json`), the exemption is gone, and the same condition is a
hard failure rather than a skip: a page row at n=0 over a ledger with trades
fails `remint_hub_clusters.py --check` and is refused by `--apply`.

## The copies that still quote the old numbers

None can be regenerated in this repo, so each carries an emitted staleness stamp
(`tools/stamp_stale_copies.py`, id `staleness-stamp`), placed above the page's
own content and naming the number it still prints:

* `docs/audit.html` - a pick-audit snapshot built from the hub at
  `generated_at 2026-12-06T06:59:18Z`. Its embedded `declared`/`recomputed`
  blocks still carry `T-ETF-01` with `t=-17.89`, `t_iid=-17.89` and
  `n_clusters=1`. Its generator is upstream's `tools/hub_pick_audit.py` (not in
  this repo; it needs the 480 KB generator and its feeds).
* `docs/code/docs/strategy_hub/strategies.html` - a verbatim copy of upstream's
  render tree; it follows upstream's next faithful regen.
* `docs/archive/strategies.html` - a frozen render of an older hub (187 rows).

`tools/stamp_stale_copies.py --check` also scans every `docs/**/*.html` for the
retired `-17.89`: a new copy that quotes it without a stamp fails CI. That is
the answer to "grep `single entry-date cluster` and `-17.89` before claiming the
site is clean" - the scan is now mechanical, not a one-off grep. The scan also
covered `docs/picks_vs_benchmark.html`, which carries neither the string nor an
`oos_split` block.

## Verification

```
python tools/remint_hub_clusters.py --check      # 237 rows; 233 page rows checked; 0 drift
python tests/test_cluster_remint.py              # 12 acceptance cases
python tools/stamp_stale_copies.py --check       # every stale copy stamped
python tests/test_stamp_stale_copies.py          # 3 cases
python tools/publish_gate.py                     # PUBLICATION GATE PASSED
```

`tests/test_cluster_remint.py` adds three cases: the split floor at n=2 and its
recovery at n=30, the `entry_date`/`entry_utc` date family, and a byte-confined
page re-render whose split cell states the withhold. Upstream's
`tests/test_hub_split_t_floor.py` pins the same four behaviours in the
generator itself, and a cross-check over all 237 hub ledgers shows upstream
`row_split()` and this repo's `split_block()` + render produce identical payloads
and cells (0 mismatches).
