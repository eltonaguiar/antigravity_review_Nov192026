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
import re
import sys
import urllib.error
import urllib.request

DEFAULT_LOCAL = "PLAN/tools/ci_anchor_gate.py"
DEFAULT_UPSTREAM = ("https://raw.githubusercontent.com/"
                    "eltonaguiar/findtorontoevents_antigravity.ca/main/tools/ci_anchor_gate.py")


def extract_canonical(source: str) -> dict:
    """Pull the CANONICAL mapping out of a gate file without importing it."""
    tree = ast.parse(source)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for tgt in node.targets:
            if isinstance(tgt, ast.Name) and tgt.id == "CANONICAL":
                return ast.literal_eval(node.value)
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
        local = extract_canonical(local_src)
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
        upstream = extract_canonical(upstream_src)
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
