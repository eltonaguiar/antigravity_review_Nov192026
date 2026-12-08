#!/usr/bin/env python3
"""Make docs/gate_stamp.json commit-safe: a commit may not carry a verdict its artifacts refute.

Why: the stamp is committed, and pages.yml stamps the SERVED verdict banner and verdict spans from
it. Nothing checked that the stamp describes the commit it travels in. On 2026-12-08 a commit moved
docs/action_status.json and nine pages to CLEAN without carrying the restamped
docs/gate_stamp.json, so the gate step "Published gate claims match the gate stamp" failed on
eleven claims that were each individually correct - the stamp simply described a different commit.
That is a restamp race, and it reads like nine broken pages.

    --check (default)  render the stamp from THIS commit's artifacts and compare the verdict the
                       committed stamp states with it. The render happens in a detached worktree of
                       HEAD on purpose: gates.yml runs verify_action_plan.py at step 1, which
                       rewrites docs/action_status.json in the working copy, so a render in place
                       would judge CI's own regeneration rather than the artifacts being committed.
                       Only the DECISION fields are compared (status, summary, blocking, conditions,
                       reasons, price identity, policy, the declared revisions). Hashes and
                       generated_at are excluded: thresholds_sha256 is a raw-byte hash that a CRLF
                       checkout changes, status_sha256 is the rewritten working copy, and
                       generated_at is build time. None of them changes what the stamp SAYS.

    --write            restamp in the working tree, rewrite the deploy-stamped verdict spans, then
                       prove every shipped page agrees (tools/check_gate_phrases.py). If any page
                       still quotes a verdict the artifacts refute, EVERYTHING is rolled back and
                       nothing is staged: a hand-typed claim is the author's to fix, not a number to
                       be overwritten. On success the stamp and the spans it changed are staged
                       together, so one commit carries the verdict and the pages that quote it.

Exit codes: 0 current (--check) or staged (--write), 1 stale (--check) or a page disagrees
(--write), 2 cannot evaluate.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable
STAMP_REL = "docs/gate_stamp.json"

#: Everything that decides what the stamp says. Deliberately excludes the three fields that make
#: two identical verdicts compare unequal (thresholds_sha256, status_sha256, generated_at).
DECISION_FIELDS = (
    "status",
    "summary",
    "blocking",
    "conditions",
    "reasons",
    "price_identity",
    "policy",
    "thresholds_revision",
    "status_as_published_at",
    "status_timestamp_source",
)

FIX = "python tools/commit_gate_stamp.py --write"


def _run(cmd, cwd=None, timeout=900):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def render_at_head(root):
    """(stamp, None) as tools/gate_render.py renders it from HEAD's artifacts, or (None, why)."""
    tmp = tempfile.mkdtemp(prefix="gate-stamp-head-")
    try:
        add = _run(["git", "-C", root, "worktree", "add", "--detach", "--quiet", tmp, "HEAD"])
        if add.returncode != 0:
            return None, "cannot create a worktree of HEAD: %s" % (
                (add.stderr or add.stdout).strip()[:300])
        r = _run([PY, os.path.join(tmp, "tools", "gate_render.py"), "--stamp"], cwd=tmp)
        path = os.path.join(tmp, "docs", "gate_stamp.json")
        if not os.path.exists(path):
            return None, "gate_render.py --stamp wrote no stamp (exit %d): %s" % (
                r.returncode, (r.stdout + r.stderr).strip()[-300:])
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), None
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return None, "cannot render the stamp from HEAD: %s" % exc
    finally:
        _run(["git", "-C", root, "worktree", "remove", "--force", tmp])
        shutil.rmtree(tmp, ignore_errors=True)


