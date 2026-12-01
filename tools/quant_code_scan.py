#!/usr/bin/env python3
"""Scan trading Python code for common math/stat and leakage defects.

Triage only: every hit needs a human read. Prints counts and examples.
"""
import argparse
import os
import re
from pathlib import Path

RULES = {
    "forward_shift": re.compile(r"\.shift\(\s*-"),
    "train_test_split": re.compile(r"train_test_split\s*\("),
    "timeseries_split": re.compile(r"TimeSeriesSplit\s*\("),
    "random_shuffle": re.compile(r"shuffle\s*=\s*True"),
    "iloc_last": re.compile(r"\.iloc\s*\[\s*-1\s*\]"),
    "np_std_no_ddof": re.compile(r"np\.std\s*\((?![^)]*ddof)"),
    "std_ddof0": re.compile(r"(\.std|np\.std)\s*\([^)]*ddof\s*=\s*0"),
    "sqrt252": re.compile(r"sqrt\s*\(\s*252\s*\)"),
    "sqrt365": re.compile(r"sqrt\s*\(\s*365\s*\)"),
    "sqrt8760": re.compile(r"sqrt\s*\(\s*8760\s*\)"),
    "auc_hard_predict": re.compile(r"roc_auc_score\s*\([^)]*\bpredict\s*\("),
    "center_rolling": re.compile(r"center\s*=\s*True"),
    "bfill": re.compile(r"\bbfill\b|backfill|fillna\s*\([^)]*method\s*=\s*['\"]bfill"),
    "fit_transform": re.compile(r"\.fit_transform\s*\("),
    "accuracy_only": re.compile(r"accuracy_score\s*\("),
    "pct_change": re.compile(r"\.pct_change\s*\("),
    "future_window": re.compile(r"rolling\s*\([^)]*\)\s*\.\s*(mean|std)\s*\(\s*\)\s*\.shift\s*\(\s*-"),
}

SKIP = (".git", "node_modules", ".venv", "venv", "__pycache__", ".worktrees", ".kilo")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--limit", type=int, default=60)
    args = ap.parse_args()
    root = Path(args.root)
    counts = {k: 0 for k in RULES}
    examples = {k: [] for k in RULES}
    files = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            p = Path(dirpath) / fn
            try:
                if p.stat().st_size > 2_000_000:
                    continue
                text = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            files += 1
            for name, rx in RULES.items():
                for m in rx.finditer(text):
                    counts[name] += 1
                    if len(examples[name]) < 8:
                        line = text.count("\n", 0, m.start()) + 1
                        frag = text[max(0, m.start() - 60):m.end() + 80].replace("\n", " ")
                        examples[name].append(f"{p.relative_to(root)}:{line}: {frag.strip()[:180]}")
    print(f"python_files={files}")
    for name in sorted(counts, key=lambda k: -counts[k]):
        print(f"{counts[name]:5d} {name}")
    print("\nEXAMPLES")
    for name in sorted(counts, key=lambda k: -counts[k]):
        if not counts[name]:
            continue
        print(f"\n## {name} ({counts[name]})")
        for e in examples[name]:
            print(" ", e)


if __name__ == "__main__":
    main()
