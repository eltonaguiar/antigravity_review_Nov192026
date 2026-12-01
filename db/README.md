# Filing system — ejaguiar1_backtests and ejaguiar1_stocks

Two databases, one convention. Backtests and forward/paper tests are separated so a historical claim
can never be mistaken for a live observation.

| Database | File | Tables | What it stores |
|---|---|---|---|
| `ejaguiar1_backtests` | `db/ejaguiar1_backtests.db` | `bt_*` | methodology, per-class picks, proof (backtest/OOS/MC/PBO/permutation), changelog |
| `ejaguiar1_stocks` | `db/ejaguiar1_stocks.db` | `ft_*` | paper runs, paper trades, marks, outcomes, forward changelog |

The SQLite files are the working copy. The same table names port to MySQL schemas
`ejaguiar1_backtests` / `ejaguiar1_stocks` without renaming columns.

## Naming conventions

- Prefix by system: `bt_` for backtests, `ft_` for forward/paper. The suffix is identical where the
  concept is identical (`*_agents`, `*_asset_classes`, `*_followups`, `*_changelog`, `*_artifacts`).
- Timestamps are `*_at`, ISO-8601 UTC (`2026-12-01T02:55:00Z`). Never a bare date and never local time.
- Stable slugs are `*_key` (`exercise_key`, `run_key`, `class_key`). Display names never key a row.
- Paths are repo-relative (`*_path`), never absolute and never a URL.
- `provider_model` is one string, `Provider/Model`, used by every changelog line.
- `status` is an enum, not free text. Backtest exercises: `COMPLETE|PARTIAL|STALLED|NOT_FILED`.
  Forward runs: `PLANNED|RUNNING|STALLED|COMPLETE`. Trades: `OPEN|CLOSED|VOID|UNPRICED`.
- Per-agent views (`v_bt_<agent>_picks`, `v_ft_<agent>_trades`) read like a custom table without
  duplicating storage. New agents still need a view; new asset classes do not.

## Backtest tables (bt_)

| Table | Purpose | Key columns |
|---|---|---|
| `bt_agents` | registry | `agent_id`, `provider`, `model`, `status`, `first_filed_at`, `last_updated_at`, `dossier_path` |
| `bt_exercises` | one run/round | `exercise_id`, `agent_id`, `exercise_key`, `started_at`, `finished_at`, `status`, `summary` |
| `bt_asset_classes` | class dictionary | `class_key`, `class_name`, `category` |
| `bt_methodology` | ordered method steps | `exercise_id`, `step_no`, `description`, `tool_path` |
| `bt_picks` | per-class picks | `class_key`, `rank_in_class`, `pick_name`, `verdict`, `n`, `edge_value`, `cost_bps`, `certainty_type`, `certainty_value`, `kill_rule` |
| `bt_proof` | proof status | `method` (`backtest/oos/monte_carlo/pbo/permutation`), `status` (`done/partial/not_done`), `artifact_path` |
| `bt_followups` | questions to agents | `sent_at`, `channel`, `question`, `response_at`, `status` |
| `bt_changelog` | dated history | `changed_at`, `provider_model`, `summary`, `evidence_path` |
| `bt_artifacts` | hashed files | `path`, `sha256`, `recorded_at` |

## Forward tables (ft_)

| Table | Purpose | Key columns |
|---|---|---|
| `ft_agents` | registry (mirrors `bt_agents`) | `agent_id`, `provider`, `model`, `status` |
| `ft_paper_runs` | a paper clock | `run_key`, `strategy_name`, `class_key`, `started_at`, `status`, `initial_capital` |
| `ft_paper_trades` | one observation | `entry_at`, `entry_price`, `size`, `take_profit`, `stop_loss`, `exit_at`, `exit_price`, `pnl`, `status` |
| `ft_marks` | mark-to-market | `trade_id`, `marked_at`, `price`, `unrealized_pnl` |
| `ft_outcomes` | resolution | `trade_id`, `resolved_at`, `outcome`, `realized_pnl`, `hit` |
| `ft_followups` / `ft_changelog` / `ft_artifacts` | same shape as bt_ | |

A backtest pick is a **claim**. A forward trade is an **observation** with a timestamp and a price.
Never copy a backtest row into `ft_*` without entry/exit timestamps and prices; use `UNPRICED` until
a real quote exists.

## Add a new filing

1. Backtest: insert `bt_agents` (if new), `bt_exercises`, then ≥1 `bt_methodology` row, one `bt_picks`
   row per class (a `UNKNOWN`/`DEAD` row is valid), and one `bt_proof` row per method attempted.
2. Forward: insert `ft_paper_runs`, then `ft_paper_trades`; add `ft_marks` as prices arrive and
   `ft_outcomes` when a trade closes. Never backfill a mark with a later price.
3. Append a `bt_changelog` / `ft_changelog` row with `changed_at`, `provider_model`, one-line summary,
   and the evidence path. Do not edit a prior changelog row; append a correction.
4. Run `python db/check_filings.py`; it fails on a missing methodology/pick/proof/backtest row.

## Queries

```sql
-- every filed agent's picks, class by class
SELECT agent_id, class_key, rank_in_class, pick_name, verdict, n, certainty_type, certainty_value
FROM bt_picks ORDER BY agent_id, class_key, rank_in_class;

-- what proof exists, and what is missing
SELECT a.agent_id, p.method, p.status
FROM bt_agents a CROSS JOIN (SELECT 'backtest' AS method UNION SELECT 'oos' UNION
  SELECT 'monte_carlo' UNION SELECT 'pbo' UNION SELECT 'permutation') p
LEFT JOIN bt_proof pr ON pr.agent_id=a.agent_id AND pr.method=p.method
ORDER BY a.agent_id, p.method;

-- forward runs: open vs closed vs unpriced
SELECT * FROM v_ft_run_summary ORDER BY agent_id;

-- changelog, newest first
SELECT changed_at, provider_model, summary FROM bt_changelog ORDER BY changed_at DESC;
```

## Commands

```bash
python db/seed_filings.py     # rebuild both DBs from the seed and export docs/agents.json
python db/check_filings.py    # validate; exit 1 on a gap
```

The site snapshot is `docs/agents.json`; the human view is `docs/agents.html`.
