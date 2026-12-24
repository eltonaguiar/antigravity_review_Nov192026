# Re-vendor the anchor gate: ETF-SWEEP-1 canon 9.0 -> 8.6

## What was broken

`Deploy GitHub Pages` has failed on every run since at least 2026-12-23 21:33Z (six
consecutive failures through 08:09Z today). The failing step is
`Verify the anchor gate agrees with the FTE authority`:

    anchor-gate parity: 4 local / 4 upstream anchors, 1 differ
      ETF-SWEEP-1: local={'bench': 9.0, ...} upstream={'bench': 8.6, ...}
    ##[error] anchor-gate-parity:: the review copy disagrees with the FTE authority

## Why

FTE moved this canon on 2026-12-19 and documented the move in
`updates/2026-12-19-anchor-canon-etf-sweep-1-repin.md` (SPY buy-and-hold annualised
over the row window: 9.04 at 2026-11-12, 8.78 at 2026-12-08, 8.6 at the current
panel end). That doc states the review repo's vendored copy is re-vendored in the
same change. It was not: `tools/shared_modules_authority.json` was still pinned to
FTE `4ff59832`, and this repo's `tools/ci_anchor_gate.py` still carried the old
9.0 / `AUTHORITY_CHANGED = "2026-12-09"`.

Because the parity step is fail-closed, the whole Pages deploy is blocked - the
review site has not published since the drift landed, while every other gate on
the build (hub freshness, anchor-stamp parity, ledger integrity, link integrity)
still passes.

## What changed

- `tools/ci_anchor_gate.py` - byte-for-byte copy of the FTE authority at
  `13adcc0e6c37600dc88c4e6174c0daa153a4ca19` (only three lines differ from the local copy: the banner text, the
  anchor table entry 9.0 -> 8.6, and `AUTHORITY_CHANGED` 2026-12-09 -> 2026-12-19).
- `tools/shared_modules_authority.json` - gate entry `sha256_review` and
  `sha256_upstream_at_pin` -> `e4c8a7e01996b9157aaebf8b1ee742a43394a48a1d1b0824183e6d5dccd6329d`, `upstream.pinned_commit` bumped to
  `13adcc0e6c37600dc88c4e6174c0daa153a4ca19` (MOMENTUM TRACKER [2026-12-24 09:56 UTC] - 1 active picks [skip ci]).
- This file.

Everything else in the manifest was verified against FTE HEAD before the bump:
`tools/check_benchmark_windows.py`, `tools/__init__.py` are byte-identical at the
new pin, and the two `forked*` modules are pinned on both sides as before. So the
daily `shared-modules-sync` check is consistent at the new pin, not just at the old one.

## How to verify

- The parity step in this PR's own `Deploy GitHub Pages` run (it is fail-closed and
  was the only failing step).
- `tests/test_shared_module_authority.py` (sha equality for the vendored entry;
  `test_anchor_table_equals_the_authority`).

No data, ledger, pick or verdict changes - this is a vendored-file re-pin per the
documented reroute procedure in the manifest itself.
