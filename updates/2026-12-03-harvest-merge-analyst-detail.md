# HARVEST: per-symbol analyst detail merged into the canonical data file

Branch `fix/harvest-merge-analyst-detail`, base `antigravity-review/main` @ `8af52f3a123c`,
commit `acf29b6a98a8`.

## What was broken

The HARVEST page (`docs/harvest.html`) fetches exactly one dataset:
`docs/data/harvest_signals.json`. The analyst-endorsement run (`c351d79`) wrote its
richer per-symbol detail to `docs/harvest.json`, which **no page reads**.

So the page kept only the consensus snapshot and lost the dated firm-level upgrades,
the analyst targets and the upside. Kilo/freebuff's "orphaned data" report was
correct: the later consensus page (`7a79992`) replaced the endorsement page, and
the endorsement data stayed in the tree unread.

I confirmed this before acting: at `antigravity-review/main` the page's fetch targets
are only `data/harvest_backtest.json`, `data/harvest_signals.json` and
`data/harvest_symbol_history.json`; `docs/harvest.json` appears in no fetch call.

## What was done

Detail merged into the canonical file, not into a second JSON:

* `analyst_detail` on each matching signal row: `price`, `target_mean`,
  `target_low`, `target_high`, `upside_pct`, `composite`, `recent_actions`,
  `latest_action_date`, `yahoo_trend`, `yahoo_total`, `yahoo_mean`, `yahoo_key`,
  `nasdaq_consensus`, `nasdaq_counts`.
* `detail_source`: source file, commit, its own `generated_utc`
  (2026-11-24T10:38:47Z), window, row counts, unmatched symbols and caveats.
* `definitions.analyst_detail`: what the field is, and both timestamps.
* `docs/harvest.json` deleted only after the merge reported a non-zero match.
* `tools/harvest_merge_analyst_detail.py`: re-runnable, refuses to delete on 0
  matches, and can be run with `--keep-orphan`.
* The page gained two columns, `Target / upside` and `Last action`, each cell
  carrying a tooltip that names the source file and its own date.

## Match result — and the part that did not match

`merged 12 of 26 detail rows`, `signals: 71`, `with analyst_detail: 12`.

14 detail symbols matched no signal row and are listed in
`detail_source.unmatched_symbols`: `BND, BTC-USD, ETH-USD, EURUSD=X, FXAIX, FZROX,
GLD, IWM, QQQ, SMH, SPY, TLT, VTSAX, XLE`. These are funds, crypto pairs and
indexes that the consensus universe does not list, so their detail has nowhere to
render in this table. They are recorded rather than dropped silently, and showing
them would need the `uncovered` table to grow a detail column — not done here.

## Labels and caveats carried into the page

* Prices and targets are **vendor reference values, not executable fills**.
* The endorsement feed is **older** than the consensus snapshot; both timestamps are
  shown rather than blended into one number.
* Finnhub `/stock/upgrade-downgrade` and `/stock/price-target` returned **403**,
  FMP `/api/v4/upgrades-downgrades` returned **429** — recorded in
  `detail_source.caveats` and on the column tooltips.

## Verification

* `python3 tools/harvest_merge_analyst_detail.py` → `merged 12 of 26`, orphan deleted
* canonical JSON parses; `signals` stays 71; `analyst_detail` on 12 rows;
  `detail_source` and `definitions.analyst_detail` present
* page: one `Target / upside` header, one `Last action` header, empty-state colspan
  updated 10 → 12, and the page still fetches `harvest_signals.json`

## Known limitation

The page was not rendered in a browser here (Chrome headless times out on this host),
so the two new columns are verified in the HTML source and the JSON, not visually.
