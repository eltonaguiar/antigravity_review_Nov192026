#!/usr/bin/env python3
"""Keep WITHDRAWN_FROM_FORWARD_SET rows out of gated labels on every surface.

The defect this closes (2026-12-27): HEN-TAC-EQ-MOM12 and HEN-TAC-EQ-DONCH55
were withdrawn from the forward pre-registration after their point-in-time
universe re-run failed (universe_re_scope.status == WITHDRAWN_FROM_FORWARD_SET),
yet their hub rows still carried status CANDIDATE.  The PBO/DSR gate passes on
their backtest ledger, and tools/reconcile_dsr_gate_status.py restored the label
from that gate alone, ignoring the withdrawal recorded on the same row.  The
export (docs/strategies.json) and the static renders (docs/strategies.html,
docs/drilldown_v4.html) repeated the label.

A row withdrawn from the forward set is not a forward candidate.  Its label is
OBSERVE (the ladder's research-only status) even when the PBO/DSR gate passes.

This tool rewrites the hub row, the flat export row and the static render labels
for every withdrawn row, recomputes the status counts from the hub rows, and can
be run read-only:

    python tools/reconcile_withdrawn_status.py           # apply
    python tools/reconcile_withdrawn_status.py --check   # exit 1 on drift
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hub_freshness as HF  # noqa: E402
import pbo_dsr_policy as policy  # noqa: E402
import remint_hub_dsr as hubio  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
EXPORT = os.path.join(DOCS, "strategies.json")
PAGES = (
    os.path.join(DOCS, "strategies.html"),
    os.path.join(DOCS, "drilldown_v4.html"),
)
WITHDRAWN = "WITHDRAWN_FROM_FORWARD_SET"
STATUS = policy.RESEARCH_ONLY_STATUS  # OBSERVE

ROW_RE = re.compile(r"<tr class='row'[\s\S]*?</tr>")
CARD_RE = re.compile(r"<div class='card' id='([^']+)'>[\s\S]*?(?=<div class='card' id=|\Z)")
DETAIL_ATTR_RE = re.compile(r"data-detail='([^']*)'")

#: Fields the embedded data-detail payload must carry from the hub row
#: (tools/render_review_rows.py verifies status and status_source).
DETAIL_SYNC_FIELDS = ("status", "status_source", "status_note", "dsr_gate")


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def is_withdrawn(row):
    urs = row.get("universe_re_scope")
    return isinstance(urs, dict) and str(urs.get("status") or "").upper() == WITHDRAWN


def withdrawn_rows(hub):
    return [r for r in (hub.get("strategies") or []) if is_withdrawn(r)]


def canonical_targets(rows):
    """Withdrawn rows that pass the PBO/DSR gate (the ones the gate restored).

    EQ-09 is withdrawn AND fails the gate, so its row already carries the gate's
    own fail text and must not be rewritten. The canonical withdrawal text is
    for rows whose passing gate would otherwise justify a gated label.
    """
    out = []
    for r in rows:
        if not is_withdrawn(r):
            continue
        if str(r.get("status") or "").upper() in policy.GATED_STATUSES:
            out.append(r)
        elif (r.get("dsr_gate") or {}).get("pass") is True:
            out.append(r)
    return out


def canonical_fields(row):
    """The status, status_source and status_note a withdrawn row must carry."""
    urs = row.get("universe_re_scope") or {}
    why = str(urs.get("why") or "the point-in-time universe re-run failed")
    ev = row.get("evidence") or {}
    dsr = row.get("dsr_gate") or {}
    at = dsr.get("dsr") or ev.get("dsr_at_n") or {}
    src = ("pbo-dsr gate PASS on the declared basis (dsr %s @110, %s @296; pbo_row %s) "
           "BUT the row is WITHDRAWN_FROM_FORWARD_SET: %s; a withdrawn row is not a "
           "forward candidate and stays %s"
           % (at.get("110"), at.get("296"), dsr.get("pbo_row"), why, STATUS))
    note = ("withdrawn from CANDIDATE: WITHDRAWN from the forward pre-registration - %s. "
            "The PBO/DSR gate passes, but a withdrawn row is not a forward candidate and "
            "stays %s." % (why, STATUS))
    gate = dict(dsr) if dsr else {}
    gate["pass"] = True if dsr.get("pass") is None else dsr.get("pass")
    gate["restored_from"] = STATUS
    gate["withdrawn_from_forward"] = True
    gate["gate_note"] = ("gate passes, but the row is withdrawn from the forward set; "
                         "status stays %s" % STATUS)
    return STATUS, src, note, gate


def recompute_counts(rows, prior=None):
    c = Counter(str(r.get("status") or "UNKNOWN").upper() for r in rows)
    order = list(prior.keys()) if isinstance(prior, dict) else sorted(c)
    out = {k: c.get(k, 0) for k in order}
    for k in sorted(c):
        if k not in out:
            out[k] = c[k]
    return out


def write_json_like(path, doc):
    indent, crlf, trailing = hubio._shape(path)
    hubio._write_atomic(path, hubio._dump_like(doc, indent, crlf, trailing))


def apply_row(row):
    st, src, note, gate = canonical_fields(row)
    changed = False
    for k, v in (("status", st), ("status_source", src), ("status_note", note), ("dsr_gate", gate)):
        if row.get(k) != v:
            row[k] = v
            changed = True
    return changed


# ----------------------------------------------------------------- surfaces
def _escape_detail(detail, ascii_mode):
    return html.escape(json.dumps(detail, ensure_ascii=ascii_mode), quote=True)


def _update_detail(chunk, hub_row):
    """Keep the page row's embedded data-detail JSON truthful about status."""
    m = DETAIL_ATTR_RE.search(chunk)
    if not m:
        return chunk
    raw = m.group(1)
    try:
        detail = json.loads(html.unescape(raw))
    except ValueError:
        return chunk
    mode = next((mode for mode in (True, False) if _escape_detail(detail, mode) == raw), None)
    if mode is None:
        return chunk
    new = dict(detail)
    changed = False
    for k in DETAIL_SYNC_FIELDS:
        if k in hub_row and (k in new or k in ("status", "status_source")) and new.get(k) != hub_row[k]:
            new[k] = hub_row[k]
            changed = True
    if not changed:
        return chunk
    new_raw = _escape_detail(new, mode)
    return DETAIL_ATTR_RE.sub(lambda mm: "data-detail='%s'" % new_raw, chunk, count=1)


