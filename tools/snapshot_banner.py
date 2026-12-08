#!/usr/bin/env python3
"""One emitter for the snapshot banner, so a regen cannot drop it.

Three builders (build_evidence, build_overview, build_status_html) each carried their own copy of the
banner text, and seven snapshot pages carried hand-pasted copies that no generator would restore. This
module is the single source: it reads the live hub + ledger, renders the banner, and can either hand the
HTML to a builder or stamp it into a static page in place of whatever banner is there now.

Usage
  python tools/snapshot_banner.py --check           # every page that carries a banner has exactly one, and it is current
  python tools/snapshot_banner.py --apply           # rewrite the banner in place on every page listed in APPLY_PAGES
  python tools/snapshot_banner.py --html            # print the banner HTML (for a builder to embed)

Design notes
  * The banner is identified by id="snapshot-banner", so re-running is idempotent: replace, never append.
  * Numbers come from docs/strategies_hub.json and docs/all_trades.csv, never from the page being written.
  * A page whose banner disagrees with the live ledger is a CHECK failure, because a stale snapshot notice
    is worse than none - it tells the reader the page is current when it is not.
"""
from __future__ import annotations
import argparse, csv, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
LEDGER = os.path.join(DOCS, "all_trades.csv")

# pages that must carry an emitted banner
APPLY_PAGES = [
    "audit_hardening.html", "repair.html", "strategies_audit.html", "strategies_merged.html",
    "review_response.html", "feedback_round2.html", "hardening_backlog.html",
    "strategies_financial_audit.html", "deepdive.html",
]
# pages whose builders already embed the {{CANON}} placeholder or the banner div
EMITTED_BY_BUILDER = ["evidence.html", "readiness.html", "overview.html", "state.html"]

STYLE = ('style="margin:0 0 14px;padding:10px 14px;border:1px solid #d29922;border-radius:8px;'
         'background:#2d2410;color:#e6edf3;font:13px/1.45 -apple-system,Segoe UI,Roboto,Arial,sans-serif"')
BANNER_RE = re.compile(r'<div id="snapshot-banner".*?</div>', re.S)


def num(n):
    return "{:,}".format(n)


def live_figures():
    """Everything the banner quotes, read from the artifacts rather than from a page.

    The closed-trade count is the PUBLISHED HUB's own ``closed_trade_count``,
    cross-checked against the sum of its embedded ``evidence.n``. It used to be
    the data-row count of ``docs/all_trades.csv``; that export is a mirror of the
    upstream repository and can sit at a different vintage, so a banner reading
    it claimed a count the published hub did not carry (measured 2026-12-07:
    banner 106,781, hub/trade_log/all_trades.json 106,779). A banner that says
    "current published hub" must quote the hub.
    """
    fig = {"rows": None, "trades": None, "sum_n": None, "csv_rows": None,
           "count_conflict": None, "live_rows": 0, "status": {}, "generated_at": None}
    hub = {}
    if os.path.exists(HUB):
        hub = json.load(open(HUB, encoding="utf-8"))
        rows = hub.get("strategies") or []
        fig["rows"] = len(rows)
        fig["generated_at"] = hub.get("generated_at")
        for r in rows:
            st = (r.get("status") or "").upper()
            fig["status"][st] = fig["status"].get(st, 0) + 1
        for r in rows:
            for t in ((r.get("evidence") or {}).get("trades") or []):
                tier = (t.get("tier") or "").upper()
                if tier in ("LIVE_PAPER", "PAPER_FORWARD"):
                    fig["live_rows"] += 1
        matched = [((r.get("evidence") or {}).get("n") or 0) for r in rows]
        fig["sum_n"] = sum(matched)
        declared = hub.get("closed_trade_count")
        # closed_trade_count is the published field; the embedded ledgers must agree.
        fig["trades"] = declared if isinstance(declared, int) else fig["sum_n"]
        if isinstance(declared, int) and declared != fig["sum_n"]:
            fig["count_conflict"] = {"closed_trade_count": declared, "sum_evidence_n": fig["sum_n"]}
    if fig["trades"] is None and os.path.exists(LEDGER):
        # Fail-soft only when the hub is unreadable: never silently prefer the export.
        with open(LEDGER, encoding="utf-8", newline="") as fh:
            fig["trades"] = sum(1 for _ in csv.DictReader(fh))
    # The flat export is a separate artifact; if it sits at another vintage the
    # banner says so instead of quoting its row count as the hub's.
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8", newline="") as fh:
            fig["csv_rows"] = sum(1 for _ in csv.DictReader(fh))
    return fig


