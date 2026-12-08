#!/usr/bin/env python3
"""Fail a publish when the hub's freshness stamp lags its content or its identity drifts.

Four questions, four answers, no wall-clock comparison across repositories:

1. **Is the freshness field coherent?** ``regenerated_at`` exists, parses, is
   ``>= generated_at``, and is not older than ``benchmark_provenance.regenerated_at``
   (a benchmark rewrite that did not advance the hub is exactly the a84cb76 defect).
2. **Does the identity reproduce?** ``benchmark_provenance.map_sha256`` and every
   per-panel sha256 are re-derived from the bytes committed in this tree
   (CRLF-folded, so a Windows checkout and Linux CI agree).
3. **Is it the expected generator?** ``generator_commit`` / ``generator_blob_sha1``
   / ``map_sha256`` / panels are compared to ``tools/hub_identity_pins.json``.
   Identity replaces "review hub generated_at vs FTE source generated_at", which
   compares two clocks kept by two different writers.
4. **Did a rewrite advance the stamp?** With ``--base REF`` the hub at REF is
   loaded from git; if the content digest changed, ``regenerated_at`` must be
   strictly newer. A re-stamp alone (no content change) is allowed.
5. **Can the served copy see the stamp?** ``regenerated_at`` must sit inside the
   first 262144 bytes, which is the range the state page reads. A field appended
   after 40 MB of rows is not a freshness signal for that reader.

    python tools/check_hub_freshness.py                    # gate
    python tools/check_hub_freshness.py --base origin/main # + rewrite check
    python tools/check_hub_freshness.py --stamp            # advance the field
    python tools/check_hub_freshness.py --pin              # re-pin identity

Exit 0 = coherent, reproducible and (with --base) advanced. Exit 1 = a named
defect. Exit 2 = the check could not run (missing hub, no git ref), which is not
a pass.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hub_freshness as HF  # noqa: E402

DEFAULT_HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
DEFAULT_PINS = os.path.join(HERE, "hub_identity_pins.json")

# tools/build_state.py probes the served hub with ``Range: bytes=0-262143`` and a
# human reads the first screen. A freshness field outside that window is carried
# but not readable - the same defect one layer down.
SERVED_HEAD = 262144


def _git():
    return shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_at_ref(ref, relpath, root=ROOT):
    proc = subprocess.run([_git(), "show", "%s:%s" % (ref, relpath)],
                          cwd=root, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("cannot read %s:%s from git - fetch the ref first (%s)"
                         % (ref, relpath, proc.stderr.decode("utf-8", "replace").strip()[:200]))
    return json.loads(proc.stdout)


def expected_identity(a):
    expect = {}
    if os.path.exists(a.pins):
        pins = load(a.pins)
        for field in ("generator_commit", "generator_blob_sha1", "map_sha256"):
            if pins.get(field):
                expect[field] = pins[field]
        if pins.get("panels"):
            expect["panels"] = pins["panels"]
    if a.expect_generator_commit:
        expect["generator_commit"] = a.expect_generator_commit
    if a.expect_generator_blob_sha1:
        expect["generator_blob_sha1"] = a.expect_generator_blob_sha1
    return expect


def head_window_errors(path, window=SERVED_HEAD):
    """The freshness stamp must be inside the bytes the served copy is read from."""
    try:
        with open(path, encoding="utf-8") as fh:
            head = fh.read(window)
    except OSError as exc:
        return ["cannot read %s: %s" % (path, exc)]
    if '"regenerated_at"' not in head:
        return ["regenerated_at is not within the first %d bytes of %s: the state page "
                "probes the served hub with a range request, so it would still read "
                "generated_at as freshness" % (window, os.path.relpath(path, ROOT))]
    return []


def check(hub, a):
    errors = list(HF.freshness_errors(hub))
    if getattr(a, "check_head", True):
        errors += head_window_errors(a.hub)
    if a.check_inputs:
        errors += HF.input_sha_errors(hub, ROOT)
    errors += HF.identity_errors(hub, expected_identity(a))
    if a.base:
        relpath = os.path.relpath(a.hub, ROOT).replace("\\", "/")
        try:
            base = load_at_ref(a.base, relpath)
        except SystemExit as exc:
            return ["cannot compare against %s: %s" % (a.base, exc)], {}
        errors += HF.advance_errors(base, hub)
        summary_base = {"ref": a.base,
                        "content_changed": HF.content_digest(base) != HF.content_digest(hub),
                        "regenerated_at": base.get("regenerated_at"),
                        "generated_at": base.get("generated_at")}
    else:
        summary_base = None
    summary = {
        "hub": os.path.relpath(a.hub, ROOT).replace("\\", "/"),
        "generated_at": hub.get("generated_at"),
        "regenerated_at": hub.get("regenerated_at"),
        "benchmark_provenance_regenerated_at":
            (hub.get("benchmark_provenance") or {}).get("regenerated_at"),
        "identity_key": HF.identity_key(hub),
        "generator_commit": (hub.get("benchmark_provenance") or {}).get("generator_commit"),
        "base": summary_base,
    }
    return errors, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--pins", default=DEFAULT_PINS)
    ap.add_argument("--base", default=None,
                    help="git ref to compare against (e.g. origin/main); requires the hub "
                         "to exist at that ref")
    ap.add_argument("--expect-generator-commit", default=None)
    ap.add_argument("--expect-generator-blob-sha1", default=None)
    ap.add_argument("--no-check-inputs", dest="check_inputs", action="store_false",
                    help="skip re-deriving map/panel hashes (mirror trees without panels)")
    ap.add_argument("--no-check-head", dest="check_head", action="store_false",
                    help="skip the served-head-window check (tiny fixtures only)")
    ap.add_argument("--stamp", action="store_true",
                    help="advance regenerated_at now and write the hub back")
    ap.add_argument("--pin", action="store_true",
                    help="write tools/hub_identity_pins.json from the current hub")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if not os.path.exists(a.hub):
        print("BLOCKED: hub not found:", a.hub)
        return 2

    if a.stamp:
        value = HF.stamp_path(a.hub)
        print("regenerated_at advanced to %s in %s"
              % (value, os.path.relpath(a.hub, ROOT)))
        return 0

    hub = load(a.hub)
    if a.pin:
        pins = HF.pins_from(hub)
        with open(a.pins, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(pins, indent=2) + "\n")
        print("pinned identity %s -> %s" % (HF.identity_key(hub),
                                            os.path.relpath(a.pins, ROOT)))
        return 0

    errors, summary = check(hub, a)
    if a.json:
        print(json.dumps({"ok": not errors, "errors": errors, "summary": summary}, indent=2))
    else:
        for err in errors:
            print("ERROR", err)
        base = summary.get("base") or {}
        print("hub freshness: generated_at %s, regenerated_at %s, benchmark stamp %s"
              % (summary.get("generated_at"), summary.get("regenerated_at"),
                 summary.get("benchmark_provenance_regenerated_at")))
        print("identity %s (generator %s)"
              % (summary.get("identity_key"), str(summary.get("generator_commit"))[:12]))
        if base:
            print("vs %s: content changed=%s, regenerated_at was %s"
                  % (base["ref"], base["content_changed"],
                     base.get("regenerated_at") or "absent"))
        print("hub freshness gate: %d error(s)" % len(errors))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
