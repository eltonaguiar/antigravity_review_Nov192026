# Cash hurdle — single source and sign convention

The picks view compares the book's return with the return available for doing nothing.
That comparison is meaningless unless the hurdle is defined once and carried with the
marks it is compared against, so it lives in exactly one place:

    docs/data/cash_hurdle.json     <-- the only authoritative definition

Nothing else may hard-code the rate or the resulting gap. `docs/live_picks_tracker.html`
fetches the file at runtime; `docs/js/cash_hurdle.js` renders the comparison;
`tools/check_cash_hurdle.py` fails the build if a second copy appears.

## Current value

| field | value |
|---|---|
| `pct` | **4.235** |
| `instrument` | 13-week T-bill |
| `as_of` | 2026-12-07 |
| `source` | `docs/live_picks_audit_parent.json` |

The repo also carries `docs/benchmark_sanity.json` -> `cash_hurdle_pct: 4.0`. That is a
**strategy-screening default** answering a different question ("is this edge big enough to
screen in?"), not the return on cash for the open book. The picks view must cite the dated
T-bill rate. This is defect D-c in `LIVE_PICKS_SCHEMA.md`; the two numbers are not
interchangeable and must never be inherited silently.

## How to move the hurdle

Edit `pct` in `docs/data/cash_hurdle.json`, update `as_of`/`source` to the new citation,
and bump the commit. No template change, no JS change. Then run:

    python tools/check_cash_hurdle.py

It re-derives the gap from the effective artifact and fails if the rendered copy, the
artifact copy, or the single-source rule has drifted.

## Sign convention (rendered in the UI, not just documented here)

    excess_pp = book_return_pct - cash_hurdle_pct

- **negative -> BEHIND cash** — the book under-earned cash by that many percentage points;
  it is an opportunity cost, not a 7% realised loss.
- **positive -> AHEAD of cash** — the book beat the hurdle by that many points.
- **zero -> LEVEL with cash.**

A bare minus sign is ambiguous to a reader (it reads as "lost 7.21%"), so the view always
prints the word *behind* / *ahead* next to the number and labels the basis (`source_as_of`
of the marks used) so a stale mark price cannot masquerade as current performance.

## Denominator

The gap is computed on the corrected book: **legs only** — rows with a numeric entry
price — which is 11 legs across 9 instruments at the pinned snapshot, with the
`USD basket` non-position row excluded. It is *not* computed on the 12-row view: that
denominator dilutes the mean by +0.248 pp toward zero and would understate the shortfall.