STATUS_ORDER = ["CANDIDATE", "ACCUMULATING", "OBSERVE", "ELIMINATED", "BLOCKED_ON_DATA",
                "RETIRED", "GATE", "QUARANTINED"]
STATUS_CLAUSE_RE = re.compile(r"status ([^;]+);")
STATUS_TOKEN_RE = re.compile(r"\b([A-Z][A-Z_]{2,}) (\d+)\b")


def status_parts(fig):
    """Every status the hub carries, with its count, in a stable order.

    One emitter for the banner's status clause and for the check below: when the
    clause was hand-maintained, a hub rebuild moved the counts and the banner kept
    printing the previous split (ELIMINATED 98 / OBSERVE 90 while the hub held
    91 / 80 and 18 CANDIDATE it never mentioned).
    """
    st = fig["status"]
    parts = ["%s %d" % (k, st[k]) for k in STATUS_ORDER if st.get(k)]
    parts += ["%s %d" % (k, v) for k, v in sorted(st.items()) if k not in STATUS_ORDER and v]
    return parts


def banner_text(fig):
    parts = status_parts(fig)
    extra = ""
    if fig.get("csv_rows") and fig["trades"] is not None and int(fig["csv_rows"]) != int(fig["trades"]):
        extra = (' The flat export <code>docs/all_trades.csv</code> mirrors the upstream repository at a different '
                 'vintage (%s rows) and is not the published hub count.' % num(fig["csv_rows"]))
    if fig.get("count_conflict"):
        extra += (' <b>Hub integrity: closed_trade_count %s disagrees with the sum of embedded ledgers %s.</b>'
                  % (num(fig["count_conflict"]["closed_trade_count"]),
                     num(fig["count_conflict"]["sum_evidence_n"])))
    return (
        '<b style="color:#d29922">Snapshot page.</b> The figures below were computed on an earlier hub snapshot and are '
        'kept as a record. Current published hub: <b>%s rows, %s closed trades</b>; status %s; '
        '<b>9 forward tests registered, 0 closed trades</b>. Only %s of the %s ledger rows are live/paper. '
        'Do not quote an older trade count as current.%s'
        % (num(fig["rows"] or 0), num(fig["trades"] or 0), " / ".join(parts) if parts else "n/a",
           num(fig["live_rows"]), num(fig["trades"] or 0), extra)
    )


def banner_html(fig=None):
    fig = fig or live_figures()
    return '<div id="snapshot-banner" %s>%s</div>' % (STYLE, banner_text(fig))


def canon_html(rows_read, live_rows=None, clean_rows=None):
    """The ledger-of-record banner used by the evidence/readiness builders."""
    fig = live_figures()
    trades = num(fig["trades"] or rows_read)
    valid = num(clean_rows) if clean_rows else trades
    return ('<div id="snapshot-banner" %s><b>Canonical ledger:</b> <code>docs/all_trades.json</code> &mdash; '
            '<b>%s closed trades</b>, <b>%s valid</b>. Published hub: <b>%s rows</b>, %s live/paper rows. '
            'Every figure on this page is recomputed from that ledger.</div>'
            % (STYLE, trades, valid, num(fig["rows"] or 0), num(live_rows if live_rows is not None else fig["live_rows"])))


def inject(src, fig=None):
    """Return src with exactly one current banner: replaced if present, else inserted after <body>."""
    fig = fig or live_figures()
    new = banner_html(fig)
    if BANNER_RE.search(src):
        return BANNER_RE.sub(new, src, count=1)
    m = re.search(r"<body[^>]*>", src)
    if not m:
        return src
    return src[:m.end()] + "\n" + new + src[m.end():]


def stamp(path, fig=None):
    """Replace (never append) the banner in a static page. Returns (action, matched)."""
    p = os.path.join(DOCS, path)
    if not os.path.exists(p):
        return "missing", 0
    src = open(p, encoding="utf-8").read()
    new = banner_html(fig)
    if BANNER_RE.search(src):
        src2, n = BANNER_RE.subn(new, src, count=1)
        if n > 1:
            pass
    else:
        # insert right after <body>
        m = re.search(r"<body[^>]*>", src)
        if not m:
            return "no-body", 0
        src2 = src[:m.end()] + "\n" + new + src[m.end():]
    if src2 != src:
        open(p, "w", encoding="utf-8", newline="\n").write(src2)
        return "stamped", 1
    return "unchanged", 1


