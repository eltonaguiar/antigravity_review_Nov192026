"""Regression pins for the class benchmark restore (PC-09 10.7 BEATS on IWC).

The defect: the review hub was regenerated without the class panels, so PENNY
rows were benchmarked against a 10-year SPY proxy. PC-09 published 11.9 LAGS on
the page while the hub of record said 10.7 BEATS against IWC. These tests pin
every layer that let the contradiction publish: the panels, the artifact, the
anchor gate, the page, and the fail-to-UNKNOWN path when the class baseline is
absent.
"""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "PLAN", "tools"))

import regen_class_benchmarks as REGEN  # noqa: E402
import ci_anchor_gate as GATE  # noqa: E402
import remint_hub_clusters as REMINT  # noqa: E402

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
PAGE = os.path.join(ROOT, "docs", "strategies.html")


def load_hub():
    with open(HUB, encoding="utf-8") as fh:
        return json.load(fh)


def test_panels_and_readme_ship_with_the_hub():
    classes, _ = REGEN.class_map()
    for cls, (_series, _label, panel) in classes.items():
        assert panel, cls
        assert os.path.exists(os.path.join(REGEN.PANEL_DIR, panel)), (cls, panel)
    assert os.path.exists(os.path.join(REGEN.PANEL_DIR, "README.md"))


def test_every_stored_benchmark_recomputes_from_the_committed_panels():
    errors, summary = REGEN.artifact_check(load_hub())
    assert errors == [], errors
    assert summary["block_present"] is True
    assert summary["benchmarked_rows"] > 200


def test_pc09_is_iwc_10_7_beats():
    rows = {s["id"]: s for s in load_hub()["strategies"]}
    b = rows["PC-09"]["benchmark"]
    assert b["bench_series"] == "IWC"
    assert b["bench_ann_pct"] == 10.7
    assert b["verdict"] == "BEATS_BENCHMARK"
    assert b["strat_ann_pct"] >= b["bench_ann_pct"]


def test_anchor_gate_passes_on_the_published_hub():
    assert GATE.check_anchors(load_hub()) == []


def test_anchor_gate_bites_when_pc09_goes_back_to_the_spy_proxy():
    hub = load_hub()
    row = next(s for s in hub["strategies"] if s["id"] == "PC-09")
    row["benchmark"] = dict(row["benchmark"], bench_ann_pct=11.9,
                            verdict="LAGS_BENCHMARK", bench_series="SPY",
                            benchmark="SPY buy-and-hold")
    failures = GATE.check_anchors(hub)
    assert [f["anchor"] for f in failures] == ["PC-09"]
    assert failures[0]["status"] == "MISMATCH"


def test_missing_class_benchmarks_publishes_unknown_not_a_number(tmp_path):
    hub = load_hub()
    hub.pop("class_benchmarks", None)
    scratch = tmp_path / "hub.json"
    scratch.write_text(json.dumps(hub), encoding="utf-8")
    errors, summary = REGEN.artifact_check(json.loads(scratch.read_text(encoding="utf-8")))
    assert summary["block_present"] is False
    assert any("UNKNOWN" in e for e in errors)
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "regen_class_benchmarks.py"),
                           "--hub", str(scratch), "--artifact-check"],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 1
    assert "class baseline: UNKNOWN" in proc.stdout


def test_page_publishes_the_panel_baselines_and_no_proxy_string():
    text = open(PAGE, encoding="utf-8", errors="replace").read()
    assert "SPY used" not in text
    # One visible chip per OPTIONS row (8 rows); the payload carries the same
    # phrase once more per row, which is why the raw substring count is 16.
    assert text.count("no class benchmark - verdict suppressed") == 8
    rows = REMINT._rows_by_id(text)
    pc09 = rows["PC-09"]
    assert "IWC micro-cap buy-and-hold" in pc09
    assert "beats IWC micro-cap" in pc09
