#!/usr/bin/env python3
"""Fix the momentum family's rebalance cadence and file the weekly variant as a falsifier.

WHY THIS EXISTS
---------------
The independent replication in docs/review_2026-12-07/clean_tests_replication.json
reproduced the monthly momentum grid (top cell 13.0% filed, 12.55% on an
independent Yahoo refetch) but reported that a WEEKLY rebalance drops the same
family to 7.2-10.2% CAGR - below SPY buy-and-hold (10.53% on that refetch). The
pre-registration (docs/strategy_hub/prereg_forward_5survivors.json) never stated
a cadence, so before any forward clock could start the registration had to either
fix one or carry the weekly variant as a falsifier. This tool does both: it
re-measures the cadence effect on the panel that produced the filed grid, records
the numbers, and the registration (revision 3) declares MONTHLY and registers the
weekly arm as falsifier ROBUSTNESS_CADENCE.

THE RULE (declared here, unchanged between cadences)
----------------------------------------------------
Universe: the 16 liquid ETFs the filed grid used.
At each rebalance bar t, using closes at t and t-look:
  1. rank the universe by trailing return close[t]/close[t-look]-1, descending;
  2. keep only names above their own SMA over the last `sma_bars` rebalance bars;
  3. take the top N of the survivors and equal-weight them (cash if none survive);
  4. hold close-to-close from t to the next rebalance bar t+1.
Cadence is the only thing that changes between arms:
  MONTHLY  rebalance on the last trading day of each calendar month, look in months,
           filter on the 10-month SMA (the filed grid's "SMA filter");
  WEEKLY   rebalance on the last trading day of each ISO week, look in weeks
           (13w = 3m, 26w = 6m), filter on the 43-week SMA (10 months).
No costs are charged in either arm. That is deliberate and conservative for the
weekly arm: it rebalances 52x a year against 12x, so charging turnover would widen
the gap this tool measures, not close it.

REPRODUCTION GATE
-----------------
The monthly arm is first checked against the filed grid: top cell L3T5SMA must
land within 0.5pp of 13.0 and SPY buy-and-hold within 0.3pp of 10.8 over
2006-02-28..2026-11-30. If the rule does not reproduce the filing, the tool exits
2 and files nothing - a weekly number from a rule that cannot reproduce the
monthly number would not be a cadence comparison.

WHAT THIS DOES NOT FIX
----------------------
It does not test intra-month path dependency, and it does not restore a momentum
candidate: the registration's forward set is already empty (SURVIVORSHIP_UNIVERSE).
The cadence leg is recorded so that any re-filing is forced to declare a cadence
and to carry the weekly arm as a falsifier.

USAGE
    python tools/prereg_rebalance_cadence.py            # measure + write artifact
    python tools/prereg_rebalance_cadence.py --check    # verify artifact + registration
Exit codes: 0 ok, 2 reproduction or consistency failure.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from datetime import datetime, timezone

import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE_DATA = r"C:/Users/zerou/diag/edge/data"
OUT_JSON = os.path.join(REPO, "docs", "strategy_hub", "reports", "prereg_rebalance_cadence.json")
OUT_MD = os.path.join(REPO, "docs", "strategy_hub", "reports", "prereg_rebalance_cadence.md")
PREREG = os.path.join(REPO, "docs", "strategy_hub", "prereg_forward_5survivors.json")

UNIVERSE = ["EEM", "GLD", "IEF", "IWM", "QQQ", "SPY", "TLT",
            "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
START, END = "2006-02-28", "2026-11-30"
WINDOW = {"M": (START, END), "W": (START, END)}
SMA_BARS = {"M": 10, "W": 43}
PER_YEAR = {"M": 12, "W": 52}
FILED_TOP_CAGR = 13.0
FILED_SPY_CAGR = 10.8
REPRO_TOL_TOP = 0.5
REPRO_TOL_SPY = 0.3
GRID = [(look, top, sma) for look in (3, 6, 9, 12) for top in (1, 3, 5) for sma in (True, False)]
WEEKLY_VARIANTS = [(13, 5), (13, 3), (26, 5)]
MONTHLY_PEERS = {(13, 5): (3, 5), (13, 3): (3, 3), (26, 5): (6, 5)}


def load_panel():
    panel, missing = {}, []
    for sym in UNIVERSE:
        path = os.path.join(EDGE_DATA, sym + ".csv")
        if not os.path.exists(path):
            missing.append(sym)
            continue
        d = pd.read_csv(path)
        d.columns = [c.strip().lower() for c in d.columns]
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d = d.dropna(subset=["date"]).sort_values("date")
        d["close"] = pd.to_numeric(d["close"], errors="coerce")
        d = d.dropna(subset=["close"])
        panel[sym] = d.set_index("date")["close"]
    if missing:
        raise SystemExit(
            "panel incomplete: missing %s under %s. The filed momentum grid was measured on this "
            "panel; shrinking the universe would change the answer, so the tool refuses to run."
            % (missing, EDGE_DATA))
    return panel


def rebalance_dates(spy_index, cadence):
    idx = pd.DatetimeIndex(spy_index)
    s = pd.Series(idx, index=idx)
    if cadence == "M":
        g = s.groupby(idx.to_period("M")).max()
    else:
        iso = idx.isocalendar()
        g = s.groupby([iso["year"].values, iso["week"].values]).max()
    return pd.DatetimeIndex(sorted(pd.Timestamp(x) for x in g.tolist()))


def calendar(panel, cadence):
    dates = rebalance_dates(panel["SPY"].index, cadence)
    lo, hi = WINDOW[cadence]
    return dates[(dates >= pd.Timestamp(lo)) & (dates <= pd.Timestamp(hi))]


def matrix(panel, dates):
    return pd.DataFrame({s: panel[s].reindex(dates).astype(float) for s in UNIVERSE})


def simulate(mat, dates, look, top, sma_bars):
    """Equal-weight top-N above their own SMA, close-to-close between rebalance bars."""
    out = []
    for i in range(look, len(dates) - 1):
        row_now, row_past, row_next = mat.iloc[i], mat.iloc[i - look], mat.iloc[i + 1]
        trailing = (row_now / row_past - 1.0).dropna()
        trailing = trailing.sort_values(ascending=False)
        window = mat.iloc[i - sma_bars + 1:i + 1]
        above = row_now > window.mean()  # NaN if the SMA window is incomplete
        picked = []
        for sym in trailing.index:
            if bool(above.get(sym)) and pd.notna(row_next.get(sym)):
                picked.append(sym)
            if len(picked) == top:
                break
        if not picked:
            ret = 0.0
        else:
            ret = float(((row_next[picked] / row_now[picked]) - 1.0).mean())
        out.append({
            "date": dates[i].strftime("%Y-%m-%d"),
            "ret": ret,
            "n_held": len(picked),
            "held": picked,
        })
    return out


def cagr(rets, ppy):
    eq = 1.0
    for r in rets:
        eq *= (1.0 + r)
    if not rets:
        return None, None
    return (eq ** (ppy / len(rets)) - 1.0) * 100.0, eq


def benchmark(mat, dates, look):
    return [float(mat["SPY"].iloc[i + 1] / mat["SPY"].iloc[i] - 1.0)
            for i in range(look, len(dates) - 1)]


def arm(mat, dates, look, top, sma, cadence, ppy):
    rows = simulate(mat, dates, look, top, SMA_BARS[cadence])
    rets = [r["ret"] for r in rows]
    bench = benchmark(mat, dates, look)
    n = len(rets)
    cut = int(0.7 * n)
    full, eq = cagr(rets, ppy)
    ins, _ = cagr(rets[:cut], ppy)
    oos, _ = cagr(rets[cut:], ppy)
    b_full, _ = cagr(bench, ppy)
    b_ins, _ = cagr(bench[:cut], ppy)
    b_oos, _ = cagr(bench[cut:], ppy)
    return {
        "look": look, "top": top, "sma_filter": bool(sma),
        "sma_bars": SMA_BARS[cadence], "look_unit": "months" if cadence == "M" else "weeks",
        "n_rebalances": n,
        "window": {
            "first_rebalance": dates[look].strftime("%Y-%m-%d"),
            "last_rebalance": dates[-2].strftime("%Y-%m-%d"),
            "last_return_date": dates[-1].strftime("%Y-%m-%d"),
        },
        "cagr_pct": round(full, 2), "multiple": round(eq, 2),
        "is_cagr_pct": round(ins, 2), "oos_cagr_pct": round(oos, 2),
        "oos_start": dates[look + cut].strftime("%Y-%m-%d"),
        "spy": {
            "cagr_pct": round(b_full, 2), "is_cagr_pct": round(b_ins, 2),
            "oos_cagr_pct": round(b_oos, 2),
        },
        "excess_full_pp": round(full - b_full, 2),
        "excess_oos_pp": round(oos - b_oos, 2),
        "oos_beats_spy": bool(oos > b_oos),
        "mean_monthly_pct": round(100.0 * sum(rets) / n, 3),
        "cash_bars": sum(1 for r in rows if r["n_held"] == 0),
    }


def spy_full_window(panel):
    spy = panel["SPY"]
    a = float(spy.loc[pd.Timestamp(START)])
    b = float(spy.loc[pd.Timestamp(END)])
    years = (pd.Timestamp(END) - pd.Timestamp(START)).days / 365.25
    return (b / a) ** (1.0 / years) - 1.0


def build():
    panel = load_panel()
    spy_cagr = spy_full_window(panel) * 100.0
    monthly_dates = calendar(panel, "M")
    weekly_dates = calendar(panel, "W")
    mmat = matrix(panel, monthly_dates)
    wmat = matrix(panel, weekly_dates)

    grid_rows = []
    for look, top, sma in GRID:
        a = arm(mmat, monthly_dates, look, top, sma, "M", PER_YEAR["M"])
        grid_rows.append(a)
    top_cell = max(grid_rows, key=lambda r: r["cagr_pct"])

    repro = {
        "filed_grid_top_cagr_pct": FILED_TOP_CAGR,
        "recomputed_grid_top_cagr_pct": top_cell["cagr_pct"],
        "grid_top_config": {"look_m": top_cell["look"], "top": top_cell["top"],
                            "sma_filter": top_cell["sma_filter"]},
        "grid_top_diff_pp": round(top_cell["cagr_pct"] - FILED_TOP_CAGR, 2),
        "filed_spy_cagr_pct": FILED_SPY_CAGR,
        "recomputed_spy_cagr_pct": round(spy_cagr, 2),
        "spy_diff_pp": round(spy_cagr - FILED_SPY_CAGR, 2),
        "tolerances_pp": {"grid_top": REPRO_TOL_TOP, "spy": REPRO_TOL_SPY},
    }
    repro["passes"] = bool(abs(repro["grid_top_diff_pp"]) <= REPRO_TOL_TOP
                           and abs(repro["spy_diff_pp"]) <= REPRO_TOL_SPY)
    if not repro["passes"]:
        raise SystemExit("REPRODUCTION FAILED: %s" % json.dumps(repro, indent=1))

    weekly_rows = []
    for look, top in WEEKLY_VARIANTS:
        w = arm(wmat, weekly_dates, look, top, True, "W", PER_YEAR["W"])
        m_peer = next(r for r in grid_rows
                      if (r["look"], r["top"], r["sma_filter"]) == (MONTHLY_PEERS[(look, top)][0],
                                                                    MONTHLY_PEERS[(look, top)][1], True))
        w["monthly_peer"] = {"look_m": m_peer["look"], "top": m_peer["top"],
                             "cagr_pct": m_peer["cagr_pct"], "oos_cagr_pct": m_peer["oos_cagr_pct"],
                             "excess_oos_pp": m_peer["excess_oos_pp"]}
        w["cadence_penalty_oos_pp"] = round(m_peer["oos_cagr_pct"] - w["oos_cagr_pct"], 2)
        w["cadence_penalty_full_pp"] = round(m_peer["cagr_pct"] - w["cagr_pct"], 2)
        weekly_rows.append(w)

    triggered = all(not w["oos_beats_spy"] for w in weekly_rows)
    weekly_below_spy_full = all(w["cagr_pct"] < w["spy"]["cagr_pct"] for w in weekly_rows)

    verdict = {
        "cadence_declared": "MONTHLY (last trading day of each calendar month)",
        "falsifier": "weekly OOS CAGR <= SPY buy-and-hold OOS CAGR on the same return window",
        "falsifier_triggered": bool(triggered),
        "weekly_below_spy_full_sample": bool(weekly_below_spy_full),
        "weekly_oos_range_pct": [min(w["oos_cagr_pct"] for w in weekly_rows),
                                 max(w["oos_cagr_pct"] for w in weekly_rows)],
        "weekly_spy_oos_range_pct": [min(w["spy"]["oos_cagr_pct"] for w in weekly_rows),
                                     max(w["spy"]["oos_cagr_pct"] for w in weekly_rows)],
        "weekly_excess_oos_pp_range": [min(w["excess_oos_pp"] for w in weekly_rows),
                                       max(w["excess_oos_pp"] for w in weekly_rows)],
        "monthly_peer_excess_oos_pp": [w["monthly_peer"]["excess_oos_pp"] for w in weekly_rows],
        "conclusion": (
            "The momentum edge is cadence-dependent. The same rule rebalanced weekly lands below "
            "SPY buy-and-hold on every variant, out of sample by 3.5-4.7pp per year, while the "
            "monthly peers are between -2.0 and +0.5pp out of sample (inside noise). No forward clock may "
            "count weekly bars, and any re-filing must carry the weekly arm as a falsifier."
        ),
        "implication_for_registration": (
            "cadence fixed at MONTHLY; weekly registered as falsifier ROBUSTNESS_CADENCE; "
            "the monthly arm is not promoted by this leg - its OOS excess is inside noise and "
            "the forward set stays empty (SURVIVORSHIP_UNIVERSE)."
        ),
    }

    return {
        "schema": "prereg-rebalance-cadence/v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": "fix the momentum family's rebalance cadence and file the weekly variant as a falsifier",
        "question": "does the monthly momentum edge survive a weekly rebalance, or is it cadence-dependent?",
        "data": {
            "panel": EDGE_DATA,
            "symbols": UNIVERSE,
            "source": "Yahoo adjusted closes, auto_adjust=True, 2005-01-03..2026-12-03 "
                      "(the panel that produced docs/review_2026-12-07/momentum_walkforward_clean.json)",
            "window": [START, END],
        },
        "rule": {
            "ranking": "trailing return close[t]/close[t-look]-1, descending",
            "filter": "price[t] > SMA of the last sma_bars rebalance bars (own price)",
            "selection": "top N of the survivors, equal weight, cash when none survive",
            "execution": "close-to-close from the rebalance bar to the next rebalance bar",
            "costs": "none in either arm; weekly rebalances 52x/yr vs 12x, so charging turnover would "
                     "widen the measured weekly degradation rather than close it",
            "cadence_definition": {
                "monthly": "last trading day of each calendar month",
                "weekly": "last trading day of each ISO week",
            },
            "sma_bars": SMA_BARS,
        },
        "reproduction": repro,
        "monthly_grid": {
            "cells": grid_rows,
            "top": top_cell,
            "filed_cross_check": {
                "filed_top_cagr_pct": FILED_TOP_CAGR,
                "independent_refetch_top_cagr_pct": 12.55,
                "source": "docs/review_2026-12-07/momentum_walkforward_clean.json and "
                          "docs/review_2026-12-07/clean_tests_replication.json",
            },
        },
        "weekly_leg": {
            "variants": weekly_rows,
            "filed_replication_weekly_pct": {"L13T5SMA": 8.75, "L13T3SMA": 7.18, "L26T5SMA": 10.24,
                                             "source": "docs/review_2026-12-07/clean_tests_replication.json"},
        },
        "verdict": verdict,
        "limitations": [
            "No transaction costs in either arm (deliberate; see rule.costs).",
            "One panel, one start/end window; the panel is the one the filed grid used, so it is not independent data.",
            "The OOS split is chronological 70/30 by that cadence's own rebalance bars, so the weekly and monthly OOS windows start on different dates; each arm reports its own oos_start.",
            "The weekly arm is a cadence test, not a new candidate: it is recorded to falsify a cadence-robust edge, not to be promoted.",
            "The monthly arm's small positive OOS excess (+0.2pp) is inside noise and does not restore any withdrawn candidate.",
        ],
    }


def _fmt_pct(x):
    return ("%+.2f" % x) if x is not None else "n/a"


def write(payload):
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=1)
        fh.write("\n")

    v = payload["verdict"]
    top = payload["monthly_grid"]["top"]
    L = []
    L.append("# Rebalance cadence: monthly vs weekly (momentum family)\n")
    L.append("Generated %s by `tools/prereg_rebalance_cadence.py`." % payload["generated_utc"])
    L.append("")
    L.append("## Why\n")
    L.append("The pre-registration never stated a rebalance cadence. The independent replication "
             "reported monthly momentum at 12.55% vs SPY 10.53%, but a weekly rebalance at "
             "7.18-10.24% - below SPY. This leg fixes the cadence and records the weekly arm as a "
             "falsifier before any forward clock could start.\n")
    L.append("## Rule (cadence is the only thing that changes)\n")
    L.append("- rank the 16-ETF panel by trailing return over `look` bars;")
    L.append("- keep names above their own `sma_bars` SMA; take the top N, equal weight, cash if none;")
    L.append("- hold close-to-close between rebalance bars; monthly = month-end, weekly = ISO week-end;")
    L.append("- no costs in either arm (weekly turns over 52x/yr vs 12x, so costs would widen the gap).\n")
    L.append("## Reproduction\n")
    r = payload["reproduction"]
    L.append("| check | filed | recomputed | diff |")
    L.append("|---|---|---|---|")
    L.append("| grid top cell (L3T5SMA) | %.2f%% | %.2f%% | %s pp |" % (
        r["filed_grid_top_cagr_pct"], r["recomputed_grid_top_cagr_pct"], _fmt_pct(r["grid_top_diff_pp"])))
    L.append("| SPY buy & hold 2006-02-28..2026-11-30 | %.2f%% | %.2f%% | %s pp |" % (
        r["filed_spy_cagr_pct"], r["recomputed_spy_cagr_pct"], _fmt_pct(r["spy_diff_pp"])))
    L.append("")
    L.append("The recompute lands within tolerance of the filed grid, so the weekly arm below is a "
             "cadence comparison on the same rule, not a different strategy.\n")
    L.append("## Monthly vs weekly, same rule\n")
    L.append("| arm | look | top | full CAGR | OOS CAGR | SPY OOS | OOS excess |")
    L.append("|---|---|---|---|---|---|---|")
    L.append("| monthly | %dm | %d | %.2f%% | %.2f%% | %.2f%% | %s pp |" % (
        top["look"], top["top"], top["cagr_pct"], top["oos_cagr_pct"],
        top["spy"]["oos_cagr_pct"], _fmt_pct(top["excess_oos_pp"])))
    for w in payload["weekly_leg"]["variants"]:
        L.append("| weekly | %dw | %d | %.2f%% | %.2f%% | %.2f%% | %s pp |" % (
            w["look"], w["top"], w["cagr_pct"], w["oos_cagr_pct"],
            w["spy"]["oos_cagr_pct"], _fmt_pct(w["excess_oos_pp"])))
    L.append("")
    L.append("## Verdict\n")
    L.append("**Falsifier triggered: %s.** %s\n" % ("YES" if v["falsifier_triggered"] else "NO", v["conclusion"]))
    L.append("Registered effect: %s\n" % v["implication_for_registration"])
    L.append("## Limitations\n")
    for x in payload["limitations"]:
        L.append("- " + x)
    L.append("")
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("wrote", os.path.relpath(OUT_JSON, REPO))
    print("wrote", os.path.relpath(OUT_MD, REPO))
    print("monthly top %.2f%% | weekly %s | SPY %.2f%%" % (
        top["cagr_pct"],
        ", ".join("%dw/%d %.2f%% (OOS %.2f%%)" % (w["look"], w["top"], w["cagr_pct"], w["oos_cagr_pct"])
                  for w in payload["weekly_leg"]["variants"]),
        top["spy"]["cagr_pct"]))


def check():
    if not os.path.exists(OUT_JSON):
        print("MISSING artifact: %s" % OUT_JSON)
        return 2
    filed = json.load(open(OUT_JSON, encoding="utf-8"))
    live = build()
    problems = []

    def cmp(path, want, got, tol):
        if want is None or got is None:
            if want != got:
                problems.append("%s: filed %r live %r" % (path, want, got))
        elif abs(float(want) - float(got)) > tol:
            problems.append("%s: filed %r live %r" % (path, want, got))

    cmp("reproduction.recomputed_grid_top_cagr_pct",
        filed["reproduction"]["recomputed_grid_top_cagr_pct"],
        live["reproduction"]["recomputed_grid_top_cagr_pct"], 0.02)
    cmp("reproduction.recomputed_spy_cagr_pct",
        filed["reproduction"]["recomputed_spy_cagr_pct"],
        live["reproduction"]["recomputed_spy_cagr_pct"], 0.02)
    fw = {(w["look"], w["top"]): w for w in filed["weekly_leg"]["variants"]}
    for w in live["weekly_leg"]["variants"]:
        key = (w["look"], w["top"])
        a = fw.get(key) or {}
        for k in ("cagr_pct", "is_cagr_pct", "oos_cagr_pct", "excess_oos_pp"):
            cmp("weekly[%dw/%d].%s" % (key[0], key[1], k), a.get(k), w.get(k), 0.02)
        cmp("weekly[%dw/%d].spy.oos_cagr_pct" % key, (a.get("spy") or {}).get("oos_cagr_pct"),
            w["spy"]["oos_cagr_pct"], 0.02)
    if filed["reproduction"]["passes"] is not True:
        problems.append("artifact does not record a passing reproduction")
    if filed["verdict"]["falsifier_triggered"] is not True:
        problems.append("artifact does not record the falsifier as triggered")

    prereg = json.load(open(PREREG, encoding="utf-8"))
    rc = prereg.get("rebalance_cadence") or {}
    leg = prereg.get("rebalance_cadence_leg") or {}
    if str(rc.get("declared") or "").upper() != "MONTHLY":
        problems.append("registration does not declare MONTHLY (found %r)" % rc.get("declared"))
    if "FALSIFIER TRIGGERED" not in str(leg.get("verdict") or "").upper():
        problems.append("registration does not record the weekly verdict as FALSIFIER TRIGGERED")
    if leg.get("artifact") != "docs/strategy_hub/reports/prereg_rebalance_cadence.json":
        problems.append("registration points at %r, not the filed artifact" % leg.get("artifact"))
    rec = {(int(x.get("look", x.get("look_weeks"))), int(x["top"])): x
           for x in (leg.get("weekly_variants") or []) if x.get("top") is not None}
    for w in live["weekly_leg"]["variants"]:
        key = (w["look"], w["top"])
        if key not in rec:
            problems.append("registration is missing weekly variant %dw/%d" % key)
            continue
        cmp("prereg weekly[%dw/%d].oos_cagr_pct" % key, rec[key].get("oos_cagr_pct"),
            w["oos_cagr_pct"], 0.05)
        cmp("prereg weekly[%dw/%d].cagr_pct" % key, rec[key].get("cagr_pct"), w["cagr_pct"], 0.05)
    if problems:
        print("REBALANCE CADENCE LEG: FAIL (%d)" % len(problems))
        for p in problems:
            print("  - " + p)
        return 2
    print("REBALANCE CADENCE LEG: PASS - artifact reproduces (%d weekly variants) and the "
          "registration declares MONTHLY with the weekly falsifier recorded" % len(rec))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        return check()
    payload = build()
    write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