def head_stamp(root):
    """docs/gate_stamp.json as committed at HEAD, or None when this commit carries none."""
    r = _run(["git", "-C", root, "show", "HEAD:" + STAMP_REL])
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def working_stamp(root):
    try:
        with open(os.path.join(root, "docs", "gate_stamp.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def diffs(committed, rendered):
    return [(f, committed.get(f), rendered.get(f)) for f in DECISION_FIELDS
            if committed.get(f) != rendered.get(f)]


def _short(value, limit=160):
    blob = json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else str(value)
    return blob if len(blob) <= limit else blob[:limit] + "..."


def check(root):
    rendered, why = render_at_head(root)
    if rendered is None:
        print("CANNOT EVALUATE: %s" % why)
        return 2
    committed = head_stamp(root)
    if committed is None:
        print("FAIL HEAD carries no %s, so no commit states the gate verdict it ships." % STAMP_REL)
        print("     render one with: %s" % FIX)
        return 1
    moved = diffs(committed, rendered)
    summary = rendered.get("summary") or {}
    if not moved:
        print("gate stamp: current - it is the render of this commit's artifacts (%s, %s pass / "
              "%s fail, blocking %s)"
              % (rendered.get("status"), summary.get("pass"), summary.get("fail"),
                 ", ".join(str(b) for b in (rendered.get("blocking") or [])) or "none"))
        wt = working_stamp(root)
        if wt is not None and diffs(wt, rendered):
            print("note: the working-tree stamp differs from HEAD's - it is not committed yet")
        return 0
    print("FAIL the committed gate stamp is not the render of this commit's artifacts:")
    for field, was, now in moved:
        print("       %-22s committed %s | this commit renders %s"
              % (field, _short(was), _short(now)))
    print("     The stamp is what pages.yml stamps the served verdict from, so a stale one")
    print("     publishes a verdict no artifact supports. Restamp and commit it WITH the artifacts:")
    print("       %s" % FIX)
    return 1


def _snapshot(root):
    """Bytes of every file the restamp may touch, so a failed restamp leaves no half-state."""
    sys.path.insert(0, HERE)
    import stamp_banner  # noqa: E402  (the pages the deploy stamps; one list, not two)

    saved = {}
    for path in [os.path.join(root, "docs", "gate_stamp.json")] + list(stamp_banner.PAGES) \
            + list(stamp_banner.SPAN_PAGES):
        try:
            with open(path, "rb") as fh:
                saved[path] = fh.read()
        except OSError:
            saved[path] = None
    return saved


def _restore(saved):
    for path, blob in saved.items():
        if blob is None:
            if os.path.exists(path):
                os.remove(path)
            continue
        with open(path, "wb") as fh:
            fh.write(blob)


def restamp(root):
    saved = _snapshot(root)
    r = _run([PY, os.path.join(root, "tools", "gate_render.py"), "--stamp"], cwd=root)
    if r.returncode not in (0, 1):  # 1 is BLOCKED, a verdict; 2 is "cannot evaluate"
        _restore(saved)
        print("FAIL gate_render.py --stamp exit %d (cannot evaluate); nothing was written:\n%s"
              % (r.returncode, (r.stdout + r.stderr).strip()[-400:]))
        return 2
    r = _run([PY, os.path.join(root, "tools", "stamp_banner.py")], cwd=root)
    if r.returncode != 0:
        _restore(saved)
        print("FAIL stamp_banner.py exit %d; nothing was written:\n%s"
              % (r.returncode, (r.stdout + r.stderr).strip()[-400:]))
        return 2
    r = _run([PY, os.path.join(root, "tools", "check_gate_phrases.py")], cwd=root)
    if r.returncode != 0:
        _restore(saved)
        print("FAIL a shipped page still quotes a verdict the artifacts refute - the restamp was "
              "rolled back:\n%s" % ((r.stdout.strip() or r.stderr.strip())[-1200:]))
        print("     Fix the prose named above (a restamp cannot rewrite a hand-typed claim), "
              "then re-run.")
        return 1

    changed = []
    for path, blob in saved.items():
        now = None
        if os.path.exists(path):
            with open(path, "rb") as fh:
                now = fh.read()
        if now != blob:
            changed.append(os.path.relpath(path, root).replace(os.sep, "/"))
    if changed:
        add = _run(["git", "-C", root, "add", *changed])
        if add.returncode != 0:
            print("FAIL could not stage the restamp: %s"
                  % ((add.stderr or add.stdout).strip()[:300]))
            return 2
        print("staged %d file(s): %s" % (len(changed), ", ".join(changed)))
    else:
        print("nothing changed: the stamp and the stamped spans already say this")

    with open(os.path.join(root, "docs", "gate_stamp.json"), encoding="utf-8") as fh:
        st = json.load(fh)
    summary = st.get("summary") or {}
    print("gate stamp: %s (%s pass / %s fail), and every shipped page agrees with it"
          % (st.get("status"), summary.get("pass"), summary.get("fail")))
    print("commit it in the SAME commit as docs/action_status.json and the pages it quotes")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="is the committed stamp the render of this commit's artifacts? (default)")
    ap.add_argument("--write", action="store_true",
                    help="restamp, verify every shipped page, and stage both (one atomic commit)")
    ap.add_argument("--root", default=ROOT, help="repository root (default: this checkout)")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    return restamp(root) if args.write else check(root)


if __name__ == "__main__":
    sys.exit(main())
