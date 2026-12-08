#!/usr/bin/env python3
"""Acceptance cases for tools/stamp_stale_copies.py.

The remint fixes the hub of record and the live page. Three pages under docs/
are copies of other artifacts and cannot be regenerated here, so each carries a
staleness stamp naming the number it still publishes. These cases pin that the
stamp is emitted, idempotent, and that an unstamped page quoting the retired t
fails the check.

Cases
  A repo state     -- every STALE page carries exactly one current stamp and no
                      other docs page quotes -17.89
  B idempotence    -- stamping an already-stamped page changes nothing
  C new copy       -- a docs page quoting -17.89 without a stamp is a failure
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import stamp_stale_copies as S  # noqa: E402


def test_repo_state_passes():
    """A: the checked-in tree is stamped and the retired t lives only there."""
    assert S.main(["--check"]) == 0
    for entry in S.STALE:
        text = open(os.path.join(ROOT, entry["path"]), encoding="utf-8",
                    errors="replace").read()
        assert text.count('id="staleness-stamp"') == 1, entry["path"]
        assert S.stamp_html(entry["origin"], entry["up"]) in text, entry["path"]
        assert S.RETIRED_T in text, entry["path"]


def test_stamp_is_idempotent():
    """B: replacing an existing stamp is a no-op the second time."""
    entry = S.STALE[0]
    text = open(os.path.join(ROOT, entry["path"]), encoding="utf-8",
                errors="replace").read()
    stamp = S.stamp_html(entry["origin"], entry["up"])
    once = S.STAMP_RE.sub(stamp, text, count=1)
    twice = S.STAMP_RE.sub(stamp, once, count=1)
    assert once == twice == text


def test_unstamped_copy_fails_the_scan():
    """C: a new docs page printing the retired t must fail until it is stamped."""
    d = tempfile.mkdtemp()
    page = os.path.join(d, "copy.html")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write("<html><body><p>t=%s on n=2</p></body></html>" % S.RETIRED_T)
    old_docs, old_stale = S.DOCS, S.STALE
    try:
        S.DOCS, S.STALE = d, ()
        rc = S.main(["--check"])
    finally:
        S.DOCS, S.STALE = old_docs, old_stale
    assert rc == 1, rc


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-46s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-46s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
