# DB review finding — backtest trades detached from runs

issue: bt_backtest_trades rows do not join to any bt_backtest_run
severity: high
database.table: ejaguiar1_backtests.bt_backtest_trades / ejaguiar1_stocks.bt_backtest_trades vs bt_backtest_runs
evidence: 32,676,918 / 32,441,049 trade rows; `SELECT COUNT(*) FROM bt_backtest_runs r LEFT JOIN bt_backtest_trades t ON t.backtest_run_id=r.id WHERE t.id IS NULL;` returns 285 (every run) in both databases; declared FK bt_backtest_trades_ibfk_1 exists but is not enforced, so 32M+ trades are orphaned relative to the runs registry
owner: db-owner
safe fix: diagnosis only — enforce InnoDB FK or rebuild run watermark; no data change this run. New note this run; see also existing notes stale-exercise-statuses, stale-picks-asof, runs-never-complete, empty-forward-tables, missing-fk-indexes.
