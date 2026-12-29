#!/usr/bin/env python3
"""Both directions for tools/commit_gate_stamp.py.

The restamp race this closes: a commit moves docs/action_status.json (and the pages that quote it)
to a new verdict without carrying docs/gate_stamp.json, so the phrase gate fails on claims that are
each individually correct. A gate for that must fail when the stamp is stale, pass when it is the
render of the commit's own artifacts, and never leave a half-written state behind.

This suite builds a throwaway GIT repository (the check renders a detached worktree of HEAD, so a
directory fixture would not exercise the code path), and requires:
  * a commit with no stamp            -> exit 1, "carries no";
  * the stamp restamped for the commit -> exit 0, "current";
  * a P0 that flipped without a restamp -> exit 1, naming the field that moved;
  * --write with a page still claiming the old verdict -> exit 1 and the stamp ROLLED BACK
    (a hand-typed claim is the author's fix, not a number to overwrite);
  * --write once the prose agrees      -> exit 0, stamp BLOCKED, stamp and page staged together;
  * a missing/absent stamp never reads as current.

    python tests/test_commit_gate_stamp.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
#: The real modules the gate imports, copied rather than stubbed: a fixture that re-implemented the
#: gate would pass while the gate broke. `trial_registry_reconcile` is imported by gate_render since
#: the trial-count reconciliation landed, and a missing sibling is a hard import error, not a stale
#: stamp - the fixture must carry every module the gate needs.
TOOLS = ("gate_render.py", "pbo_dsr_policy.py", "trial_registry_reconcile.py",
         "check_gate_phrases.py", "stamp_banner.py", "commit_gate_stamp.py")

THRESHOLDS = {
    "frozen_at": "2026-12-07T00:00:00+00:00",
    "thresholds_updated_at": "2026-12-08T00:00:00+00:00",
}

PAGE_CLEAN = ('<html><body><p>paper only: the research gate is <b>CLEAN</b> '
              '(14 pass / 0 fail)</p></body></html>')
PAGE_BLOCKED = ('<html><body><p>paper only: the research gate is <b>BLOCKED</b> '
                '(13 pass / 1 fail)</p></body></html>')


def _write_json(path, obj):
    path.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")


def _status(state="PASS", summary=None, thresholds=None):
    summary = summary or {"pass": 14, "fail": 0, "manual": 0}
    raw = Path(thresholds).read_bytes().replace(b"\r\n", b"\n") if thresholds else b""
    return {
        "generated_at": "2026-12-08T01:00:00+00:00",
        "thresholds_revision": "2026-12-08T00:00:00+00:00",
        "thresholds_sha256": hashlib.sha256(raw).hexdigest(),
        "summary": summary,
        "checks": [{"id": "T1", "priority": "P0", "state": state, "evidence": "closed_tests=1"}],
    }


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def build(tmp, page=PAGE_CLEAN, state="PASS", summary=None, commit=True):
    """A minimal repo the gate can actually run in: real tools, four docs files, one page."""
    repo = Path(tmp) / "repo"
    (repo / "tools").mkdir(parents=True)
    (repo / "docs").mkdir()
    for name in TOOLS:
        shutil.copy(ROOT / "tools" / name, repo / "tools" / name)
    thresholds = repo / "docs" / "gate_thresholds.json"
    _write_json(thresholds, THRESHOLDS)
    _write_json(repo / "docs" / "action_status.json",
                _status(state, summary, thresholds))
    _write_json(repo / "docs" / "strategies.json", {"rows": []})
    (repo / "docs" / "index.html").write_text(page, encoding="utf-8")
    # the gate imports its siblings, so a run byte-compiles them; that is not a repo change
    (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    assert _git(repo, "init", "-q").returncode == 0
    if commit:
        _git(repo, "add", "-A")
        r = subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
             "commit", "-q", "-m", "fixture"],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stdout + r.stderr
    return repo


def run(repo, *args):
    return subprocess.run(
        [sys.executable, str(repo / "tools" / "commit_gate_stamp.py"), *args],
        cwd=str(repo), capture_output=True, text=True, timeout=300,
    )


def stamp_of(repo):
    return json.loads((Path(repo) / "docs" / "gate_stamp.json").read_text(encoding="utf-8"))


def restamp_and_commit(repo):
    r = run(repo, "--write")
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-q", "-m", "stamp"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    return r


class CommitSafeTests(unittest.TestCase):
    def test_a_commit_with_no_stamp_is_not_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = build(tmp)
            r = run(repo, "--check")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("carries no", r.stdout)
            self.assertIn("--write", r.stdout)

    def test_a_restamp_committed_with_the_artifacts_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = build(tmp)
            restamp_and_commit(repo)
            r = run(repo, "--check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("current", r.stdout)
            self.assertIn("CLEAN", r.stdout)

    def test_a_p0_that_flipped_without_a_restamp_is_stale_and_names_the_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = build(tmp)
            restamp_and_commit(repo)
            # The race: the artifacts move, the stamp does not travel with them.
            thresholds = repo / "docs" / "gate_thresholds.json"
            _write_json(repo / "docs" / "action_status.json",
                        _status("FAIL", {"pass": 13, "fail": 1, "manual": 0}, thresholds))
            _git(repo, "add", "-A")
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                            "commit", "-q", "-m", "artifacts only"], capture_output=True, text=True)
            r = run(repo, "--check")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("status", r.stdout)
            self.assertIn("committed CLEAN", r.stdout)
            self.assertIn("renders BLOCKED", r.stdout)
            self.assertIn("P0 T1 is FAIL", r.stdout)

    def test_write_rolls_back_when_a_page_still_quotes_the_old_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = build(tmp)
            restamp_and_commit(repo)
            thresholds = repo / "docs" / "gate_thresholds.json"
            _write_json(repo / "docs" / "action_status.json",
                        _status("FAIL", {"pass": 13, "fail": 1, "manual": 0}, thresholds))
            # page still says CLEAN (PAGE_CLEAN) -> a restamp may not paper over it
            r = run(repo, "--write")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("rolled back", r.stdout)
            self.assertEqual(stamp_of(repo)["status"], "CLEAN")  # unchanged on disk
            staged = _git(repo, "diff", "--cached", "--name-only").stdout
            self.assertNotIn("gate_stamp.json", staged)

    def test_write_stages_the_stamp_and_the_page_that_quotes_it_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = build(tmp)
            restamp_and_commit(repo)
            thresholds = repo / "docs" / "gate_thresholds.json"
            _write_json(repo / "docs" / "action_status.json",
                        _status("FAIL", {"pass": 13, "fail": 1, "manual": 0}, thresholds))
            (repo / "docs" / "index.html").write_text(PAGE_BLOCKED, encoding="utf-8")
            r = run(repo, "--write")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(stamp_of(repo)["status"], "BLOCKED")
            staged = _git(repo, "diff", "--cached", "--name-only").stdout.split()
            self.assertIn("docs/gate_stamp.json", staged)
            self.assertIn("docs/index.html", staged)
            self.assertIn("SAME commit", r.stdout)

    def test_check_never_rewrites_the_committed_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = build(tmp)
            restamp_and_commit(repo)
            before = (repo / "docs" / "gate_stamp.json").read_bytes()
            run(repo, "--check")
            self.assertEqual((repo / "docs" / "gate_stamp.json").read_bytes(), before)
            self.assertEqual(_git(repo, "status", "--porcelain").stdout.strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
