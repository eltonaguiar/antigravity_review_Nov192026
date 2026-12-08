#!/usr/bin/env python3
"""Audit the hub page against the hub JSON: counts, taxonomy, banners, derived tab.

The 2026-12-08 audit (docs/review_2026-12-08/hub_entry_audit.json) found the page
advertising CANDIDATE 74 / ACCUMULATING 70 in a hand-typed legend while the hub
JSON that drives every row carried 0 CANDIDATE (18 on the next rebuild), and a
status INSUFFICIENT_EVIDENCE that the page's STATUS_META did not define at all.
The tab label said 74, a third render said 27. Nothing compared them, so the
page could advertise a count no artifact contained.

This tool compares them, in one place, from the artifacts:

  * docs/strategies_hub.json is the source of record (the hub is the ledger of
    record - tools/reconcile_strategies_status.py moves the export and the
    renders toward it, not the other way round);
  * every status the hub carries must be defined on the page (taxonomy);
  * every count the page prints - stamped legend cells, the machine-readable
    counts block, the snapshot banner's status clause - must equal the hub's;
  * the derived-status tab's "advertised live" count must equal the number of
    hub rows holding CANDIDATE/FORWARD/PROVEN, and its label may carry no typed
    number (that is how 74 survived a data fix);
  * the row-eligibility section is kept from the original audit so downstream
    readers keep the per-row view of which requirement each row fails.

    python tools/hub_entry_audit.py            # write the JSON artifact
    python tools/hub_entry_audit.py --check    # exit 1 unless every check passes
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
PAGE = os.path.join(DOCS, "strategies_merged.html")
DERIVED_PAGE = os.path.join(DOCS, "status_derived.html")
DERIVED_JSON = os.path.join(DOCS, "status_derivation.json")
OUT = os.path.join(DOCS, "review_2026-12-08", "hub_entry_audit.json")
SOURCE_PAGE = "https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html"

LIVE_STATUSES = ("PROVEN", "FORWARD", "CANDIDATE")
CELL_RE = re.compile(r'\bdata-count="([A-Z_]+)"')
META_RE = re.compile(r"\[['\"]([A-Z_]+)['\"],\s*'(#[0-9a-fA-F]{6})',\s*'((?:[^'\\]|\\.)*)'\]")
BLOCK_RE = re.compile(r'<script type="application/json" id="hub-status-counts">\s*(\{.*?\})\s*</script>', re.S)
BANNER_RE = re.compile(r'<div id="snapshot-banner".*?</div>', re.S)
BANNER_STATUS_RE = re.compile(r'\b([A-Z][A-Z_]{2,})\s+(\d+)\b')
KPI_RE = re.compile(r'<div class="kpi"><b>([^<]+)</b><span>([^<]+)</span></div>')
LABEL_RE = re.compile(r'data-tab="dstatus"[^>]*>([^<]*)</button>')


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def iter_cells(text):
    """Yield (inner, key) for every <td data-count=...>, quote-aware on the tag."""
    pos = 0
    while True:
        i = text.find("<td", pos)
        if i < 0:
            return
        j, quote = i + 3, None
        while j < len(text):
            ch = text[j]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in ('"', "'"):
                quote = ch
            elif ch == ">":
                break
            j += 1
        tag = text[i:j + 1]
        k = text.find("</td>", j)
        if k < 0:
            return
        m = CELL_RE.search(tag)
        if m:
            yield text[j + 1:k].strip(), m.group(1)
        pos = k + len("</td>")


def status_meta(page_text):
    i = page_text.find("var STATUS_META = [")
    if i < 0:
        return {}
    j = page_text.find("];", i)
    return {m.group(1): {"colour": m.group(2),
                         "definition": html.unescape(m.group(3)).replace("\\'", "'")}
            for m in META_RE.finditer(page_text[i:j])}


def banner_statuses(page_text):
    m = BANNER_RE.search(page_text)
    if not m:
        return None, None
    body = re.sub(r"<[^>]+>", " ", m.group(0))
    clause = ""
    hit = re.search(r"status ([^;]+);", body)
    if hit:
        clause = hit.group(1)
    return clause, {k: int(v) for k, v in BANNER_STATUS_RE.findall(clause)}


def row_eligibility(rows):
    """Per-row requirement check, kept from the original audit shape."""
    failures, by_status, passing = Counter(), Counter(), []
    for r in rows:
        ev = r.get("evidence") or {}
        n = ev.get("n")
        if n is None:
            n = len(ev.get("trades") or [])
        req = r.get("required_n")
        why = []
        if isinstance(req, int) and isinstance(n, int) and n < req:
            why.append("n_trades %d < required_n %d" % (n, req))
        verdict = str(((r.get("oos") or {}).get("verdict")) or "").upper()
        if verdict == "OOS_WEAK":
            why.append("oos OOS_WEAK")
        if str(r.get("falsifier_state") or "").upper() == "TRIGGERED":
            why.append("falsifier TRIGGERED")
        st = str(r.get("status") or "UNKNOWN").upper()
        if why:
            by_status[st] += 1
            for w in why:
                failures[w] += 1
        else:
            passing.append(str(r.get("id")))
    return {
        "rule": "a row fails if any of: evidence.n < required_n; oos.verdict == OOS_WEAK; "
                "falsifier_state == TRIGGERED. Rows passing this section are not 'validated' - "
                "they pass three mechanical checks only.",
        "total_rows": len(rows),
        "rows_failing_at_least_one_check": sum(by_status.values()),
        "rows_passing_all_checkable": len(passing),
        "passing_ids": passing,
        "failures_by_status": dict(by_status.most_common()),
        "failing_requirement_counts": failures.most_common(60),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--derived-page", default=DERIVED_PAGE)
    ap.add_argument("--derived-json", default=DERIVED_JSON)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true", help="exit 1 unless every check passes")
    a = ap.parse_args(argv)

    hub, page = load(a.hub), read(a.page)
    rows = hub.get("strategies") or hub.get("rows") or []
    hub_counts = Counter(str(r.get("status") or "UNKNOWN").upper() for r in rows)
    declared = {str(k).upper(): int(v) for k, v in (hub.get("status_counts") or {}).items()}
    failures = []

    internal = sorted(k for k in set(declared) | set(hub_counts)
                      if declared.get(k, 0) != hub_counts.get(k, 0))
    if internal:
        failures.append("hub is internally inconsistent: declared status_counts disagree with its rows for %s"
                        % ", ".join(internal))
    if len(rows) != int(hub.get("count") or len(rows)):
        failures.append("hub count field %r disagrees with %d rows" % (hub.get("count"), len(rows)))

    # ---- page taxonomy -----------------------------------------------------
    meta = status_meta(page)
    in_repo_not_on_page = sorted(s for s in hub_counts if s not in meta)
    defined_but_empty = sorted(s for s in meta if s not in hub_counts)
    on_page_not_in_repo = defined_but_empty
    if in_repo_not_on_page:
        failures.append("page cannot render hub status(es): %s" % ", ".join(in_repo_not_on_page))

    # ---- stamped counts ----------------------------------------------------
    cells = {}
    for inner, key in iter_cells(page):
        cells[key] = inner
    if not cells:
        failures.append("page legend carries no data-count cells - counts are typed, not derived")
    stamped = {}
    for key in sorted(set(hub_counts) | {k for k in cells if k in hub_counts}):
        shown = cells.get(key)
        if shown is None:
            failures.append("page has no count cell for hub status %s" % key)
            continue
        if not re.fullmatch(r"\d+", shown or ""):
            failures.append("count cell %s is not stamped from the hub (shows %r)" % (key, shown))
            continue
        stamped[key] = int(shown)
        if int(shown) != hub_counts.get(key, 0):
            failures.append("page says %s %s, hub says %d" % (key, shown, hub_counts.get(key, 0)))

    block = None
    mb = BLOCK_RE.search(page)
    if not mb:
        failures.append("page has no machine-readable hub-status-counts block")
    else:
        try:
            block = json.loads(mb.group(1))
        except json.JSONDecodeError as exc:
            failures.append("hub-status-counts block is not JSON: %s" % exc)
        else:
            if {k.upper(): v for k, v in (block.get("status_counts") or {}).items()} != dict(hub_counts):
                failures.append("counts block disagrees with the hub's rows")
            if block.get("rows") != len(rows):
                failures.append("counts block says %r rows, hub has %d" % (block.get("rows"), len(rows)))
            if block.get("hub_generated_at") != hub.get("generated_at"):
                failures.append("counts block was stamped from a different hub vintage (%r vs %r)"
                                % (block.get("hub_generated_at"), hub.get("generated_at")))

    # ---- snapshot banner ---------------------------------------------------
    clause, banner_counts = banner_statuses(page)
    if banner_counts is None:
        failures.append("page has no snapshot banner to compare")
        banner_counts = {}
    else:
        for key, want in hub_counts.items():
            got = banner_counts.get(key)
            if got is None:
                failures.append("snapshot banner omits %s (hub has %d)" % (key, want))
            elif got != want:
                failures.append("snapshot banner says %s %d, hub says %d" % (key, got, want))
        for key, got in banner_counts.items():
            if key not in hub_counts and key in meta:
                failures.append("snapshot banner advertises %s %d, hub has 0" % (key, got))

    # ---- the page must read the same JSON that drives the rows -------------
    if not re.search(r"HUB_SOURCE\s*=\s*['\"]strategies_hub\.json['\"]", page):
        failures.append("page does not declare strategies_hub.json as its count source")
    if re.search(r"fetch\(['\"]strategies\.json['\"]\)", page):
        failures.append("page still fetches strategies.json as its count source")

    # ---- derived-status tab ------------------------------------------------
    derived = {"page": os.path.basename(a.derived_page), "checks": []}
    live_in_hub = sum(hub_counts.get(s, 0) for s in LIVE_STATUSES)
    derived["hub_live_rows"] = live_in_hub
    derived["hub_live_statuses"] = list(LIVE_STATUSES)
    label = LABEL_RE.search(page)
    derived["tab_label"] = html.unescape(label.group(1)).strip() if label else None
    if label and re.search(r"\d", derived["tab_label"]):
        failures.append("derived-status tab label still carries a typed count: %r" % derived["tab_label"])
    if os.path.exists(a.derived_page):
        dpage = read(a.derived_page)
        kpis = {k.strip(): v.strip() for v, k in KPI_RE.findall(dpage)}
        derived["kpis"] = kpis
        adv = kpis.get("advertised live")
        derived["page_advertised_live"] = adv
        if adv is None:
            failures.append("derived-status page has no 'advertised live' KPI")
        elif not re.fullmatch(r"\d+", adv) or int(adv) != live_in_hub:
            failures.append("derived-status page advertises %r live rows, hub has %d in %s - re-run "
                            "tools/derive_status.py then tools/build_status_html.py"
                            % (adv, live_in_hub, "/".join(LIVE_STATUSES)))
        if re.search(r"None survives the derivation", dpage) and kpis.get("survive derivation") not in (None, "0"):
            failures.append("derived-status page says 'None survives' while its own KPI says %r survive"
                            % kpis.get("survive derivation"))
    else:
        failures.append("derived-status page %s is missing" % a.derived_page)

    derivation = None
    if os.path.exists(a.derived_json):
        derivation = load(a.derived_json)
        summ = derivation.get("summary") or {}
        derived["status_derivation_advertised_live"] = summ.get("advertised_live")
        derived["status_derivation_generated_at"] = derivation.get("generated_at")
        if summ.get("advertised_live") != live_in_hub:
            failures.append("status_derivation.json advertises %r live rows, hub has %d - re-run "
                            "tools/derive_status.py (it reads the hub's own statuses)"
                            % (summ.get("advertised_live"), live_in_hub))

    payload = {
        "schema": "hub-entry-audit/v1",
        "generator": "tools/hub_entry_audit.py",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_page": SOURCE_PAGE,
        "page_eligibility_rules": {
            **{k: v["definition"] for k, v in meta.items()},
            "counts_rule": "every count on the page is stamped from docs/strategies_hub.json and re-derived in the browser from the same file",
        },
        "crosscheck_repo": {
            "file": "docs/strategies_hub.json",
            "rows": len(rows),
            "generated_at": hub.get("generated_at"),
            "gate_applied_at": hub.get("gate_applied_at"),
            "status_counts": dict(sorted(hub_counts.items())),
            "declared_status_counts": dict(sorted(declared.items())),
        },
        "taxonomy_disagreement": {
            "in_repo_not_on_page": in_repo_not_on_page,
            "on_page_not_in_repo": on_page_not_in_repo,
            "defined_but_empty": defined_but_empty,
            "mismatch": bool(in_repo_not_on_page),
            "note": "on_page_not_in_repo is a defined-but-empty status - legal while it carries a 0 count; "
                    "in_repo_not_on_page means the page cannot render a row the hub carries.",
        },
        "banner_reconciliation": {
            "stamped_legend": stamped,
            "counts_block": (block or {}).get("status_counts"),
            "snapshot_banner": banner_counts,
            "snapshot_banner_clause": clause,
            "hub": dict(sorted(hub_counts.items())),
            "equal": not [f for f in failures if f.startswith(("page says", "page has no count cell",
                                                              "count cell", "counts block",
                                                              "snapshot banner"))],
        },
        "derived_tab": derived,
        "row_eligibility": row_eligibility(rows),
        "failures": failures,
        "verdict": "PASS" if not failures else "FAIL",
        "passing_ids": None,
    }
    payload.pop("passing_ids")

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=1)
        fh.write("\n")
    print("hub: %d rows, %s" % (len(rows), ", ".join("%s %d" % (k, v) for k, v in sorted(hub_counts.items()))))
    print("page: %d count cells, banner clause %r" % (len(cells), clause))
    print("taxonomy: missing on page=%s defined-but-empty=%s"
          % (in_repo_not_on_page, defined_but_empty))
    print("verdict: %s (%d failure(s)) -> %s" % (payload["verdict"], len(failures), a.out))
    for f in failures:
        print("  FAIL " + f)
    if a.check and failures:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
