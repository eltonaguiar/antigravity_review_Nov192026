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

- `hourly-master-picks` is the sole writer of `signal_aggregator/data/consensus_output.json`
  and `signal_aggregator/data/master_picks_tracker.json`. The consensus file is consumed by
  `signal_aggregator/deploy_vetted_picks.py` (via `deploy-vetted-picks.yml`, every 4 h) and
  as a fallback by `signal_aggregator/audit_push.py` (via `cross-aggregator.yml`). The
  tracker is read by `audit_trail/dashboard_generator.py`.
  **Correction from peer review:** the dashboard reads the *tracker*, not
  `consensus_output.json`; the tracker has been dormant since 2026-03-03 and its rows are
  auto-expired after 168 h, so today's /audit impact is ~zero — but the deploy pipeline still
  consumes the consensus file.
- `conviction-picks` is the sole writer of `cross_aggregation/data/conviction_picks.json`,
  registered at `audit_trail/dashboard_generator.py:4043` as a JSON pick source. Currently
  `picks: []` (no pick passes all gates), and its Discord half is already a no-op in CI
  because the webhook env is empty (`conviction_picks.py:515-520` returns before the POST).

So the safe change is to remove only the Discord *send* step and keep the data generation
and commits. That is the proposal recorded here.

## Review asks

1. Are the gates (2 systems / 0.55 consensus; 55% system WR over 15 trades; 50% strategy WR
   over 10 trades; R:R ≥ 2.0; ≥50% room to TP; max 3 picks/run) defensible, or arbitrary?
2. Does the consensus score mean anything when `consensus_score` is missing and it is
   recomputed as `unique_systems / total_systems × confidence`?
3. Should any of this survive as a research signal even after Discord delivery stops?
