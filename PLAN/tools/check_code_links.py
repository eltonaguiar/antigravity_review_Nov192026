#!/usr/bin/env python3
"""Gate: every code_path referenced by the strategy hub must resolve in the
published tree (docs/code/<path>), or be explicitly registered in
docs/_code_missing.json as "not published" (file absent from every repo).

This is the check that would have caught the original defect, where the pages
linked /code/<path> absolute server paths that GitHub Pages never serves, and
where 10 referenced files existed in no repo at all.

Exit codes: 0 = all links resolve or are declared missing; 1 = a referenced
file is neither staged nor declared (a NEW dead link). Run from the repo root.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
# script lives in PLAN/tools -> repo root is two levels up
REPO = os.path.abspath(os.path.join(ROOT, "..", ".."))
HUB = os.path.join(REPO, "docs", "strategies_hub.json")
STAGE = os.path.join(REPO, "docs", "code")
MISSING = os.path.join(REPO, "docs", "_code_missing.json")


def load_hub():
    if not os.path.isfile(HUB):
        print(f"SKIP: {HUB} not present (hub not generated yet)")
        return None
    with open(HUB, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        return data
    return data.get("strategies", data.get("rows", []))


def main():
    rows = load_hub()
    if rows is None:
        return 0

    with open(MISSING, encoding="utf-8") as fh:
        declared_missing = set(json.load(fh))

    all_paths = set()
    blank = 0
    for r in rows:
        p = (r.get("code_path") or "").strip()
        if not p:
            blank += 1
            continue
        all_paths.add(p)

    problems = []
    for p in sorted(all_paths):
        target = os.path.join(STAGE, p.replace("/", os.sep))
        if os.path.isfile(target):
            continue
        if p in declared_missing:
            continue
        problems.append(p)

    print(f"hub rows: {len(rows)} | with code_path: {len(all_paths)} | "
          f"blank: {blank} | staged: {sum(1 for p in all_paths if os.path.isfile(os.path.join(STAGE, p.replace('/', os.sep))))} | "
          f"declared missing: {len(declared_missing)}")

    if problems:
        print("NEW DEAD CODE LINKS (referenced but neither staged nor declared missing):")
        for p in problems:
            print(f"  MISSING: {p}")
        print(f"{len(problems)} dead code link(s) — stage the file under docs/code/ "
              f"or add it to docs/_code_missing.json if it genuinely does not exist.")
        return 1

    print("code-link integrity: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
