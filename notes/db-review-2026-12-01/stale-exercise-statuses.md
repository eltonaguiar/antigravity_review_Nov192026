# DB review finding — stale/incomplete backtest exercises

issue: exercises not in terminal state
severity: medium
database.table: ejaguiar1_backtests.bt_exercises
evidence: `SELECT status, COUNT(*) FROM bt_exercises GROUP BY 1;` -> COMPLETE=7, PARTIAL=5, STALLED=1, NOT_FILED=1 (14 rows). `SELECT MAX(finished_at) FROM bt_exercises;` -> 2026-12-01T03:14:36Z (~2h 50m before this run). bt_agents: NOT_FILED=1, PARTIAL=1 of 6.
owner: db-review
safe fix: triage STALLED/NOT_FILED exercises; mark complete or re-file. Diagnosis only — no data change unless authorized.
