#!/usr/bin/env python3
"""Anchor-parity guard for strategies_hub.json.

Verifies that the deployed hub's benchmark stamps match what FTE's FIXED
generator produces for the four anchor rows. Exits non-zero (fails CI) when the
hub carries stale/deflated stamps (the A6 regression signature).

Why anchor rows: HERMES-N07 / PC-09 / BOND_TLT_TREND / ETF-SWEEP-1 have long,
stable trade windows. A benchmark that silently falls back to a truncated SPY
series deflates them and flips verdicts. That is exactly what shipped on
2026-12-08: PC-09 read 11.9 LAGS against a 10-year SPY proxy while the hub of
record read 10.7 BEATS against IWC.

The panels ship with the hub (docs/strategy_hub/class_benchmarks/), so this
guard seeds the generator's series cache from those committed copies. It never
needs data/cache and never tolerates a substituted series: a missing panel is a
failure, not a fallback.

Usage:
    python3 PLAN/tools/verify_anchor_parity.py [path_to_strategies_hub.json]
       (default: docs/strategies_hub.json in the review repo CWD)

Requires an FTE checkout (FTE_REPO env or --fte-repo) carrying the fixed
tools/strategy_hub.py on origin/main; the class panels come from THIS repo.
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

def _canon():
    """The four expected stamps, imported from the ONE canon.

    This file used to hold a second EXPECTED table. It was correct on
    2026-12-08 only because someone edited it in the same change as the gate;
    a table with no comparison is the defect that let the PLAN copy of the gate
    keep the superseded stamp for a day. The authority is
    tools/ci_anchor_gate.py (vendored from FTE); this tool only recomputes and
    compares against it.
    """
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(root, "tools", "ci_anchor_gate.py")
    spec = importlib.util.spec_from_file_location("_anchor_canon_authority", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {aid: (float(spec_["bench"]), spec_["verdict"])
            for aid, spec_ in module.CANONICAL.items()}


EXPECTED = _canon()

FTE_REPO = os.environ.get("FTE_REPO") or r"C:\Users\zerou\fte_repo"
GIT = r"C:\Program Files\Git\cmd\git.exe"


def load_fixed_generator(fte_repo):
    """Import origin/main's fixed strategy_hub.py as a module.

    The generator resolves ROOT from ``__file__``, so it is staged inside the FTE
    repo tree (tools/) for any relative paths it reads. Class panels are not read
    from data/cache here: they are seeded from this repo's committed copies.
    """
    src = subprocess.run(
        [GIT, "show", "origin/main:tools/strategy_hub.py"],
        cwd=fte_repo, capture_output=True, text=True,
    ).stdout
    if not src:
        raise SystemExit("could not read origin/main:tools/strategy_hub.py from %s" % fte_repo)
    stage = os.path.join(fte_repo, "tools", "_verify_anchor_gen.py")
    with open(stage, "w", encoding="utf-8") as fh:
        fh.write(src)
    # The pinned generator loads tools/class_benchmarks.json (the one class map).
    # A checkout whose worktree predates that file would otherwise fail at import,
    # so stage origin/main's copy beside it.
    cb = subprocess.run(
        [GIT, "show", "origin/main:tools/class_benchmarks.json"],
        cwd=fte_repo, capture_output=True, text=True,
    ).stdout
    if cb:
        with open(os.path.join(fte_repo, "tools", "class_benchmarks.json"),
                  "w", encoding="utf-8") as fh:
            fh.write(cb)
    sys.path.insert(0, fte_repo)
    sys.path.insert(0, os.path.join(fte_repo, "tools"))
    spec = importlib.util.spec_from_file_location("_verify_anchor_gen", stage)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, stage


def seed_panels(mod, panel_dir):
    mod.CLASS_PANEL_DIR = panel_dir
    missing = []
    for cls, (sym, _label) in mod.CLASS_BENCH.items():
        series = mod._published_panel_series(sym)
        if not series:
            missing.append("%s -> %s" % (cls, sym))
            continue
        mod._SERIES[sym] = series
        mod._SERIES_SRC[sym] = os.path.join(panel_dir, mod.CLASS_PANELS.get(sym, ""))
    if missing:
        raise SystemExit("class panels missing from %s: %s" % (panel_dir, ", ".join(missing)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hub", nargs="?", default="docs/strategies_hub.json")
    ap.add_argument("--fte-repo", default=FTE_REPO)
    a = ap.parse_args()

    hub = json.load(open(a.hub, encoding="utf-8"))
    rows = {s.get("id"): s for s in hub.get("strategies", [])}
    root = os.path.dirname(os.path.dirname(os.path.abspath(a.hub)))
    panel_dir = os.path.join(root, "docs", "strategy_hub", "class_benchmarks")

    mod, tmp_path = load_fixed_generator(a.fte_repo)
    try:
        seed_panels(mod, panel_dir)
        failures = []
        for aid, (exp_bench, exp_verdict) in EXPECTED.items():
            s = rows.get(aid)
            if not s:
                failures.append((aid, "MISSING ROW", ""))
                continue
            live = mod.benchmark_vs_spy(s) or {}
            bench = live.get("bench_ann_pct")
            verdict = live.get("verdict")
            stored = (s.get("benchmark") or {}).get("bench_ann_pct")
            stored_v = (s.get("benchmark") or {}).get("verdict")
            ok_bench = bench is not None and stored is not None and abs(stored - bench) <= 0.15
            if not ok_bench or stored_v != verdict or verdict != exp_verdict:
                failures.append((aid, "stored %r %s / canonical %r %s / expected %r %s"
                                 % (stored, stored_v, bench, verdict, exp_bench, exp_verdict), ""))
    finally:
        os.unlink(tmp_path)

    if failures:
        print("ANCHOR PARITY FAIL:")
        for aid, detail, _ in failures:
            print("  %s: %s" % (aid, detail))
        sys.exit(1)
    print("ANCHOR PARITY PASS: all 4 anchors match fixed-generator recompute "
          "(panels from %s)." % panel_dir)
    sys.exit(0)


if __name__ == "__main__":
    main()
