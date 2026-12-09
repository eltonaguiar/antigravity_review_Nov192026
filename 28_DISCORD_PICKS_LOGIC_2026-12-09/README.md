# Discord picks logic — preserved for strategy review (2026-12-09)

This folder documents the logic behind the two **pick-producing** Discord workflows in
`eltonaguiar/findtorontoevents_antigravity.ca`, before their Discord delivery is switched
off. Nothing here runs in this repo; it exists so the selection rules can be reviewed on
their merits.

| Doc | Covers |
|---|---|
| [`HOURLY_MASTER_PICKS.md`](HOURLY_MASTER_PICKS.md) | `hourly-master-picks.yml` — symbol-level consensus, 2-system / 0.55-score gate |
| [`CONVICTION_PICKS.md`](CONVICTION_PICKS.md) | `conviction-picks.yml` — ultra-selective gates (WR, trades, R:R, DSR), max 3/run |
| [`DISABLE_DECISIONS.md`](DISABLE_DECISIONS.md) | which Discord workflows are safe to disable and which carry non-Discord data |

## Why this matters

Both workflows do more than post to Discord:

- `hourly-master-picks` writes `signal_aggregator/data/consensus_output.json` (plus the
  picks tracker/history), and `audit_trail/dashboard_generator.py` reads that file as a
  fallback source of active picks. **The /audit page depends on it.**
- `conviction-picks` writes `cross_aggregation/data/conviction_picks.json`, which
  `audit_trail/dashboard_generator.py` registers as a JSON pick source. **/audit depends on it too.**

So the safe change is to remove only the Discord *send* step and keep the data generation
and commits. That is the proposal recorded here.

## Review asks

1. Are the gates (2 systems / 0.55 consensus; 55% system WR over 15 trades; 50% strategy WR
   over 10 trades; R:R ≥ 2.0; ≥50% room to TP; max 3 picks/run) defensible, or arbitrary?
2. Does the consensus score mean anything when `consensus_score` is missing and it is
   recomputed as `unique_systems / total_systems × confidence`?
3. Should any of this survive as a research signal even after Discord delivery stops?
