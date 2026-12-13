"""Aggregate the per-class hunt files into one board, with a BH correction.

Each class was searched in its own process (class_hunt.py). This reads the
results, applies Benjamini-Hochberg at q = 0.10 across the classes, and writes
a markdown table plus a JSON summary.

A class with no random-entry null (a continuous-weight rule such as inverse vol)
has no p-value. It enters the correction at p = 1.0 and is marked, rather than
being dropped or quietly passed.

Writes results/hunt/summary.json and results/hunt/summary.md.
"""
from __future__ import annotations

import glob
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results", "hunt")
Q = 0.10


def main() -> None:
    rows = []
    for fp in sorted(glob.glob(os.path.join(RESULTS, "*.json"))):
        if os.path.basename(fp) == "summary.json":
            continue
        d = json.load(open(fp, encoding="utf-8"))
        null = d.get("null") or {}
        p = null.get("p_value")
        rows.append({
            "cls": d["cls"], "n_symbols": d["n_symbols"],
            "cost_bps": d["cost_bps_round_trip"], "trials": d["trials"],
            "picked": d["picked"],
            "select_sharpe": d["picked_select_sharpe"],
            "confirm_sharpe": d["picked_confirm_sharpe"],
            "luck_bar": d["luck_bar"],
            "buy_hold_confirm": d["buy_hold_confirm_sharpe"],
            "edge_vs_bh": d["picked_confirm_edge_vs_bh"],
            "p_value": p, "has_null": p is not None,
            "continuous_weight": bool(d.get("continuous_weight")),
            "pooled_x1": (d.get("pooled_by_cost") or {}).get("x1"),
            "pooled_x4": (d.get("pooled_by_cost") or {}).get("x4"),
            "verdict": d["verdict"],
        })

    # Benjamini-Hochberg across classes, missing p treated as 1.0
    m = len(rows)
    for r in rows:
        r["p_used"] = r["p_value"] if r["p_value"] is not None else 1.0
    order = sorted(range(m), key=lambda i: rows[i]["p_used"])
    rejected = set()
    for rank, i in enumerate(order, start=1):
        if rows[i]["p_used"] <= Q * rank / m:
            rejected = set(order[:rank])
    for i, r in enumerate(rows):
        r["bh_significant"] = i in rejected
        r["bh_rank"] = order.index(i) + 1

    rows.sort(key=lambda r: (r["bh_significant"], r["confirm_sharpe"]), reverse=True)
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "q": Q, "n_classes": m, "n_significant": len(rejected), "rows": rows}

    with open(os.path.join(RESULTS, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    lines = ["| class | symbols | picked on select | select | confirm | luck bar | buy & hold | null p | verdict |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        p = "—" if r["p_value"] is None else f"{r['p_value']:.3f}"
        if r["continuous_weight"]:
            p = "no trade list"
        lines.append(f"| {r['cls']} | {r['n_symbols']} | `{r['picked']}` | "
                     f"{r['select_sharpe']:.2f} | {r['confirm_sharpe']:.2f} | "
                     f"{r['luck_bar']:.2f} | {r['buy_hold_confirm']:.2f} | {p} | "
                     f"{r['verdict']}{' · BH' if r['bh_significant'] else ''} |")
    md = "\n".join(lines) + "\n"
    with open(os.path.join(RESULTS, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(md)
    print(f"BH q={Q}: {len(rejected)} of {m} classes significant")


if __name__ == "__main__":
    main()
