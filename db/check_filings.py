#!/usr/bin/env python3
"""Validate the two filing databases. Exits 1 if a filed agent is missing a required record.

Checks:
  * every FILED agent has methodology, at least one pick, at least four proof rows, a backtest row
  * every pick's asset class exists
  * every forward run's agent exists in ft_agents; every CLOSED trade has a pnl
  * bt_agents and ft_agents cover the same ids
  * prints per-agent class coverage so an unfiled class is visible, not guessed
"""
from __future__ import annotations
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BT = os.path.join(HERE, "ejaguiar1_backtests.db")
FT = os.path.join(HERE, "ejaguiar1_stocks.db")
CORE = ["EQUITY", "ETF", "CRYPTO", "FOREX", "BOND", "COMMODITY",
        "MUTUAL_FUND", "OPTIONS", "PREDICTION_MARKET", "PRIVATE_CREDIT"]


def rows(con, sql, args=()):
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(sql, args)]


def main() -> int:
    if not (os.path.exists(BT) and os.path.exists(FT)):
        print("MISSING DB: run python db/seed_filings.py first")
        return 1
    bt = sqlite3.connect(BT)
    ft = sqlite3.connect(FT)
    problems = []

    agents = rows(bt, "SELECT * FROM bt_agents ORDER BY agent_id")
    ft_ids = {r["agent_id"] for r in rows(ft, "SELECT agent_id FROM ft_agents")}
    if {a["agent_id"] for a in agents} != ft_ids:
        problems.append("bt_agents and ft_agents ids differ")

    print("== backtest DB (ejaguiar1_backtests) ==")
    for a in agents:
        aid = a["agent_id"]
        if a["status"] != "FILED":
            print(f"  {aid:12s} {a['status']:9s} (no filing required)")
            continue
        n_meth = bt.execute("SELECT COUNT(*) FROM bt_methodology m JOIN bt_exercises e ON e.exercise_id=m.exercise_id WHERE e.agent_id=?", (aid,)).fetchone()[0]
        n_pick = bt.execute("SELECT COUNT(*) FROM bt_picks WHERE agent_id=?", (aid,)).fetchone()[0]
        n_proof = bt.execute("SELECT COUNT(*) FROM bt_proof WHERE agent_id=?", (aid,)).fetchone()[0]
        methods = {r["method"] for r in rows(bt, "SELECT DISTINCT method FROM bt_proof WHERE agent_id=?", (aid,))}
        n_follow = bt.execute("SELECT COUNT(*) FROM bt_followups WHERE agent_id=?", (aid,)).fetchone()[0]
        print(f"  {aid:12s} FILED  methodology={n_meth:2d} picks={n_pick:2d} proof={n_proof:2d} followups={n_follow}")
        if n_meth < 1:
            problems.append(f"{aid}: no methodology rows")
        if n_pick < 1:
            problems.append(f"{aid}: no picks")
        if n_proof < 4:
            problems.append(f"{aid}: fewer than 4 proof rows")
        if "backtest" not in methods:
            problems.append(f"{aid}: no backtest proof row")
        covered = {r["class_key"] for r in rows(bt, "SELECT DISTINCT class_key FROM bt_picks WHERE agent_id=?", (aid,))}
        missing = [c for c in CORE if c not in covered]
        if missing:
            print(f"               classes with no pick: {', '.join(missing)}")

    bad_class = rows(bt, "SELECT DISTINCT p.class_key FROM bt_picks p LEFT JOIN bt_asset_classes c ON c.class_key=p.class_key WHERE c.class_key IS NULL")
    for r in bad_class:
        problems.append(f"pick references unknown class {r['class_key']}")

    print("== forward DB (ejaguiar1_stocks) ==")
    for r in rows(ft, "SELECT * FROM v_ft_run_summary ORDER BY agent_id, run_key"):
        print(f"  {r['agent_id']:12s} {r['run_key']:26s} {r['status']:7s} trades={r['n_trades']} closed={r['n_closed']} open={r['n_open']} unpriced={r['n_unpriced']} pnl={r['realized_pnl']}")
    for t in rows(ft, "SELECT trade_id, agent_id, status, pnl FROM ft_paper_trades WHERE status='CLOSED' AND pnl IS NULL"):
        problems.append(f"closed trade {t['trade_id']} ({t['agent_id']}) has no pnl")
    for t in rows(ft, "SELECT DISTINCT r.agent_id FROM ft_paper_runs r LEFT JOIN ft_agents a ON a.agent_id=r.agent_id WHERE a.agent_id IS NULL"):
        problems.append(f"forward run references unknown agent {t['agent_id']}")

    print("== cross-db coverage ==")
    for r in rows(bt, "SELECT agent_id, COUNT(DISTINCT class_key) AS n FROM bt_picks GROUP BY agent_id"):
        print(f"  {r['agent_id']:12s} classes with a pick: {r['n']}")

    bt.close(); ft.close()
    if problems:
        print("\nFAIL:")
        for p in problems:
            print("  -", p)
        return 1
    print("\nOK: all filed agents have methodology, picks, proof and a backtest row.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
