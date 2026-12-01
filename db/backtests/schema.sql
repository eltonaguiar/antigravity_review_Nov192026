-- ejaguiar1_backtests — backtesting system of record
-- Naming: bt_<entity>; timestamps *_at (ISO-8601 UTC); stable slugs *_key; repo-relative *_path.
-- Mirrors ejaguiar1_stocks (ft_*) with the same agent/class/pick columns where comparable.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS bt_agents (
  agent_id        TEXT PRIMARY KEY,
  display_name    TEXT NOT NULL,
  provider        TEXT NOT NULL,
  model           TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('FILED','PARTIAL','NOT_FILED')),
  first_filed_at  TEXT,
  last_updated_at TEXT,
  dossier_path    TEXT,
  notes           TEXT
);

CREATE TABLE IF NOT EXISTS bt_exercises (
  exercise_id  INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id     TEXT NOT NULL REFERENCES bt_agents(agent_id),
  exercise_key TEXT NOT NULL,
  title        TEXT NOT NULL,
  started_at   TEXT,
  finished_at  TEXT,
  repo_sha     TEXT,
  status       TEXT NOT NULL CHECK (status IN ('COMPLETE','PARTIAL','STALLED','NOT_FILED')),
  summary      TEXT,
  UNIQUE (agent_id, exercise_key)
);

CREATE TABLE IF NOT EXISTS bt_asset_classes (
  class_key  TEXT PRIMARY KEY,
  class_name TEXT NOT NULL,
  category   TEXT
);

CREATE TABLE IF NOT EXISTS bt_methodology (
  methodology_id INTEGER PRIMARY KEY AUTOINCREMENT,
  exercise_id    INTEGER NOT NULL REFERENCES bt_exercises(exercise_id),
  step_no        INTEGER NOT NULL,
  description    TEXT NOT NULL,
  tool_path      TEXT,
  evidence_path  TEXT,
  UNIQUE (exercise_id, step_no)
);

CREATE TABLE IF NOT EXISTS bt_picks (
  pick_id         INTEGER PRIMARY KEY AUTOINCREMENT,
  exercise_id     INTEGER NOT NULL REFERENCES bt_exercises(exercise_id),
  agent_id        TEXT NOT NULL REFERENCES bt_agents(agent_id),
  class_key       TEXT NOT NULL REFERENCES bt_asset_classes(class_key),
  rank_in_class   INTEGER,
  pick_name       TEXT NOT NULL,
  instrument      TEXT,
  direction       TEXT,
  verdict         TEXT NOT NULL,
  n               INTEGER,
  edge_value      REAL,
  edge_unit       TEXT,
  cost_bps        REAL,
  certainty_type  TEXT,
  certainty_value REAL,
  kill_rule       TEXT,
  evidence_path   TEXT,
  as_of_date      TEXT,
  created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bt_proof (
  proof_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  exercise_id   INTEGER NOT NULL REFERENCES bt_exercises(exercise_id),
  agent_id      TEXT NOT NULL REFERENCES bt_agents(agent_id),
  method        TEXT NOT NULL CHECK (method IN ('backtest','oos','monte_carlo','pbo','permutation')),
  status        TEXT NOT NULL CHECK (status IN ('done','partial','not_done')),
  detail        TEXT,
  artifact_path TEXT,
  n             INTEGER,
  created_at    TEXT NOT NULL,
  UNIQUE (exercise_id, method)
);

CREATE TABLE IF NOT EXISTS bt_followups (
  followup_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id         TEXT NOT NULL REFERENCES bt_agents(agent_id),
  sent_at          TEXT,
  channel          TEXT,
  question         TEXT NOT NULL,
  response_at      TEXT,
  response_summary TEXT,
  status           TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','answered','no_response'))
);

CREATE TABLE IF NOT EXISTS bt_changelog (
  change_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  changed_at     TEXT NOT NULL,
  agent_id       TEXT REFERENCES bt_agents(agent_id),
  provider_model TEXT NOT NULL,
  summary        TEXT NOT NULL,
  evidence_path  TEXT
);

CREATE TABLE IF NOT EXISTS bt_artifacts (
  artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id    TEXT REFERENCES bt_agents(agent_id),
  exercise_id INTEGER REFERENCES bt_exercises(exercise_id),
  kind        TEXT,
  path        TEXT NOT NULL,
  sha256      TEXT,
  recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bt_picks_agent ON bt_picks(agent_id);
CREATE INDEX IF NOT EXISTS idx_bt_picks_class ON bt_picks(class_key);
CREATE INDEX IF NOT EXISTS idx_bt_proof_agent ON bt_proof(agent_id);

CREATE VIEW IF NOT EXISTS v_bt_copilot_picks AS
  SELECT p.*, c.class_name, e.exercise_key FROM bt_picks p
  JOIN bt_asset_classes c ON c.class_key = p.class_key
  JOIN bt_exercises e ON e.exercise_id = p.exercise_id
  WHERE p.agent_id = 'copilot';
CREATE VIEW IF NOT EXISTS v_bt_kilo_picks AS
  SELECT p.*, c.class_name, e.exercise_key FROM bt_picks p
  JOIN bt_asset_classes c ON c.class_key = p.class_key
  JOIN bt_exercises e ON e.exercise_id = p.exercise_id
  WHERE p.agent_id = 'kilo';
CREATE VIEW IF NOT EXISTS v_bt_zoo_picks AS
  SELECT p.*, c.class_name, e.exercise_key FROM bt_picks p
  JOIN bt_asset_classes c ON c.class_key = p.class_key
  JOIN bt_exercises e ON e.exercise_id = p.exercise_id
  WHERE p.agent_id = 'zoo';
CREATE VIEW IF NOT EXISTS v_bt_antigravity_picks AS
  SELECT p.*, c.class_name, e.exercise_key FROM bt_picks p
  JOIN bt_asset_classes c ON c.class_key = p.class_key
  JOIN bt_exercises e ON e.exercise_id = p.exercise_id
  WHERE p.agent_id = 'antigravity';
CREATE VIEW IF NOT EXISTS v_bt_buffy_picks AS
  SELECT p.*, c.class_name, e.exercise_key FROM bt_picks p
  JOIN bt_asset_classes c ON c.class_key = p.class_key
  JOIN bt_exercises e ON e.exercise_id = p.exercise_id
  WHERE p.agent_id = 'buffy';

CREATE VIEW IF NOT EXISTS v_bt_agent_class_coverage AS
  SELECT a.agent_id, a.display_name, c.class_key, COUNT(p.pick_id) AS n_picks,
         MAX(p.verdict) AS verdict
  FROM bt_agents a CROSS JOIN bt_asset_classes c
  LEFT JOIN bt_picks p ON p.agent_id = a.agent_id AND p.class_key = c.class_key
  GROUP BY a.agent_id, c.class_key;
