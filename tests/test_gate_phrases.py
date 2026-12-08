#!/usr/bin/env python3
"""Both directions for tools/check_gate_phrases.py.

A gate whose only evidence is a green run is untested. This suite builds fixture
trees (a gate_stamp.json plus one page), and requires:
  * a page that quotes the stamp's own split and status -> exit 0;
  * a page that quotes a stale split                     -> exit 1, naming the file;
  * a page that carried the previous verdict after the stamp moved -> exit 1;
  * a BLOCKED stamp with its own split                   -> exit 0 (the gate is not
    one-directional: it checks the claim against the stamp, it does not forbid the
    word BLOCKED);
  * readiness.html's 24-gate sheet, which counts different things, is not read as a
    gate claim (no false positive on a second scorecard).

    python tests/test_gate_phrases.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = os.path.join(os.path.dirname(HERE), "tools", "check_gate_phrases.py")

CLEAN = {"generated_at": "2026-12-08T05:19:26Z", "status": "CLEAN",
         "summary": {"pass": 14, "fail": 0, "manual": 0}, "blocking": []}
BLOCKED = {"generated_at": "2026-12-08T02:37:04Z", "status": "BLOCKED",
           "summary": {"pass": 12, "fail": 2, "manual": 0}, "blocking": ["T1", "T4"]}

PAGE_CLEAN = ('<html><body><div id="gate-verdict-banner">Render-time gate: CLEAN &middot; '
              '14 pass / 0 fail &middot; detail on state.html</div>'
              '<p>the strategy gate is <b>CLEAN</b> (14 pass / 0 fail)</p></body></html>')
PAGE_STALE_SPLIT = PAGE_CLEAN.replace("14 pass / 0 fail", "12 pass / 2 fail")
PAGE_STALE_STATUS = PAGE_CLEAN.replace("gate is <b>CLEAN</b>", "gate is <b>BLOCKED</b>")
#: The banner block is stamped at deploy time (tools/stamp_banner.py in pages.yml), so a
#: stale committed banner is not a shipped claim; the prose beside it is.
PAGE_BANNER_ONLY_STALE = ('<html><body><div id="gate-verdict-banner">Render-time gate: '
                          'BLOCKED &middot; 12 pass / 2 fail</div><p>paper only.</p></body></html>')
PAGE_BLOCKED = ('<html><body><b>Gate status: BLOCKED</b> &mdash; 12 pass / 2 fail'
                ' (P0: T1, T4)</body></html>')
READINESS = ('<html><body><div class="sub">This page scores research readiness across '
             '<b>24 gates</b> (7 pass / 10 fail / 7 not wired).</div>'
             '<p>gate_stamp.json scores 14 checks (14 pass / 0 fail, 0 manual; '
             'gate status <b>CLEAN</b>, blocking none).</p></body></html>')


def run(docs):
    return subprocess.run([sys.executable, CHECKER, "--docs", docs],
                          capture_output=True, text=True)


def case(label, stamp, page, want_exit, needle, extra=None):
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "gate_stamp.json"), "w", encoding="utf-8") as fh:
            json.dump(stamp, fh)
        with open(os.path.join(tmp, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page)
        for name, body in (extra or {}).items():
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(body)
        r = run(tmp)
    blob = r.stdout + r.stderr
    ok = (r.returncode == want_exit) and (needle in blob if needle else True)
    print("%-58s %s (exit %d, want %d)" % (label, "PASS" if ok else "FAIL", r.returncode, want_exit))
    if not ok:
        print("   stdout:", r.stdout.strip()[:400])
        print("   stderr:", r.stderr.strip()[:400])
    return ok


def main():
    results = [
        case("page quotes the stamp's split and status", CLEAN, PAGE_CLEAN, 0, "claim(s) checked"),
        case("stale split after the stamp moved", CLEAN, PAGE_STALE_SPLIT, 1, "12 pass / 2 fail"),
        case("stale BLOCKED verdict after the stamp went CLEAN", CLEAN, PAGE_STALE_STATUS, 1, "claims"),
        case("BLOCKED stamp with its own split is consistent", BLOCKED, PAGE_BLOCKED, 0, "claim(s) checked"),
        case("a CLEAN claim against a BLOCKED stamp fails", BLOCKED, PAGE_CLEAN, 1, "claims"),
        case("the 24-gate readiness sheet is not a gate claim", CLEAN, READINESS, 0, "claim(s) checked"),
        case("a stale committed banner is restamped at deploy", CLEAN, PAGE_BANNER_ONLY_STALE, 0,
             "claim(s) checked"),
    ]
    bad = sum(1 for ok in results if not ok)
    print("%d/%d cases passed" % (len(results) - bad, len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
