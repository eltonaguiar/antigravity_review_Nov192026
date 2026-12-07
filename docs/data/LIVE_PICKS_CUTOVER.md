# Live picks tracker cut-over (t_c182fee0)

**Decision — adopted path (b).** `docs/live_picks_tracker.html` now renders from the derived
artifact `docs/data/live_picks_effective.json` (schema `live-picks-effective/v2`) instead of the
live tracker's `picks[]`/`summary{}`. Path (a) was not safe: the owning seat's mark refresher is
still rewriting `docs/data/live_picks_tracker.json` — at the cut-over commit its `summary.positions`
was back to 12 and the derived `book`/`by_instrument` block was gone, so any structure the page
depended on could be clobbered between deploys. The artifact is the single source of truth; the live
file is a marks-only input, and the page and its file header say so explicitly so nobody "fixes" it
back. The artifact was rebuilt to v2 from the pinned snapshot (`git a892cac`, marks as of
`2026-12-07T18:56:34Z`) in the same commit, keeping the corrected basis rather than mixing in the
later 19:42Z marks: the banner, `#info`, the by-instrument table, the per-leg EXIT/HOLD detail and
the cash-hurdle card all read that one artifact and therefore show one `source_as_of`.

**Verification (rendered in a browser against a served copy, then the published page).** 11 positions
(legs), 9 instruments, 1 excluded USD-basket row, mean PnL -2.97%; SPY is one instrument at 27.3%
over 3 legs (PARTIAL_EXIT: 1 exit + 2 holds); 6 of 11 legs are EXIT and 5 HOLD; the book is -7.21 pp
behind the 4.235% cash hurdle; post-exit survivors average -0.91% while the exits realise -4.69%.
`tools/check_picks_guard.py` exits 0 (all S/I/M/A checks PASS, including A17 provenance on the v2
artifact) and `tools/build_live_picks_effective.py --check`,
`tools/verify_live_picks_effective.py`, `tools/check_cash_hurdle.py` (19/19),
`node tools/test_cash_hurdle.mjs` (17/17), `tests/test_live_picks_book.py` (82 checks) and
`tests/test_live_picks_guard.py` (15/15) all pass. Two readers that assumed the v1 `entry` field were
made v2-aware (`docs/js/cash_hurdle.js` and `tools/check_cash_hurdle.py`) so the rebuilt artifact no
longer reads as a zero-leg book.
