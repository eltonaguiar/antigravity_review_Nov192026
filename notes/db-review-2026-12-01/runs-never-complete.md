# DB review finding — paper runs never marked COMPLETE

issue: ft_paper_runs have no COMPLETE rows though trades close
severity: medium
database.table: ejaguiar1_stocks.ft_paper_runs, ejaguiar1_stocks.ft_paper_trades
evidence: `SELECT status, COUNT(*) FROM ft_paper_runs GROUP BY 1;` -> PLANNED=1, RUNNING=4. `SELECT status, COUNT(*) FROM ft_paper_trades GROUP BY 1;` -> CLOSED=3, OPEN=2, UNPRICED=1. Join check: `SELECT r.run_id, r.status, COUNT(t.trade_id) FROM ft_paper_runs r LEFT JOIN ft_paper_trades t ON t.run_id=r.run_id GROUP BY r.run_id;` shows closed trades under RUNNING runs.
owner: db-review
safe fix: mark runs whose trades are all CLOSED/VOID as COMPLETE. Update-only, reversible; set finished_at-style timestamp in ISO-8601 UTC (*_at convention).
