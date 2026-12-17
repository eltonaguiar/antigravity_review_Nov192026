#!/usr/bin/env python3
"""Acceptance cases for tools/build_index_live.py.

The tool exists because index.html froze at its last hand edit while state.json
kept refreshing. What must hold:

  A content   the block names its as-of stamp and carries the real counts,
              class verdicts and live picks from the artifact, clipped not dumped
  B escaping  agent-supplied prose is escaped, never injected as HTML
  C replace   only the marked block changes; CRLF is preserved and exactly one
              line ending after END is consumed (a stray blank line is a diff
              every run, and a no-op run must stay a no-op)
  D refusal   no markers means a loud failure, not a silent append
  E idempotent main --apply writes once and reports unchanged on the second run

Runs standalone (python tests/test_index_live.py) and under pytest.
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load():
    spec = importlib.util.spec_from_file_location("build_index_live", ROOT / "tools" / "build_index_live.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


STATE = {
    "generated_at": "2026-12-17T17:49:07Z",
    "summary": {"agents": 5, "backtest_candidates": 18, "forward_validated": 0,
                "live_capital": 0, "live_picks": 0},
    "classes": [
        {"class": "Stocks", "verdict": "NO EDGE", "best": "H-201 cross-sectional momentum, top-3 of 10 \u2014 REFUTED"},
        {"class": "ETFs", "verdict": "VEHICLE ONLY",
         "best": "Broad-market index buy & hold (vehicle); H-277 low-vol rejected; vol overlay = de-risking, not alpha"},
    ],
    "live_picks": [
        {"agent": "Antigravity", "class": "Stocks", "status": "REFUTED, not live",
         "performance": "No priced PnL on a sealed agent row; the shared paper book is mean -6.694% (11 priced)"},
    ],
}

INDEX = (
    "<html>\r\n<body>\r\n"
    "<!-- LIVE_STATE:START -->\r\n<!-- LIVE_STATE:END -->\r\n"
    "<p>after</p>\r\n</body></html>\r\n"
)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def test_block_names_as_of_and_real_data(self):
        block = self.m.render_block(STATE)
        self.assertIn("2026-12-17T17:49:07Z", block)
        self.assertIn("18", block)                # backtest candidates
        self.assertIn("$0", block)                # capital at risk
        self.assertIn("VEHICLE ONLY", block)
        self.assertIn("Broad-market index", block)
        self.assertIn("Antigravity", block)
        self.assertTrue(block.startswith(self.m.START))
        self.assertTrue(block.strip().endswith(self.m.END))

    def test_long_prose_is_clipped(self):
        state = json.loads(json.dumps(STATE))
        tail = "TAIL_MARKER_NOT_RENDERED"
        state["classes"][0]["best"] = ("long prose " * 20) + tail
        block = self.m.render_block(state)
        self.assertIn("\u2026", block)
        self.assertNotIn(tail, block)

    def test_prose_is_escaped(self):
        state = json.loads(json.dumps(STATE))
        state["classes"][0]["best"] = "<script>alert(1)</script>"
        block = self.m.render_block(state)
        self.assertNotIn("<script>", block)
        self.assertIn("&lt;script&gt;", block)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def test_replaces_only_the_block_and_keeps_crlf(self):
        block = self.m.render_block(STATE)
        out = self.m.apply_block(INDEX, block)
        self.assertIn("<p>after</p>", out)
        self.assertIn("2026-12-17T17:49:07Z", out)
        self.assertEqual(out.count(self.m.START), 1)
        self.assertNotIn("\n\n<p>after</p>", out.replace("\r\n", "\n"))
        self.assertNotIn("<html>\n", out)          # untouched prefix keeps CRLF
        second = self.m.apply_block(out, block)
        self.assertEqual(out, second)

    def test_missing_markers_refused(self):
        with self.assertRaises(SystemExit):
            self.m.apply_block("<html></html>", "x")

    def test_main_apply_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "state.json").write_text(json.dumps(STATE), encoding="utf-8")
            (d / "index.html").write_bytes(INDEX.encode("utf-8"))
            self.m.STATE, self.m.INDEX = d / "state.json", d / "index.html"
            self.assertEqual(self.m.main(["--apply"]), 0)
            first = (d / "index.html").read_bytes()
            self.assertIn(b"2026-12-17T17:49:07Z", first)
            self.assertEqual(self.m.main(["--apply"]), 0)
            self.assertEqual((d / "index.html").read_bytes(), first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
