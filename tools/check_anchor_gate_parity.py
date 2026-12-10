#!/usr/bin/env python3
"""Fail when the review copy of the anchor gate disagrees with the FTE authority.

Why this exists
---------------
`tools/ci_anchor_gate.py` lives in TWO repositories: FTE `tools/` is the source of
record, and the review repo carries a copy at `PLAN/tools/`. They are separate
files with separate CANONICAL tables, and nothing compared them. On 2026-12-08 the
review copy still asserted PC-09 = 11.9 LAGS while FTE had moved to 10.7 BEATS
(IWC), so the gate failed the correct hub and passed a regression (t_03784b0c).
The shadowing bug that let the stale copy win is fixed; this closes the other
half: the two copies can no longer drift apart unnoticed.

Contract
--------
exit 0  the CANONICAL tables are equal
exit 1  they differ (prints every anchor that differs, both sides)
exit 2  the upstream copy could not be read -> UNVERIFIABLE, never a pass.
        An unreadable authority is not agreement.

Only the CANONICAL table is compared, deliberately: it is the part that decides
which stamps the gate accepts. The rest of each file (docstrings, --print-canon,
prose checks) may legitimately differ between the two repos.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import urllib.error
import urllib.request

DEFAULT_LOCAL = "PLAN/tools/ci_anchor_gate.py"
DEFAULT_UPSTREAM = ("https://raw.githubusercontent.com/"
                    "eltonaguiar/findtorontoevents_antigravity.ca/main/tools/ci_anchor_gate.py")


_SAFE_OS_FUNCS = {
    "join": os.path.join,
    "dirname": os.path.dirname,
    "abspath": os.path.abspath,
    "normpath": os.path.normpath,
    "realpath": os.path.realpath,
}


def _safe_eval(node: ast.AST, env: dict) -> str:
    """Evaluate the tiny subset of Python the shim uses to build a path.

    Understands string constants, names already bound in ``env``, and the
    ``os.path`` calls ``join``/``dirname``/``abspath``/``normpath``/``realpath``.
    Anything else raises ``ValueError`` so the caller treats the file as
    unparseable rather than guessing.
    """
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            return node.value
        raise ValueError(f"unsupported constant {node.value!r}")
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        raise ValueError(f"unresolved name {node.id!r}")
    if isinstance(node, ast.Call):
        func = node.func
        if (isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Attribute)
                and isinstance(func.value.value, ast.Name)
                and func.value.value.id == "os"
                and func.value.attr == "path"
                and func.attr in _SAFE_OS_FUNCS):
            args = [_safe_eval(a, env) for a in node.args]
            return _SAFE_OS_FUNCS[func.attr](*args)
        raise ValueError(f"unsupported call {ast.dump(node.func)}")
    raise ValueError(f"unsupported expression {ast.dump(node)}")


def _resolve_indirect_canonical(source: str, path: str | None, value_node: ast.AST) -> dict | None:
    """Resolve ``CANONICAL = _gate.CANONICAL`` without importing the shim.

    The review copy (``PLAN/tools/ci_anchor_gate.py``) is a shim that loads the
    authority through ``importlib.util.spec_from_file_location(..., AUTHORITY)``
    with ``AUTHORITY = os.path.join(ROOT, "tools", "ci_anchor_gate.py")`` and
    then re-exports ``CANONICAL = _gate.CANONICAL``. ``ast.literal_eval`` cannot
    turn that ``Attribute`` into a dict, so here we statically re-derive the
    module path (``ROOT`` is three ``dirname`` hops up from the shim) and parse
    the referenced file's literal ``CANONICAL`` instead.

    Returns ``None`` when the indirection cannot be resolved statically; the
    caller turns that into a ``ValueError`` so the input stays unparseable and
    the checker can never report agreement (exit 0) it did not verify.
    """
    if path is None or not isinstance(value_node, ast.Attribute):
        return None
    if not isinstance(value_node.value, ast.Name):
        return None

    tree = ast.parse(source)
    env = {"__file__": os.path.abspath(path)}
    # Bind the module-level names the shim derives from __file__ (ROOT, then
    # AUTHORITY). Unsupported statements are skipped.
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for tgt in node.targets:
            if not isinstance(tgt, ast.Name):
                continue
            try:
                env[tgt.id] = _safe_eval(node.value, env)
            except ValueError:
                continue

    authority: str | None = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if (isinstance(node.func.value, ast.Attribute)
                and isinstance(node.func.value.value, ast.Name)
                and node.func.value.value.id == "importlib"
                and node.func.value.attr == "util"
                and node.func.attr == "spec_from_file_location"
                and len(node.args) >= 2):
            try:
                authority = _safe_eval(node.args[1], env)
            except ValueError:
                continue
            break
    if authority is None:
        return None
    try:
        with open(authority, encoding="utf-8") as fh:
            return extract_canonical(fh.read(), authority)
    except OSError:
        return None


def extract_canonical(source: str, path: str | None = None) -> dict:
    """Pull the CANONICAL mapping out of a gate file without importing it.

    Most gate files assign a literal dict. The review copy is a shim that
    re-exports the authority with ``CANONICAL = _gate.CANONICAL``; when ``path``
    is given and the value is that attribute indirection, the referenced module
    file is resolved statically and its literal CANONICAL is parsed instead.
    """
    tree = ast.parse(source)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for tgt in node.targets:
            if isinstance(tgt, ast.Name) and tgt.id == "CANONICAL":
                try:
                    return ast.literal_eval(node.value)
                except (ValueError, TypeError) as exc:
                    resolved = _resolve_indirect_canonical(source, path, node.value)
                    if resolved is not None:
                        return resolved
                    raise ValueError(f"cannot parse CANONICAL: {exc}") from exc
    raise ValueError("no module-level CANONICAL = {...} assignment found")


def fetch(url: str, timeout: float = 20.0) -> str | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as fh:  # noqa: S310
            return fh.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def diff_canonical(local: dict, upstream: dict) -> list[dict]:
    out = []
    for aid in sorted(set(local) | set(upstream)):
        lo, up = local.get(aid), upstream.get(aid)
        if lo != up:
            out.append({"anchor": aid, "local": lo, "upstream": up})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--local", default=DEFAULT_LOCAL, help=f"path to the copy ({DEFAULT_LOCAL})")
    ap.add_argument("--upstream-url", default=DEFAULT_UPSTREAM, help="raw URL of the FTE authority")
    ap.add_argument("--upstream-file", default="", help="read the authority from disk instead of the URL")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args(argv)

    try:
        local_src = open(args.local, encoding="utf-8").read()
    except OSError as exc:
        print(f"::error::anchor-gate-parity::cannot read local copy {args.local}: {exc}")
        return 2
    try:
        local = extract_canonical(local_src, args.local)
    except (SyntaxError, ValueError) as exc:
        print(f"::error file={args.local}::cannot parse CANONICAL: {exc}")
        return 1

    if args.upstream_file:
        try:
            upstream_src = open(args.upstream_file, encoding="utf-8").read()
        except OSError as exc:
            print(f"::error::anchor-gate-parity::cannot read upstream file {args.upstream_file}: {exc}")
            return 2
    else:
        upstream_src = fetch(args.upstream_url)
    if upstream_src is None:
        print("::warning::anchor-gate-parity::upstream copy unreadable - UNVERIFIABLE (not a pass)")
        return 2
    try:
        upstream = extract_canonical(upstream_src, args.upstream_file or None)
    except (SyntaxError, ValueError) as exc:
        print(f"::error::anchor-gate-parity::cannot parse upstream CANONICAL: {exc}")
        return 2

    diffs = diff_canonical(local, upstream)
    if args.json:
        print(json.dumps({"local": local, "upstream": upstream, "differences": diffs,
                          "equal": not diffs}, indent=1, sort_keys=True))
    else:
        print(f"anchor-gate parity: {len(local)} local / {len(upstream)} upstream anchors, "
              f"{len(diffs)} differ")
        for d in diffs:
            print(f"  {d['anchor']}: local={d['local']} upstream={d['upstream']}")
        if diffs:
            print("::error::anchor-gate-parity::the review copy disagrees with the FTE authority - "
                  "the gate would accept stamps the source of record rejects (or vice versa)")
        else:
            print("OK - review copy and FTE authority agree on every anchor")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
