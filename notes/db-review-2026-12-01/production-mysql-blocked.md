# DB review finding — production MySQL blocked

issue: production MySQL on gx10-c9b9.local unreachable
severity: high
database.table: gx10-c9b9.local:3306 (schema ejaguiar1_backtests / ejaguiar1_stocks)
evidence: `timeout 3 bash -c '</dev/tcp/gx10-c9b9.local/3306'` -> connection refused; same on 192.168.2.52. `~/dbpasses.txt` absent locally, so credentials cannot be read by label and pymysql cannot connect. Live checks blocked: table count vs documented 322/409, bt_backtest_runs last import age, bt_backtest_trades row divergence between databases, trading_picks.status vocabulary.
owner: db-owner / infra
safe fix: restore the MySQL listener or deploy the credentials file (read /home/eaguiar2015/dbpasses.txt on gx10-c9b9.local by label); never guess credentials. Diagnosis only — no data change.
