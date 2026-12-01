#!/usr/bin/env python3
"""Audit every .md under a path containing 'kimi'.

This is a triage tool, not a claim that a doc is wrong. It extracts the
fields a strategy claim must have and flags the common defects: random
train/test splits, look-ahead language, no costs, no OOS/forward statement,
no data spec, no sample size, and impossible claims.

Usage:
  python tools/kimi_docs_audit.py --root /path/to/repo --out reports/kimi_docs_audit.csv
"""
import argparse
import csv
import hashlib
import os
import re
from pathlib import Path

FLAGS = {
    "random_split": re.compile(r"random\s*(train|split)|train_test_split|shuffle\s*=\s*True|random\s+80", re.I),
    "lookahead": re.compile(r"look[- ]?ahead|future\s+data|leak(age)?|shift\s*\(\s*-|peek", re.I),
    "walk_forward": re.compile(r"walk[- ]?forward|time[- ]?series\s+split|purged|embargo|expanding\s+window", re.I),
    "oos": re.compile(r"out[- ]?of[- ]?sample|\bOOS\b|holdout|hold[- ]?out", re.I),
    "forward": re.compile(r"forward\s+test|paper\s+trad|live\s+test|sealed|pre[- ]?regist", re.I),
    "cost": re.compile(r"fee|commission|slippage|spread|transaction\s+cost|round[- ]?trip", re.I),
    "metric": re.compile(r"sharpe|profit\s+factor|\bPF\b|win\s*rate|\bWR\b|deflated|DSR|AUC|calmar", re.I),
    "data_spec": re.compile(r"yfinance|binance|coinbase|polygon|alpaca|databento|1m|5m|15m|1h|4h|daily|timeframe|frequency", re.I),
    "sample_n": re.compile(r"\bn\s*[=:]\s*\d+|\d[\d,]*\s+(trades|observations|samples|rows|picks)", re.I),
    "impossible": re.compile(r"100\s*%|guaranteed|risk[- ]?free|can'?t\s+lose|always\s+wins|no\s+drawdown", re.I),
    "auc_only": re.compile(r"\bAUC\b|accuracy", re.I),
    "param": re.compile(r"depth\s*[=:]\s*\d+|n_estimators|lookback|look[- ]?back|window\s*[=:]|threshold\s*[=:]|learning_rate", re.I),
}

csv_fields = ["path", "bytes", "risk", "flags", "title"]


def first_heading(text):
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()[:100]
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", default="reports/kimi_docs_audit.csv")
    ap.add_argument("--max-bytes", type=int, default=120_000)
    args = ap.parse_args()
    root = Path(args.root)
    rows = []
    seen = set()
    duplicates = 0
    for dirpath, dirnames, filenames in os.walk(root):
        low = dirpath.lower()
        if "node_modules" in low or ".git" in low or "__pycache__" in low:
            continue
        for fn in filenames:
            if not fn.lower().endswith(".md"):
                continue
            p = Path(dirpath) / fn
            if "kimi" not in str(p).lower():
                continue
            try:
                if p.stat().st_size > args.max_bytes:
                    continue
                text = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            digest = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()
            if digest in seen:
                duplicates += 1
                continue
            seen.add(digest)
            flags = [name for name, rx in FLAGS.items() if rx.search(text)]
            risk = 0
            for f in ("random_split", "lookahead", "impossible"):
                if f in flags:
                    risk += 3
            for f in ("cost", "oos", "forward", "data_spec", "sample_n", "walk_forward"):
                if f not in flags:
                    risk += 1
            if "auc_only" in flags and "cost" not in flags:
                risk += 1
            rows.append({
                "path": str(p.relative_to(root)),
                "bytes": p.stat().st_size,
                "risk": risk,
                "flags": ",".join(flags),
                "title": first_heading(text),
            })
    rows.sort(key=lambda r: (-r["risk"], r["path"]))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=csv_fields)
        w.writeheader()
        w.writerows(rows)
    print(f"docs={len(rows)} duplicates_skipped={duplicates}")
    print(f"risk>=8: {sum(1 for r in rows if r['risk'] >= 8)}")
    print(f"risk>=5: {sum(1 for r in rows if r['risk'] >= 5)}")
    print("top 25:")
    for r in rows[:25]:
        print(f"{r['risk']:2d} {r['path']} :: {r['flags']}")


if __name__ == "__main__":
    main()
