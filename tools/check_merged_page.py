#!/usr/bin/env python3
"""Structural validator for docs/strategies_merged.html (the tabbed hub page).

Run after ANY edit to that page, and before claiming a page change is done.

Three separate edits to this file broke something a human eye would miss:
  * a rename regex truncated a title attribute at the '>' inside "PF >= 1.2",
    swallowing data-src / role / aria-controls on that one button;
  * an iframe was never closed while the next one nested inside it (41 opens / 40 closes);
  * a bare git commit subject sat as loose text nodes inside the nav and among the iframes.

Exit 0 = clean, 1 = problems.
Usage: python tools/check_merged_page.py [path]
"""
import os, re, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = os.path.join(REPO, "docs", "strategies_merged.html")
LEAK = re.compile(r"\b[0-9a-f]{7,40}\b\s*\(\s*(feat|fix|chore|docs|data|picks|review|verify|ux|diag)\b", re.I)


def main(argv):
    path = argv[1] if len(argv) > 1 else DEFAULT
    if not os.path.exists(path):
        print("FAIL: page not found: " + path); return 1
    html = open(path, encoding="utf-8", errors="replace").read()
    docs = os.path.dirname(path)
    problems, warnings = [], []

    opens, closes = html.count("<iframe"), html.count("</iframe>")
    if opens != closes:
        problems.append("iframe tags unbalanced: %d open / %d close" % (opens, closes))
    depth = 0
    for m in re.finditer(r"<iframe\b|</iframe>", html):
        if m.group(0) == "</iframe>":
            depth -= 1
            if depth < 0:
                problems.append("</iframe> before any <iframe> - malformed nesting"); break
        else:
            depth += 1
            if depth > 1:
                problems.append("nested <iframe> - one pane sits inside another"); break

    pane_ids = set(re.findall(r'<iframe[^>]*\bid="(f-[^"]+)"', html)) | set(
        re.findall(r'<[a-z]+[^>]*class="[^"]*\bpane\b[^"]*"[^>]*\bid="(f-[^"]+)"', html)) | set(
        re.findall(r'<[a-z]+[^>]*\bid="(f-[^"]+)"[^>]*class="[^"]*\bpane\b', html))
    tabs = []
    for raw, label in re.findall(r"<button\b([^>]*class=\"tab\"[^>]*)>([^<]*)</button>", html, re.S):
        tid = re.search(r'data-tab="([^"]+)"', raw)
        ctl = re.search(r'aria-controls="([^"]+)"', raw)
        src = re.search(r'data-src="([^"]*)"', raw)
        tid_v = tid.group(1) if tid else None
        if tid_v: tabs.append(tid_v)
        else: problems.append("tab has no data-tab: " + raw[:70])
        if 'role="tab"' not in raw: problems.append("%s: missing role=tab" % tid_v)
        if not ctl: problems.append("%s: missing aria-controls" % tid_v)
        elif ctl.group(1) not in pane_ids: problems.append("%s: aria-controls=%s has no pane" % (tid_v, ctl.group(1)))
        if not label.strip(): problems.append("%s: empty label" % tid_v)
        if len(label.strip()) > 44: warnings.append("%s: label %d chars" % (tid_v, len(label.strip())))
        if src and src.group(1) and not src.group(1).startswith(("http://", "https://")):
            if not os.path.exists(os.path.normpath(os.path.join(docs, src.group(1)))):
                problems.append("%s: data-src target missing: %s" % (tid_v, src.group(1)))

    if len(tabs) != len(set(tabs)):
        problems.append("duplicate data-tab values: %s" % sorted({t for t in tabs if tabs.count(t) > 1}))
    for pid in sorted(pane_ids):
        if pid[2:] not in set(tabs): warnings.append("pane %s has no tab" % pid)
    scan = re.sub(r'(?is)<div[^>]*>(?:(?!</div>).)*?Page build provenance.*?</div>', ' ', html)
    for m in LEAK.finditer(scan):
        problems.append("commit subject leaked into the page: %r" % m.group(0)[:40])
    for marker, label in (("Gate status: BLOCKED", "gate-status banner"),
                          ("TAB KEYBOARD NAV", "keyboard navigation"),
                          ("strategy_n_canonical.json", "canonical-n badge"),
                          ("Data-quality warning", "data-quality banner")):
        if marker not in html: warnings.append("missing expected feature: " + label)

    print("page: %s  (%d bytes)" % (path, len(html)))
    print("tabs: %d  panes: %d  iframes: %d/%d" % (len(tabs), len(pane_ids), opens, closes))
    for p in problems: print("  PROBLEM  " + p)
    for w in warnings: print("  warn     " + w)
    if problems:
        print("\nFAIL: %d problem(s), %d warning(s)" % (len(problems), len(warnings))); return 1
    print("\nOK: no structural problems (%d warning(s))" % len(warnings)); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
