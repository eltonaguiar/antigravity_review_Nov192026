#!/usr/bin/env python3
"""Aggregate the equity/ETF review round: what do N independent models actually agree on?

Reads every docs/stock_review__<tag>.json and produces one consensus artifact:
per-strategy KEEP/REJECT tallies, the objections grouped by theme, the picks, and the reviewer set
(with its distinct-model count, because ten reviews on three backends is not ten opinions).
"""
from __future__ import annotations
import collections, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(DOCS, "stock_reviews_round1.json")

THEMES = [
    ("dsr_below_bar", r"dsr|deflat|multiple.?test|sr0|0\.4[0-9] bar"),
    ("sample_floor", r"non.?overlap|200 ?trade|40 ?trade|sample size|too few|small n"),
    ("dropped_rows", r"dropped|discard|excluded|survivor"),
    ("side_contradiction", r"side|sign|mislab"),
    ("unverifiable", r"unverifi|no price|missing series|9,?221"),
    ("pbo_unavailable", r"pbo|overfit"),
    ("no_forward", r"forward|closed trade|paper"),
    ("costs", r"cost|slippage|bps|fee"),
]

def theme_of(text):
    hits = [name for name, pat in THEMES if re.search(pat, text, re.I)]
    return hits[0] if hits else "other"

def main():
    files = sorted(glob.glob(os.path.join(DOCS, "stock_review__*.json")))
    reviews, models = [], []
    for p in files:
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        tag = os.path.basename(p)[len("stock_review__"):-len(".json")]
        reviews.append({"tag": tag, "doc": d})
        models.append(str(d.get("model_self") or d.get("model") or tag))
    per = collections.defaultdict(lambda: {"KEEP": 0, "REJECT": 0, "objections": [], "themes": collections.Counter()})
    picks = collections.Counter()
    for r in reviews:
        for x in r["doc"].get("per_strategy") or []:
            sid = x.get("id")
            v = str(x.get("verdict", "")).upper()
            if v.startswith("K"):
                per[sid]["KEEP"] += 1
            elif v.startswith("R"):
                per[sid]["REJECT"] += 1
            ob = str(x.get("objection") or "")
            if ob:
                per[sid]["objections"].append({"by": r["tag"], "text": ob[:240]})
                per[sid]["themes"][theme_of(ob)] += 1
        pk = r["doc"].get("pick")
        picks[str(pk)] += 1
    rows = []
    for sid, v in per.items():
        rows.append({"id": sid, "keep": v["KEEP"], "reject": v["REJECT"],
                     "consensus": ("KEEP" if v["KEEP"] > v["REJECT"] else "REJECT" if v["REJECT"] else "NO VERDICT"),
                     "top_theme": (v["themes"].most_common(1)[0][0] if v["themes"] else None),
                     "themes": dict(v["themes"]), "objections": v["objections"][:4]})
    rows.sort(key=lambda r: (r["keep"] - r["reject"], r["id"]))
    payload = {"schema": "stock-reviews-round1/v1",
               "round": 1, "scope": "EQUITY + ETF, tradeable next-open fills, 10 strategies",
               "reviewers": len(reviews), "models": sorted(set(models)),
               "distinct_models": len(set(models)),
               "picks": dict(picks),
               "strategies": rows,
               "summary": {"reviewed": len(reviews), "distinct_models": len(set(models)),
                           "picked_none": picks.get("NONE", 0) + picks.get("None", 0),
                           "any_keep": sum(1 for r in rows if r["keep"] > 0),
                           "unanimous_reject": [r["id"] for r in rows if r["reject"] == len(reviews) and reviews]}}
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print("reviewers %d | distinct models %d | picks %s" % (len(reviews), len(set(models)), dict(picks)))
    for r in rows[:10]:
        print("  %-22s keep=%d reject=%d  %-12s %s" % (r["id"], r["keep"], r["reject"], r["consensus"], r["top_theme"] or ""))
    return 0

if __name__ == "__main__":
    sys.exit(main())
