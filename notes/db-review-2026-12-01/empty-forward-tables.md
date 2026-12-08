# DB review finding — empty forward tables

issue: forward tables hold no rows
severity: low
database.table: ejaguiar1_stocks.ft_artifacts, ejaguiar1_stocks.ft_marks, ejaguiar1_stocks.ft_outcomes
evidence: COUNT(*) = 0 for all three. Query: `SELECT COUNT(*) FROM ft_marks;` (same for ft_artifacts, ft_outcomes). integrity_check: ok on both DBs.
owner: db-review
safe fix: confirm pre-trade/pre-mark state is intended; no data change. If marks/outcomes should exist, backfill from trade source with entry/exit timestamps and prices (UNPRICED until a real quote exists).
