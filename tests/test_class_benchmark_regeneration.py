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
import pathlib
import subprocess
import sys
import tempfile
import traceback

# No third-party imports here on purpose. When a84cb76 landed, .github/workflows/
# gates.yml ran this file with the runner's stock Python and had no pip step, so
# `import pytest` killed the step with ModuleNotFoundError before a single pin ran
# and every later gate in the job was skipped. CI now installs pytest (210ccc5),
# but the __main__ runner below keeps the pins executable with the stdlib alone -
# the gate must not depend on a step earlier in the same job to be able to fail.

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Preferred: the vendored FTE authority at tools/. Fallback: the deprecated
# PLAN/tools shim. Two insert(0, ...) calls put the LAST inserted first, which is
# how the stale PLAN copy shadowed tools/ and inverted the anchor gate. Append
# the fallback so a future tools/ci_anchor_gate.py can never be shadowed again.
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(ROOT, "PLAN", "tools"))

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


def test_pc09_is_iwc_price_only_9_4_beats():
    # AUTHORITY_CHANGED 2026-12-09: the IWC panel is PRICE-ONLY, so the anchor is
    # 9.4 BEATS (the dividend-adjusted panel read 10.7). fte 4ff59832ed06 moved it;
    # this test pins the review mirror to the same number.
    rows = {s["id"]: s for s in load_hub()["strategies"]}
    b = rows["PC-09"]["benchmark"]
    assert b["bench_series"] == "IWC"
    assert b["bench_ann_pct"] == 9.4
    assert b["excess_ann_pct"] == 1.8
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

def test_panel_file_never_escapes_the_repository():
    """A published panel_file must be a path a reader can open from the repo.

    The restore wrote os.path.relpath(src, ROOT) from the BUILDING checkout, so every
    class published "../wt-review-.../docs/strategy_hub/class_benchmarks/..." while the
    bytes were the committed panels. The artifact gate now refuses that shape, and the
    normalizer maps it back to published_panel.
    """
    hub = load_hub()
    block = hub["class_benchmarks"]
    for cls, rec in block.items():
        pf = rec.get("panel_file")
        if pf is None:
            continue  # OPTIONS has no series
        assert not os.path.isabs(pf), (cls, pf)
        assert not pf.replace("\\", "/").startswith(".."), (cls, pf)
        assert pf.replace("\\", "/") == rec["published_panel"].replace("\\", "/")


def test_artifact_check_bites_on_an_escaping_panel_file():
    hub = load_hub()
    rec = hub["class_benchmarks"]["PENNY"]
    original = rec["panel_file"]
    try:
        rec["panel_file"] = "../wt-review-t_deadbeef/docs/strategy_hub/class_benchmarks/IWC_1d.csv"
        errors, _ = REGEN.artifact_check(hub)
        assert any("escapes the repository" in e for e in errors), errors
        fixed = REGEN.normalize_panel_files(hub)
        assert "PENNY" in fixed
        assert rec["panel_file"] == rec["published_panel"]
        assert rec.get("loaded_panel_basename") == "IWC_1d.csv"
    finally:
        rec["panel_file"] = original
        rec.pop("loaded_panel_basename", None)
        hub.pop("panel_file_normalized", None)


def test_flip_audit_reproduces_the_restore_claim_within_one_row():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import class_benchmark_flip_audit as FLIP
    fresh = FLIP.audit(load_hub())
    rep = fresh["reproduced"]
    assert rep["flips_vs_10y_spy_proxy"] > 0
    assert rep["options_verdicts_suppressed"] == 8
    # The commit said 46; the reconstruction is 47 under this cutoff and the
    # difference must stay a boundary (cutoff-bar) difference, never a bigger gap.
    assert abs(rep["sum"] - fresh["claim"]["claimed_flips"]) <= 1, rep
    assert rep["flips_vs_full_spy"] < rep["flips_vs_10y_spy_proxy"]

if __name__ == "__main__":
    # Run the pins without pytest, so the CI step that invokes this file is not
    # a no-op (or an ImportError). A tmp_path argument is supplied from tempfile.
    failures = 0
    for name in sorted(n for n in globals() if n.startswith("test_")):
        fn = globals()[name]
        kwargs = {}
        if "tmp_path" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
            kwargs["tmp_path"] = pathlib.Path(tempfile.mkdtemp(prefix="cb-regression-"))
        try:
            fn(**kwargs)
            print("ok  ", name)
        except Exception:  # noqa: BLE001 - a runner prints and counts
            failures += 1
            print("FAIL", name)
            traceback.print_exc()
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)
