#!/usr/bin/env python3
"""The shared-module authority guard: one canon, one copy, a red test on drift.

What went wrong (2026-12-08): ``ci_anchor_gate.py`` was maintained twice - FTE
``tools/`` and this repo's ``PLAN/tools/`` - with nothing comparing them. The
review copy kept the superseded PC-09 canon (11.9 LAGS) after the correction
(10.7 BEATS), and because ``tests/test_class_benchmark_regeneration.py`` called
``sys.path.insert(0, ...)`` twice, the stale copy sat first and was the one that
ran. The gate then rejected the correct hub and passed the very regression it
exists to catch.

These pins make that shape impossible to repeat silently:

  * the anchor canon has ONE home in this repo (``tools/ci_anchor_gate.py``, a
    byte-for-byte vendored copy of FTE's file), pinned by sha256 in
    ``tools/shared_modules_authority.json``;
  * the live ``CANONICAL`` table must equal the table pinned in the manifest, so
    editing the gate without re-pinning - or re-pinning to a stale value - fails;
  * the gate must accept the published hub and reject a PC-09 revert;
  * ``PLAN/tools/ci_anchor_gate.py`` is a shim with no canon, and importing the
    name with the preferred/fallback path order resolves to ``tools/``;
  * the inventory names the authority for every module shared with FTE and pins
    both digests when the copies are legitimately forked.

Runs under pytest and with the stdlib alone (``python tests/test_shared_module_authority.py``),
because a gate that depends on an earlier CI step to import pytest can silently
become a no-op.
"""

import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST_PATH = os.path.join(ROOT, "tools", "shared_modules_authority.json")
AUTHORITY_PATH = os.path.join(ROOT, "tools", "ci_anchor_gate.py")
SHIM_PATH = os.path.join(ROOT, "PLAN", "tools", "ci_anchor_gate.py")
CLASS_BENCHMARK_TEST = os.path.join(ROOT, "tests", "test_class_benchmark_regeneration.py")
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")

sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_shared_module_authority as CHECK  # noqa: E402


def manifest():
    return CHECK.load_manifest(MANIFEST_PATH)


