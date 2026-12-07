#!/usr/bin/env python3
"""Enforce the PBO/DSR gate on the PUBLISHED artifacts, not just the JSON.

The gate in tools/gate_pbo_dsr.py cleans the data of record. The site is served
from static renders, so a page can keep advertising a status the data no longer
carries -- that is exactly how "74 rows advertised vs 0 derived" survived: the
JSON moved and the render did not.

    python tools/render_status_gate.py --check   # exit 1 if any page advertises
                                                 # a status the gate refuses
    python tools/render_status_gate.py --apply   # rewrite demoted rows/status
                                                 # counts in docs/*.html

`--apply` only ever demotes (GATED -> OBSERVE), never promotes, and only for ids
that carry gate provenance in docs/strategies.json (`status_before_gate`,
`gate_demoted_at` written by gate_pbo_dsr.py --repair). It refuses to touch a row
whose data status is still a gated claim: fix the data first, then the render.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
sys.path.insert(0, HERE)

import pbo_dsr_policy as policy  # noqa: E402

ROW_RE = re.compile(r"<tr class='row'[\s\S]*?</tr>")
ID_RE = re.compile(r"&quot;id&quot;: &quot;([^&]+)&quot;")
STATUS_ATTR_RE = re.compile(r"data-status='([A-Z_]+)'")
STATUS_CELL_RE = re.compile(r"<td class='st s-([A-Z_]+)'>([A-Z_]+)")
JSON_STATUS_RE = re.compile(r"&quot;status&quot;: &quot;([A-Z_]+)&quot;")
PILL_RE = re.compile(r"(<span class='pill'[^>]*>)(CANDIDATE): (\d+)")
#: The prose summary line ("status 27 CANDIDATE / 57 ACCUMULATING / ...") is the
#: same claim in sentence form; a page that updates its pills but not its prose
#: still advertises the old count.
SUMMARY_RE = re.compile(
    r"status (\d+) CANDIDATE / (\d+) ACCUMULATING / (\d+) OBSERVE / (\d+) ELIMINATED"
    r" / (\d+) BLOCKED_ON_DATA / (\d+) RETIRED / (\d+) GATE")
OBS_PILL_RE = re.compile(r"(<span class='pill'[^>]*>)(OBSERVE): (\d+)")


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def data_rows():
    return load(os.path.join(DOCS, "strategies.json")).get("rows") or []


def counts(rows):
    c = {}
    for r in rows:
        c[str(r.get("status") or "UNKNOWN").upper()] = c.get(str(r.get("status") or "UNKNOWN").upper(), 0) + 1
    return c


def demoted(rows):
    """id -> (label_now, why) for rows carrying gate provenance."""
    out = {}
    for r in rows:
        if not r.get("gate_demoted_at") or not r.get("status_before_gate"):
            continue
        if str(r.get("status") or "").upper() == policy.RESEARCH_ONLY_STATUS:
            out[str(r.get("id"))] = (str(r["status"]), ", ".join(r.get("gate_reasons") or []))
    return out


def scan_claims(path):
    """(id, status, raw_chunk) for every row-level status claim in a page."""
    t = open(path, encoding="utf-8", errors="replace").read()
    claims = []
    for chunk in ROW_RE.findall(t):
        m = ID_RE.search(chunk)
        s = STATUS_ATTR_RE.search(chunk)
        if not m or not s:
            continue
        claims.append((m.group(1), s.group(1), chunk))
    return t, claims


def check_page(path):
    t, claims = scan_claims(path)
    rows = data_rows()
    by_id = {str(r.get("id")): r for r in rows}
    problems = []
    for rid, status, _chunk in claims:
        if status not in policy.GATED_STATUSES:
            continue
        row = by_id.get(rid)
        if row is None:
            problems.append("%s: %s advertised on the page but absent from the data"
                            % (os.path.basename(path), rid))
            continue
        now = str(row.get("status") or "").upper()
        if now not in policy.GATED_STATUSES:
            problems.append("%s: %s is rendered as %s but the data of record says %s"
                            % (os.path.basename(path), rid, status, now))
    # PBO/DSR pass is required even when the data and the page agree on a claim.
    pbo_root = os.path.dirname(DOCS)
    pbo_art, pbo_err = policy.validate_pbo_artifact(
        os.path.join(DOCS, "pbo_cscv.json"), repo_root=pbo_root)
    dsr = load(os.path.join(DOCS, "dsr_sensitivity.json"))
    for rid, status, _chunk in claims:
        if status not in policy.GATED_STATUSES:
            continue
        v = policy.evaluate_row(rid, status, dsr, pbo_art, pbo_err)
        if not v["pass"]:
            problems.append("%s: %s claims %s without both gates (%s)"
                            % (os.path.basename(path), rid, status,
                               "; ".join(v["reasons"])[:160]))
    actual = counts(rows)
    for m in PILL_RE.finditer(t):
        want = int(m.group(3))
        if want != actual.get("CANDIDATE", 0):
            problems.append("%s: CANDIDATE pill says %d, data says %d"
                            % (os.path.basename(path), want, actual.get("CANDIDATE", 0)))
            break
    for m in SUMMARY_RE.finditer(t):
        if int(m.group(1)) != actual.get("CANDIDATE", 0):
            problems.append("%s: prose summary says %s CANDIDATE, data says %d"
                            % (os.path.basename(path), m.group(1), actual.get("CANDIDATE", 0)))
            break
    for m in OBS_PILL_RE.finditer(t):
        want = int(m.group(3))
        if want != actual.get("OBSERVE", 0):
            problems.append("%s: OBSERVE pill says %d, data says %d"
                            % (os.path.basename(path), want, actual.get("OBSERVE", 0)))
            break
    return problems


NOTE_RE = re.compile(r"<br><span class='stale' title='[^']*'>PBO GATE FAIL: [A-Z_]+</span>")


def apply_page(path, dem, actual):
    t = open(path, encoding="utf-8", errors="replace").read()
    changed = 0
    before = t

    def repl(m):
        chunk = m.group(0)
        mid = ID_RE.search(chunk)
        if not mid or mid.group(1) not in dem:
            return chunk
        rid = mid.group(1)
        new_status, why = dem[rid]
        # Idempotent: strip any earlier provenance note before writing exactly
        # one, so re-running --apply cannot stack notes on the same row.
        base = NOTE_RE.sub("", chunk)
        out = STATUS_ATTR_RE.sub(lambda s: "data-status='%s'" % new_status, base)
        out = STATUS_CELL_RE.sub(lambda s: "<td class='st s-%s'>%s" % (new_status, new_status),
                                 out, count=1)
        out = JSON_STATUS_RE.sub(lambda s: "&quot;status&quot;: &quot;%s&quot;" % new_status,
                                 out, count=1)
        note = ("<br><span class='stale' title='%s'>PBO GATE FAIL: %s</span>"
                % (why.replace("'", "&#39;").replace('"', "&quot;")[:240], new_status))
        out = STATUS_CELL_RE.sub(lambda s: s.group(0) + note, out, count=1)
        return out

    t = ROW_RE.sub(repl, t)
    t = PILL_RE.sub(lambda m: m.group(1) + "CANDIDATE: %d" % actual.get("CANDIDATE", 0), t)
    t = SUMMARY_RE.sub(
        "status %d CANDIDATE / %d ACCUMULATING / %d OBSERVE / %d ELIMINATED"
        " / %d BLOCKED_ON_DATA / %d RETIRED / %d GATE"
        % (actual.get("CANDIDATE", 0), actual.get("ACCUMULATING", 0),
           actual.get("OBSERVE", 0), actual.get("ELIMINATED", 0),
           actual.get("BLOCKED_ON_DATA", 0), actual.get("RETIRED", 0),
           actual.get("GATE", 0)), t)
    t = OBS_PILL_RE.sub(lambda m: m.group(1) + "OBSERVE: %d" % actual.get("OBSERVE", 0), t)
    if t != before:
        changed = 1
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(t)
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--pages", nargs="*", default=None,
                    help="default: docs/strategies.html docs/strategies_merged.html")
    a = ap.parse_args(argv)
    pages = a.pages or [os.path.join(DOCS, "strategies.html"),
                        os.path.join(DOCS, "strategies_merged.html")]
    pages = [p for p in pages if os.path.exists(p)]
    rows = data_rows()
    dem, actual = demoted(rows), counts(rows)

    if a.apply:
        for p in pages:
            n = apply_page(p, dem, actual)
            print("apply: %s - %d demoted row(s) rewritten" % (os.path.basename(p), n))
        # Re-read, because the check must judge the file on disk.
        rows = data_rows()
        dem, actual = demoted(rows), counts(rows)

    if a.check or a.apply:
        problems = []
        for p in pages:
            problems.extend(check_page(p))
        if problems:
            print("RENDER BLOCKED (%d): page advertises a status the gate refuses" % len(problems))
            for x in problems[:40]:
                print("  -", x)
            return 1
        print("RENDER CLEAN: no page advertises a status without both gates "
              "(rows checked in %d page(s))" % len(pages))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
