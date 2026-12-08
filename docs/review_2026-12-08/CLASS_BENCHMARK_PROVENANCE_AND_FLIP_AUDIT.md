# Class-benchmark provenance repair + verdict-flip reconciliation (cycle 71)

Date: 2026-12-08 (02:17-03:05 EST). Repo: review (antigravity_review_Nov192026).
Subject: the class-baseline restore landed at a84cb76 (01:57Z).

## Finding 1 (high) - the published `panel_file` escaped the repository for all 9 classes

`tools/strategy_hub.py::class_benchmarks_block()` publishes

    "panel_file": os.path.relpath(src, ROOT)

where ROOT is the FTE checkout that ran the generator. The review restore seeds the
series from THIS repo (`tools/regen_class_benchmarks.py::seed_panels`), so the relative
path was computed against a foreign root and every class published:

    ../wt-review-t_e8ada8b4/docs/strategy_hub/class_benchmarks/<SERIES>_1d.csv

Measured on the shipped hub (docs/strategies_hub.json, generated_at 2026-12-08T00:26:58Z):

* 9 classes carried the escaping path (CRYPTO, EQUITY, ETF, FOREX, COMMODITY, BOND,
  FUTURES, PENNY, MEMECOIN);
* the bytes measured WERE the committed panels - the `benchmark_provenance.panels`
  sha256 matches all 7 committed CSVs byte for byte, and the same path appeared in
  `published_panel` beside it. So only the published provenance path was wrong; no
  number moved.
* neither gate checked it: `check_class_benchmarks.py` validated `published_panel` only,
  and `regen_class_benchmarks.py --artifact-check` validated the panel's existence.

Impact: a reader following the published provenance path lands outside the repo (and the
artifact leaked a machine-local worktree name into a public file). The restore's own
claim - "the number that ships is the number the repository can re-derive" - was only
true via `published_panel`, not via the field named `panel_file`.

### Fix

* `tools/regen_class_benchmarks.py`: `normalize_panel_files()` maps `panel_file` to
  `published_panel`, records the run's own file as `loaded_panel_basename`, and stamps
  `panel_file_normalized`. New `--repair-panel-paths` rewrites a shipped hub without
  rebuilding anything; the normalizer also runs inside the full regen path.
* `tools/regen_class_benchmarks.py --artifact-check`: fails when `panel_file` is absent,
  absolute, starts with `..`, or differs from `published_panel`.
* `tools/check_class_benchmarks.py`: same rule as a published-artifact-only gate.
* `docs/strategies_hub.json`: repaired in place. Diff is 41 insertions / 18 deletions;
  the file round-trips byte-identically under the tool's own serializer (40,168,844
  bytes), so no other byte moved.
* Regression pins: `tests/test_class_benchmark_regeneration.py` +3
  (`panel_file` never escapes; the gate bites on an injected `../wt-review-...` path;
  the flip audit reproduces within one row).

Proof the gate bites: on the pre-repair hub,

    python tools/regen_class_benchmarks.py --artifact-check   -> rc 1, 9 errors
      "class_benchmarks[BOND].panel_file '../wt-review-t_e8ada8b4/...' escapes the repository"

after the repair:

    artifact-check rc 0 (227 benchmarked rows, 0 errors)
    check_class_benchmarks --check-panels rc 0 (9 panels, 0 errors)
    ci_anchor_gate docs/strategies_hub.json --check-ann-method --check-bench-method rc 0

## Finding 2 (medium) - the restore's "flipped 46 verdicts" is not reproducible without stating the basis

The restore commit says the panel-less regen "flipped 46 verdicts". That number cannot be
checked from the shipped artifacts: the pre-state was a 10-year SPY proxy (yfinance), so
the comparison depends on the proxy's cutoff bar, not only on the class baseline.

New `tools/class_benchmark_flip_audit.py` recomputes the comparison from the committed
panels and the published hub three ways and publishes the per-row ledger in
`docs/review_2026-12-08/class_benchmark_verdict_flips.json`:

| basis | flips |
|---|---|
| vs FULL SPY panel over the row window (the class-basis effect alone) | 32 |
| vs 10-year SPY proxy (what the defective run used) | 39 |
| + OPTIONS verdicts now suppressed (no class series) | 8 |
| reconstructed total | 47 |

Delta vs the claimed 46: +1. The one-row difference is the cutoff bar itself - the proxy
run's series began on the first bar its fetch returned, not on `spy_last - 3652 days`
here 2016-12-04. The tool states that boundary in the artifact and a test pins
`abs(sum - claimed) <= 1`, so a larger gap fails CI.

Composition (by class, 10y-proxy basis): BOND 19 (TLT), FOREX 7 (EUR/USD),
CRYPTO 3 (BTC), FUTURES 3 (ES), COMMODITY 2 (GLD), PENNY 1 (IWC), EQUITY 1, ETF 3.
The EQUITY and ETF flips are SPY-vs-SPY and therefore proxy-window effects, not
class-basis effects - which is exactly why the two bases are published side by side.

Reader-facing consequence worth stating: under a per-class baseline a LOSING strategy
can "beat" its class (e.g. `BOND_FOMC_POSTMEETING_DRIFT` -1.9%/yr vs TLT -8.1%/yr =
BEATS). That is the designed semantics of `benchmark_vs_spy` (excess over holding the
class), not an error - but the page chip reads "beats TLT buy-and-hold +6.3%/yr" for a
negative-return row, so the wording matters. Recorded here rather than changed: any
wording change touches fte's renderer and every mirrored page.

## Deploy gates run locally (all rc 0)

publish_gate, gate_pbo_dsr (18/18), render_status_gate --check, check_code_links
(296 rows / 69 staged / 0 missing), check_ledger_integrity (0 critical),
snapshot_banner --check (11/13), ci_anchor_gate (4/4 anchors + ann_method),
check_class_benchmarks --check-panels, regen --artifact-check, flip_audit --check,
pytest tests/test_class_benchmark_regeneration.py (10 passed = 7 existing + 3 new).

Gate side-effects restored before commit: docs/status_gate_report.json and
docs/snapshot_banner_audit.json (both rewritten by read-only-looking gates).
