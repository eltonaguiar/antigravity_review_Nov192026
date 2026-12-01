-- ejaguiar1_stocks — forward / paper-trading system of record
-- Naming: ft_<entity>; mirrors ejaguiar1_backtests (bt_*) with the same agent/class/pick columns
-- plus the forward-only fields: entry_at, entry_price, exit_at, exit_price, marks, outcomes.
-- A backtest pick is a claim; an ft_paper_trade is an observation with a timestamp and a price.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ft_agents (
  agent_id        TEXT PRIMARY KEY,
  display_name    TEXT NOT NULL,
  provider        TEXT NOT NULL,
  model           TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('FILED','PARTIAL','NOT_FILED')),
  first_filed_at  TEXT,
  last_updated_at TEXT,
  notes           TEXT
);

CREATE TABLE IF NOT EXISTS ft_asset_classes (
  class_key  TEXT PRIMARY KEY,
  class_name TEXT NOT NULL,
  category   TEXT
);

CREATE TABLE IF NOT EXISTS ft_paper_runs (
  run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id        TEXT NOT NULL REFERENCES ft_agents(agent_id),
  run_key         TEXT NOT NULL,
  strategy_name   TEXT NOT NULL,
  class_key       TEXT NOT NULL REFERENCES ft_asset_classes(class_key),
  started_at      TEXT,
  status          TEXT NOT NULL CHECK (status IN ('PLANNED','RUNNING','STALLED','COMPLETE')),
  initial_capital REAL NOT NULL DEFAULT 0,
  notes           TEXT,
  UNIQUE (agent_id, run_key)
);

CREATE TABLE IF NOT EXISTS ft_paper_trades (
  trade_id        INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL REFERENCES ft_paper_runs(run_id),
  agent_id        TEXT NOT NULL REFERENCES ft_agents(agent_id),
  class_key       TEXT NOT NULL REFERENCES ft_asset_classes(class_key),
  pick_name       TEXT NOT NULL,
  instrument      TEXT,
  direction       TEXT,
  entry_at        TEXT,
  entry_price     REAL,
  size            REAL,
  take_profit     REAL,
  stop_loss       REAL,
  exit_at         TEXT,
  exit_price      REAL,
  pnl             REAL,
  status          TEXT NOT NULL CHECK (status IN ('OPEN','CLOSED','VOID','UNPRICED')),
  prediction_note TEXT,
  created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ft_marks (
  mark_id       INTEGER PRIMARY KEY AUTOINCREMENT,
  trade_id      INTEGER NOT NULL REFERENCES ft_paper_trades(trade_id),
  marked_at     TEXT NOT NULL,
  price         REAL,
  unrealized_pnl REAL
);

CREATE TABLE IF NOT EXISTS ft_outcomes (
  outcome_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  trade_id     INTEGER NOT NULL UNIQUE REFERENCES ft_paper_trades(trade_id),
  resolved_at  TEXT NOT NULL,
  outcome      TEXT NOT NULL,
  realized_pnl REAL,
  hit          INTEGER,
  notes        TEXT
);

CREATE TABLE IF NOT EXISTS ft_followups (
  followup_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id         TEXT NOT NULL REFERENCES ft_agents(agent_id),
  sent_at          TEXT,
  channel          TEXT,
  question         TEXT NOT NULL,
  response_at      TEXT,
  response_summary TEXT,
  status           TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','answered','no_response'))
);

CREATE TABLE IF NOT EXISTS ft_changelog (
  change_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  changed_at     TEXT NOT NULL,
  agent_id       TEXT REFERENCES ft_agents(agent_id),
  provider_model TEXT NOT NULL,
  summary        TEXT NOT NULL,
  evidence_path  TEXT
);

CREATE TABLE IF NOT EXISTS ft_artifacts (
  artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id    TEXT REFERENCES ft_agents(agent_id),
  run_id      INTEGER REFERENCES ft_paper_runs(run_id),
  kind        TEXT,
  path        TEXT NOT NULL,
  sha256      TEXT,
  recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ft_trades_run ON ft_paper_trades(run_id);
CREATE INDEX IF NOT EXISTS idx_ft_trades_agent ON ft_paper_trades(agent_id);
CREATE INDEX IF NOT EXISTS idx_ft_marks_trade ON ft_marks(trade_id);

CREATE VIEW IF NOT EXISTS v_ft_copilot_trades AS
  SELECT t.*, r.run_key, r.strategy_name FROM ft_paper_trades t
  JOIN ft_paper_runs r ON r.run_id = t.run_id WHERE t.agent_id = 'copilot';
CREATE VIEW IF NOT EXISTS v_ft_kilo_trades AS
  SELECT t.*, r.run_key, r.strategy_name FROM ft_paper_trades t
  JOIN ft_paper_runs r ON r.run_id = t.run_id WHERE t.agent_id = 'kilo';
CREATE VIEW IF NOT EXISTS v_ft_zoo_trades AS
  SELECT t.*, r.run_key, r.strategy_name FROM ft_paper_trades t
  JOIN ft_paper_runs r ON r.run_id = t.run_id WHERE t.agent_id = 'zoo';
CREATE VIEW IF NOT EXISTS v_ft_antigravity_trades AS
  SELECT t.*, r.run_key, r.strategy_name FROM ft_paper_trades t
  JOIN ft_paper_runs r ON r.run_id = t.run_id WHERE t.agent_id = 'antigravity';
CREATE VIEW IF NOT EXISTS v_ft_buffy_trades AS
  SELECT t.*, r.run_key, r.strategy_name FROM ft_paper_trades t
  JOIN ft_paper_runs r ON r.run_id = t.run_id WHERE t.agent_id = 'buffy';

CREATE VIEW IF NOT EXISTS v_ft_run_summary AS
  SELECT r.agent_id, r.run_key, r.strategy_name, r.class_key, r.status,
         COUNT(t.trade_id) AS n_trades,
         SUM(CASE WHEN t.status = 'CLOSED' THEN 1 ELSE 0 END) AS n_closed,
         SUM(CASE WHEN t.status = 'OPEN' THEN 1 ELSE 0 END) AS n_open,
         SUM(CASE WHEN t.status = 'UNPRICED' THEN 1 ELSE 0 END) AS n_unpriced,
         ROUND(SUM(COALESCE(t.pnl,0)), 4) AS realized_pnl
  FROM ft_paper_runs r LEFT JOIN ft_paper_trades t ON t.run_id = r.run_id
  GROUP BY r.run_id;
