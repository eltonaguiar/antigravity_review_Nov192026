# C3 SPY-DIP-5D: an open position counted as a trade (2026-12-26)

What was broken
- The SPY_1d.csv panel refresh appended six rows (2026-12-07..12-14). The last row sits in a
  DIP-5D position opened 2026-12-10, still open on the panel's final bar.
- `tools/c3_regime_diagnosis.py: find_trades` closed any position that had no rule exit at
  `min(i + max_hold, n - 1)` - the panel's LAST BAR - when the hold cap was still in the
  future. So the open position was published as a 225th closed trade (2026-12-10 ->
  2026-12-14, 2 days held, -0.893 pct), and the 70/30 split moved from 157/67 (cut
  2014-12-18) to 158/67 (cut 2015-01-08).
- Every PUBLISHED constant then mismatched the panel (t_all 3.588 vs 3.607, t_holdout 1.310
  vs 1.400, ...), and `tests/test_c3_regime_diagnosis.py` was 6/11.

What changed
- `find_trades` stops at a position whose hold cap is past the panel's last bar: it has no
  exit, so it is a mark, not a realized round trip. A position that does reach its hold cap
  inside the panel is still closed at the cap, as filed.
- The three artifacts regenerated with `python tools/c3_regime_diagnosis.py`
  (c3_regime_diagnosis.json, C3_HOLDOUT_REGIME_DIAGNOSIS.md, c3_trades_by_year.svg): only the
  panel span/row count and 2026's dip-day count (6 -> 9) moved. No PUBLISHED constant needed
  editing - they reproduce unchanged (n 224, holdout 67, cut 2014-12-18, t_all 3.607,
  t_holdout 1.400, DSR 0.98255 / 0.61838, max DD -26.32).

How it was verified
- Before the fix: `python tests/test_c3_regime_diagnosis.py` -> 6/11, the failing cut
  reported as 2015-01-08 and the no-lookahead case naming the 2026-12-10 -> 2026-12-14 trade.
- After: `python tests/test_c3_regime_diagnosis.py` -> 11/11; `python -m pytest
  tests/test_c3_regime_diagnosis.py -q` -> no failing case (the file is a script, so pytest
  reports its SystemExit(0) as an internal error after every case passes).
- `python tools/c3_regime_diagnosis.py --check` -> artifacts current.
- Adjacent gates touched by the PR: check_class_benchmarks.py --check-panels (227 rows, 0
  errors), regen_class_benchmarks.py --artifact-check (0 errors), class_benchmark_flip_audit.py
  --check (IN SYNC), check_shared_module_authority.py (OK), check_hub_freshness.py --base
  origin/main (0 errors), pytest tests/test_class_benchmark_regeneration.py
  tests/test_shared_module_authority.py tests/test_hub_freshness.py -> 47 passed.
