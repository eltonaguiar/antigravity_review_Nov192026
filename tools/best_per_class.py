#!/usr/bin/env python3
"""Best-per-class board: the frontier baseline plus each class reviewer's winner.

Reads docs/leverage_frontier_real_rf.json (the published baseline) and
reports/agent_reviews/<CLASS>/result.json (the 2026-12-14 per-class review winners) and writes
docs/best_per_class.json and docs/best_per_class.html.

Usage: python tools/best_per_class.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "docs")
REV = os.path.join(ROOT, "reports", "agent_reviews")

CLASSES = ["BOND", "COMMODITY", "CRYPTO", "EQUITY", "ETF", "FOREX", "FUTURES"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    base = json.load(open(os.path.join(D, "leverage_frontier_real_rf.json"), encoding="utf-8"))
    out = {"as_of": "2026-12-14", "families": {
        "vol_target": "exposure = clip(target/predicted_vol, floor, cap), OOS 2020-01-01.., "
                      "real FRED rf on cash, borrow rf+100bps, class round-trip cost",
        "return_discovery": "rank_multi sweep champions, 300-bar OOS tail, DSR per class (round 8)"},
        "classes": {}}

    rd_path = os.path.join(D, "round8_perclass_dsr_20261214.json")
    rd = json.load(open(rd_path, encoding="utf-8")) if os.path.exists(rd_path) else {}
    rd_map = {"EQUITY": "equities", "FOREX": "forex", "COMMODITY": "commodities",
              "FUTURES": "futures", "BOND": "bonds", "CRYPTO": "crypto", "ETF": None}

    for cls in CLASSES:
        c = base["classes"][cls]
        hold = c["hold"]
        grid = c["grid"]
        best_sr = max(grid, key=lambda g: (g["sharpe"] if g["sharpe"] is not None else -99))
        dom = c.get("dominating") or []
        row = {
            "hold": hold,
            "best_sharpe_config": best_sr,
            "dominating_configs": dom,
            "review": None,
            "return_discovery_champion": None,
        }
        p = os.path.join(REV, cls, "result.json")
        if os.path.exists(p):
            r = json.load(open(p, encoding="utf-8"))
            w = r.get("winner") or {}
            row["review"] = {
                "winner_name": w.get("name"),
                "params": w.get("params"),
                "cagr_pct": w.get("cagr_pct"),
                "max_dd_pct": w.get("max_dd_pct"),
                "sharpe": w.get("sharpe"),
                "dominates_hold": w.get("dominates_hold"),
                "cost_stress_x2": w.get("cost_stress_x2"),
                "verdict": r.get("verdict"),
            }
        k = rd_map.get(cls)
        if k and k in rd.get("classes", {}):
            ch = rd["classes"][k]["champion"]
            row["return_discovery_champion"] = {
                "symbol": ch.get("symbol"), "family": ch.get("family"), "params": ch.get("params"),
                "oos_ann_sharpe": ch.get("oos_ann_sharpe"), "active_bars": ch.get("active_bars"),
                "dsr": rd["classes"][k].get("dsr"), "verdict": rd["classes"][k].get("verdict"),
                "n_trials": rd["classes"][k].get("n_trials")}
        out["classes"][cls] = row

    if a.write:
        with open(os.path.join(D, "best_per_class.json"), "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        with open(os.path.join(D, "best_per_class.html"), "w", encoding="utf-8") as fh:
            fh.write(render(out))
        print("wrote docs/best_per_class.json and docs/best_per_class.html")
    for cls, r in out["classes"].items():
        rv = r["review"] or {}
        print("%-10s hold %6s/%7s/%5s | bestS %5s %6s/%7s | review %s %6s/%7s/%5s dom=%s" % (
            cls, r["hold"]["cagr_pct"], r["hold"]["max_dd_pct"], r["hold"]["sharpe"],
            r["best_sharpe_config"]["sharpe"], r["best_sharpe_config"]["cagr_pct"],
            r["best_sharpe_config"]["max_dd_pct"], rv.get("winner_name"), rv.get("cagr_pct"),
            rv.get("max_dd_pct"), rv.get("sharpe"), rv.get("dominates_hold")))
    return out


def render(o):
    rows = []
    for cls, r in o["classes"].items():
        h, b, rv = r["hold"], r["best_sharpe_config"], (r["review"] or {})
        ch = r["return_discovery_champion"] or {}
        rows.append(
            "<tr><td><b>%s</b></td><td>%.2f%% / %.1f%% / %.2f</td><td>cap %.2f, t %.2f, f %.2f<br>%.2f%% / %.1f%% / %.2f</td>"
            "<td>%s<br>%.2f%% / %.1f%% / %.2f<br>dominates: <b>%s</b></td><td>%s %s<br>OOS SR %s, DSR %s</td></tr>"
            % (cls, h["cagr_pct"], h["max_dd_pct"], h["sharpe"], b["cap"], b["target_vol"], b["floor"],
               b["cagr_pct"], b["max_dd_pct"], b["sharpe"], rv.get("winner_name") or "-",
               rv.get("cagr_pct") or 0, rv.get("max_dd_pct") or 0, rv.get("sharpe") or 0,
               rv.get("dominates_hold"), ch.get("symbol") or "-", ch.get("family") or "",
               ch.get("oos_ann_sharpe") or "-", ch.get("dsr") if ch.get("dsr") is not None else "-"))
    return """<!doctype html><html><head><meta charset=utf-8><title>Best per asset class, 2026-12-14</title>
<style>body{font-family:system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem}
table{border-collapse:collapse;width:100%%;font-size:.83rem}th,td{border:1px solid #d8d8d8;padding:.35rem .45rem;vertical-align:top}
th{background:#f2f2f2}.note{font-size:.82rem;color:#555}</style></head><body>
<h1>Very best per asset class so far — 2026-12-14 (paper only)</h1>
<p class="note">OOS 2020-01-01..2026-11, real FRED T-bill cash, borrowing rf+100bps, class round-trip
costs. Format: CAGR / max drawdown / Sharpe. Nothing here is proven: grid-selected, and every
return-discovery champion has DSR &lt; 0.95. Dominance = higher CAGR AND smaller max drawdown than
equal-weight hold.</p>
<table><tr><th>class</th><th>hold (equal weight)</th><th>best-Sharpe vol-target (baseline grid)</th>
<th>per-class reviewer winner (2026-12-14)</th><th>return-discovery champion (DSR)</th></tr>
%s</table>
<p class="note">Generated by tools/best_per_class.py from docs/leverage_frontier_real_rf.json,
reports/agent_reviews/*/result.json and docs/round8_perclass_dsr_20261214.json.</p>
</body></html>""" % "\n".join(rows)


if __name__ == "__main__":
    main()
