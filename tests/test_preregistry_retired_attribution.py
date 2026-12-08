#!/usr/bin/env python3
"""Acceptance cases for the retired-trial attribution in tools/preregistry.py.

The defect these pin: the pre-registration chain computes `gate.trials` and
`gate.t_min` from the forward artifact. On 2026-12-08 the artifact still carried
the four-trial z_fade hurdle (2.50) while the registry declared five trials
(KYT-05R retired but counted, `multiple_testing.retired_trials_counted`) and the
runner enforced 2.58. Publishing the corrected spec is legitimate -- but the chain
must SAY why the hurdle moved, and it must keep saying it: `verify` is computed
against the previous published copy, so a second run would otherwise overwrite the
explanation with UNCHANGED after one publish.

Cases
  A retired gain is named      -- z_fade's 4 -> 5 trials / 2.50 -> 2.58 is published
                                  as CORRECTED with the retired-trial explanation
  B no retired trial, no pass  -- the same trials move with
                                  multiple_testing.retired_trials_counted removed is
                                  NOT explained (MUTATED), so the attribution cannot
                                  be a blanket excuse for any hurdle drift
  C the record is sticky       -- a second run keeps CORRECTED and the explanation

Each case runs the real tool in a scratch tree, so nothing under docs/ is touched.

Standalone: python tests/test_preregistry_retired_attribution.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "tools", "preregistry.py")
FWD = os.path.join(ROOT, "docs", "forward_progress.json")
KPR = os.path.join(ROOT, "docs", "kyt_preregistrations.json")

ZFADE = ("PR-2026-12-03-01", "PR-2026-12-03-02", "KYT-05", "KYT-06")


def _sandbox(weak_artifact=True, drop_retired=False):
    """A scratch tree with the real tool, the real registry and a chosen artifact."""
    d = tempfile.mkdtemp(prefix="prereg_retired_")
    os.makedirs(os.path.join(d, "tools"))
    os.makedirs(os.path.join(d, "docs"))
    shutil.copyfile(TOOL, os.path.join(d, "tools", "preregistry.py"))
    shutil.copyfile(KPR, os.path.join(d, "docs", "kyt_preregistrations.json"))
    # An empty hub keeps the run to the eight forward tests; the attribution under
    # test is a forward-spec rule and does not read hub rows.
    with open(os.path.join(d, "docs", "strategies_hub.json"), "w", encoding="utf-8") as fh:
        json.dump({"strategies": []}, fh)
    with open(FWD, encoding="utf-8") as fh:
        fwd = json.load(fh)
    if weak_artifact:
        for t in fwd.get("tests") or []:
            if t.get("family") == "z_fade":
                t["gate"]["trials"] = 4
                t["gate"]["t_min"] = 2.5
    with open(os.path.join(d, "docs", "forward_progress.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(fwd, fh)
    if drop_retired:
        path = os.path.join(d, "docs", "kyt_preregistrations.json")
        with open(path, encoding="utf-8") as fh:
            reg = json.load(fh)
        (reg.get("multiple_testing") or {}).pop("retired_trials_counted", None)
        # keep the declared denominator consistent with the removal
        for fam in ("z_fade",):
            (reg.get("multiple_testing") or {}).setdefault("family_trials", {})[fam] = 4
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(reg, fh)
    return d


def _run(tree, *args):
    r = subprocess.run([sys.executable, os.path.join(tree, "tools", "preregistry.py"), *args],
                       cwd=tree, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    with open(os.path.join(tree, "docs", "preregistry.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _entry(doc, tid):
    for e in doc.get("entries") or []:
        if e.get("id") == tid:
            return e
    raise AssertionError("entry %s missing from the registry" % tid)


def test_retired_trial_gain_is_named():
    """A: the 4 -> 5 / 2.50 -> 2.58 move is explained, not silently accepted."""
    tree = _sandbox(weak_artifact=True)
    # establish a prior published copy carrying the WEAK hurdle, as the mirror did
    _run(tree, "--update")
    with open(FWD, encoding="utf-8") as fh:
        correct = json.load(fh)
    with open(os.path.join(tree, "docs", "forward_progress.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(correct, fh)
    doc = _run(tree)
    for tid in ("PR-2026-12-03-01", "PR-2026-12-03-02"):
        e = _entry(doc, tid)
        assert e["verify"] == "CORRECTED", (tid, e["verify"], e.get("moved"))
        text = " ".join((e.get("correction") or {}).get("attribution") or [])
        assert "retired" in text and "KYT-05R" in text, (tid, text)


def test_unexplained_move_is_not_attributed():
    """B: without a retired trial to count, the same move stays MUTATED."""
    tree = _sandbox(weak_artifact=True, drop_retired=True)
    _run(tree, "--update")
    with open(FWD, encoding="utf-8") as fh:
        correct = json.load(fh)
    # the sandbox registry has no retired trials, so strip its five-trial denominator
    # to the four the artifact used and move ONLY the hurdle by hand instead: a
    # trials move with nothing to explain it.
    path = os.path.join(tree, "docs", "kyt_preregistrations.json")
    with open(path, encoding="utf-8") as fh:
        reg = json.load(fh)
    (reg.get("multiple_testing") or {}).get("family_trials", {})["z_fade"] = 4
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(reg, fh)
    for t in correct.get("tests") or []:
        if t.get("family") == "z_fade":
            t["gate"]["trials"] = 5
            t["gate"]["t_min"] = 2.58
    with open(os.path.join(tree, "docs", "forward_progress.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(correct, fh)
    doc = _run(tree)
    e = _entry(doc, "PR-2026-12-03-01")
    assert e["verify"] == "MUTATED", (e["verify"], e.get("correction"))
    assert not (e.get("correction") or {}).get("kind") == "retired_trial_counted", e


def test_the_record_is_sticky():
    """C: a second publish does not overwrite the explanation with UNCHANGED."""
    tree = _sandbox(weak_artifact=True)
    _run(tree, "--update")
    with open(FWD, encoding="utf-8") as fh:
        correct = json.load(fh)
    with open(os.path.join(tree, "docs", "forward_progress.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(correct, fh)
    first = _run(tree)
    second = _run(tree)
    for tid in ("PR-2026-12-03-01", "PR-2026-12-03-02"):
        a, b = _entry(first, tid), _entry(second, tid)
        assert a["verify"] == b["verify"] == "CORRECTED", (tid, a["verify"], b["verify"])
        assert ((b.get("correction") or {}).get("attribution")
                == (a.get("correction") or {}).get("attribution")), tid


def _main():
    failures = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print("FAIL", name, "->", exc)
        else:
            print("ok  ", name)
    print("%d failure(s)" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_main())
