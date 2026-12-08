# P0 UNBLOCK — RESOLVED (2026-12-08)

Both P0s named in `P0_UNBLOCK_BRIEF.md` (2026-12-07) are closed on this tree, and the render
stamp is CLEAN. Evidence artifacts sit beside this note.

```
docs/action_status.json   14 pass / 0 fail / 0 manual      (was 12/2)
tools/gate_render.py --stamp -> exit 0, CLEAN              (was BLOCKED on T1 + T4)
```

## T1 — KYT-05's six characters

* `docs/kyt_preregistrations.json` -> `tests[KYT-05].universe` now carries
  `EURUSD=X .. USDCHF=X`; the correction is recorded on the row in `universe_correction`
  (from/to, evidence, and the explicit list of fields that did NOT change: params, rule,
  gate, cost, `registered_at`, `forward_start`).
* The registry is **8 of 8 runnable, 0 blocked**. The brief expected `9/9` because the
  artifact it was written from had nine rows; the ninth row was `KYT-05R`, the duplicate
  filed on 2026-12-07 to work around the typo. Once KYT-05 is corrected in place, that row
  double-counts the same rule/gate/cost/window, so it moved to `superseded_entries`
  (published by the audit as SUPERSEDED, not counted as a trial). 8/8 with 0 blocked is the
  same acceptance — no blocked registration — without double counting the hypothesis.
* The runner (`tools/hub_prereg_forward.py` in the fte repo) now measures KYT-05:
  **9 closed forward trades**, mean +1.93 %, 6 open legs, first 2026-07-07 / last 2026-11-04,
  `errors: []`. Bars are yfinance raw daily bars the runner fetched with the corrected
  symbols; a spot check reproduces the trade (`EURUSD=X` 2026-06-22 close 1.146276, z -1.95).
* `docs/forward_progress.json` + `.html` are regenerated from that run.
* T1's evidence string names what closed, what is running, and what is unserved, and stays
  machine-readable (`49804ef`): `fresh=True closed_tests=1 open_legs=19 unserved=none;
  registry runnable=8/8 blocked=0` — `tools/gen_readiness.py` still parses
  `closed_tests=` and `runnable=A/B blocked=C`, and `tests/test_t1_forward_books.py` pins it.

## Registry mirror gate (landed on main while this ran)

`6b00efc` added `tools/registry_sync.py --check` and a CI step that requires the mirror
`docs/kyt_preregistrations.json` to equal the **source of record** (the published FTE file,
content-hashed with CRLF folded). This correction is published to that source —
`eltonaguiar/findtorontoevents_antigravity.ca`, commit `d04ad904` — and the mirror is
byte-identical to it (sha256 `d213004d…`, 8 tests), so the new step passes.

The gate's KYT-05/KYT-05R provenance pin used to accept only the 2026-12-07 shape (void
KYT-05 + live KYT-05R). It now pins both honest shapes and refuses the dishonest ones:

* `legacy_void_plus_re_registration` — KYT-05 keeps `measurement_void_reason` and its filed
  universe; KYT-05R is a live test with `=X` symbols and the two universes differ.
* `corrected_in_place` — KYT-05 carries `universe_correction` (from/to, kind, unchanged
  fields) and `=X` symbols; KYT-05R sits in `superseded_entries` with its provenance intact.

A row with neither field, a correction whose `to` does not match the filed universe, a
correction that changes nothing, a corrected row that still claims the void, or KYT-05R
present as both live and superseded all fail. `tests/test_registry_sync.py` covers each.

## T4 — per-row basis *and* fill convention

The brief's hypothesis (basis alone) was tested and does **not** hold: re-measuring on the
raw panel or on a per-cell basis pick moves `within_pct` only 16.9 -> 17.1. The live defect
was the comparison itself: one convention (next-open) on one panel, comparing an **unlevered**
bar return with `net_pct` (levered price return minus recorded cost).

`tools/ledger_reconcile.py` now scores each engine at the documented bar convention and price
panel its own prices obey, measured on rows **outside** the gate sample by
`tools/fill_convention_by_engine.py`, leverage applied and gross compared to gross. Tolerance
(25 bps) and threshold (80 %) unchanged.

```
before   within=18.3  matched=383  median_cost=13.5
after    within=89.5  matched=935  median_cost=0.0     (1,500 sampled, seed 7)
seed-11  90.7 (893/985) - independent replication
```

`matched >= 400` is now reachable because the sample is 1,500 (the 600 draw could not exceed
383). The impossibility check is untouched: 98.4 % of fills sit inside their bar's range.

## What this note does NOT claim

* No strategy was changed, validated or promoted: 0 CANDIDATE / 0 PROVEN.
* `docs/ledger_reconciliation.json`'s own report-level gates still report three long-standing
  findings (zero-duration trades, top-5 overlap, benchmark majority). They are not P0 checks
  and they were failing before this change.
* Narrative pages (`docs/state.html` class prose / `the Current answer` paragraph,
  `docs/readiness_verification.json`) still quote the 02:37Z "gate BLOCKED on two P0s"
  snapshot. They are refreshed from their own sources on a separate cadence; a follow-up card
  carries the exact lines that need restating.
* `tools/measure_dsr_dispersion.py --check` reports drift because the committed measurement
  was minted from a 106,779-row ledger and the committed ledger now carries 106,781 rows.
  That workflow step is explicitly non-blocking (`::warning::`), and it was drifting before
  this change.
