# R10-02 Bounded point-in-time survivorship delta, 2020-2026 - RESULT (2026-12-26)

Verdict: **HYPOTHESIS-SUPPORTED**: the survivor benchmark is inflated by at least 1pp/yr; measured -7.47pp/yr. Kill rule (delta >= 0) did not fire. Program N=282, z=3.7493.

- Window 2020-01-06..2026-12-07, 356 weeks. Sample: 116 of 120 current members had prices; removed-since-2020 names with prices: 76 of 143 (the other 67 have no Yahoo series - delisted - which itself shows how much of the index's dead history is unavailable).
- Survivor EW (120 current names held always): 15.67%/yr. PIT-sample EW (names only while members, plus removed names while members): 8.20%/yr.
- Delta -7.467pp/yr, 95% CI [-10.69, -4.83] (paired 13-week block bootstrap, 2000 resamples).
- Descriptive split of the same delta (not new tests): membership timing -2.29pp/yr (current-EW holds winners before they joined the index) + delisting -5.18pp/yr (removed names are absent from a survivors-only list).

Reading: an equal-weight benchmark built from today's list overstates the 2020-2026 return by about 7pp/yr, most of it from missing delisted names. Because Yahoo drops delisting returns and 67 removed names have no series at all, this is a LOWER bound on the true inflation. It extends KF-2026-035/054: the survivorship inflation is large in the recent, PIT-feasible window too, not just before 2020.

Limits (pre-stated): 120-of-503 sample; weekly adjusted closes; reused tickers not detectable from the intervals file; no costs (both legs cost-free, so the delta is not a cost artefact).
