#!/usr/bin/env python3
"""Acceptance cases for the forward-progress artifact parity gate.

The defect these pin: `docs/forward_progress.json` published z_fade's hurdle as
`t_min 2.50` over `trials 4` while the registry mirror declares five z_fade trials
(KYT-05R retired but counted) and the runner (`tools/hub_prereg_forward.py`)
enforces 2.58. The rendered table recomputed the bar; the ARTIFACT did not, and no
gate read the artifact at all, so a forward t of 2.52-2.57 was published as a pass
and measured as a failure.

Cases
  A clean artifact passes        -- the committed artifact agrees with the registry
  B weak hurdle is refused       -- the pre-fix numbers (trials 4 / t_min 2.50) fail,
                                    naming every z_fade row they flatter
  C dropped test is refused      -- a registry test with no artifact row fails
  D unpriced leg is refused      -- an open leg without mark/mark_date fails
  E stale mark is refused        -- a mark 10 days before generated_at fails
  F stale verdict is refused     -- n >= min_n with an INSUFFICIENT_N verdict fails
  G sync refuses a bad authority -- --sync will not adopt an artifact that fails
                                    its own checks against the upstream registry
  H chain is checked too         -- docs/preregistry.json (built FROM the artifact)
                                    publishing the old 2.50 fails even when the
                                    artifact itself was corrected
  L pre-horizon artifact         -- no frozen horizon is a PENDING note by default,
                                    a failure under --require-upstream-horizon
  M sync refuses pre-horizon     -- --sync will not adopt an authority artifact that
                                    dropped the frozen horizon once required

Standalone: python tests/test_forward_progress_parity.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import forward_progress_parity as P  # noqa: E402


def _artifact():
    return copy.deepcopy(P.load(os.path.join(ROOT, "docs", "forward_progress.json")))


def _registry():
    return copy.deepcopy(P.load(os.path.join(ROOT, "docs", "kyt_preregistrations.json")))


def _zfade_rows(art):
    return [t for t in art["tests"] if t.get("family") == "z_fade"]


def test_clean_artifact_passes():
    """A: the committed artifact is consistent with the registry and its marks."""
    problems, _notes = P.check(_artifact(), _registry())
    assert problems == [], problems


def test_weak_hurdle_is_refused():
    """B: the published 2.50/trials-4 hurdle on z_fade rows fails, per row."""
    art = _artifact()
    for t in _zfade_rows(art):
        t["gate"]["trials"] = 4
        t["gate"]["t_min"] = 2.5
    problems, _ = P.check(art, _registry())
    text = "\n".join(problems)
    for row in _zfade_rows(art):
        assert row["id"] in text, ("row not named", row["id"], problems)
    assert "2.58" in text, problems
    assert any("gate.trials=4" in p for p in problems), problems


def test_dropped_test_is_refused():
    """C: a registry test the artifact silently omits fails."""
    art = _artifact()
    dropped = art["tests"].pop(0)["id"]
    problems, _ = P.check(art, _registry())
    assert any("missing from the artifact" in p and dropped in p for p in problems), problems


def test_unpriced_open_leg_is_refused():
    """D: an 'open now' leg with no mark is not a marked position."""
    art = _artifact()
    leg = None
    for t in art["tests"]:
        legs = ((t.get("realized") or {}).get("open_positions")) or []
        if legs:
            leg = legs[0]
            break
    assert leg is not None, "fixture artifact carries no open leg"
    leg.pop("mark_date", None)
    problems, _ = P.check(art, _registry())
    assert any("open leg publishes no mark_date" in p for p in problems), problems


def test_stale_mark_is_refused():
    """E: a mark 10 days before generated_at is stale for an 'open now' row."""
    art = _artifact()
    for t in art["tests"]:
        for leg in ((t.get("realized") or {}).get("open_positions")) or []:
            leg["mark_date"] = "2026-11-20"
    problems, _ = P.check(art, _registry())
    assert any("stale close" in p for p in problems), problems


def test_stale_verdict_is_refused():
    """F: n >= min_n on an INSUFFICIENT_N verdict is a frozen artifact."""
    art = _artifact()
    t = art["tests"][0]
    t["n"] = t["gate"].get("min_n") or t["gate"].get("min_closed_trades")
    t["verdict"] = "INSUFFICIENT_N (%d/100 closed forward trades)" % t["n"]
    problems, _ = P.check(art, _registry())
    assert any("still reads" in p for p in problems), problems


def test_sync_refuses_an_authority_artifact_that_has_drifted():
    """G: --sync will not copy an upstream artifact whose own gate is weak."""
    art = _artifact()
    for t in _zfade_rows(art):
        t["gate"]["trials"] = 4
        t["gate"]["t_min"] = 2.5
    d = tempfile.mkdtemp(prefix="fp_sync_")
    path = os.path.join(d, "fp.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh)
    original = P.fetch
    payload = json.dumps(art).encode("utf-8")

    def fake_fetch(remote_path, timeout=45):
        # both the artifact and the registry come from the same fixture dir
        if remote_path == P.FTE_JSON:
            return payload, "fixture://fp"
        with open(os.path.join(ROOT, "docs", "kyt_preregistrations.json"), "rb") as fh:
            return fh.read(), "fixture://registry"

    P.fetch = fake_fetch
    try:
        class A:
            max_mark_age_days = 3
            no_page = True
            require_upstream_horizon = False
        try:
            P.sync(A())
        except SystemExit as exc:
            assert "refusing to sync" in str(exc), exc
        else:
            raise AssertionError("sync adopted an artifact that fails its own checks")
    finally:
        P.fetch = original


def test_preregistry_chain_is_checked_too():
    """H: correcting the artifact does not correct the chain built from it."""
    chain_path = os.path.join(ROOT, "docs", "preregistry.json")
    chain = copy.deepcopy(P.load(chain_path))
    hit = 0
    for e in chain.get("entries") or []:
        if e.get("kind") == "forward_test" and (e.get("spec") or {}).get("family") == "z_fade":
            e["spec"]["gate"]["t_min"] = 2.5
            e["spec"]["gate"]["trials"] = 4
            hit += 1
    assert hit, "fixture chain carries no z_fade forward entry"
    d = tempfile.mkdtemp(prefix="fp_chain_")
    path = os.path.join(d, "preregistry.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(chain, fh)
    original = P.PREREGISTRY
    P.PREREGISTRY = path
    try:
        problems, _ = P.check(_artifact(), _registry())
    finally:
        P.PREREGISTRY = original
    assert any("preregistry chain" in p and "2.58" in p for p in problems), problems


def test_missing_gate_provenance_is_refused():
    """I: a mirror written by a pre-contract writer (no gate_provenance) fails.

    Measured 2026-12-08: the 18:33:08Z mirror passed every other check while the
    19:29:09Z writer had started publishing its own denominator reconciliation.
    """
    art = _artifact()
    art.pop("gate_provenance", None)
    problems, _ = P.check(art, _registry())
    assert any("no gate_provenance" in p for p in problems), problems


def test_gate_provenance_hurdle_mismatch_is_refused():
    """J: the block must certify the SAME bar the runner enforces."""
    art = _artifact()
    gp = art["gate_provenance"]
    row = next(r for t, r in gp["tests"].items() if r.get("family") == "z_fade")
    row["t_min"] = 2.5
    problems, _ = P.check(art, _registry())
    assert any("gate_provenance" in p and "certifies the wrong bar" in p for p in problems), problems


def test_gate_provenance_denominator_disagreement_is_refused():
    """K: declared != computed inside the block means the bar used another family size."""
    art = _artifact()
    fam = art["gate_provenance"]["family_trials"]
    key = sorted(fam)[0]
    fam[key] = {"declared": 9, "computed": 4}
    problems, _ = P.check(art, _registry())
    assert any("declared 9 != computed 4" in p for p in problems), problems



def test_missing_artifact_horizon_is_pending_until_required():
    """L: a pre-horizon artifact is a NAMED pending state, not a silent pass.

    The registry files a frozen horizon for every test; an artifact that publishes
    none leaves the evidence kill unevaluable. Before the upstream writer adopted
    the block that is reported as PENDING; with --require-upstream-horizon (the
    posture once it does publish) the same artifact must FAIL, naming each row.
    """
    art = _artifact()
    for t in art["tests"]:
        t.pop("horizon", None)
        t.pop("horizon_state", None)
    problems, notes = P.check(art, _registry())
    assert problems == [], problems
    assert sum(1 for n in notes if n.startswith("PENDING")) == len(art["tests"]), notes
    problems, _ = P.check(art, _registry(), require_artifact_horizon=True)
    named = [p for p in problems if "publishes no fixed horizon" in p]
    assert len(named) == len(art["tests"]), problems


def test_sync_refuses_a_pre_horizon_authority_when_required():
    """M: --sync must not adopt an upstream copy that dropped the horizon block."""
    art = _artifact()
    for t in art["tests"]:
        t.pop("horizon", None)
        t.pop("horizon_state", None)
    payload = json.dumps(art).encode("utf-8")
    original = P.fetch

    def fake_fetch(remote_path, timeout=45):
        if remote_path == P.FTE_JSON:
            return payload, "fixture://fp"
        with open(os.path.join(ROOT, "docs", "kyt_preregistrations.json"), "rb") as fh:
            return fh.read(), "fixture://registry"

    P.fetch = fake_fetch
    try:
        class A:
            max_mark_age_days = 3
            no_page = True
            require_upstream_horizon = True
        try:
            P.sync(A())
        except SystemExit as exc:
            assert "refusing to sync" in str(exc) and "fixed horizon" in str(exc), exc
        else:
            raise AssertionError("sync adopted a pre-horizon artifact under the required posture")
    finally:
        P.fetch = original


def test_page_without_the_frozen_horizon_is_refused():
    """N: a page that drops the deadline is a defect even when the JSON carries it."""
    art = _artifact()
    problems, _ = P.check(art, _registry(), page="<html>pace projection only</html>")
    text = "\n".join(problems)
    assert "does not print" in text, problems
    for row in art["tests"]:
        assert row["id"] in text, ("row not named", row["id"])


def test_committed_page_prints_every_frozen_horizon():
    """O: the page and the artifact committed together must agree (artifact-level)."""
    page = P.page_text_for(P.ARTIFACT)
    assert page is not None, "no page is committed beside the artifact"
    assert P.check_page_horizons(_artifact(), page) == []


def _main():
    failures = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - standalone runner reports, pytest asserts
            failures += 1
            print("FAIL", name, "->", exc)
        else:
            print("ok  ", name)
    print("%d failure(s)" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_main())
