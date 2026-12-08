"""Guards for the DSR trial-denominator decision (docs/DSR_TRIAL_DENOMINATOR_DECISION.md).

The defect this catches: docs/evidence_dedupe__e7b2.json was a stale 536-row snapshot
while the registry held 790 rows, so tools/gate_dsr_pbo.resolve_trials silently fell
back to the 790 registry rows and the evidence-based N=110 never reached the report.
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import evidence_dedupe__e7b2 as dedupe  # noqa: E402
import gate_dsr_pbo as gate  # noqa: E402


def load(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def test_committed_dedupe_snapshot_matches_the_registry():
    art = load("docs/evidence_dedupe__e7b2.json")
    rows = dedupe.load_rows(str(REPO / "docs" / "trial_registry.jsonl"))
    computed = dedupe.analyse(rows)
    assert computed["chain_valid"], computed["chain_problem"]
    for key in ("n_rows", "n_distinct_family_params", "n_distinct_family_params_round",
                "collapse_ratio", "multiplicity_factor", "last_hash"):
        assert art[key] == computed[key], key


def test_decision_text_is_derived_from_the_counts():
    art = load("docs/evidence_dedupe__e7b2.json")
    text = art["dsr_gate_decision"]
    assert "(110)" in text
    assert str(art["n_distinct_family_params"]) in text
    assert str(art["n_rows"]) in text
    assert str(art["n_distinct_family_params_round"]) in text
    # the stale hardcoded snapshot size must not survive a registry append
    assert "536" not in text


def test_gate_resolves_110_from_the_artifact_not_790():
    art = load("docs/evidence_dedupe__e7b2.json")
    hub = load("docs/strategies_hub.json")
    n, source = gate.resolve_trials(hub, None)
    assert n == art["n_distinct_family_params"] == 110
    assert "evidence_dedupe" in source
    assert n != art["n_rows"]


def test_committed_gate_report_is_the_no_override_run():
    art = load("docs/evidence_dedupe__e7b2.json")
    report = load("docs/dsr_pbo_gate_report.json")
    assert report["n_trials"] == art["n_distinct_family_params"]
    assert "evidence_dedupe" in report["n_source"]


def test_gate_basis_is_row_variance_at_both_counts():
    dsr = load("docs/dsr_sensitivity.json")
    basis = dsr["gate_basis"]
    assert basis["field"] == "rows_row_basis"
    assert basis["construction"] == "row-variance"
    assert basis["trial_counts"] == [110, 296]


def test_stale_snapshot_falls_back_with_a_warning(tmp_path, monkeypatch, capsys):
    art = load("docs/evidence_dedupe__e7b2.json")
    summary = load("docs/trial_registry_summary.json")
    registry = (REPO / "docs" / "trial_registry.jsonl").read_text(encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    stale = dict(art, n_rows=art["n_rows"] - 1)
    (docs / "evidence_dedupe__e7b2.json").write_text(json.dumps(stale), encoding="utf-8")
    (docs / "trial_registry_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (docs / "trial_registry.jsonl").write_text(registry, encoding="utf-8")
    monkeypatch.setattr(gate, "REPO", tmp_path)
    n, source = gate.resolve_trials({}, None)
    assert n == summary["n_enumerated"]
    assert "n_enumerated" in source
    assert "stale" in capsys.readouterr().out