def sync_pages(pages, withdrawn_ids, counts, check_only, hub_by_id=None):
    hub_by_id = hub_by_id or {}
    drifted = []
    for path in pages:
        if not os.path.exists(path):
            continue
        t = read(path)
        out = t
        if path.endswith("strategies.html"):
            def fix_row(m):
                chunk = m.group(0)
                rid = next((rid for rid in withdrawn_ids
                            if ("&quot;id&quot;: &quot;%s&quot;" % rid) in chunk), None)
                if rid is None:
                    return chunk
                c = chunk
                c = c.replace("data-status='CANDIDATE'", "data-status='%s'" % STATUS)
                c = c.replace("&quot;status&quot;: &quot;CANDIDATE&quot;",
                              "&quot;status&quot;: &quot;%s&quot;" % STATUS, 1)
                c = c.replace("<td class='st s-CANDIDATE'>CANDIDATE",
                              "<td class='st s-%s'>%s" % (STATUS, STATUS), 1)
                return _update_detail(c, hub_by_id.get(rid, {}))
            out = ROW_RE.sub(fix_row, out)
            out = re.sub(r"(<span class='pill'>)CANDIDATE: \d+",
                         lambda m: m.group(1) + "CANDIDATE: %d" % counts.get("CANDIDATE", 0), out)
            out = re.sub(r"(<span class='pill'>)OBSERVE: \d+",
                         lambda m: m.group(1) + "OBSERVE: %d" % counts.get("OBSERVE", 0), out)
            out = re.sub(
                r"status \d+ CANDIDATE / \d+ ACCUMULATING / \d+ OBSERVE / \d+ ELIMINATED"
                r" / \d+ BLOCKED_ON_DATA / \d+ RETIRED / \d+ GATE",
                "status %d CANDIDATE / %d ACCUMULATING / %d OBSERVE / %d ELIMINATED"
                " / %d BLOCKED_ON_DATA / %d RETIRED / %d GATE"
                % (counts.get("CANDIDATE", 0), counts.get("ACCUMULATING", 0),
                   counts.get("OBSERVE", 0), counts.get("ELIMINATED", 0),
                   counts.get("BLOCKED_ON_DATA", 0), counts.get("RETIRED", 0),
                   counts.get("GATE", 0)), out)
        elif path.endswith("drilldown_v4.html"):
            def fix_card(m):
                chunk = m.group(0)
                if m.group(1) not in withdrawn_ids:
                    return chunk
                return chunk.replace("<div>status <b>CANDIDATE</b></div>",
                                     "<div>status <b>%s</b></div>" % STATUS, 1)
            out = CARD_RE.sub(fix_card, out)

        if out != t and not check_only:
            write(path, out)

        # Always verify the file on disk: in check mode `out` is only what a
        # rewrite WOULD produce, and judging that would hide the drift.
        t2 = read(path)
        name = os.path.basename(path)
        if path.endswith("strategies.html"):
            for chunk in ROW_RE.findall(t2):
                for rid in withdrawn_ids:
                    if ("&quot;id&quot;: &quot;%s&quot;" % rid) not in chunk:
                        continue
                    if ("data-status='CANDIDATE'" in chunk
                            or "&quot;status&quot;: &quot;CANDIDATE&quot;" in chunk
                            or "s-CANDIDATE'>CANDIDATE" in chunk):
                        drifted.append("%s: %s still labelled CANDIDATE" % (name, rid))
                    hub_row = hub_by_id.get(rid)
                    dm = DETAIL_ATTR_RE.search(chunk)
                    if hub_row is not None and dm:
                        try:
                            detail = json.loads(html.unescape(dm.group(1)))
                        except ValueError:
                            detail = None
                        if detail is None:
                            drifted.append("%s: %s data-detail unreadable" % (name, rid))
                        else:
                            for k in ("status", "status_source"):
                                if k in hub_row and detail.get(k) != hub_row.get(k):
                                    drifted.append("%s: %s data-detail %s lags the hub row" % (name, rid, k))
            m = re.search(r"<span class='pill'>CANDIDATE: (\d+)", t2)
            if m and int(m.group(1)) != counts.get("CANDIDATE", 0):
                drifted.append("%s: CANDIDATE pill says %s, hub says %d"
                               % (name, m.group(1), counts.get("CANDIDATE", 0)))
            m = re.search(r"<span class='pill'>OBSERVE: (\d+)", t2)
            if m and int(m.group(1)) != counts.get("OBSERVE", 0):
                drifted.append("%s: OBSERVE pill says %s, hub says %d"
                               % (name, m.group(1), counts.get("OBSERVE", 0)))
        elif path.endswith("drilldown_v4.html"):
            for m in CARD_RE.finditer(t2):
                if m.group(1) in withdrawn_ids and "<div>status <b>CANDIDATE</b></div>" in m.group(0):
                    drifted.append("%s: %s still status CANDIDATE" % (name, m.group(1)))
    return drifted


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--export", default=EXPORT)
    a = ap.parse_args(argv)

    hub = load(a.hub)
    rows = hub.get("strategies") or []
    wrows = withdrawn_rows(hub)
    crows = canonical_targets(rows)
    wids = [str(r.get("id")) for r in wrows]
    cids = [str(r.get("id")) for r in crows]

    problems = []
    for r in wrows:
        if str(r.get("status") or "").upper() in policy.GATED_STATUSES:
            problems.append("hub %s: status %s on a WITHDRAWN_FROM_FORWARD_SET row"
                            % (r.get("id"), r.get("status")))
    for r in crows:
        st, src, note, gate = canonical_fields(r)
        if r.get("status") != st or r.get("status_source") != src or r.get("status_note") != note:
            problems.append("hub %s: status fields are not the canonical withdrawal text" % r.get("id"))

    # export
    export = load(a.export) if os.path.exists(a.export) else {"rows": []}
    ex_problems = []
    for r in export.get("rows") or []:
        if str(r.get("id")) in wids and str(r.get("status") or "").upper() in policy.GATED_STATUSES:
            ex_problems.append("export %s: status %s on a withdrawn row" % (r.get("id"), r.get("status")))
        if str(r.get("id")) in cids:
            base = next(h for h in crows if str(h.get("id")) == str(r.get("id")))
            st, src, note, gate = canonical_fields(base)
            if r.get("status_source") != src or r.get("status_note") != note:
                ex_problems.append("export %s: status fields are not the canonical withdrawal text" % r.get("id"))

    hub_counts = recompute_counts(rows, hub.get("status_counts"))
    export_counts = recompute_counts(export.get("rows") or [], export.get("counts"))

    if a.check:
        if hub.get("status_counts") != hub_counts:
            problems.append("hub status_counts %s != rows %s" % (hub.get("status_counts"), hub_counts))
        problems += ex_problems
        if "counts" in export and export.get("counts") != export_counts:
            problems.append("export counts %s != rows %s" % (export.get("counts"), export_counts))
        problems += sync_pages(PAGES, set(wids), hub_counts, check_only=True,
                               hub_by_id={str(r.get("id")): r for r in rows})
        if problems:
            print("WITHDRAWN STATUS BLOCKED (%d):" % len(problems))
            for p in problems:
                print("  -", p)
            return 1
        print("OK: %d withdrawn row(s) (%s), %d gate-restored (%s) carry OBSERVE on hub, export and renders"
              % (len(wids), ", ".join(wids), len(cids), ", ".join(cids)))
        return 0

    changed = False
    for r in crows:
        changed |= apply_row(r)
    hub_counts = recompute_counts(rows, hub.get("status_counts"))
    if changed or hub.get("status_counts") != hub_counts:
        hub["status_counts"] = hub_counts
        if "counts" in hub:
            hub["counts"] = hub_counts
        HF.advance(hub)
        write_json_like(a.hub, hub)
        print("hub: updated %s" % ", ".join(cids) if cids else "hub: counts updated")

    ex_changed = False
    for r in export.get("rows") or []:
        if str(r.get("id")) in cids:
            base = next(h for h in crows if str(h.get("id")) == str(r.get("id")))
            st, src, note, gate = canonical_fields(base)
            for k, v in (("status", st), ("status_source", src), ("status_note", note), ("dsr_gate", gate)):
                if r.get(k) != v:
                    r[k] = v
                    ex_changed = True
    export_counts = recompute_counts(export.get("rows") or [], export.get("counts"))
    if ex_changed or export.get("counts") != export_counts:
        export["counts"] = export_counts
        write_json_like(a.export, export)
        print("export: updated %s" % ", ".join(cids) if cids else "export: counts updated")

    drift = sync_pages(PAGES, set(wids), hub_counts, check_only=False,
                       hub_by_id={str(r.get("id")): r for r in rows})
    if drift:
        for d in drift:
            print("  -", d)
        return 1
    print("reconcile_withdrawn_status: %d withdrawn row(s), %d gate-restored -> %s on hub, export and renders"
          % (len(wids), len(cids), STATUS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
