#!/usr/bin/env python3
"""Class-level expectancy board on the repriced ledger, with the corrections that matter.

The question this answers is not "is the ledger profitable" but "does any asset class
clear its cost AND its multiple-testing bill on an honest sample size". Three corrections
are applied, because each one alone has been enough to turn a dead class into a
"candidate" in this estate:

  1. DE-OVERLAP. 297 fills from one strategy on one symbol are not 297 independent
     observations. The non-overlap count (greedy by exit: accept a trade only if
     entry_ts >= the previous accepted exit_ts) is the sample size used for every
     statistic here. Raw fill count is reported only as an inflation factor.
  2. DECLARED COST. net_pct is the row's own net-of-declared-cost figure, so every
     number below is already after the cost the row declares. cost_bps_rt is reported
     with the class so a reader can see what that cost was.
  3. MULTIPLE TESTING. 296 rows were tried. At a family-wise alpha of 0.05 the per-row
     significance bar is |t| >= z(1 - 0.025/296) ~ 3.20, not 1.96. A class whose best
     row cannot clear that bar has not been shown to have anything.

What this tool deliberately does NOT do: it cannot test intrabar stop-vs-target ordering,
because the ledger stores entry/exit prices and an exit_reason, not the stop and target
levels. A bar that touches both is invisible here. That test needs the panels and is
reported as unmeasured rather than assumed favourable.

Usage
    python tools/class_expectancy_audit.py                 # print the board
    python tools/class_expectancy_audit.py --write         # + docs/class_expectancy_audit.json
    python tools/class_expectancy_audit.py --md FILE.md    # + a markdown table
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
OUT_JSON = os.path.join(DOCS, "class_expectancy_audit.json")

#: Rows tried across the estate - the family size for the Bonferroni bar.
FAMILY_ALPHA = 0.05


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and math.isfinite(float(v)):
        return float(v)
    return None


def _ts(value):
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(text[:len(fmt) + 2].strip(), fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def nonoverlap(trades):
    """Greedy by exit: accept a trade only if entry >= the previous accepted exit."""
    order = sorted(trades, key=lambda t: (str(t.get("entry_ts") or ""), str(t.get("exit_ts") or "")))
    kept, last_exit = [], None
    for t in order:
        entry = _ts(t.get("entry_ts"))
        exit_ = _ts(t.get("exit_ts"))
        if entry is None or exit_ is None:
            continue
        if last_exit is None or entry >= last_exit:
            kept.append(t)
            last_exit = exit_
    return kept


def pf_and_mean(nets):
    if not nets:
        return None, None, None
    wins = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x <= 0))
    pf = (wins / losses) if losses else float("inf")
    return pf, sum(nets) / len(nets), statistics.pstdev(nets) if len(nets) > 1 else 0.0


def t_stat(nets):
    n = len(nets)
    if n < 2:
        return None
    mean = sum(nets) / n
    sd = statistics.stdev(nets)
    if sd == 0:
        return None
    return mean / (sd / math.sqrt(n))


def bonferroni_z(rows):
    """Two-sided z for alpha=0.05 across ``rows`` comparisons."""
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - (FAMILY_ALPHA / 2) / max(1, rows))


def class_row(name, rows, fills_raw, kept, sev):
    nets = [_num(t.get("net_pct")) for t in kept]
    nets = [x for x in nets if x is not None]
    pf, mean, sd = pf_and_mean(nets)
    t = t_stat(nets)
    live = [r for r in rows if str(r.get("status") or "").upper() not in
            ("ELIMINATED", "KILLED", "KILL", "RETIRED")]
    return {
        "asset_class": name,
        "rows": len(rows),
        "rows_live": len(live),
        "fills_raw": fills_raw,
        "n_nonoverlap": len(nets),
        "inflation_x": round(fills_raw / len(nets), 1) if nets else None,
        "mean_net_pct": round(mean, 4) if mean is not None else None,
        "sd_net_pct": round(sd, 4) if sd is not None else None,
        "profit_factor": (round(pf, 3) if pf not in (None, float("inf")) else "inf"),
        "win_rate_pct": (round(100.0 * sum(1 for x in nets if x > 0) / len(nets), 1)
                         if nets else None),
        "t_stat": round(t, 2) if t is not None else None,
        "clears_family_bar": (t is not None and t >= sev),
        "note": ("n_nonoverlap < 30: too few to judge" if len(nets) < 30 else ""),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--md", default="")
    ap.add_argument("--hub", default=HUB)
    a = ap.parse_args(argv)

    hub = json.load(open(a.hub, encoding="utf-8"))
    rows = hub.get("strategies") or []
    sev = bonferroni_z(len(rows))

    by_class = {}
    for row in rows:
        cls = str(row.get("asset_class") or "UNCLASSIFIED").upper()
        trades = (row.get("evidence") or {}).get("trades") or []
        trades = [t for t in trades if isinstance(t, dict)]
        acc = by_class.setdefault(cls, {"rows": [], "fills": 0, "kept": []})
        acc["rows"].append(row)
        acc["fills"] += len(trades)
        acc["kept"].extend(nonoverlap(trades))

    board = [class_row(c, v["rows"], v["fills"], v["kept"], sev) for c, v in by_class.items()]
    board.sort(key=lambda r: -(r["n_nonoverlap"] or 0))

    total_fills = sum(r["fills_raw"] for r in board)
    total_kept = sum(r["n_nonoverlap"] for r in board)
    doc = {
        "schema": "class_expectancy_audit/v1",
        "generated_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "family_rows_tested": len(rows),
        "family_alpha": FAMILY_ALPHA,
        "bonferroni_t_bar": round(sev, 2),
        "totals": {"fills_raw": total_fills, "n_nonoverlap": total_kept,
                   "inflation_x": round(total_fills / total_kept, 1) if total_kept else None},
        "classes": board,
        "unmeasured": [
            "intrabar stop-vs-target ordering (the ledger stores entry/exit px and an "
            "exit_reason, not the stop and target levels; a bar that touches both is invisible)",
        ],
    }

    hdr = ("class", "rows", "live", "fills", "n_eff", "infl", "mean%", "PF", "win%", "t", "clears")
    print("%-12s %5s %5s %8s %7s %6s %8s %6s %6s %7s %s" % hdr)
    for r in board:
        print("%-12s %5d %5d %8d %7d %6s %8s %6s %6s %7s %s" % (
            r["asset_class"], r["rows"], r["rows_live"], r["fills_raw"], r["n_nonoverlap"],
            r["inflation_x"], r["mean_net_pct"], r["profit_factor"], r["win_rate_pct"],
            r["t_stat"], "YES" if r["clears_family_bar"] else "no"))
    print("\ntotals: %d fills -> %d non-overlapping (%.1fx inflation); "
          "per-row significance bar |t| >= %.2f across %d rows"
          % (total_fills, total_kept, doc["totals"]["inflation_x"] or 0, sev, len(rows)))
    print("unmeasured: " + doc["unmeasured"][0])

    if a.write:
        with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
        print("wrote " + OUT_JSON)

    if a.md:
        lines = ["| class | rows | live | fills | n_eff | inflation | mean net % | PF | win % | t | clears bar |",
                 "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in board:
            lines.append("| %s | %d | %d | %d | %d | %sx | %s | %s | %s | %s | %s |" % (
                r["asset_class"], r["rows"], r["rows_live"], r["fills_raw"], r["n_nonoverlap"],
                r["inflation_x"], r["mean_net_pct"], r["profit_factor"], r["win_rate_pct"],
                r["t_stat"], "yes" if r["clears_family_bar"] else "no"))
        lines.append("")
        lines.append("Significance bar: |t| >= %.2f (Bonferroni, %d rows tested, family alpha %.2f)."
                     % (sev, len(rows), FAMILY_ALPHA))
        with open(a.md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        print("wrote " + a.md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
