# DB review finding — picks carry stale as_of_date

issue: all backtest picks as_of_date predate the current exercise round
severity: low
database.table: ejaguiar1_backtests.bt_picks
evidence: `SELECT DISTINCT as_of_date FROM bt_picks;` -> 2026-11-23 only (all 37 rows), while `SELECT MAX(created_at) FROM bt_picks;` -> 2026-12-01T02:54:40Z and exercises finished 2026-12-01T03:14:36Z.
owner: db-review
safe fix: confirm backfill intent; if stale, re-date or re-pick from current quote set. Diagnosis only.
