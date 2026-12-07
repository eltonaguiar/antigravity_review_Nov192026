#!/usr/bin/env python3
"""Stamp the hub's QUARANTINED rows onto the export AND the pages that render them.

docs/strategies.json recomputes each row's status from its own ledger ("status_source": "computed from
ledger"), so it has no concept of the price-identity quarantine the hub applies. docs/strategies.html and
docs/drilldown_v4.html are static renders, so they keep whatever status they were built with. Measured
2026-12-07: exactly four rows disagreed on every surface - R13_meme_rev, FU-04, HERMES-CRYPTO-VOLTREND20,
ET-05 - so the page pill counted "QUARANTINED: 4" while all four rows still advertised ELIMINATED /
ACCUMULATING / OBSERVE, and a reader picking up the export could not tell a row withheld for bad prices from
one that merely ranked low. Moving the pill toward the export, or the export toward the pre-quarantine
ladder, fixes the symptom in the wrong direction: the hub is the ledger of record, so both surfaces move to it.

This tool closes that gap and nothing else. For rows the hub marks QUARANTINED it copies the status and the
quarantine fields (quarantined, counts_as_evidence, status_before_quarantine, quarantine_reason,
quarantined_at), stamps
the same status onto the matching row of both renders, recomputes the export counts block and the page pills
FROM THE EXPORT so the two cannot drift, and leaves every other field and row untouched.

    python tools/reconcile_strategies_status.py            # apply
    python tools/reconcile_strategies_status.py --check    # exit 1 on drift, writes nothing
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
EXPORT = os.path.join(DOCS, "strategies.json")
PAGE_STRATEGIES = os.path.join(DOCS, "strategies.html")
PAGE_DRILLDOWN = os.path.join(DOCS, "drilldown_v4.html")

QSTATUS = "QUARANTINED"
#: every status the hub page prints a pill for, in the order the page prints them
PILL_ORDER = ["CANDIDATE", "ACCUMULATING", "OBSERVE", "ELIMINATED",
              "BLOCKED_ON_DATA", "GATE", "RETIRED", QSTATUS]
SHORT_NOTE = "price identity failed &middot; excluded from evidence"

ROW_RE = re.compile(r"<tr class='row'[\s\S]*?</tr>")
CARD_OPEN_RE = re.compile(r"<div class='card' id='([^']+)'>")
ROW_ID_RE = re.compile(r"&quot;id&quot;: &quot;([^&]+)&quot;")
STATUS_ATTR_RE = re.compile(r"data-status='([A-Z_]+)'")
DETAIL_STATUS_RE = re.compile(r"&quot;status&quot;: &quot;([A-Z_]+)&quot;")
ST_CELL_RE = re.compile(r"<td class='st s-[A-Z_]+'>[\s\S]*?</td>")
#: the cell's own label + the spans the generator put after it (benchmark, holdout and evidence chips)
ST_OPEN_RE = re.compile(r"<td class='st s-[A-Z_]+'>(?P<label>[^<]*)(?P<rest>[\s\S]*?)</td>")
#: the prefix this tool injects, so a second run can strip and rebuild it instead of stacking notes
INJECTED_RE = re.compile(
    r"^<br><span class='stale' title='[^']*'>price identity failed &middot; excluded from evidence</span>"
    r"<br><span class='rule'>pre-quarantine: (?P<before>[^<]*)</span>")
DRILL_STATUS_RE = re.compile(r"<div>status <b>[A-Z_]+</b></div>")
PILL_RE = re.compile(r"(<span class='pill'[^>]*>)(%s): (\d+)" % "|".join(PILL_ORDER))


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def read(p):
    with open(p, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def write(p, text):
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def esc(text):
    """Escape a hub sentence for a single-quoted HTML attribute or body text."""
    return html.escape(str(text or ""), quote=True)


def quarantined_rows(hub):
    """id -> {before, reason} for every row the price-identity gate withheld."""
    out = {}
    for r in hub.get("strategies") or []:
        if str(r.get("status") or "").upper() != QSTATUS:
            continue
        out[str(r.get("id"))] = {
            "before": str(r.get("status_before_quarantine") or r.get("ladder_recomputed") or ""),
            "reason": str(r.get("quarantine_reason") or ""),
            "at": str(r.get("quarantined_at") or ""),
        }
    return out


def counts_of(rows):
    return dict(sorted(Counter(str(r.get("status") or "") for r in rows).items()))


# --------------------------------------------------------------------------- export

def sync_export(hub, export, quars):
    """Stamp the quarantine fields and recompute counts; return (changes, old_counts, new_counts)."""
    rows = export.get("rows") or []
    by_id = {str(r.get("id")): r for r in rows if r.get("id")}
    changes = []
    for rid, q in quars.items():
        row = by_id.get(rid)
        if row is None:
            continue  # absent is a different defect; --check reports it, apply never invents a row
        before = {k: row.get(k) for k in ("status", "quarantined", "counts_as_evidence",
                                          "status_before_quarantine", "quarantine_reason")}
        if str(before["status"] or "").upper() != QSTATUS:
            row["status"] = QSTATUS
            row["status_source"] = (
                "hub quarantine (price identity failed); export ladder would have said %s"
                % (row.get("ladder_recomputed") or before["status"] or "unknown"))
        if before["quarantined"] is not True:
            row["quarantined"] = True
        if before["counts_as_evidence"] is not False:
            row["counts_as_evidence"] = False
        if not before["status_before_quarantine"]:
            row["status_before_quarantine"] = q["before"] or before["status"] or "unknown"
        if not before["quarantine_reason"]:
            row["quarantine_reason"] = q["reason"]
        if q["at"] and not row.get("quarantined_at"):
            row["quarantined_at"] = q["at"]
        after = {k: row.get(k) for k in before}
        if after != before:
            changes.append({"id": rid, "before": before, "after": after})
    old_counts = dict(export.get("counts") or {})
    actual = counts_of(rows)
    # keep the shipped key order so a re-run that changes no count is a no-op diff
    new_counts = {k: actual[k] for k in list(old_counts) + sorted(actual) if k in actual and actual[k]}
    export["counts"] = new_counts
    export["quarantine_reconciled"] = {
        "from_hub": os.path.basename(HUB),
        "hub_generated_at": hub.get("generated_at"),
        "rows_stamped": sorted(quars),
        "fields": ["status", "quarantined", "counts_as_evidence",
                   "status_before_quarantine", "quarantine_reason", "quarantined_at"],
        "rule": "only rows the hub marks QUARANTINED are stamped; every other field is untouched",
    }
    return changes, old_counts, new_counts


def export_problems(hub, export, quars):
    rows = export.get("rows") or []
    by_id = {str(r.get("id")): r for r in rows if r.get("id")}
    bad = []
    for rid in sorted(quars):
        row = by_id.get(rid)
        if row is None:
            bad.append("export: %s missing" % rid)
            continue
        if str(row.get("status") or "").upper() != QSTATUS:
            bad.append("export: %s is %s, hub says %s" % (rid, row.get("status"), QSTATUS))
        if row.get("quarantined") is not True:
            bad.append("export: %s lacks quarantined=true" % rid)
        if row.get("counts_as_evidence") is not False:
            bad.append("export: %s lacks counts_as_evidence=false" % rid)
        if not row.get("status_before_quarantine"):
            bad.append("export: %s lacks status_before_quarantine" % rid)
        if not row.get("quarantine_reason"):
            bad.append("export: %s lacks quarantine_reason" % rid)
        if quars[rid]["at"] and not row.get("quarantined_at"):
            bad.append("export: %s lacks quarantined_at" % rid)
    actual = counts_of(rows)
    declared = dict(export.get("counts") or {})
    if declared != actual:
        bad.append("export: counts block says %s, rows count %s" % (declared, actual))
    hub_counts = hub.get("status_counts") or hub.get("counts") or {}
    if hub_counts:
        diff = {k: (actual.get(k, 0), hub_counts.get(k, 0))
                for k in set(actual) | set(hub_counts)
                if actual.get(k, 0) != hub_counts.get(k, 0)}
        if diff:
            bad.append("export: counts disagree with the hub ledger (export, hub) %s" % diff)
    return bad


# --------------------------------------------------------------------------- renders

def _quar_cell(cell, q):
    """Rebuild a status cell as QUARANTINED, keeping every span the generator put there.

    The trailing spans carry the row's own evidence chips (HEADLINE OFF, SHARED LEDGER, the benchmark
    verdict, the holdout state). Dropping them would silently delete flags other gates count on this
    page, so the quarantine note is prepended and the rest is preserved verbatim.
    """
    m = ST_OPEN_RE.search(cell)
    label, rest = (m.group("label").strip(), m.group("rest")) if m else ("", "")
    injected = INJECTED_RE.match(rest)
    if injected:  # re-run: undo the previous injection so the cell is rebuilt, not stacked
        label, rest = injected.group("before").strip(), rest[injected.end():]
    before = label if label and label != QSTATUS else (q["before"] or "unrecorded")
    head = ("<td class='st s-%s'>%s<br><span class='stale' title='%s'>%s</span>"
            "<br><span class='rule'>pre-quarantine: %s</span>"
            % (QSTATUS, QSTATUS, esc(q["reason"]), SHORT_NOTE, esc(before)))
    return head + rest + "</td>"


def sync_strategies_page(text, quars, counts):
    """Stamp the four rows + the panel detail, then the pills. Returns (text, changes)."""
    changes = []

    def fix_row(m):
        chunk = m.group(0)
        mid = ROW_ID_RE.search(chunk)
        if not mid or mid.group(1) not in quars:
            return chunk
        rid = mid.group(1)
        old = STATUS_ATTR_RE.search(chunk).group(1)
        new = STATUS_ATTR_RE.sub("data-status='%s'" % QSTATUS, chunk, count=1)
        new = ST_CELL_RE.sub(lambda _m: _quar_cell(_m.group(0), quars[rid]), new, count=1)
        new = DETAIL_STATUS_RE.sub("&quot;status&quot;: &quot;%s&quot;" % QSTATUS, new, count=1)
        if new != chunk:
            changes.append({"surface": os.path.basename(PAGE_STRATEGIES), "id": rid, "before": old})
        return new

    text = ROW_RE.sub(fix_row, text)

    def fix_pill(m):
        label, n = m.group(2), int(m.group(3))
        want = counts.get(label, 0)
        if n != want:
            changes.append({"surface": os.path.basename(PAGE_STRATEGIES), "pill": label,
                            "before": n, "after": want})
            return m.group(1) + "%s: %d" % (label, want)
        return m.group(0)

    return PILL_RE.sub(fix_pill, text), changes


def _cards(text):
    """(start, end, id) for every drilldown card, block-delimited by the next card open."""
    opens = [(m.start(), m.group(1)) for m in CARD_OPEN_RE.finditer(text)]
    for i, (start, rid) in enumerate(opens):
        end = opens[i + 1][0] if i + 1 < len(opens) else len(text)
        yield start, end, rid


def sync_drilldown(text, quars):
    changes = []
    out, cursor = [], 0
    for start, end, rid in _cards(text):
        if rid not in quars:
            continue
        chunk = text[start:end]
        q = quars[rid]
        new = DRILL_STATUS_RE.sub("<div>status <b>%s</b></div>" % QSTATUS, chunk, count=1)
        if "quarantined:" not in new:
            note = ("<div class='meta'>quarantined: %s &mdash; %s</div>"
                    % (esc(q["before"] or "unrecorded"), esc(q["reason"])))
            # place the note at the end of this card, immediately before the next card opens
            tail = new.rfind("</div>")
            new = new[:tail] + note + new[tail:]
        if new != chunk:
            changes.append({"surface": os.path.basename(PAGE_DRILLDOWN), "id": rid,
                            "before": "card status"})
        out.append(text[cursor:start])
        out.append(new)
        cursor = end
    out.append(text[cursor:])
    return "".join(out), changes


def render_problems(export, quars):
    """Anything a reader would still see that contradicts the hub quarantine."""
    bad = []
    rows = export.get("rows") or []
    by_id = {str(r.get("id")): r for r in rows if r.get("id")}
    counts = counts_of(rows)

    text = read(PAGE_STRATEGIES)
    page_status = {}
    for chunk in ROW_RE.findall(text):
        mid = ROW_ID_RE.search(chunk)
        s = STATUS_ATTR_RE.search(chunk)
        if mid and s:
            page_status[mid.group(1)] = s.group(1)
    for rid in sorted(by_id):
        want = str(by_id[rid].get("status") or "").upper()
        got = page_status.get(rid)
        if got is None:
            bad.append("strategies.html: row %s missing" % rid)
        elif got != want:
            bad.append("strategies.html: %s rendered as %s, export says %s" % (rid, got, want))
    for rid in sorted(quars):
        chunk = next((c for c in ROW_RE.findall(text)
                      if (ROW_ID_RE.search(c) or [None, ""])[1] == rid), None)
        if chunk is None:
            continue
        cell = ST_CELL_RE.search(chunk)
        if not cell or "s-%s" % QSTATUS not in cell.group(0):
            bad.append("strategies.html: %s status cell is not styled s-%s" % (rid, QSTATUS))
        det = DETAIL_STATUS_RE.search(chunk)
        if not det or det.group(1) != QSTATUS:
            bad.append("strategies.html: %s panel detail still says %s"
                       % (rid, det.group(1) if det else "nothing"))
    for m in PILL_RE.finditer(text):
        want = counts.get(m.group(2), 0)
        if int(m.group(3)) != want:
            bad.append("strategies.html: %s pill says %s, export says %d"
                       % (m.group(2), m.group(3), want))

    if os.path.exists(PAGE_DRILLDOWN):
        dtext = read(PAGE_DRILLDOWN)
        for start, end, rid in _cards(dtext):
            if rid not in quars:
                continue
            st = DRILL_STATUS_RE.search(dtext[start:end])
            if not st or QSTATUS not in st.group(0):
                bad.append("drilldown_v4.html: %s card still says %s"
                           % (rid, st.group(0) if st else "nothing"))
    return bad


# --------------------------------------------------------------------------- plumbing

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if any quarantined row is unmasked on the export or a render")
    ap.add_argument("--report", default=os.path.join(
        DOCS, "review_2026-12-07", "strategies_json_quarantine_reconcile.json"))
    a = ap.parse_args(argv)

    hub, export = load(HUB), load(EXPORT)
    quars = quarantined_rows(hub)

    if a.check:
        bad = export_problems(hub, export, quars) + render_problems(export, quars)
        if bad:
            print("FAIL: %d drift(s) between the hub quarantine and the published export/render:"
                  % len(bad))
            for b in bad[:25]:
                print("  -", b)
            return 1
        print("OK: %d quarantined row(s) masked on the export and both renders; "
              "counts and pills agree" % len(quars))
        return 0

    changes, old_counts, new_counts = sync_export(hub, export, quars)
    write(EXPORT, json.dumps(export, indent=1))

    render_changes = []
    if os.path.exists(PAGE_STRATEGIES):
        before = read(PAGE_STRATEGIES)
        after, ch = sync_strategies_page(before, quars, new_counts)
        if after != before:
            write(PAGE_STRATEGIES, after)
        render_changes += ch
    if os.path.exists(PAGE_DRILLDOWN):
        before = read(PAGE_DRILLDOWN)
        after, ch = sync_drilldown(before, quars)
        if after != before:
            write(PAGE_DRILLDOWN, after)
        render_changes += ch

    os.makedirs(os.path.dirname(a.report), exist_ok=True)
    write(a.report, json.dumps({
        "schema": "strategies-quarantine-reconcile/2",
        "hub": os.path.relpath(HUB, ROOT),
        "export": os.path.relpath(EXPORT, ROOT),
        "renders": [os.path.relpath(p, ROOT) for p in (PAGE_STRATEGIES, PAGE_DRILLDOWN)
                    if os.path.exists(p)],
        "hub_generated_at": hub.get("generated_at"),
        "rows": {rid: {"status_before_quarantine": q["before"],
                       "quarantine_reason": q["reason"],
                       "quarantined_at": q["at"]} for rid, q in sorted(quars.items())},
        "export_changes": changes,
        "render_changes": render_changes,
        "counts_before": old_counts,
        "counts_after": new_counts,
        "rule": ("status and the four quarantine fields come from the hub; every other export field "
                 "is untouched; pills are recomputed from the export so they cannot drift"),
    }, indent=1))

    print("export rows stamped: %d  counts %s -> %s" % (len(changes), old_counts, new_counts))
    print("render changes: %d (%s)" % (len(render_changes),
                                       ", ".join(sorted({str(c.get("pill") or c.get("id"))
                                                         for c in render_changes}))))
    print("report:", os.path.relpath(a.report, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