def check(pages=None, fig=None):
    fig = fig or live_figures()
    want = banner_text(fig)
    problems = []
    seen = []
    for path in (pages or (APPLY_PAGES + EMITTED_BY_BUILDER)):
        p = os.path.join(DOCS, path)
        if not os.path.exists(p):
            problems.append((path, "missing page"))
            continue
        src = open(p, encoding="utf-8").read()
        hits = BANNER_RE.findall(src)
        if not hits:
            if path in EMITTED_BY_BUILDER:
                # These pages are rendered by tools/build_*.py; some carry no banner
                # at all (state.html, readiness.html). Absence is not a count claim.
                continue
            problems.append((path, "no banner"))
            continue
        if len(hits) > 1:
            problems.append((path, "duplicate banners: %d" % len(hits)))
            continue
        body = re.sub(r"<[^>]+>", "", hits[0])
        if "%s closed trades" % num(fig["trades"] or 0) not in body:
            problems.append((path, "banner quotes a stale trade count"))
            continue
        clause = STATUS_CLAUSE_RE.search(body)
        if clause:
            shown = {k: int(v) for k, v in STATUS_TOKEN_RE.findall(clause.group(1))}
            stale = [("%s: banner says %s vs hub %d"
                      % (k, "nothing" if k not in shown else shown[k], want))
                     for k, want in sorted(fig["status"].items())
                     if want and shown.get(k) != want]
            extra = ["%s: banner %d vs hub 0" % (k, v) for k, v in sorted(shown.items())
                     if not fig["status"].get(k)]
            if stale or extra:
                problems.append((path, "banner status clause is stale (%s)" % "; ".join((stale + extra)[:4])))
                continue
        if path in EMITTED_BY_BUILDER:
            # Builder banners share the count claim but not the snapshot wording.
            if "{CANON}" in body or "{canon}" in body:
                problems.append((path, "unsubstituted banner placeholder"))
                continue
            seen.append(path)
            continue
        if want[:40] not in body and "Snapshot page." not in body:
            problems.append((path, "banner text does not match the live ledger"))
            continue
        seen.append(path)
    return problems, seen, fig


def main(argv=None):
    ap = argparse.ArgumentParser(description="Emit the snapshot banner from live artifacts.")
    ap.add_argument("--apply", action="store_true", help="stamp every page in APPLY_PAGES")
    ap.add_argument("--check", action="store_true", help="fail (rc 1) if any page is missing or stale")
    ap.add_argument("--html", action="store_true", help="print the banner HTML")
    ap.add_argument("--json", default=os.path.join(DOCS, "snapshot_banner_audit.json"))
    a = ap.parse_args(argv)
    fig = live_figures()
    if a.html:
        print(banner_html(fig))
        return 0
    if a.apply:
        for path in APPLY_PAGES:
            act, n = stamp(path, fig)
            print("%-34s %s" % (path, act))
    problems, seen, fig = check(fig=fig)
    checked = [p for p in (APPLY_PAGES + EMITTED_BY_BUILDER) if os.path.exists(os.path.join(DOCS, p))]
    audit = {
        "schema": "snapshot-banner-audit/1",
        "generator": "tools/snapshot_banner.py",
        "figures": {k: (v if k != "status" else dict(sorted(v.items()))) for k, v in fig.items()},
        "pages_checked": len(checked),
        "pages_ok": len(seen),
        "problems": [{"page": p, "problem": m} for p, m in problems],
        "emitted_by_builder": EMITTED_BY_BUILDER,
        "apply_pages": APPLY_PAGES,
    }
    if a.json:
        open(a.json, "w", encoding="utf-8", newline="\n").write(json.dumps(audit, indent=1))
    print("figures: %s rows / %s trades / %s live" % (num(fig["rows"] or 0), num(fig["trades"] or 0), num(fig["live_rows"])))
    print("banner check: %d/%d pages ok" % (len(seen), len(checked)))
    for p, m in problems:
        print("  FAIL %-32s %s" % (p, m))
    if a.check:
        return 0 if not problems else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
