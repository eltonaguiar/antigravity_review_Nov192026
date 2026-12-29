#!/usr/bin/env python3
"""Acceptance: a WITHDRAWN_FROM_FORWARD_SET row may never carry a gated label.

On 2026-12-27 HEN-TAC-EQ-MOM12 and HEN-TAC-EQ-DONCH55 were withdrawn from the
forward pre-registration (their point-in-time universe re-run failed) yet kept
status CANDIDATE on the hub, the export and both static renders, because the
PBO/DSR gate passed on their backtest ledger and
tools/reconcile_dsr_gate_status.py restored the label without reading the
withdrawal on the same row. These cases pin the repair:

  * --check reports a withdrawn row labelled CANDIDATE (hub, export, pages);
  * apply sets OBSERVE + canonical withdrawal provenance on hub and export,
    fixes the page row labels and the page count pills, and recomputes counts;
  * apply is idempotent and --check is clean afterwards;
  * a withdrawn row that FAILS the gate (EQ-09 shape) keeps its gate fail text.

    python tests/test_reconcile_withdrawn_status.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

results = []


def check(name, fn):
    try:
        fn()
    except AssertionError as exc:
        results.append((False, name, str(exc)))
    except Exception as exc:  # noqa: BLE001 - report, do not mask
        results.append((False, name, "%s: %s" % (type(exc).__name__, exc)))
    else:
        results.append((True, name, ""))


def tool():
    spec = importlib.util.spec_from_file_location(
        "reconcile_withdrawn_status", os.path.join(ROOT, "tools", "reconcile_withdrawn_status.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = tool()


def row_html(rid, status):
    return ("<tr class='row' data-cls='EQUITY' data-status='%s' data-detail='{&quot;id&quot;: &quot;%s&quot;, "
            "&quot;status&quot;: &quot;%s&quot;}'>"
            "<td class='st s-%s'>%s</td></tr>" % (status, rid, status, status, status))


def card_html(rid, status):
    return ("<div class='card' id='%s'><h3>x</h3><div>status <b>%s</b></div></div>"
            % (rid, status))


def fixture(with_failed=False):
    rows = [
        {
            "id": "HEN-TAC-EQ-MOM12", "status": "CANDIDATE",
            "status_source": "pbo-dsr gate PASS ... status restored after judging",
            "status_note": "demoted from CANDIDATE ... WITHDRAWN from the forward pre-registration",
            "status_before_gate": "CANDIDATE",
            "universe_re_scope": {"status": "WITHDRAWN_FROM_FORWARD_SET", "why": "PIT t -0.71 vs filed 4.96"},
            "dsr_gate": {"pass": True, "dsr": {"110": 0.999995, "296": 0.999974}, "pbo_row": 0.0,
                         "basis": "row-variance", "impl": "dsr-v2.0.0", "restored_from": "OBSERVE"},
        },
        {"id": "KEEP-1", "status": "CANDIDATE", "status_source": "pass", "status_note": "x"},
    ]
    if with_failed:
        rows.append({
            "id": "EQ-09", "status": "OBSERVE", "status_source": "pbo-dsr hard gate FAIL: dsr_0.9214_below_0.95",
            "status_note": "demoted from CANDIDATE: ... upstream is OBSERVE",
            "universe_re_scope": {"status": "WITHDRAWN_FROM_FORWARD_SET", "why": "t 1.78 on 18 equities"},
            "dsr_gate": {"pass": False, "dsr": {"110": 0.9214, "296": 0.8602}, "pbo_row": 0.0},
        })
    counts = {"CANDIDATE": sum(1 for r in rows if r["status"] == "CANDIDATE"),
              "OBSERVE": sum(1 for r in rows if r["status"] == "OBSERVE")}
    hub = {"protocol": "strategy-record/v1", "generated_at": "2026-12-26T15:33:02+00:00",
           "strategies": copy.deepcopy(rows), "status_counts": dict(counts)}
    export = {"protocol": "strategy-summary/v1", "generated_at": "2026-12-26T15:33:02+00:00",
              "rows": copy.deepcopy(rows), "counts": dict(counts)}
    page = ("<html><span class='pill'>CANDIDATE: %d</span><span class='pill'>OBSERVE: %d</span>\n" % (
        counts.get("CANDIDATE", 0), counts.get("OBSERVE", 0))
        + "\n".join(row_html(r["id"], r["status"]) for r in rows) + "</html>")
    drill = "<html>" + "\n".join(card_html(r["id"], r["status"]) for r in rows) + "</html>"
    return hub, export, page, drill


def with_fixture(fn, with_failed=False):
    hub, export, page, drill = fixture(with_failed)
    tmp = tempfile.mkdtemp(prefix="rws_test_")
    hubp = os.path.join(tmp, "strategies_hub.json")
    expp = os.path.join(tmp, "strategies.json")
    p1 = os.path.join(tmp, "strategies.html")
    p2 = os.path.join(tmp, "drilldown_v4.html")
    with open(hubp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(hub, fh, indent=1)
    with open(expp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(export, fh, indent=1)
    with open(p1, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)
    with open(p2, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(drill)
    old_pages = MOD.PAGES
    MOD.PAGES = (p1, p2)
    try:
        return fn(hubp, expp, p1, p2)
    finally:
        MOD.PAGES = old_pages


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def test_check_flags_withdrawn_candidate():
    def run(hubp, expp, p1, p2):
        rc = MOD.main(["--check", "--hub", hubp, "--export", expp])
        assert rc == 1, "check should fail on a withdrawn CANDIDATE row, got %r" % rc
    with_fixture(run)


def test_apply_fixes_all_surfaces_and_is_idempotent():
    def run(hubp, expp, p1, p2):
        rc = MOD.main(["--hub", hubp, "--export", expp])
        assert rc == 0, "apply should exit 0, got %r" % rc
        hub = load(hubp)
        r = next(x for x in hub["strategies"] if x["id"] == "HEN-TAC-EQ-MOM12")
        assert r["status"] == "OBSERVE", r["status"]
        assert "WITHDRAWN_FROM_FORWARD_SET" in r["status_source"]
        assert r["dsr_gate"].get("withdrawn_from_forward") is True
        assert hub["status_counts"].get("CANDIDATE") == 1
        assert hub["status_counts"].get("OBSERVE") == 1
        other = next(x for x in hub["strategies"] if x["id"] == "KEEP-1")
        assert other["status"] == "CANDIDATE", "unrelated row changed"
        exp = load(expp)
        er = next(x for x in exp["rows"] if x["id"] == "HEN-TAC-EQ-MOM12")
        assert er["status"] == "OBSERVE"
        assert exp["counts"].get("CANDIDATE") == 1 and exp["counts"].get("OBSERVE") == 1
        t = open(p1, encoding="utf-8").read()
        assert "CANDIDATE: 1" in t and "OBSERVE: 1" in t, "pills not updated"
        assert "data-status='OBSERVE'" in t, "row data-status unchanged"
        assert "&quot;status&quot;: &quot;OBSERVE&quot;" in t, "row detail JSON status unchanged"
        assert "s-OBSERVE'>OBSERVE" in t, "row status cell unchanged"
        assert "KEEP-1&quot;, &quot;status&quot;: &quot;CANDIDATE&quot;" in t, "unrelated row label changed"
        d = open(p2, encoding="utf-8").read()
        assert "<div class='card' id='HEN-TAC-EQ-MOM12'><h3>x</h3><div>status <b>OBSERVE</b></div></div>" in d, \
            "drilldown card status unchanged"
        assert "<div class='card' id='KEEP-1'><h3>x</h3><div>status <b>CANDIDATE</b></div></div>" in d, \
            "unrelated drilldown card changed"
        assert MOD.main(["--check", "--hub", hubp, "--export", expp]) == 0
        before = (open(hubp, "rb").read(), open(expp, "rb").read(), open(p1, "rb").read())
        assert MOD.main(["--hub", hubp, "--export", expp]) == 0
        after = (open(hubp, "rb").read(), open(expp, "rb").read(), open(p1, "rb").read())
        assert before[1] == after[1] and before[2] == after[2], "apply is not idempotent on export/page"
    with_fixture(run)


def test_failed_gate_withdrawn_row_text_untouched():
    def run(hubp, expp, p1, p2):
        before = next(x for x in load(hubp)["strategies"] if x["id"] == "EQ-09")
        rc = MOD.main(["--hub", hubp, "--export", expp])
        assert rc == 0, "apply should exit 0, got %r" % rc
        after = next(x for x in load(hubp)["strategies"] if x["id"] == "EQ-09")
        assert after["status"] == "OBSERVE"
        assert after["status_source"] == before["status_source"], "EQ-09 fail text was rewritten"
        assert MOD.main(["--check", "--hub", hubp, "--export", expp]) == 0
    with_fixture(run, with_failed=True)


def test_gate_reconcile_never_restores_withdrawn():
    spec = importlib.util.spec_from_file_location(
        "reconcile_dsr_gate_status", os.path.join(ROOT, "tools", "reconcile_dsr_gate_status.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._withdrawn({"universe_re_scope": {"status": "WITHDRAWN_FROM_FORWARD_SET"}}) is True
    assert mod._withdrawn({"universe_re_scope": {"status": "OTHER"}}) is False
    assert mod._withdrawn({}) is False


def main():
    for name, fn in [
        ("check flags a withdrawn CANDIDATE row", test_check_flags_withdrawn_candidate),
        ("apply fixes hub, export and renders; idempotent", test_apply_fixes_all_surfaces_and_is_idempotent),
        ("failed-gate withdrawn row keeps its fail text", test_failed_gate_withdrawn_row_text_untouched),
        ("reconcile_dsr_gate_status recognises withdrawn rows", test_gate_reconcile_never_restores_withdrawn),
    ]:
        check(name, fn)

    failed = 0
    for ok, name, why in results:
        print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  -> " + why))
        if not ok:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
