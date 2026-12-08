#!/usr/bin/env python3
"""T1 evidence: what is RUNNING must be reported beside what has CLOSED.

The defect these pin is one of silence. check_T1() returned
``fresh=True closed_tests=0``, which is true and reads as "nothing is happening".
On 2026-12-08 the forward book was not empty: 13 legs were open and marked across
PR-2026-12-03-01/02, and KYT-05 had served zero bars in 171 days because its filed
universe never resolved. Both facts were in docs/forward_progress.json and neither
reached the verdict string a reader (or the render-time gate) actually sees.

Two invariants matter:
  1. the PASS condition is unchanged - a forward trade must CLOSE. Disclosure is not
     a relaxation, and case D proves a close still flips the verdict;
  2. the fields downstream parsers require (closed_tests=N, runnable=A/B blocked=C)
     must survive the new legs. tools/gen_readiness.py dies hard on a missing
     closed_tests=, so case F feeds the generated string back through its real
     parse_t1() rather than re-implementing the regex here.

    python tests/test_t1_forward_books.py        (or: pytest tests/test_t1_forward_books.py)
"""
from __future__ import annotations

import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import verify_action_plan as V  # noqa: E402
import gen_readiness as G  # noqa: E402


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fwd(tests, gen=None):
    return {"generated_at": gen or _now(), "tests": tests}


def _leg(i, realized=None, errors=None, days=None):
    t = {"id": i, "realized": realized if realized is not None else {"n": 0, "open_positions": []},
         "errors": errors or []}
    if days is not None:
        t["progress"] = {"days_open": days, "eta_days": None, "pace_note": "no pace yet"}
    return t


def _run(doc, audit=None, monkeypatch=None):
    """Call the real check_T1 against a synthetic forward_progress.json."""
    saved = V.jload
    V.jload = lambda rel: (doc if rel.endswith("forward_progress.json")
                           else (audit if rel.endswith("prereg_forward_audit.json") else {}))
    try:
        return V.check_T1()
    finally:
        V.jload = saved


AUDIT = {"summary": {"tests": 9, "runnable": 8, "blocked": 1}}


def test_open_legs_are_counted_from_the_new_list_form():
    """13 open legs across two tests - the state on 2026-12-08 - are reported, not hidden."""
    doc = _fwd([_leg("PR-A", {"n": 0, "open_positions": [{}, {}, {}, {}, {}, {}]}),
                _leg("PR-B", {"n": 0, "open_positions": [{}, {}, {}, {}, {}, {}, {}]})])
    ok, ev = _run(doc, AUDIT)
    assert ok is False, ev                       # a mark is not a close
    assert "closed_tests=0" in ev, ev
    assert "open_legs=13" in ev, ev


def test_open_legs_are_counted_from_the_older_count_form():
    """Artifacts written before the leg list are counts; they must not crash or read as 0."""
    doc = _fwd([_leg("OLD", {"n": 0, "open_positions": 6}),
                _leg("NEW", {"n": 0, "open_positions": 7})])
    ok, ev = _run(doc, AUDIT)
    assert ok is False and "open_legs=13" in ev, ev


def test_a_never_served_id_is_named_with_its_days_open():
    """KYT-05: 171 days registered and 0 bars. The verdict string must name it, not just count it."""
    doc = _fwd([_leg("KYT-05", errors=["EURUSD: 0 bars for a 200-bar lookback - symbol did not resolve"],
                     days=171),
                _leg("KYT-01", days=3)])
    ok, ev = _run(doc, AUDIT)
    assert ok is False, ev
    assert "unserved=KYT-05(171d)" in ev, ev
    ok2, ev2 = _run(_fwd([_leg("KYT-01", days=3)]), AUDIT)
    assert "unserved=none" in ev2, ev2


def test_a_closed_trade_still_passes():
    """Disclosure must not change what passes: one closed forward trade is still the bar."""
    doc = _fwd([_leg("PR-A", {"n": 1, "open_positions": []})])
    ok, ev = _run(doc, AUDIT)
    assert ok is True, ev
    assert "closed_tests=1" in ev, ev


def test_a_stale_file_still_fails_even_with_open_legs():
    """Freshness stays a separate leg: an aged artifact cannot pass on its content alone."""
    old = (datetime.datetime.now(datetime.timezone.utc)
           - datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = _fwd([_leg("PR-A", {"n": 1, "open_positions": [{}]})], gen=old)
    ok, ev = _run(doc, AUDIT)
    assert ok is False, ev
    assert "fresh=False" in ev, ev


def test_downstream_parser_reads_the_new_evidence_string():
    """gen_readiness.parse_t1 is the real consumer; feed it the real string, not a copy of its regex."""
    doc = _fwd([_leg("PR-A", {"n": 0, "open_positions": [{}] * 13}),
                _leg("KYT-05", errors=["no bars"], days=171)], )
    ok, ev = _run(doc, AUDIT)
    action = {"summary": {"pass": 12, "fail": 2, "manual": 0},
              "checks": [{"id": "T1", "state": "FAIL", "evidence": ev}]}
    gate = {"status": "BLOCKED", "blocking": ["T1"], "summary": {"pass": 12, "fail": 2, "manual": 0},
            "reasons": ["P0 T1 is FAIL: " + ev]}
    t1 = G.parse_t1(action, gate)
    assert t1["closed_tests"] == 0, t1
    assert t1["runnable"] == 8 and t1["tests"] == 9 and t1["blocked"] == 1, t1
    assert t1["open_legs"] == 13, t1
    assert t1["unserved"] == "KYT-05(171d)", t1
    assert t1["fresh"] is True, t1


def test_parse_t1_survives_a_pre_2026_12_08_artifact():
    """An artifact written before the new legs existed must still parse (absent, not an error)."""
    action = {"summary": {"pass": 12, "fail": 2, "manual": 0},
              "checks": [{"id": "T1", "state": "FAIL",
                          "evidence": "fresh=True closed_tests=0; registry runnable=8/9 blocked=1"}]}
    gate = {"status": "BLOCKED", "blocking": ["T1"], "reasons": ["P0 T1 is FAIL: fresh=True closed_tests=0"]}
    t1 = G.parse_t1(action, gate)
    assert t1["closed_tests"] == 0 and t1["open_legs"] is None and t1["unserved"] is None, t1
    assert t1["fresh"] is True, t1


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print("%d/%d cases pass" % (len(fns), len(fns)))
