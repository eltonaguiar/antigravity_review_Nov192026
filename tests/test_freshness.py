#!/usr/bin/env python3
"""Acceptance cases for tools/freshness.py.

Covers the three render states (fresh / stale / unknown), the threshold coming
from one config value, embedded-timestamp-wins-over-mtime, idempotent stamping,
and a guard that the shipped pages carry no hardcoded cadence prose.

Runs standalone (python tests/test_freshness.py) and under pytest.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(os.path.abspath(__file__)).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))

import freshness  # noqa: E402

NOW = dt.datetime(2026, 12, 7, 20, 0, tzinfo=dt.timezone.utc)


def write_artifact(root, rel, generated, mtime=None):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"generated_at": generated, "rows": []}), encoding="utf-8")
    if mtime is not None:
        ts = mtime.timestamp()
        os.utime(path, (ts, ts))
    return path


def cfg(expected_hours=3, sources=None, default=168):
    return {
        "default_expected_hours": default,
        "pages": {
            "docs/page.html": {
                "expected_hours": expected_hours,
                "sources": sources or [{"path": "docs/data.json", "keys": ["generated_at"]}],
            }
        },
    }


def test_fresh_rendering():
    with tempfile.TemporaryDirectory() as d:
        write_artifact(d, "docs/data.json", "2026-12-07T19:00Z")
        block = freshness.render_block("docs/page.html", config=cfg(3), root=d, now=NOW)
        v = freshness.evaluate(dt.datetime(2026, 12, 7, 19, 0, tzinfo=dt.timezone.utc), NOW, 3)
    assert v["state"] == "fresh", v
    assert "freshness-badge fresh" in block
    assert 'data-state="fresh"' in block
    assert 'data-as-of="2026-12-07T19:00:00Z"' in block
    assert "FRESH" in block


def test_stale_rendering_and_day_count():
    with tempfile.TemporaryDirectory() as d:
        write_artifact(d, "docs/data.json", "2026-11-24T10:42Z")
        block = freshness.render_block("docs/page.html", config=cfg(168), root=d, now=NOW)
        # 2026-11-24T10:42Z -> 2026-12-07T20:00Z = 13 d 9 h 18 m
    assert 'data-state="stale"' in block
    assert "freshness-badge stale" in block
    assert "STALE" in block and "13.4 d old" in block, block
    m = re.search(r'data-age-days="([0-9.]+)"', block)
    assert m and abs(float(m.group(1)) - 13.388) < 0.01, m.group(1) if m else None


def test_unknown_rendering_and_page_still_renders():
    with tempfile.TemporaryDirectory() as d:
        block = freshness.render_block("docs/page.html", config=cfg(3), root=d, now=NOW)
        page = (Path(d) / "docs" / "page.html")
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<html><body>hello</body></html>", encoding="utf-8")
        new, changed = freshness.stamp_text(page.read_text(), block)
    assert 'data-state="unknown"' in block
    assert "freshness-badge unknown" in block
    assert "no source timestamp" in block
    assert 'data-as-of=""' in block
    assert changed and "hello" in new and "freshness-badge unknown" in new


def test_threshold_is_inclusive_and_single_config_value():
    exact = dt.datetime(2026, 12, 7, 18, 0, tzinfo=dt.timezone.utc)  # exactly 2 h before NOW
    assert freshness.evaluate(exact, NOW, 2)["state"] == "fresh"
    over = exact - dt.timedelta(seconds=1)
    v = freshness.evaluate(over, NOW, 2)
    assert v["state"] == "stale" and abs(v["age_hours"] - 2.0003) < 0.001
    # a page with no expected_hours of its own inherits the single default
    c = cfg()
    del c["pages"]["docs/page.html"]["expected_hours"]
    pc = freshness.page_config("docs/page.html", c)
    assert pc["expected_hours"] == 168


def test_embedded_timestamp_beats_file_mtime():
    """The artifact mtime can be newer than its data; the data stamp must win."""
    with tempfile.TemporaryDirectory() as d:
        write_artifact(d, "docs/data.json", "2026-11-24T10:42Z", mtime=NOW)
        block = freshness.render_block("docs/page.html", config=cfg(168), root=d, now=NOW)
    assert 'data-state="stale"' in block
    assert "13.4 d old" in block


def test_mtime_fallback_when_no_embedded_stamp():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "docs" / "data.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"rows": []}), encoding="utf-8")
        old = NOW - dt.timedelta(days=10)
        os.utime(path, (old.timestamp(), old.timestamp()))
        stamp, basis = freshness.source_timestamp(path)
    assert basis == "mtime"
    assert stamp is not None and abs((stamp - old).total_seconds()) < 2


def test_stamp_is_idempotent():
    with tempfile.TemporaryDirectory() as d:
        write_artifact(d, "docs/data.json", "2026-12-07T19:00Z")
        page = Path(d) / "docs" / "page.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<html><body>x</body></html>\n", encoding="utf-8")
        first = freshness.stamp_file("docs/page.html", config=cfg(3), root=d, now=NOW)
        second = freshness.stamp_file("docs/page.html", config=cfg(3), root=d, now=NOW)
        text = page.read_text(encoding="utf-8")
    assert first is True and second is False
    assert text.count(freshness.BEGIN) == 1 and text.count(freshness.END) == 1


def test_shipped_pages_have_no_hardcoded_cadence_prose():
    pages = ["docs/state.html", "docs/best-picks.html", "docs/speculative-markets.html"]
    # The defect was a page asserting its OWN refresh cadence in prose. These
    # patterns target that assertion; they deliberately do not match unrelated
    # infrastructure notes (e.g. "the hub is re-pinned every 10 minutes").
    banned = re.compile(
        r"refreshed every|updated every|regenerated every|"
        r"every\s+\d+\s*(?:hours?|hrs?)\b|\d+-hour job|refreshed hourly|updated hourly",
        re.I,
    )
    offenders = []
    for rel in pages:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for m in banned.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            offenders.append("%s:%d %r" % (rel, line, m.group(0)))
    assert not offenders, offenders


def test_block_inserted_inside_body_never_after_html():
    """A page without markers gets the block inside <body>, not after </html>."""
    with tempfile.TemporaryDirectory() as d:
        write_artifact(d, "docs/data.json", "2026-12-07T19:00Z")
        page = Path(d) / "docs" / "page.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<html><body><h1>x</h1></body></html>\n", encoding="utf-8")
        freshness.stamp_file("docs/page.html", config=cfg(3), root=d, now=NOW)
        text = page.read_text(encoding="utf-8")
    assert text.count(freshness.BEGIN) == 1
    assert text.index(freshness.BEGIN) < text.index("</body>"), "block must sit inside <body>"
    assert text.index(freshness.END) < text.index("</body>")
    assert not text[text.index("</html>") + len("</html>"):].strip(), "nothing may follow </html>"


def test_shipped_pages_keep_freshness_block_inside_body():
    config = freshness.load_config()
    offenders = []
    for key in config["pages"]:
        text = (ROOT / key).read_text(encoding="utf-8")
        if text.index(freshness.BEGIN) > text.index("</body>"):
            offenders.append(key)
        if freshness.BEGIN in text[text.index("</html>"):]:
            offenders.append(key + " (after </html>)")
    assert not offenders, offenders


def test_shipped_pages_have_no_hardcoded_render_or_staleness_date():
    """The badge owns freshness; header prose must not print its own render date
    or a hand-written staleness figure that drifts from the artifact."""
    banned = re.compile(r"Rendered\s+20\d\d-\d\d-\d\d|source data\s*~|~\s*\d+\s*wk\s+stale", re.I)
    offenders = []
    for rel in ("docs/state.html", "docs/best-picks.html", "docs/speculative-markets.html"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for m in banned.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            offenders.append("%s:%d %r" % (rel, line, m.group(0)))
    assert not offenders, offenders


def test_state_title_has_no_hardcoded_date():
    text = (ROOT / "docs" / "state.html").read_text(encoding="utf-8")
    title = re.search(r"<title>(.*?)</title>", text, re.S)
    assert title, "state.html has no <title>"
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", title.group(1)), title.group(1)


def test_all_configured_pages_are_stamped():
    config = freshness.load_config()
    for key in config["pages"]:
        text = (ROOT / key).read_text(encoding="utf-8")
        assert freshness.BEGIN in text and freshness.END in text, key
        assert 'class="freshness-asof"' in text, key


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-46s %s" % (fn.__name__, exc))
        else:
            print("PASS %s" % fn.__name__)
    print("\n%d/%d passed" % (len(tests) - failed, len(tests)))
    sys.exit(0 if failed == 0 else 1)
