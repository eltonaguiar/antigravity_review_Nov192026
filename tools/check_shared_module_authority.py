#!/usr/bin/env python3
"""Check that every module shared with FTE is pinned, and the anchor canon agrees.

The defect this closes: ``ci_anchor_gate.py`` existed twice - FTE ``tools/`` and
this repo's ``PLAN/tools/`` - and nothing compared them. The review copy kept the
superseded PC-09 canon (11.9 LAGS) after the 2026-12-08 correction (10.7 BEATS),
so the gate rejected the correct hub and passed the regression it exists to
catch. "Two unsynced copies of a canon" is the defect; the stale number was the
symptom.

The inventory lives in ``tools/shared_modules_authority.json``: one entry per
module name that exists in both repos, naming the authority and pinning the
bytes. This script checks, offline:

  * every pinned file still hashes to its pin;
  * a ``vendored`` entry's review bytes equal its recorded upstream bytes;
  * the live anchor table (``tools/ci_anchor_gate.py:CANONICAL``) equals the
    table pinned in the manifest - the guard the divergence walked past;
  * no second module defines an anchor table (``CANONICAL`` assignment or a dict
    literal keyed PC-09) under tools/ or PLAN/tools/.

With ``--upstream-root <path-to-FTE-checkout>`` it also proves the pins against
the real upstream: every pinned upstream file exists with the pinned digest, the
shared-name sweep finds no module the manifest does not list, and FTE's own
``tools/anchor_canon.pin.json`` carries the same table. That is what the daily
``shared-modules-sync`` workflow runs; the offline checks run in tests.

Exit 0 clean, 9 on any drift.
"""

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", "shared_modules_authority.json")
AUTHORITY = os.path.join(ROOT, "tools", "ci_anchor_gate.py")
TOOL_DIRS = ("tools", os.path.join("PLAN", "tools"))
TRIVIAL = {"__init__.py"}