def gate_module():
    spec = importlib.util.spec_from_file_location("_guard_authority_gate", AUTHORITY_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_hub():
    with open(HUB, encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- pins


def test_every_shared_module_names_its_authority_and_guard():
    mods = manifest()["modules"]
    assert mods, "the shared-module inventory is empty"
    for entry in mods:
        assert entry.get("authority"), entry
        assert entry.get("relationship") in ("vendored", "forked", "forked-superset"), entry
        assert entry.get("guard"), entry
        assert entry.get("note"), entry


def test_vendored_copy_matches_its_pin():
    """Offline pin check: every module, and vendored copies equal on both sides."""
    problems = CHECK.local_checks(manifest())
    assert problems == [], problems


def test_forked_copies_are_pinned_on_both_sides():
    for entry in manifest()["modules"]:
        if entry["relationship"].startswith("forked"):
            assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256_review"] or "")
            assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256_upstream_at_pin"] or "")
            assert entry["sha256_review"] != entry["sha256_upstream_at_pin"], (
                "%s is declared forked but its bytes are identical; declare it vendored"
                % entry["review_path"])


# --------------------------------------------------------------------------- canon


def test_anchor_table_equals_the_authority():
    gate = gate_module()
    pinned = manifest()["anchor_canon"]
    assert CHECK.canon_table(gate) == pinned["anchors"]
    assert gate.AUTHORITY_CHANGED == pinned["authority_changed"]
    assert float(gate.TOLERANCE) == float(pinned["tolerance_pp"])


def test_a_drifted_pin_is_visible_to_the_guard():
    """The guard bites: a manifest that still says 11.9 LAGS must be reported."""
    gate = gate_module()
    stale = json.loads(json.dumps(manifest()))
    stale["anchor_canon"]["anchors"]["PC-09"] = {"bench": 11.9, "verdict": "LAGS_BENCHMARK"}
    problems = CHECK.anchor_table_drift(gate, stale)
    assert any("PC-09" in p for p in problems), problems


def test_no_second_anchor_table_in_production_code():
    findings = CHECK.duplicate_canon_tables(AUTHORITY_PATH)
    assert findings == [], findings


def test_gate_accepts_the_published_hub():
    assert gate_module().check_anchors(load_hub()) == []


def test_gate_bites_when_pc09_reverts_to_the_spy_proxy():
    hub = load_hub()
    row = next(s for s in hub["strategies"] if s["id"] == "PC-09")
    row["benchmark"] = dict(row["benchmark"], bench_ann_pct=11.9, verdict="LAGS_BENCHMARK",
                            bench_series="SPY", benchmark="SPY buy-and-hold")
    failures = gate_module().check_anchors(hub)
    assert [f["anchor"] for f in failures] == ["PC-09"], failures
    assert failures[0]["status"] == "MISMATCH"


# --------------------------------------------------------------------------- shim


def test_plan_shim_carries_no_canon():
    """The old location must not hold a second table a future editor can 'fix'."""
    source = open(SHIM_PATH, encoding="utf-8", errors="replace").read()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            for target in node.targets:
                assert not (isinstance(target, ast.Name) and target.id == "CANONICAL"), (
                    "PLAN/tools/ci_anchor_gate.py holds its own CANONICAL table again")
    for literal in ("9.4", "10.7", "11.9", "8.6", "9.0", "-0.1"):
        assert literal not in source, "the shim hardcodes the anchor value %s" % literal


def _run_cli(script, *args):
    proc = subprocess.run([sys.executable, script] + list(args),
                          capture_output=True, text=True, cwd=ROOT,
                          env={k: v for k, v in os.environ.items()
                               if k not in ("PYTHONPATH", "PYTHONHOME")})
    return proc.returncode, proc.stdout, proc.stderr


def test_plan_shim_prints_the_same_canon_as_the_authority():
    rc1, out1, err1 = _run_cli(os.path.relpath(AUTHORITY_PATH, ROOT), "--print-canon")
    rc2, out2, err2 = _run_cli(os.path.relpath(SHIM_PATH, ROOT), "--print-canon")
    assert rc1 == 0, err1
    assert rc2 == 0, err2
    assert json.loads(out1) == json.loads(out2)
    doc = json.loads(out2)
    assert doc["anchors"]["PC-09"] == {"bench": 9.4, "verdict": "BEATS_BENCHMARK"}


# --------------------------------------------------------------------------- sys.path


def _import_with_path(preferred, fallback, use_append_fallback):
    """Import a probe module with one of the two path orders; return its marker."""
    saved_path = list(sys.path)
    saved_modules = {k: sys.modules.pop(k) for k in list(sys.modules) if k == "order_probe"}
    try:
        sys.path.insert(0, preferred)
        if use_append_fallback:
            sys.path.append(fallback)          # the fixed order
        else:
            sys.path.insert(0, fallback)       # the old, broken order
        spec = importlib.util.find_spec("order_probe")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.MARKER, module.__file__
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("order_probe", None)
        sys.modules.update(saved_modules)


def test_preferred_tools_path_wins_over_the_plan_fallback():
    """Two insert(0, ...) calls invert the intent; append+insert does not."""
    tmp = tempfile.mkdtemp(prefix="shared-order-")
    try:
        preferred = os.path.join(tmp, "tools")
        fallback = os.path.join(tmp, "PLAN", "tools")
        os.makedirs(preferred)
        os.makedirs(fallback)
        for directory, marker in ((preferred, "preferred"), (fallback, "fallback")):
            with open(os.path.join(directory, "order_probe.py"), "w", encoding="utf-8") as fh:
                fh.write("MARKER = %r\n" % marker)

        broken_marker, _ = _import_with_path(preferred, fallback, use_append_fallback=False)
        fixed_marker, fixed_file = _import_with_path(preferred, fallback, use_append_fallback=True)

        assert broken_marker == "fallback", (
            "the regression shape no longer reproduces; update this proof")
        assert fixed_marker == "preferred", fixed_file
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_class_benchmark_test_sets_the_preferred_order():
    """The class-benchmark test must insert tools/ and APPEND PLAN/tools."""
    source = open(CLASS_BENCHMARK_TEST, encoding="utf-8").read()
    inserts = re.findall(r"sys\.path\.insert\(0,\s*os\.path\.join\(ROOT,\s*([^)]*)\)\)", source)
    appends = re.findall(r"sys\.path\.append\(os\.path\.join\(ROOT,\s*([^)]*)\)\)", source)
    assert '"tools"' in inserts, ("tools/ must be insert(0, ...) (the preferred copy): %r" % inserts)
    assert '"PLAN", "tools"' in appends, ("PLAN/tools must be append(...) (fallback only): %r" % appends)
    assert not any("PLAN" in i for i in inserts), (
        "PLAN/tools is inserted first again, so a future tools/ci_anchor_gate.py would be shadowed")


# --------------------------------------------------------------------------- sweep


def test_inventory_covers_every_module_shared_with_upstream():
    """The sweep that found the anchor gate, runnable offline when FTE is beside us."""
    upstream = os.environ.get("SHARED_MODULE_UPSTREAM")
    if not upstream:
        for candidate in (os.path.join(os.path.dirname(ROOT), "findtorontoevents_antigravity.ca"),
                          os.path.join(os.path.dirname(ROOT), "ft-fullsite-spec")):
            if os.path.isdir(os.path.join(candidate, "tools")):
                upstream = candidate
                break
    if not upstream or not os.path.isdir(os.path.join(upstream, "tools")):
        print("skip: no FTE checkout (set SHARED_MODULE_UPSTREAM)")
        return "skip"
    problems = CHECK.upstream_checks(manifest(), upstream)
    assert problems == [], problems


if __name__ == "__main__":
    failures = 0
    for name in sorted(n for n in list(globals()) if n.startswith("test_")):
        fn = globals()[name]
        try:
            outcome = fn()
            if outcome == "skip":
                print("skip", name)
            else:
                print("ok  ", name)
        except Exception:  # noqa: BLE001 - the runner prints and counts
            failures += 1
            import traceback
            print("FAIL", name)
            traceback.print_exc()
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)
