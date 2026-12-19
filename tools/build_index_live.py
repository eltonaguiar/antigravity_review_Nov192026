#!/usr/bin/env python3
"""Render the LIVE_STATE block in docs/index.html from docs/state.json.

Why: the front page is hand-written prose plus marked data blocks, and it froze
at its last hand edit (2026-12-08) while state.json kept refreshing every 2 h.
state.json is the estate's live artifact, already rendered into state.html by
tools/build_state.py; this tool copies its summary, per-class verdicts and live
picks into a marked block so the front page tracks the same source.

The block names its own as-of stamp (state.json's generated_at), so the page can
never look fresher than the artifact it read. It is deliberately a marked block,
the same pattern as VALID_PICKS in this page, not a whole-page generator.

Inputs (read only): docs/state.json
Outputs: docs/index.html with --apply, replaces the block between
         <!-- LIVE_STATE:START --> and <!-- LIVE_STATE:END -->

Usage: python3 tools/build_index_live.py [--apply]
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "docs" / "state.json"
INDEX = ROOT / "docs" / "index.html"
START = "<!-- LIVE_STATE:START -->"
END = "<!-- LIVE_STATE:END -->"

# Long prose cells are clipped at a word boundary; the full text lives on
# state.html, which this block links to.
BEST_CHARS = 110
PERF_CHARS = 90


def clip(text, limit):
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + "\u2026"


def render_block(state):
    """The marked block body (including markers) as HTML."""
    gen = state.get("generated_at") or "unknown"
    summary = state.get("summary") or {}
    classes = state.get("classes") or []
    picks = state.get("live_picks") or []

    esc = html.escape
    counts = [
        ("agents", summary.get("agents")),
        ("backtest candidates", summary.get("backtest_candidates")),
        ("forward validated", summary.get("forward_validated")),
        ("live picks", summary.get("live_picks")),
        ("capital at risk", "$%s" % (summary.get("live_capital", "?"),)),
    ]
    badges = "".join(
        '<span class="badge"><b>%s</b> %s</span>' % (esc(str(v)), esc(label))
        for label, v in counts
    )

    lines = [START,
             '<section id="live-state">',
             '  <h2>Live state &mdash; what the estate measured at the last refresh</h2>',
             '  <p class="lede">Rendered from <code>state.json</code>, source as of <b>%s</b>.'
             ' The full board is <a href="state.html">state.html</a>. Paper only, no trade'
             ' recommendations.</p>' % esc(gen),
             '  <div class="badges">%s</div>' % badges,
             '  <table>',
             '    <thead><tr><th>Asset class</th><th>Verdict</th><th>Best attempt</th></tr></thead>',
             '    <tbody>']
    for c in classes:
        lines.append(
            '      <tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>'
            % (esc(str(c.get("class"))), esc(str(c.get("verdict") or "-")),
               esc(clip(c.get("best"), BEST_CHARS))))
    lines += ['    </tbody>', '  </table>']

    if picks:
        lines += ['  <table>',
                  '    <thead><tr><th>Agent</th><th>Class</th><th>Status</th><th>Measured</th></tr></thead>',
                  '    <tbody>']
        for p in picks:
            lines.append(
                '      <tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
                % (esc(str(p.get("agent"))), esc(str(p.get("class"))),
                   esc(str(p.get("status") or "-")), esc(clip(p.get("performance"), PERF_CHARS))))
        lines += ['    </tbody>', '  </table>']
    lines += ['</section>', END]
    return "\n".join(lines) + "\n"


def apply_block(index_text, block):
    """Replace the marked block in index_text; refuses when markers are absent.

    index.html is CRLF, so the block is converted to match and exactly one line
    ending after the END marker is consumed (the old code dropped a single \\n).
    """
    i, j = index_text.find(START), index_text.find(END)
    if i < 0 or j < i:
        raise SystemExit("index.html has no LIVE_STATE markers; add them once, then re-run")
    if "\r\n" in index_text:
        block = block.replace("\r\n", "\n").replace("\n", "\r\n")
    rest = index_text[j + len(END):]
    if rest.startswith("\r\n"):
        rest = rest[2:]
    elif rest.startswith("\n"):
        rest = rest[1:]
    else:
        # END at EOF with no line ending: don't grow one from the block.
        block = block.rstrip("\r\n")
    return index_text[:i] + block + rest


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render the LIVE_STATE block in docs/index.html.")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)

    if not STATE.exists():
        raise SystemExit("state.json missing at %s" % STATE)
    state = json.loads(STATE.read_text(encoding="utf-8"))
    block = render_block(state)
    if not args.apply:
        sys.stdout.write(block)
        return 0
    index = INDEX.read_text(encoding="utf-8")
    new = apply_block(index, block)
    if new == index:
        print("index.html LIVE_STATE unchanged")
        return 0
    tmp = INDEX.with_suffix(".html.tmp")
    tmp.write_text(new, encoding="utf-8")
    tmp.replace(INDEX)
    print("applied LIVE_STATE block to docs/index.html (as of %s)" % state.get("generated_at"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