def sha256(path):
    """sha256 of the file's LF-normalised bytes.

    Pins must not depend on core.autocrlf: on Windows a checkout is CRLF while
    the git blob (and every Linux CI checkout) is LF, so a raw byte hash would
    pass locally and fail in CI - or worse, the two copies would "differ" only
    by line endings. This is the same normalisation the hub identity uses.
    """
    with open(path, "rb") as fh:
        data = fh.read().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def load_manifest(path=MANIFEST):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_authority_gate():
    spec = importlib.util.spec_from_file_location("_shared_authority_gate", AUTHORITY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canon_table(gate):
    return {aid: {"bench": float(spec["bench"]), "verdict": spec["verdict"]}
            for aid, spec in gate.CANONICAL.items()}


def anchor_table_drift(gate, manifest):
    """Return human-readable differences between the live and pinned canon."""
    live = canon_table(gate)
    pinned = manifest.get("anchor_canon", {}).get("anchors") or {}
    problems = []
    for aid in sorted(set(live) | set(pinned)):
        if aid not in pinned:
            problems.append("anchor %s is live but not pinned" % aid)
        elif aid not in live:
            problems.append("anchor %s is pinned but not live" % aid)
        elif live[aid] != pinned[aid]:
            problems.append("anchor %s live=%s pinned=%s"
                            % (aid, live[aid], pinned[aid]))
    changed = manifest.get("anchor_canon", {}).get("authority_changed")
    if gate.AUTHORITY_CHANGED != changed:
        problems.append("AUTHORITY_CHANGED live=%s pinned=%s"
                        % (gate.AUTHORITY_CHANGED, changed))
    tol = manifest.get("anchor_canon", {}).get("tolerance_pp")
    if float(gate.TOLERANCE) != float(tol):
        problems.append("TOLERANCE live=%s pinned=%s" % (gate.TOLERANCE, tol))
    return problems


def _has_bench_values(node):
    """True when a Dict literal's values are dicts carrying a ``bench`` key."""
    for value in node.values:
        if isinstance(value, ast.Dict):
            keys = [k.value for k in value.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            if "bench" in keys or {"bench_ann_pct", "verdict"} <= set(keys):
                return True
        elif isinstance(value, ast.Tuple):
            # (bench, verdict) pairs, the shape PLAN/tools/verify_anchor_parity used
            if any(isinstance(e, ast.Constant) and isinstance(e.value, (int, float))
                   for e in value.elts):
                return True
    return False


def duplicate_canon_tables(gate_path=AUTHORITY):
    """Files under the tool dirs that define an anchor table besides the authority."""
    findings = []
    gate = load_authority_gate()
    anchor_ids = set(gate.CANONICAL)
    authority = os.path.normcase(os.path.abspath(gate_path))
    for rel in TOOL_DIRS:
        base = os.path.join(ROOT, rel)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if not name.endswith(".py"):
                continue
            path = os.path.join(base, name)
            if os.path.normcase(os.path.abspath(path)) == authority:
                continue
            try:
                tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
            except SyntaxError as exc:  # pragma: no cover - a broken tool is its own finding
                findings.append("%s: cannot parse (%s)" % (os.path.join(rel, name), exc))
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "CANONICAL":
                            findings.append("%s:%d assigns CANONICAL"
                                            % (os.path.join(rel, name), node.lineno))
                elif isinstance(node, ast.Dict):
                    # An anchor table is keyed by anchor id and its values carry
                    # ``bench``/``verdict``. A strategy-id map (DECISIONS, cost
                    # basis, mark expectations) shares the keys but not the shape.
                    keyed = [k.value for k in node.keys
                             if isinstance(k, ast.Constant) and isinstance(k.value, str)
                             and k.value in anchor_ids]
                    if keyed and _has_bench_values(node):
                        findings.append("%s:%d holds an anchor table (%s)"
                                        % (os.path.join(rel, name), node.lineno, ", ".join(sorted(keyed))))
    return findings


def local_checks(manifest):
    """Offline: pins vs files, vendored equality, canon table, single canon."""
    problems = []
    for entry in manifest.get("modules", []):
        rel = entry["review_path"]
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(path):
            problems.append("%s: pinned module is missing" % rel)
            continue
        digest = sha256(path)
        if digest != entry.get("sha256_review"):
            problems.append("%s: file sha256 %s != pin %s (the copy moved; re-pin with a reason)"
                            % (rel, digest[:12], str(entry.get("sha256_review"))[:12]))
        if entry.get("relationship") == "vendored" and \
                entry.get("sha256_review") != entry.get("sha256_upstream_at_pin"):
            problems.append("%s: declared vendored but review and upstream pins differ" % rel)
        if not entry.get("authority"):
            problems.append("%s: no authority named" % rel)
        if not entry.get("relationship"):
            problems.append("%s: no authority relationship recorded" % rel)

    gate = load_authority_gate()
    problems.extend(anchor_table_drift(gate, manifest))
    problems.extend("second canon: " + f for f in duplicate_canon_tables())

    for entry in manifest.get("compatibility_shims", []):
        rel = entry["path"]
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(path):
            problems.append("%s: declared shim is missing" % rel)
            continue
        try:
            tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
        except SyntaxError as exc:
            problems.append("%s: shim cannot parse (%s)" % (rel, exc))
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in ("CANONICAL", "ANCHORS"):
                        problems.append("%s:%d: shim defines its own canon" % (rel, node.lineno))
    return problems


def upstream_checks(manifest, upstream_root):
    """Online/sync: pins vs the real upstream tree, plus the shared-name sweep."""
    problems = []
    upstream_tools = os.path.join(upstream_root, "tools")
    if not os.path.isdir(upstream_tools):
        return ["upstream root has no tools/: %s" % upstream_root]

    for entry in manifest.get("modules", []):
        up = os.path.join(upstream_root, entry["upstream_path"].replace("/", os.sep))
        if not os.path.exists(up):
            problems.append("%s: upstream file is gone (%s)" % (entry["upstream_path"], upstream_root))
            continue
        digest = sha256(up)
        if digest != entry.get("sha256_upstream_at_pin"):
            problems.append("%s: upstream moved sha256 %s != pin %s (re-vendor + re-pin)"
                            % (entry["upstream_path"], digest[:12],
                               str(entry.get("sha256_upstream_at_pin"))[:12]))
        if entry.get("relationship") == "vendored" and digest != entry.get("sha256_review"):
            problems.append("%s: vendored copy is not byte-identical to upstream" % entry["review_path"])

    # Sweep: any .py name under our tool dirs that also exists upstream must be
    # declared. This is how ci_anchor_gate.py hid: a shared name, no entry.
    declared = {entry["upstream_path"] for entry in manifest.get("modules", [])}
    for rel in TOOL_DIRS:
        base = os.path.join(ROOT, rel)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if not name.endswith(".py"):
                continue
            if name in TRIVIAL:
                continue
            if os.path.exists(os.path.join(upstream_tools, name)) and \
                    "tools/" + name not in declared:
                problems.append("%s/%s: shared with upstream but absent from the inventory"
                                % (rel.replace(os.sep, "/"), name))

    pin_path = os.path.join(upstream_root, "tools", "anchor_canon.pin.json")
    if os.path.exists(pin_path):
        pin = json.load(open(pin_path, encoding="utf-8"))
        mine = manifest.get("anchor_canon", {})
        if pin.get("anchors") != mine.get("anchors"):
            problems.append("FTE anchor pin and this manifest hold different anchor tables")
        if pin.get("authority_changed") != mine.get("authority_changed"):
            problems.append("FTE anchor pin AUTHORITY_CHANGED=%s, manifest=%s"
                            % (pin.get("authority_changed"), mine.get("authority_changed")))
    else:
        problems.append("upstream has no tools/anchor_canon.pin.json (the authority-side ratchet is missing)")
    return problems


def print_pins(manifest):
    print("live pins (paste into %s):" % os.path.relpath(MANIFEST, ROOT).replace(os.sep, "/"))
    for entry in manifest.get("modules", []):
        path = os.path.join(ROOT, entry["review_path"].replace("/", os.sep))
        if os.path.exists(path):
            print("  %-40s %s" % (entry["review_path"], sha256(path)))
    gate = load_authority_gate()
    print("live canon:")
    print(json.dumps({"authority_changed": gate.AUTHORITY_CHANGED,
                      "tolerance_pp": gate.TOLERANCE,
                      "anchors": canon_table(gate)}, indent=2, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upstream-root", help="path to an FTE checkout (enables the sync checks)")
    parser.add_argument("--print-pins", action="store_true", help="print the current pins and canon")
    args = parser.parse_args(argv)

    manifest = load_manifest()
    if args.print_pins:
        print_pins(manifest)
        return 0

    problems = local_checks(manifest)
    scope = "offline"
    if args.upstream_root:
        scope = "offline + upstream %s" % args.upstream_root
        problems.extend(upstream_checks(manifest, args.upstream_root))

    if problems:
        print("SHARED-MODULE AUTHORITY: %d problem(s) [%s]" % (len(problems), scope))
        for p in problems:
            print("  DRIFT " + p)
        return 9
    print("SHARED-MODULE AUTHORITY: OK (%d pinned module(s), anchor canon %s, %s)"
          % (len(manifest.get("modules", [])), manifest["anchor_canon"]["authority_changed"], scope))
    return 0


if __name__ == "__main__":
    sys.exit(main())
