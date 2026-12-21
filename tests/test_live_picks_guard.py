#!/usr/bin/env python3
"""Acceptance tests for the non-clobber guard (tools/check_picks_guard.py).

Each test exercises the real CLI/code path against a scratch copy of the repo's data
files, so a regression in the guard itself fails here:

  * the derived pipeline must not change one byte of the live tracker;
  * the artifact must be regenerable from the live file and must carry an as_of,
    with a stale as_of surfaced rather than silently accepted;
  * the reconciliation invariants (12 rows - 1 basket = 11 legs; SPY 1 instrument /
    3 legs / 27.273%; 9 instruments; 6 of 11 EXIT on a daily close) must reject a
    hand-revert to 12 positions or 3 SPY instruments.

    python tests/test_live_picks_guard.py     # prints PASS/FAIL per case, exit 1 on any fail
    python -m pytest tests/test_live_picks_guard.py -q
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import check_picks_guard as guard  # noqa: E402

PY = sys.executable
LIVE_REL = guard.SOURCE_REL
ART_REL = guard.ARTIFACT_REL


# ------------------------------------------------------------------ helpers
def sha(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def pinned_bytes() -> bytes:
    return guard.read_pinned(ROOT)


def read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
        fh.write("\n")


def make_tree(live_obj=None, art_obj=None, live_bytes=None, art_bytes=None):
    """A scratch repo root with the live file, artifact, pinned snapshot and tools."""
    base = tempfile.mkdtemp(prefix="picks-guard-test-")
    root = os.path.join(base, "repo")
    os.makedirs(os.path.join(root, "docs", "data"))
    os.makedirs(os.path.join(root, "tools"))
    lb = live_bytes if live_bytes is not None else (
        json.dumps(live_obj, indent=1).encode() if live_obj is not None
        else open(os.path.join(ROOT, LIVE_REL), "rb").read())
    ab = art_bytes if art_bytes is not None else (
        json.dumps(art_obj, indent=1).encode() if art_obj is not None
        else open(os.path.join(ROOT, ART_REL), "rb").read())
    with open(os.path.join(root, LIVE_REL), "wb") as fh:
        fh.write(lb)
    with open(os.path.join(root, ART_REL), "wb") as fh:
        fh.write(ab)
    with open(os.path.join(root, "docs", "data", "pinned_tracker.json"), "wb") as fh:
        fh.write(pinned_bytes())
    for name in os.listdir(os.path.join(ROOT, "tools")):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(ROOT, "tools", name),
                         os.path.join(root, "tools", name))
    return base, root


def cleanup(base: str) -> None:
    shutil.rmtree(base, ignore_errors=True)


def build_view(root: str, out: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PY, os.path.join(root, "tools", "build_live_picks_effective.py"),
         "--root", root, "--source", "live", "--out", out, "--quiet"],
        cwd=root, capture_output=True, text=True,
    )


def run_guard(root: str, artifact: str | None = None, **kwargs):
    return guard.run_guard(root, pinned_bytes(), artifact, **kwargs)


def failure_ids(rep) -> str:
    return " | ".join(rep.failures)


# ------------------------------------------------------------------ read-only guard
def test_guard_passes_on_current_tree():
    live = os.path.join(ROOT, LIVE_REL)
    before = sha(live)
    rep = guard.run_guard(ROOT, pinned_bytes())
    assert not rep.failures, failure_ids(rep)
    assert sha(live) == before, "the guard itself changed the live file"
    assert any(cid == "G3" and status == "PASS" for cid, status, _ in rep.rows)


def test_pipeline_leaves_live_bytes_identical():
    base, root = make_tree()
    try:
        live = os.path.join(root, LIVE_REL)
        before = sha(live)
        out = os.path.join(base, "eff.json")
        proc = build_view(root, out)
        assert proc.returncode == 0, proc.stderr
        assert sha(live) == before, "builder changed the live file"
        emitted = read_json(out)
        assert emitted["source_file_sha256"] == before
        rep = run_guard(root)
        assert not rep.failures, failure_ids(rep)
    finally:
        cleanup(base)


def test_mutating_pipeline_is_caught():
    base, root = make_tree()
    try:
        live = os.path.join(root, LIVE_REL)
        rep = guard.Report()
        guard.check_read_only(root, rep, mutate=lambda: open(live, "ab").write(b"\n"))
        g3 = [row for row in rep.rows if row[0] == "G3"]
        assert g3 and g3[0][1] == "FAIL", "a pipeline that writes the live file was not caught"
        assert "MUTATED THE LIVE FILE" in g3[0][2]
    finally:
        cleanup(base)


# ------------------------------------------------------------------ as_of / regeneration
def test_artifact_carries_a_parseable_as_of():
    """Whatever marks the shipped artifact is a view of (pinned or live), its
    source_as_of is the timestamp the page prints as the one basis, so it must be present
    and parseable."""
    art = read_json(os.path.join(ROOT, ART_REL))
    assert art.get("source_as_of"), "artifact carries no source_as_of"
    assert guard.parse_iso(art["source_as_of"]) is not None


def test_stale_as_of_is_surfaced_not_silently_accepted():
    """An artifact left on the pinned 18:56Z marks while the live file's as_of moves on
    is named with its age and the refresh command - it can never read as current. The
    live marks themselves stay on the pinned snapshot, so the artifact under test is still
    a faithful view of *something* and only its staleness is at issue."""
    pinned = pinned_bytes()
    live = json.loads(pinned)
    live["as_of_utc"] = "2026-12-10T19:00:00+00:00"  # marks unchanged -> pinned scope
    # The view as it stood before the live as_of advanced: a build of the pinned source,
    # which still carries the pinned as_of.
    stale_view = guard.load_builder(ROOT).build(
        ROOT, json.loads(pinned), pinned, {"ref": "working-tree"})
    base, root = make_tree(live_obj=live, art_obj=stale_view)
    try:
        rep = run_guard(root)
        assert rep.failures, "a 72h-stale artifact passed the default window"
        assert "STALE" in failure_ids(rep), failure_ids(rep)
        assert "build_live_picks_effective.py" in failure_ids(rep), "no remediation named"

        # The window is honoured rather than hard-coded: the same pair passes wide.
        rep = run_guard(root, max_staleness_h=24 * 10)
        assert not rep.failures, failure_ids(rep)
    finally:
        cleanup(base)


def test_future_marked_artifact_is_rejected():
    """An artifact whose source_as_of is ahead of the build clock is a clock error."""
    base, root = make_tree()
    try:
        live = read_json(os.path.join(root, LIVE_REL))
        live["as_of_utc"] = "2026-12-31T00:00:00+00:00"
        write_json(os.path.join(root, LIVE_REL), live)
        out = os.path.join(base, "eff.json")
        proc = build_view(root, out)
        assert proc.returncode == 0, proc.stderr
        rep = run_guard(root, artifact=out)
        assert rep.failures, "a view marked after it was built passed"
        assert any(cid == "A16" and status == "FAIL" for cid, status, _ in rep.rows)
    finally:
        cleanup(base)


def test_regenerates_from_updated_marks():
    """If the live file legitimately moves marks, a rebuild yields a fresh view."""
    base, root = make_tree()
    try:
        live_path = os.path.join(root, LIVE_REL)
        live = read_json(live_path)
        # A marks refresh that happens now: newer than the pinned 18:56Z, not in the future.
        now = guard.dt.datetime.now(guard.dt.timezone.utc).replace(microsecond=0)
        new_as_of = now - guard.dt.timedelta(minutes=5)
        live["as_of_utc"] = new_as_of.isoformat()
        for row in live["picks"]:
            entry, mark = row.get("entry_px"), row.get("mark_px")
            if isinstance(entry, (int, float)) and isinstance(mark, (int, float)):
                new_mark = round(mark * 0.99, 4)
                row["mark_px"] = new_mark
                row["pnl_pct"] = round((new_mark - entry) / entry * 100, 3)
        write_json(live_path, live)
        before = sha(live_path)

        out = os.path.join(base, "eff.json")
        proc = build_view(root, out)
        assert proc.returncode == 0, proc.stderr
        assert sha(live_path) == before, "rebuild changed the live file"

        fresh = read_json(out)
        assert fresh["source_as_of"] == new_as_of.isoformat()
        assert fresh["book"]["n_legs"] == 11
        assert fresh["book"]["n_instruments"] == 9
        assert fresh["book"]["mean_pnl_pct"] != -2.972, "marks moved but the mean did not"
        assert fresh["schema"] == "live-picks-effective/v2"

        rep = run_guard(root, artifact=out)
        assert not rep.failures, failure_ids(rep)
    finally:
        cleanup(base)


# ------------------------------------------------------------------ invariants
def _books():
    live = read_json(os.path.join(ROOT, LIVE_REL))
    pinned = json.loads(pinned_bytes())
    return guard.derive(ROOT, pinned), guard.derive(ROOT, live)


def test_invariant_rows_minus_basket_is_eleven():
    pinned, _ = _books()
    b = pinned["book"]
    assert b["n_rows"] == 12 and b["n_excluded_rows"] == 1
    assert b["n_rows"] - b["n_excluded_rows"] == b["n_legs"] == 11
    assert len(pinned["positions"]) == 11
    assert [e["symbol"] for e in pinned["excluded"]][0].startswith("USD basket")


def test_invariant_spy_is_one_instrument_three_legs_27_3pct():
    pinned, _ = _books()
    spies = [i for i in pinned["by_instrument"] if i["symbol"] == "SPY"]
    assert len(spies) == 1, f"SPY appears as {len(spies)} instruments"
    assert spies[0]["legs"] == 3
    assert abs(spies[0]["weight_pct"] - 27.273) <= 0.001
    assert spies[0]["action"] == "PARTIAL_EXIT"
    assert sum(1 for leg in pinned["positions"] if leg["symbol"] == "SPY") == 3


def test_invariant_nine_instruments():
    pinned, live = _books()
    assert pinned["book"]["n_instruments"] == 9
    assert len({leg["symbol"] for leg in pinned["positions"]}) == 9
    assert live["book"]["n_instruments"] == 9, "a marks refresh changed the instrument count"


def test_invariant_six_of_eleven_exit_on_a_daily_close():
    pinned, _ = _books()
    exits = [leg for leg in pinned["positions"] if leg["action"] == "EXIT"]
    assert len(exits) == 6 and pinned["book"]["n_legs"] == 11
    for leg in pinned["positions"]:
        assert leg["action"] in ("EXIT", "HOLD")
        assert (leg["action"] == "EXIT") == (leg["mark_px"] <= leg["stop_px"])
        assert leg["action_basis"].startswith("close ")


# ------------------------------------------------------------------ hand-reverts
def test_hand_reverted_twelve_positions_fails():
    live = read_json(os.path.join(ROOT, LIVE_REL))
    base, root = make_tree(live_obj=guard.mutate_live_twelve(live))
    try:
        rep = run_guard(root)
        assert rep.failures, "12 priced rows passed the guard"
        assert any(cid in ("I1", "I2", "S0") for cid, status, _ in rep.rows
                   if status == "FAIL"), failure_ids(rep)
        assert "12" in failure_ids(rep)
    finally:
        cleanup(base)


def test_hand_reverted_three_spy_instruments_fails():
    live = read_json(os.path.join(ROOT, LIVE_REL))
    base, root = make_tree(live_obj=guard.mutate_live_spy_split(live))
    try:
        rep = run_guard(root)
        assert rep.failures, "three SPY instruments passed the guard"
        assert any(cid == "I4" and status == "FAIL" for cid, status, _ in rep.rows), \
            failure_ids(rep)
        assert "instruments" in failure_ids(rep)
    finally:
        cleanup(base)


def test_hand_reverted_artifact_fails():
    art = read_json(os.path.join(ROOT, ART_REL))
    base, root = make_tree(art_obj=guard.revert_artifact(art))
    try:
        rep = run_guard(root)
        assert rep.failures, "a hand-reverted artifact passed"
        assert any(cid in ("A2", "A3", "A4", "A7", "A8") for cid, status, _ in rep.rows
                   if status == "FAIL"), failure_ids(rep)
    finally:
        cleanup(base)


# ------------------------------------------------------------------ selftest wiring
def test_selftest_controls_all_behave():
    proc = subprocess.run([PY, os.path.join(ROOT, "tools", "check_picks_guard.py"),
                           "--selftest"], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-1000:]
    assert "SELFTEST OK" in proc.stdout


# ------------------------------------------------------------------ standalone runner
def main() -> int:
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failed = []
    for name, fn in tests:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not raise
            failed.append((name, exc))
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
        else:
            print(f"PASS {name}")
    print()
    if failed:
        print(f"{len(failed)} of {len(tests)} test(s) failed")
        return 1
    print(f"{len(tests)} test(s) passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
