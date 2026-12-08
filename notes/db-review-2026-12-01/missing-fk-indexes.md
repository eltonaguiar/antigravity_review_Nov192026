# DB review finding — missing indexes on FK join columns

issue: foreign-key columns lack supporting indexes
severity: low
database.table: ejaguiar1_backtests.bt_picks (exercise_id), ejaguiar1_backtests.bt_proof (exercise_id); also bt_artifacts.agent_id/exercise_id, bt_changelog.agent_id, bt_exercises.agent_id, bt_followups.agent_id, bt_methodology.exercise_id
evidence: `PRAGMA index_list('bt_picks');` returns only idx_bt_picks_agent / idx_bt_picks_class — no index on exercise_id. `PRAGMA foreign_key_list('bt_picks');` confirms bt_picks.exercise_id -> bt_exercises.exercise_id. README proof query joins bt_proof on agent_id+method without an index on bt_proof.exercise_id/agent_id.
owner: db-review
safe fix: `CREATE INDEX idx_bt_picks_exercise ON bt_picks(exercise_id);` and `CREATE INDEX idx_bt_proof_exercise ON bt_proof(exercise_id);` — read-only, reversible.
