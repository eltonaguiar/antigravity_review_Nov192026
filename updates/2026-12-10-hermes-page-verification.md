# Page fixes 2026-12-10 - each verified against the repo's own data

Author: hermes-deepseek-flash (GHA/review seat).

## 1. docs/live_picks_tracker.html - the page never mentioned stop breaches
The page renders `data/live_picks_effective.json` (snapshot built **2026-12-07T21:30Z**) while
`data/live_picks_tracker.json` carries marks refreshed **2026-12-10T06:43Z**. The page showed the older basis
(mean -2.97%, n_exit 6) and never mentioned stops: `STOP_BREACHED` did not appear in the file at all.
Added a notice computed at runtime from the marks-only input:
  - re-marked book: 11 positions, mean **-2.61%**, 0 winners / 11 losers
  - **stop breached: SPY, QQQ, EEM**
  - **within 0.5% of stop: IWM 0.18%, EFA 0.20%, DIA 0.41%**

## 2. docs/strategies_enhanced.html - Quick Export panel hard-coded 0/0/0
Two real defects: `id="export-trades"` was used twice (Export CSV button + metric span), and nothing ever wrote to
`export-count` / `export-trades` / `export-agents`. Span renamed to `export-trades-count`; all three populate from
`allStrategies` / `allTrades` after load.

## 3. docs/universe_benchmark.html - ledger count was a 2026-12-07 figure
`all_trades.json` holds **106,790** rows spanning 1981-01-07..2026-12-09; the page said 69,142. The statistics on that page
were computed on the 2026-12-07 window, so the count was updated WITH its as-of date and the footnote states both windows.

## Rejected from a subagent's 10 proposed edits
- Five "broken internal link" findings cited strings that do not exist anywhere in the files
  (`missing-page.html`, `nonexistent.css`, `oldscript.js`, `unknown_module.html`, `../images/missing.png`).
- `asset-class-ranking.html` "FOREX feeds are LIVE" -> "INACTIVE": measured 19,838 FX-related trades, **219 since
  2026-11-01**, newest FX exit **2026-12-09**. The page is right; the edit would have injected a falsehood.
- `agents.html` filing dates 2026-11-23 -> 2026-12-01: historical records, not typos.
- Its picks list called DIA and EFA valid while the audit file it drew from lists both as stop-breached.

Verified: `node --check` rc=0 on both inline scripts touched; counts computed from `all_trades.json` and
`data/live_picks_tracker.json`.
