#!/usr/bin/env python3
"""Put the render-time gate verdict on the page that gets published.

Why: gates.yml and pages.yml are independent workflows, so Pages can ship while
tools/gate_render.py says BLOCKED. Publishing a site whose own gate rejects it,
without saying so, is the failure this step removes. Deploy is not blocked (that
would freeze every seat's commits); instead the verdict is stamped into index.html
at build time, so the first thing a reader sees is the gate state.

Exit codes: 0 = banner written or not needed, 2 = stamp missing/unreadable
(never publish silently without a stamp).
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
STAMP = os.path.join(DOCS, "gate_stamp.json")
PAGES = [os.path.join(DOCS, "index.html"), os.path.join(DOCS, "overview.html")]
MARKER = "gate-verdict-banner"

#: Pages that carry the verdict in prose have no builder of their own, so the verdict
#: is stamped into them here instead of being typed by hand. Any element carrying
#: data-gate-verdict gets "STATUS (P pass / F fail)"; data-gate-status gets "STATUS".
#: These surfaces are excluded from tools/check_gate_phrases.py for the same reason the
#: banner is: pages.yml rewrites them from the stamp on every deploy, so their committed
#: bytes are not a claim the site ships.
SPAN_PAGES = [os.path.join(DOCS, f) for f in (
    "index.html", "overview.html", "live_picks_tracker.html", "strategies_merged.html",
    "market_snapshot.html", "clean_data_tests.html", "picks_vs_benchmark.html",
    "simulations.html")]
SPAN_RE = re.compile(
    r"<(?P<tag>[a-z][a-z0-9]*)(?P<attrs>[^>]*\bdata-gate-(?:verdict|status)\b[^>]*)>"
    r"(?P<body>.*?)</(?P=tag)>", re.S | re.I)


def banner(stamp):
    status = str(stamp.get("status") or "UNKNOWN")
    summary = stamp.get("summary") or {}
    blocking = stamp.get("blocking") or []
    cond = stamp.get("conditions") or {}
    reasons = stamp.get("reasons") or []
    dsr = [r for r in reasons if "DSR eligibility" in r]
    colour, bg = ("#f85149", "#2b1113") if status != "PASS" else ("#3fb950", "#10261a")
    bits = [
        f"Render-time gate: {status}",
        f"{summary.get('pass', '?')} pass / {summary.get('fail', '?')} fail",
    ]
    if blocking:
        bits.append("blocking " + ", ".join(str(b) for b in blocking))
    if dsr:
        bits.append(f"{len(dsr)} advertised rows fail DSR eligibility at N>=296")
    if cond.get("advertised_rows"):
        bits.append(f"{cond['advertised_rows']} rows advertised")
    bits.append("detail on state.html")
    return (
        f'<div id="{MARKER}" style="margin:0;padding:10px 16px;background:{bg};'
        f'border-bottom:2px solid {colour};color:#e6edf3;font:13px/1.45 '
        f'-apple-system,Segoe UI,Roboto,Arial,sans-serif">'
        f'<b style="color:{colour}">{bits[0]}</b> &middot; ' + " &middot; ".join(bits[1:]) +
        "</div>\n"
    )


def phrases(stamp):
    status = str(stamp.get("status") or "UNKNOWN")
    summary = stamp.get("summary") or {}
    p, f = summary.get("pass", "?"), summary.get("fail", "?")
    return {"verdict": f"{status} ({p} pass / {f} fail)", "status": status}


def stamp_spans(html, phr):
    def sub(m):
        body = phr["verdict"] if "data-gate-verdict" in m.group("attrs").lower() else phr["status"]
        return f"<{m.group('tag')}{m.group('attrs')}>{body}</{m.group('tag')}>"
    return SPAN_RE.sub(sub, html)


def main():
    if not os.path.exists(STAMP):
        print("gate_stamp.json missing - refusing to publish without a gate verdict", file=sys.stderr)
        return 2
    try:
        with open(STAMP, encoding="utf-8") as fh:
            stamp = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"gate_stamp.json unreadable: {exc}", file=sys.stderr)
        return 2

    block = banner(stamp)
    written = []
    for page in PAGES:
        if not os.path.exists(page):
            continue
        with open(page, encoding="utf-8") as fh:
            html = fh.read()
        if MARKER in html:  # idempotent: rebuilds from the stamp each run
            start = html.index(f'<div id="{MARKER}"')
            end = html.index("</div>\n", start) + len("</div>\n")
            html = html[:start] + block + html[end:]
        else:
            anchor = html.lower().find("<body")
            if anchor < 0:
                continue
            close = html.index(">", anchor) + 1
            html = html[:close] + "\n" + block + html[close:]
        with open(page, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(html)
        written.append(os.path.basename(page))
    phr = phrases(stamp)
    spanned = []
    for page in SPAN_PAGES:
        if not os.path.exists(page):
            continue
        with open(page, encoding="utf-8") as fh:
            html = fh.read()
        if "data-gate-verdict" not in html and "data-gate-status" not in html:
            continue
        new = stamp_spans(html, phr)
        if new != html:
            with open(page, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(new)
            spanned.append(os.path.basename(page))
    print("gate banner " + str(stamp.get("status")) + " written to: " + ", ".join(written))
    if spanned:
        print("stamped verdict span(s) in: " + ", ".join(spanned))
    return 0


if __name__ == "__main__":
    sys.exit(main())
