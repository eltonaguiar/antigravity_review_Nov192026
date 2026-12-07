#!/usr/bin/env python3
"""Regression suite for tools/verify_readiness.py — proves both directions.

A validator that always fails is useless: the regeneration task needs the checker to go
green on a consistent page.  This suite builds a self-contained fixture in a temp dir
(synthetic page + the four source JSONs), asserts the clean case exits 0, then breaks one
invariant at a time and asserts the matching check fails with a message that names the
page cell and the source value.  It never touches docs/ or the live page.

    python tools/test_verify_readiness.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATOR = os.path.join(HERE, "verify_readiness.py")

ACTION = {"summary": {"pass": 1, "fail": 1, "manual": 0},
          "checks": [{"id": "T1", "state": "FAIL", "evidence": "fresh=True closed_tests=0"},
                     {"id": "T2", "state": "PASS", "evidence": "ok"}]}
GATE = {"status": "BLOCKED", "blocking": ["T1"], "summary": {"pass": 1, "fail": 1}}
FWD = {"tests": [
    {"id": "T-A", "realized": {"n": 0}, "verdict": "INSUFFICIENT_N",
     "progress": {"min_n": 100, "n": 0, "eta_days": None, "pace_note": "no pace yet"}},
    {"id": "T-B", "realized": {"n": 0}, "verdict": "INSUFFICIENT_N",
     "progress": {"min_n": 100, "n": 0, "eta_days": None, "pace_note": "no pace yet"}},
]}
DRAWDOWN = {"drawdown_summary": {"total_strategies": 10, "exceed_minus_25_percent": 6,
                                 "exceed_minus_50_percent": 4, "exceed_minus_100_percent": 1},
            "worst_ten_strategies": [{"row_id": "X-1", "asset_class": "EQUITY",
                                      "trade_count": 50, "max_drawdown": -1.5}]}
HUB = {"count": 3, "strategies": [
    {"id": "A", "asset_class": "BOND", "benchmark": {"ann_method": "nav"}},
    {"id": "B", "asset_class": "ETF", "benchmark": {"ann_method": "nav"}},
    {"id": "C", "asset_class": "ETF", "benchmark": None},
]}

BANNER = ('<div id="readiness-verification" style="border:1px solid #f85149">'
          'Verified contradictions: row 1 said PASS while T1=FAIL; G8 said 109 strategies '
          'and -322.9%; G10 said BOND was entirely negative; ann_method null on all 3 rows.'
          '</div>')

PAGE = """<!DOCTYPE html><html><head><title>Readiness</title></head><body>
%(banner)s
<div class="wrap">
<section><h2>Scorecard</h2>
<table>
<tr><th>#</th><th>Criterion</th><th>Status</th><th>Evidence (computed)</th><th>Next action</th></tr>
<tr><td class="id">1</td><td class="crit">Forward ledger can record trades, pace published</td>
<td><span class="v bad">%(row1)s</span></td>
<td class="ev">%(row1_ev)s</td><td class="nx">Publish the pace.</td></tr>
<tr><td class="id">G1</td><td class="crit">Time-to-verdict published per forward test</td>
<td><span class="v nv">%(g1)s</span></td><td class="ev">2 tests, none schedulable.</td>
<td class="nx">Publish days-to-n.</td></tr>
<tr><td class="id">G8</td><td class="crit">Drawdown circuit breaker per strategy (&lt; -50%% trips)</td>
<td><span class="v bad">FAIL</span></td><td class="ev">%(g8)s</td>
<td class="nx">Halt at a pre-declared drawdown.</td></tr>
<tr><td class="id">G10</td><td class="crit">At least one class beats its benchmark with a CI excluding zero</td>
<td><span class="v ok">PASS</span></td><td class="ev">%(g10)s</td>
<td class="nx">Promote nothing until a class clears zero.</td></tr>
</table></section>
<section><h2>Benchmark excess by class, with intervals</h2>
<table>
<tr><th>Class</th><th>Rows</th><th>Mean annualised excess</th><th>SD</th><th>Share positive</th><th>95%% interval</th><th>Clears zero</th></tr>
<tr><td class="id">BOND</td><td>3</td><td class="pos">+1.58%%</td><td>3.2</td><td>64%%</td><td>+0.48%% .. +2.69%%</td><td class="pos">yes</td></tr>
<tr><td class="id">ETF</td><td>2</td><td class="neg">-1.04%%</td><td>9.4</td><td>29%%</td><td>-4.19%% .. -1.12%%</td><td class="pos">yes</td></tr>
</table>
<p class="sub">%(bench_note)s</p></section>
<section><h2>Drawdown</h2>
<p class="sub">Drawdown, from the trade sequence itself: 10 strategies with trades: 6 exceed -25%%, 4 exceed -50%%, 1 exceed -100%%.</p>
</section>
<section><h2>Annualization</h2>
<p class="sub">%(ann)s</p></section>
</div></body></html>"""

GOOD = {
    "banner": "",
    "row1": "FAIL",
    "row1_ev": "0 live/paper rows. action_status.json T1=FAIL with 0 closed tests.",
    "g1": "FAIL",
    "g8": "4 strategies compound to a drawdown worse than -50%; the worst is X-1 at -150.0%.",
    "g10": "1 of 2 classes show a positive annualised excess whose 95% interval excludes zero. "
           "BOND +1.6% [+0.5,+2.7], ETF -1.0% [-4.2,-1.1]. ETF is entirely negative, so it "
           "reliably underperforms its own benchmark.",
    "bench_note": "1 of 2 classes show a positive excess whose interval excludes zero. "
                  "ETF is entirely below zero.",
    "ann": "ann_method is present on 2 of 3 hub rows.",
}


def build(dirpath, **over):
    spec = dict(GOOD)
    spec.update(over)
    for name, obj in (("action_status.json", ACTION), ("gate_stamp.json", GATE),
                      ("forward_progress.json", FWD), ("regime_drawdown.json", DRAWDOWN),
                      ("strategies_hub.json", HUB)):
        with open(os.path.join(dirpath, name), "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
    page = os.path.join(dirpath, "readiness.html")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(PAGE % spec)
    return page, dirpath


def run(page, docs):
    return subprocess.run([sys.executable, VALIDATOR, "--page", page, "--docs", docs],
                          capture_output=True, text=True)


CASES = [
    ("clean page", {}, 0, "all consistent"),
    ("row 1 claims PASS", {"row1": "PASS"}, 1, "row 1 status cell = 'PASS'"),
    ("G1 claims NOT WIRED", {"g1": "NOT WIRED"}, 1, "G1 status cell = 'NOT WIRED'"),
    ("G8 stale 109 / -322.9%",
     {"g8": "109 strategies compound to a drawdown worse than -50%; the worst is -322.9%."},
     1, "stale literal 109"),
    ("G10 calls an entirely positive interval negative",
     {"g10": "1 of 2 classes show a positive excess. BOND +1.6% [+0.5,+2.7], "
             "ETF -1.0% [-4.2,-1.1]. Two classes (BOND, ETF) have intervals entirely negative."},
     1, "'entirely negative' about BOND"),
    ("ann_method null on all rows", {"ann": "ann_method is null on all 3 hub rows."},
     1, "ann_method is null on all rows"),
    ("no ann_method coverage figure", {"ann": "The hub has no annualisation method recorded."},
     1, "states no ann_method coverage"),
    ("banner gone while checks fail",
     {"row1": "PASS", "banner": ""}, 1, "verified-issues banner"),
    ("banner left on a clean page", {"banner": BANNER}, 1, "is still on the page"),
]


def main():
    bad = 0
    for label, over, want_exit, needle in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            page, docs = build(tmp, **over)
            r = run(page, docs)
        ok = r.returncode == want_exit and needle in r.stdout
        print("%-4s %-46s exit=%d (want %d)%s"
              % ("ok" if ok else "FAIL", label, r.returncode, want_exit,
                 "" if ok else "  <- missing %r" % needle))
        if not ok:
            bad += 1
            print(r.stdout)
            print(r.stderr)
    print()
    if bad:
        print("FAIL: %d of %d cases wrong" % (bad, len(CASES)))
        return 1
    print("OK: %d cases behave as specified" % len(CASES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
