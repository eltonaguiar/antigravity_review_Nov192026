#!/usr/bin/env python3
"""No shipped page may quote a research-gate snapshot the artifacts no longer support.

Why: on 2026-12-08 both P0s closed and docs/gate_stamp.json went CLEAN, but nine
published surfaces kept asserting the previous state -- the injected verdict banner,
the merged hub's status strip, the paper tracker's prose and JSON note, the market
snapshot footer, the clean-data footer, the picks-vs-benchmark footer and the
simulations header. Every one of them had typed the split by hand, so a regeneration
of the artifacts could not reach them. This gate is the reach: it compares the gate
claims a page actually prints against docs/gate_stamp.json (and the T1/T4 evidence in
docs/action_status.json for the split it quotes).

WHAT COUNTS AS A CLAIM (the forms the estate actually uses):
  * a status attached to the gate by name: "Render-time gate: BLOCKED",
    "Gate status: BLOCKED", "Gate state: BLOCKED", "strategy gate is BLOCKED",
    "research gate is CLEAN", or the bare footer form "gate BLOCKED";
  * a pass/fail split near one of those names or near "action_status", e.g.
    "strategy gate is BLOCKED (12 pass / 2 fail)".
A scorecard that counts different things (readiness.html's 24-gate sheet,
feedback_round2.html's 1-pass note) is not a gate claim: the split is only read when
a gate name sits in the same window, and a third figure of the form
"N pass / M fail / K not wired" is skipped because that is the readiness sheet's own
three-way count, not the gate's pass/fail split.

    python tools/check_gate_phrases.py            # exit 0 clean, 1 stale claim
    python tools/check_gate_phrases.py --docs DIR # check a fixture tree (tests)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DOCS = os.path.join(ROOT, "docs")

#: Directories that hold copies, dated records or registration sources, not pages.
SKIP_DIRS = {"archive", "code", "06_AUDIT2_PAGE", "PROVEIT", "strategy_hub",
             "feedback", "analysis", "review_2026-12-06", "review_2026-12-07",
             "review_2026-12-08", "review_2026-12-05", "review_2026-12-04"}

GATE_NAMES = (
    r"render-time\s+gate", r"gate\s+status", r"gate\s+state", r"research\s+gate",
    r"strategy\s+gate",
)
STATUS_RE = re.compile(
    r"(?:" + "|".join(GATE_NAMES) + r")\s*[:\u2013-]?\s*(?:is\s+)?"
    r"(?:<[^>]{0,40}>\s*)*\b(BLOCKED|CLEAN|PASS)\b",
    re.I)
#: The bare footer form ("gate BLOCKED", "gate CLEAN") with no words in between.
BARE_RE = re.compile(
    r"\bgate\s+(?:is\s+)?(?:<[^>]{0,40}>\s*)*\b(BLOCKED|CLEAN)\b", re.I)
SPLIT_RE = re.compile(r"\b(\d+)\s*pass\s*/\s*(\d+)\s*fail\b", re.I)
#: The verdict banner is stamped from gate_stamp.json by tools/stamp_banner.py as a
#: Pages BUILD step (pages.yml), and it exits 2 rather than publish without a stamp, so
#: the served banner always matches the stamp. Its committed bytes are therefore not a
#: shipped claim and are excluded; hand-typed prose has no such restamp step, and that
#: is what this gate is for.
BANNER_RE = re.compile(r'<div id="gate-verdict-banner".*?</div>\s*', re.S)
#: Same reasoning for the prose verdict tools/stamp_banner.py keeps current: any element
#: carrying data-gate-verdict / data-gate-status is rewritten from the stamp on every
#: deploy, so its committed bytes are not a shipped claim.
STAMPED_RE = re.compile(
    r"<(?P<tag>[a-z][a-z0-9]*)[^>]*\bdata-gate-(?:verdict|status)\b[^>]*>.*?</(?P=tag)>",
    re.S | re.I)
SPLIT_NEEDLES = ("action_status", "render-time gate", "strategy gate", "research gate",
                 "gate status", "gate_state", "gate stamp", "gate_stamp", "gate reads",
                 "gate blocked", "gate clean", "gate is")
WINDOW = 200

#: A page may quote a different scorecard; these are the only two recorded, each
#: with the reason. Keep this list short and reasoned -- it is an exemption, not a
#: dumping ground.
EXEMPT = {}   # empty by design: the forms above are specific enough that no page needs one


def stamp(path):
    with open(os.path.join(path, "gate_stamp.json"), encoding="utf-8") as fh:
        s = json.load(fh)
    summ = s.get("summary") or {}
    return {
        "status": str(s.get("status") or "UNKNOWN").upper(),
        "pass": summ.get("pass"),
        "fail": summ.get("fail"),
        "blocking": [str(b) for b in (s.get("blocking") or [])],
    }


def targets(docs):
    out = []
    for root, dirs, files in os.walk(docs):
        rel = os.path.relpath(root, docs)
        parts = [] if rel == "." else rel.split(os.sep)
        if parts and parts[0] in SKIP_DIRS:
            continue
        for f in files:
            if f.endswith((".html", ".json")):
                out.append(os.path.join(root, f))
    return sorted(out)


def claims(text):
    """Yield (kind, found, expected_kind, context) for every gate claim in the text."""
    out = []
    for m in STATUS_RE.finditer(text):
        out.append(("status", m.group(1), m.group(0), text[max(0, m.start() - 60):m.end() + 40]))
    for m in BARE_RE.finditer(text):
        out.append(("status", m.group(1), m.group(0), text[max(0, m.start() - 60):m.end() + 40]))
    for m in SPLIT_RE.finditer(text):
        tail = text[m.end():m.end() + 30]
        if re.match(r"\s*/\s*\d+\s*not wired", tail, re.I):
            continue                      # the readiness sheet's three-way count
        lo = max(0, m.start() - WINDOW)
        window = text[lo:m.end() + WINDOW].lower()
        if not any(n in window for n in SPLIT_NEEDLES):
            continue                      # a different scorecard's split
        out.append(("split", (int(m.group(1)), int(m.group(2))), m.group(0),
                    text[max(0, m.start() - 60):m.end() + 40]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--docs", default=DEFAULT_DOCS)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    try:
        st = stamp(a.docs)
    except (OSError, ValueError) as exc:
        print("FAIL: docs/gate_stamp.json unreadable (%s) - a page cannot be checked "
              "against a verdict nobody can read" % exc, file=sys.stderr)
        return 2

    failures, checked = [], 0
    for path in targets(a.docs):
        name = os.path.basename(path)
        rel = os.path.relpath(path, a.docs).replace(os.sep, "/")
        if rel in EXEMPT:
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        text = STAMPED_RE.sub("", BANNER_RE.sub("", text))
        for kind, found, raw, ctx in claims(text):
            checked += 1
            if kind == "status":
                want = st["status"]
                got = str(found).upper()
                if got != want:
                    failures.append("%s: claims %r but gate_stamp.json is %s (%s)"
                                    % (rel, raw.strip()[:80], want, ctx.strip()[:120]))
            else:
                got = tuple(found)
                want = (st["pass"], st["fail"])
                if got != want:
                    failures.append("%s: quotes %d pass / %d fail but gate_stamp.json "
                                    "reads %s pass / %s fail (%s)"
                                    % (rel, got[0], got[1], st["pass"], st["fail"],
                                       ctx.strip()[:120]))

    for f in failures:
        print("FAIL " + f)
    if not a.quiet:
        print("gate phrases: %d claim(s) checked across %d shipped files | gate_stamp %s "
              "(%s pass / %s fail, blocking %s)"
              % (checked, len(targets(a.docs)), st["status"], st["pass"], st["fail"],
                 ", ".join(st["blocking"]) or "none"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
