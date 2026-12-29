#!/usr/bin/env python3
"""Consistency checks on the published dominance frontier.

These are artifact tests: they verify the JSON in docs/ actually satisfies the definition it
claims, so a later edit cannot publish a "dominates" flag that contradicts its own numbers.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PATH = os.path.join(ROOT, "docs", "risk_frontier.json")

if not os.path.isfile(PATH):
    print("SKIP: docs/risk_frontier.json not built")
    sys.exit(0)

doc = json.load(open(PATH, encoding="utf-8"))
fails = []
checks = 0


def check(name, cond, detail=None):
    global checks
    checks += 1
    if cond:
        print("PASS", name)
    else:
        fails.append(name)
        print("FAIL", name, detail)


def main():
    check("criterion is stated as dominance, not Sharpe",
          "CAGR > hold AND max drawdown > hold" in doc.get("criterion", ""), doc.get("criterion"))
    check("model fit window ends before prove window",
          doc["is_fit_window"].endswith("2019-12-31") and doc["prove_window"].startswith("2020-01-01"),
          (doc["is_fit_window"], doc["prove_window"]))
    check("comparison count is declared", doc.get("comparisons_added", 0) > 0, doc.get("comparisons_added"))

    for cls, c in doc["classes"].items():
        if c.get("error"):
            print("note:", cls, "error:", c["error"])
            continue
        hold = c.get("hold") or {}
        grid = c.get("grid") or []
        check("%s: 12 grid points" % cls, len(grid) == 12, len(grid))
        bad = [g for g in grid if g["dominates_hold"] and not (
            g["cagr_pct"] > (hold.get("cagr_pct") or 0) and g["max_dd_pct"] > (hold.get("max_dd_pct") or -100))]
        check("%s: every dominance flag is earned" % cls, not bad, bad[:2])
        check("%s: n_dominating matches the grid" % cls,
              c.get("n_dominating") == sum(1 for g in grid if g["dominates_hold"]),
              (c.get("n_dominating"), sum(1 for g in grid if g["dominates_hold"])))

    print("%d checks, %d failed" % (checks, len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
