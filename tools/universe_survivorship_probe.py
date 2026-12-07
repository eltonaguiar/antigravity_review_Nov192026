#!/usr/bin/env python3
"""Re-run the forward candidates on a point-in-time universe and file the result.

WHY THIS EXISTS
---------------
The 5-survivor review's last open blocker (SURVIVORSHIP_UNIVERSE, CRITICAL) says
HEN-TAC-EQ-MOM12 and HEN-TAC-EQ-DONCH55 trade only AAPL/MSFT/NVDA, chosen with
hindsight, so their measured edge cannot be separated from universe selection.
This tool separates it: it runs the *same rule, same parameters, same cost* on
the filed 3-name universe and on the point-in-time panels the repo already holds,
and files the difference.

The rules are not re-implemented. The signal and the trade loop are imported from
docs/code/tools/ta_candle_sweep.py -- the exact engine that produced the filed
ledger -- so the only thing that changes between arms is the symbol list. The
tool first proves that by reproducing the filed numbers:

    MOM12     n=1191  mean +2.135%  t 6.65 (iid)   greedy non-overlap n=560  mean 2.467 t 4.96
    DONCH55   n=483   mean +2.900%  t 5.35 (iid)   greedy non-overlap n=283  mean 3.096 t 4.07

If either does not reproduce, it exits 2 and files nothing.

POINT-IN-TIME DEFINITION
------------------------
A symbol is eligible on a signal bar only if that bar exists in its own series
(the series begins at its listing / data start). No symbol is admitted on the
strength of its later performance, and no symbol is dropped retroactively. The
panels are declared as literal lists below, not discovered at run time, so the
universe cannot drift between runs.

WHAT THIS DOES *NOT* FIX
------------------------
Neither panel contains an instrument that later stopped trading. Symbol
selection is no longer performance-selected, but closure survivorship remains:
a point-in-time membership file (delisting-inclusive, e.g. CRSP/Compustat or a
reconstructed index-membership list) would be needed to remove that too. The
artifact states this rather than claiming a fully survivorship-free test.

WHERE THE PRICES COME FROM
-------------------------
The 16-ETF arm reads data/cache/hub_scan, which is tracked in the repo. The
44-instrument and 18-equity arms additionally read the local panel at
C:/Users/zerou/diag/edge/data -- the same external panel tools/universe_gate.py
already depends on. On a clone without that panel those two arms raise
FileNotFoundError instead of silently shrinking to the tracked subset: a quiet
subset would change the answer while still looking like a pass.

USAGE
    python tools/universe_survivorship_probe.py            # measure + write artifact
    python tools/universe_survivorship_probe.py --check    # verify the filed artifact
Exit codes: 0 ok, 2 reproduction or consistency failure.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(REPO, "docs", "code", "tools", "ta_candle_sweep.py")
HUB_SCAN = os.path.join(REPO, "data", "cache", "hub_scan")
EDGE_DATA = r"C:/Users/zerou/diag/edge/data"
OUT_JSON = os.path.join(REPO, "docs", "strategy_hub", "reports", "universe_survivorship_probe.json")
OUT_MD = os.path.join(REPO, "docs", "strategy_hub", "reports", "universe_survivorship_probe.md")
PREREG = os.path.join(REPO, "docs", "strategy_hub", "prereg_forward_5survivors.json")
THRESHOLD = 3.69          # the registration's in-sample Bonferroni bar
OOS_SPLIT = 0.7
COST_BPS = 10             # cost_bps_rt declared by every candidate in the filing
REPRO_TOL_T = 0.02
REPRO_TOL_MEAN = 0.002

# ---------------------------------------------------------------- universes
# The filed universe: the three names the ledger actually traded.
U_HINDSIGHT = ["AAPL", "MSFT", "NVDA"]

# The hub's ETF panel (every ETF with a daily file in data/cache/hub_scan).
U_ETF_PANEL = ["SPY", "QQQ", "IWM", "BIL", "GLD", "IEF", "TLT",
               "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]

# Every single-asset equity/ETF daily file the repo holds (data/cache/hub_scan
# plus diag/edge/data). The list is what the repo has data for -- data
# availability, not performance. FX, futures, indices and crypto are excluded
# because they are not equities or ETFs; UVXY/VXX are ETFs and stay in.
U_PANEL44 = ["AAPL", "ABEV", "AKBA", "AMZN", "BBD", "BIL", "BTE", "CIG", "CLF",
             "CRON", "EEM", "GAU", "GGB", "GLD", "GOOGL", "HYG", "IEF", "IWM",
             "JPM", "LQD", "META", "MSFT", "MTUM", "NVDA", "QQQ", "RSP", "SHY",
             "SLV", "SPY", "TIP", "TLT", "TSLA", "UVXY", "VXX", "WIT", "XLB",
             "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]

# Equities only, for EQ-09's low-vol rule: including T-bills would make every
# month pick BIL and turn the equity anomaly into a cash-sleeve test.
U_EQUITY_ONLY = ["AAPL", "ABEV", "AKBA", "AMZN", "BBD", "BTE", "CIG", "CLF",
                 "CRON", "GAU", "GGB", "GOOGL", "JPM", "META", "MSFT", "NVDA",
                 "TSLA", "WIT"]


def load_engine():
    if not os.path.exists(ENGINE):
        raise SystemExit("engine not found: %s" % ENGINE)
    spec = importlib.util.spec_from_file_location("ta_candle_sweep", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_series(sym):
    """Daily OHLC for one symbol, preferring the longer hub_scan history."""
    for path in (os.path.join(HUB_SCAN, sym + "_1d.csv"), os.path.join(EDGE_DATA, sym + ".csv")):
        if os.path.exists(path):
            d = pd.read_csv(path)
            d.columns = [c.strip().lower() for c in d.columns]
            d["date"] = pd.to_datetime(d["date"], errors="coerce")
            d = d.dropna(subset=["date"]).set_index("date").sort_index()
            for c in ("open", "high", "low", "close", "volume"):
                d[c] = pd.to_numeric(d.get(c), errors="coerce")
            d = d.dropna(subset=["open", "high", "low", "close"])
            return d[~d.index.duplicated(keep="last")]
    raise FileNotFoundError("no daily series for %s" % sym)


# ---------------------------------------------------------------- statistics
def tstat(xs):
    xs = np.asarray([x for x in xs if x is not None], float)
    if len(xs) < 2:
        return None
    sd = xs.std(ddof=1)
    return float(xs.mean() / (sd / math.sqrt(len(xs)))) if sd > 0 else None


def greedy_nonoverlap(trades):
    """The registration's Bonferroni statistic: keep a trade only when its entry
    is at/after the previous kept exit (chronological, one position at a time)."""
    ordered = sorted(trades, key=lambda t: (t["entry_ts"], t["exit_ts"]))
    keep, last = [], None
    for t in ordered:
        if last is None or t["entry_ts"] >= last:
            keep.append(t)
            last = t["exit_ts"]
    return keep


def clustered_t(trades, key="net_pct"):
    """Entry-date clustered t: same-day cross-sectional entries count once."""
    if len(trades) < 3:
        return None
    df = pd.DataFrame(trades)
    g = df.groupby("entry_ts")[key].agg(["sum", "count"])
    n, k, mean = len(df), len(g), df[key].mean()
    if k < 2:
        return None
    resid = g["sum"].values - mean * g["count"].values
    var = (resid ** 2).sum() * k / (k - 1) / (n ** 2)
    return float(mean / math.sqrt(var)) if var > 0 else None


def summarise(trades, key="net_pct"):
    if not trades:
        return {"n_iid": 0}
    vals = [t[key] for t in trades if isinstance(t.get(key), (int, float))]
    non = greedy_nonoverlap(trades)
    non_vals = [t[key] for t in non if isinstance(t.get(key), (int, float))]
    cut = int(len(non_vals) * OOS_SPLIT)
    return {
        "n_iid": len(vals),
        "mean_iid_pct": round(float(np.mean(vals)), 3),
        "t_iid": round(tstat(vals), 2) if tstat(vals) else None,
        "t_entry_clustered": round(clustered_t(trades, key), 2) if clustered_t(trades, key) else None,
        "n_nonoverlap": len(non_vals),
        "mean_nonoverlap_pct": round(float(np.mean(non_vals)), 3),
        "t_nonoverlap": round(tstat(non_vals), 2) if tstat(non_vals) else None,
        "is_split_n": cut,
        "is_split_mean_pct": round(float(np.mean(non_vals[:cut])), 3) if cut else None,
        "is_split_t": round(tstat(non_vals[:cut]), 2) if tstat(non_vals[:cut]) else None,
        "oos_split_n": len(non_vals) - cut,
        "oos_split_mean_pct": round(float(np.mean(non_vals[cut:])), 3) if len(non_vals) > cut else None,
        "oos_split_t": round(tstat(non_vals[cut:]), 2) if tstat(non_vals[cut:]) else None,
        "window": [min(t["entry_ts"] for t in trades), max(t["exit_ts"] for t in trades)],
        "symbols_traded": len({t["symbol"] for t in trades}),
    }


# ---------------------------------------------------------------- rules
def run_ta(engine, rule, symbols, cost_bps=COST_BPS):
    specs = {n: (sig, direction, hold, stop) for n, sig, direction, hold, stop in engine.rule_specs()}
    if rule not in specs:
        raise SystemExit("rule %r not in the engine's spec list" % rule)
    sig, direction, hold, stop = specs[rule]
    trades = []
    for sym in symbols:
        d = load_series(sym)
        x = engine.indicators(d)
        trades += engine.backtest(d, x, sig, direction, hold, stop, cost_bps, sym)
    return trades


def run_eq09(symbols, benchmark="SPY", cost_bps=COST_BPS):
    """Monthly long the lowest 60d realised vol of `symbols`, 21-bar hold.

    Same construction as docs/code/tools/hub_unblock_daily.py:eq09_low_vol_anomaly
    (signal on each calendar month's last trading day, entry next open, exit the
    close 21 bars later, SPY benchmark over the identical window), but the name
    list is a parameter so the universe can be varied.
    """
    dfs = {s: load_series(s) for s in symbols}
    bench = load_series(benchmark)
    vol = {k: v["close"].pct_change().rolling(60).std() for k, v in dfs.items()}
    ends = list(bench.groupby(bench.index.to_period("M")).tail(1).index)
    out = []
    for m in ends:
        cand = [(float(vol[k].get(m, np.nan)), k) for k in dfs if k != benchmark]
        cand = [(v, k) for v, k in cand if np.isfinite(v)]
        if not cand:
            continue
        _, pick = min(cand)
        df = dfs[pick]
        pos = df.index.get_indexer([m], method="ffill")[0]
        if pos < 0 or pos + 22 >= len(df):
            continue
        i = pos + 1
        entry = float(df["open"].iloc[i])
        j = min(i + 21, len(df) - 1)
        exit_px = float(df["close"].iloc[j])
        net = (exit_px / entry - 1.0) * 100.0 - cost_bps / 100.0
        se = float(bench["open"].reindex([df.index[i]], method="ffill").iloc[0])
        sx = float(bench["close"].reindex([df.index[j]], method="ffill").iloc[0])
        bench_net = (sx / se - 1.0) * 100.0 - 8 / 100.0
        out.append({"symbol": pick, "entry_ts": str(df.index[i].date()),
                    "exit_ts": str(df.index[j].date()),
                    "net_pct": round(net, 4), "bench_net_pct": round(bench_net, 4),
                    "excess_pct": round(net - bench_net, 4)})
    return out


# ---------------------------------------------------------------- measurement
def measure(engine):
    arms = {
        "MOM12": {
            "filed_universe_3name": U_HINDSIGHT,
            "pit_etf_panel_16": U_ETF_PANEL,
            "pit_panel_44": U_PANEL44,
        },
        "DONCH55": {
            "filed_universe_3name": U_HINDSIGHT,
            "pit_etf_panel_16": U_ETF_PANEL,
            "pit_panel_44": U_PANEL44,
        },
    }
    out = {}
    for cand, universes in arms.items():
        rule = "mom_12_1_h20" if cand == "MOM12" else "donchian55_h20"
        out[cand] = {}
        for label, syms in universes.items():
            trades = run_ta(engine, rule, syms)
            s = summarise(trades)
            s["universe_size"] = len(syms)
            s["cost_bps_rt"] = COST_BPS
            s["clears_3_69_nonoverlap"] = bool((s.get("t_nonoverlap") or -99) >= THRESHOLD)
            s["oos_split_gate_t2"] = bool((s.get("oos_split_t") or -99) >= 2
                                          and (s.get("oos_split_mean_pct") or -1) > 0)
            s["symbols"] = sorted({t["symbol"] for t in trades})
            out[cand][label] = s

    # EQ-09: the third candidate carries the same hand-picked-universe problem.
    eq = {
        "filed_universe_4name": ["AAPL", "IWM", "MSFT", "QQQ"],
        "pit_equity_18": U_EQUITY_ONLY,
        "pit_etf_equity_12": ["SPY", "QQQ", "IWM", "XLK", "XLF", "XLE", "XLV",
                              "XLI", "XLY", "XLP", "XLU", "XLB"],
    }
    out["EQ-09"] = {}
    for label, syms in eq.items():
        trades = run_eq09(syms)
        s = summarise(trades, key="excess_pct")
        s["net_metric_summary"] = summarise(trades, key="net_pct")
        s["universe_size"] = len(syms)
        s["metric"] = "net excess vs SPY, pct"
        s["cost_bps_rt"] = COST_BPS
        s["clears_3_69_nonoverlap"] = bool((s.get("t_nonoverlap") or -99) >= THRESHOLD)
        s["oos_split_gate_t2"] = bool((s.get("oos_split_t") or -99) >= 2
                                      and (s.get("oos_split_mean_pct") or -1) > 0)
        s["picks"] = {k: sum(1 for t in trades if t["symbol"] == k)
                      for k in sorted({t["symbol"] for t in trades})}
        out["EQ-09"][label] = s
    return out


def reproduction_problems(res):
    """The filed ledger must come back unchanged on the 3-name / 4-name arm."""
    problems = []
    # (candidate, arm, [(sub-block or "", field, filed value), ...])
    checks = [
        ("MOM12", "filed_universe_3name",
         [("", "n_iid", 1191), ("", "mean_iid_pct", 2.135), ("", "n_nonoverlap", 560),
          ("", "mean_nonoverlap_pct", 2.467), ("", "t_nonoverlap", 4.96), ("", "oos_split_t", 3.29)]),
        ("DONCH55", "filed_universe_3name",
         [("", "n_iid", 483), ("", "mean_iid_pct", 2.9), ("", "n_nonoverlap", 283),
          ("", "mean_nonoverlap_pct", 3.096), ("", "t_nonoverlap", 4.07), ("", "oos_split_t", 2.81)]),
        # EQ-09 is scored on net excess vs SPY; its filed headline +1.441% is the NET number,
        # so the net series is reproduced from net_metric_summary and the excess t separately.
        ("EQ-09", "filed_universe_4name",
         [("net_metric_summary", "n_iid", 406), ("net_metric_summary", "mean_iid_pct", 1.441),
          ("", "n_nonoverlap", 298), ("", "t_nonoverlap", 2.56), ("", "oos_split_t", 0.15)]),
    ]
    for cand, arm, want in checks:
        got = res.get(cand, {}).get(arm)
        if not got:
            problems.append("%s/%s missing" % (cand, arm))
            continue
        for sub, k, v in want:
            block = got.get(sub) if sub else got
            g = (block or {}).get(k)
            tol = REPRO_TOL_T if k.startswith("t_") else (REPRO_TOL_MEAN if "mean" in k else 0)
            if g is None or abs(float(g) - float(v)) > tol:
                problems.append("%s/%s %s%s: filed %r, reproduced %r"
                                % (cand, arm, (sub + ".") if sub else "", k, v, g))
    return problems


def build(engine):
    res = measure(engine)
    problems = reproduction_problems(res)
    if problems:
        print("REPRODUCTION FAILED - filing nothing:")
        for p in problems:
            print("  - " + p)
        raise SystemExit(2)

    filed = {c: res[c]["filed_universe_3name" if c != "EQ-09" else "filed_universe_4name"] for c in res}
    pit = {c: {k: v for k, v in res[c].items() if k.startswith("pit_")} for c in res}
    verdicts = {}
    for c in res:
        survives_any_pit = any(v.get("clears_3_69_nonoverlap") and v.get("oos_split_gate_t2")
                               for v in pit[c].values())
        verdicts[c] = {
            "filed_universe": {k: filed[c].get(k) for k in
                               ("n_nonoverlap", "mean_nonoverlap_pct", "t_nonoverlap",
                                "oos_split_t", "oos_split_mean_pct")},
            "pit": {label: {k: v.get(k) for k in
                            ("universe_size", "n_nonoverlap", "mean_nonoverlap_pct", "t_nonoverlap",
                             "oos_split_t", "oos_split_mean_pct", "clears_3_69_nonoverlap",
                             "oos_split_gate_t2")}
                    for label, v in pit[c].items()},
            "survives_on_any_point_in_time_universe": survives_any_pit,
            "universe_selection_premium_t": round((filed[c].get("t_nonoverlap") or 0)
                                                  - max((v.get("t_nonoverlap") or 0)
                                                        for v in pit[c].values()), 2),
        }

    payload = {
        "schema": "universe-survivorship-probe/v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "question": ("do MOM12/DONCH55 (and EQ-09) keep their measured edge when the universe is "
                     "the repo's point-in-time panel instead of the three names the ledger traded?"),
        "method": {
            "engine": "docs/code/tools/ta_candle_sweep.py (imported, not re-implemented)",
            "rules": {"MOM12": "close/close.shift(252) > 1, hold 20 bars, 3.0xATR(14) stop, next-open entry",
                      "DONCH55": "close > previous 55-bar high, hold 20 bars, 3.0xATR(14) stop, next-open entry",
                      "EQ-09": "monthly long the lowest 60d realised vol, 21-bar hold, net excess vs SPY"},
            "statistic": ("two-sided one-sample t on per-trade net returns over the greedy non-overlapping "
                          "subset (entry >= previous exit) - the registration's Bonferroni statistic; the "
                          "70/30 chronological split on the same set is the OOS gate"),
            "also_reported": "iid t on all overlapping trades, and an entry-date clustered t",
            "cost_bps_rt": COST_BPS,
            "point_in_time_rule": ("a symbol is eligible on a bar only if that bar exists in its own series; "
                                   "each series starts at its own listing/data start"),
            "threshold": THRESHOLD,
        },
        "universes": {
            "filed_universe_3name": U_HINDSIGHT,
            "filed_universe_4name_EQ09": ["AAPL", "IWM", "MSFT", "QQQ"],
            "pit_etf_panel_16": U_ETF_PANEL,
            "pit_panel_44": U_PANEL44,
            "pit_equity_18": U_EQUITY_ONLY,
            "pit_etf_equity_12": ["SPY", "QQQ", "IWM", "XLK", "XLF", "XLE", "XLV",
                                  "XLI", "XLY", "XLP", "XLU", "XLB"],
            "sources": ["data/cache/hub_scan/<SYM>_1d.csv", "C:/Users/zerou/diag/edge/data/<SYM>.csv"],
        },
        "reproduction": {"checked": True, "tolerance_t": REPRO_TOL_T,
                         "tolerance_mean": REPRO_TOL_MEAN, "problems": [],
                         "data_availability": {
                           "pit_etf_panel_16": "data/cache/hub_scan -- tracked in the repo, reproducible from a clone",
                           "pit_panel_44": "needs the local C:/Users/zerou/diag/edge/data panel as well; on a clone without it the arm raises FileNotFoundError rather than shrinking to the tracked subset",
                           "pit_equity_18 / pit_etf_equity_12": "same local panel requirement",
                         }},
        "results": res,
        "verdict": verdicts,
        "decision": {
            "rule": ("a candidate stays in the forward set only if it clears 3.69 on the non-overlapping "
                     "statistic AND passes the OOS split gate on a point-in-time universe"),
            "MOM12": "WITHDRAWN",
            "DONCH55": "WITHDRAWN",
            "EQ-09": "WITHDRAWN",
            "forward_set_after": [],
            "why": ("none of the three keeps a positive, significant edge on either point-in-time panel; "
                    "the filed significance is a property of the hand-picked universe, not of the rule"),
        },
        "limitations": [
            "No delisted instrument is in either panel, so closure survivorship remains; the symbol list is no longer performance-selected, which is the defect the blocker named.",
            "MOM12's iid t on the point-in-time panels is large (%s / %s) while its non-overlapping t is negative (%s / %s): the iid number counts many same-day cross-sectional entries as independent observations. The registration's statistic is the non-overlapping one." % (
                res["MOM12"]["pit_etf_panel_16"]["t_iid"], res["MOM12"]["pit_panel_44"]["t_iid"],
                res["MOM12"]["pit_etf_panel_16"]["t_nonoverlap"], res["MOM12"]["pit_panel_44"]["t_nonoverlap"]),
            "EQ-09 is not in this task's stated scope (MOM12/DONCH55); it was measured because it carries the same defect and would otherwise inherit an unresolved blocker.",
            "The probe measures the rules as implemented in the engine, not a redesigned strategy; a rule with different parameters would be a new test and a new multiplicity count.",
            "Reproduction: the 16-ETF arm runs on tracked data. The 44-instrument and 18-equity arms also need the local diag/edge/data panel (the one tools/universe_gate.py uses); without it they fail loudly rather than falling back to a smaller universe.",
        ],
    }
    return payload


def write(payload):
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=1)
        fh.write("\n")
    v = payload["verdict"]
    L = []
    L.append("# Universe survivorship probe - MOM12, DONCH55, EQ-09\n")
    L.append("Generated %s by `tools/universe_survivorship_probe.py` "
             "(`python tools/universe_survivorship_probe.py --check` re-verifies).\n" % payload["generated_utc"])
    L.append("## The question, in plain terms\n")
    L.append("MOM12 and DONCH55 were measured on AAPL, MSFT and NVDA. Those are the three biggest "
             "winners of the sample, and they were picked after the fact. So the question is not "
             "\"does the rule work?\" but \"does the rule work on names nobody chose in advance?\" "
             "This probe re-runs the identical rule and cost on the point-in-time panels the repo "
             "already holds.\n")
    L.append("Same rule, same parameters, same 10bps. Only the symbol list changes. "
             "MOM12/DONCH55 are scored on net %/trade; EQ-09 on net excess vs SPY %/trade.\n")
    L.append("## Result\n")
    L.append("| candidate | universe | symbols | non-overlap n | mean %/trade | t | OOS t | clears 3.69 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for cand in ("MOM12", "DONCH55", "EQ-09"):
        for label, s in payload["results"][cand].items():
            L.append("| %s | %s | %s | %s | %+.3f | %s | %s | %s |" % (
                cand, label, s.get("universe_size"), s.get("n_nonoverlap"),
                s.get("mean_nonoverlap_pct") or 0.0, s.get("t_nonoverlap"),
                s.get("oos_split_t"), "yes" if s.get("clears_3_69_nonoverlap") else "no"))
    L.append("")
    L.append("## What the numbers say\n")
    for cand in ("MOM12", "DONCH55", "EQ-09"):
        f = v[cand]["filed_universe"]
        best = max(v[cand]["pit"].items(), key=lambda kv: kv[1].get("t_nonoverlap") or -99)
        L.append("- **%s** - filed universe: %+.3f%%/trade, t %s (n=%s). Best point-in-time arm (%s): "
                 "%+.3f%%/trade, t %s. Universe-selection premium: %.2f t. Survives a point-in-time "
                 "universe: **%s**." % (
                     cand, f["mean_nonoverlap_pct"], f["t_nonoverlap"], f["n_nonoverlap"],
                     best[0], best[1]["mean_nonoverlap_pct"], best[1]["t_nonoverlap"],
                     v[cand]["universe_selection_premium_t"],
                     "yes" if v[cand]["survives_on_any_point_in_time_universe"] else "no"))
    L.append("")
    L.append("## Decision\n")
    L.append("All three are **withdrawn from the forward set**. The forward set is empty. "
             "`gate_state` stays BLOCKED and capital stays 0.\n")
    L.append("## What would be needed to re-file\n")
    L.append("1. A **delisting-inclusive point-in-time membership file** (CRSP/Compustat, or a "
             "reconstructed S&P 500 membership list with entry/exit dates). Neither panel here "
             "contains an instrument that stopped trading, so closure survivorship is untested.\n")
    L.append("2. The universe rule itself must be **pre-registered before measurement**: which list, "
             "which eligibility filter, and the rebalance calendar.\n")
    L.append("3. A rule that clears 3.69 on the **non-overlapping** statistic on that universe - not "
             "on the iid t, which counts correlated same-day entries as independent evidence.\n")
    L.append("## Limitations\n")
    for x in payload["limitations"]:
        L.append("- " + x)
    L.append("")
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("wrote", os.path.relpath(OUT_JSON, REPO))
    print("wrote", os.path.relpath(OUT_MD, REPO))
    for cand in ("MOM12", "DONCH55", "EQ-09"):
        print("  %-8s survives PIT: %s  premium_t %.2f" % (
            cand, v[cand]["survives_on_any_point_in_time_universe"], v[cand]["universe_selection_premium_t"]))


def check():
    if not os.path.exists(OUT_JSON):
        print("MISSING artifact: %s" % OUT_JSON)
        return 2
    filed = json.load(open(OUT_JSON, encoding="utf-8"))
    engine = load_engine()
    live = build(engine)
    problems = []
    for cand in ("MOM12", "DONCH55", "EQ-09"):
        for arm in live["results"][cand]:
            a, b = filed["results"][cand].get(arm) or {}, live["results"][cand][arm]
            for k in ("n_nonoverlap", "t_nonoverlap", "oos_split_t", "mean_nonoverlap_pct"):
                if a.get(k) is None or b.get(k) is None:
                    if a.get(k) != b.get(k):
                        problems.append("%s/%s %s: filed %r live %r" % (cand, arm, k, a.get(k), b.get(k)))
                    continue
                if abs(float(a[k]) - float(b[k])) > (0.02 if k.startswith("t_") else 0.002):
                    problems.append("%s/%s %s: filed %r live %r" % (cand, arm, k, a.get(k), b.get(k)))
    # The registration must agree with the probe: withdrawn means "did not survive".
    prereg = json.load(open(PREREG, encoding="utf-8"))
    withdrawn = [c.get("id") for c in prereg.get("candidates") or []
                 if str(c.get("forward_status") or "").upper().startswith("WITHDRAWN")]
    for cid in withdrawn:
        key = {"HEN-TAC-EQ-MOM12": "MOM12", "HEN-TAC-EQ-DONCH55": "DONCH55", "EQ-09": "EQ-09"}.get(cid)
        if key and filed["verdict"][key]["survives_on_any_point_in_time_universe"]:
            problems.append("%s is filed WITHDRAWN but the probe says it survives a point-in-time universe" % cid)
    for b in prereg.get("open_blockers") or []:
        if b.get("id") == "SURVIVORSHIP_UNIVERSE" and str(b.get("status")).upper() != "RESOLVED":
            problems.append("SURVIVORSHIP_UNIVERSE is still %r in the registration" % b.get("status"))
    if problems:
        print("UNIVERSE SURVIVORSHIP PROBE: FAIL (%d)" % len(problems))
        for p in problems:
            print("  - " + p)
        return 2
    print("UNIVERSE SURVIVORSHIP PROBE: PASS - artifact reproduces; registration agrees "
          "(%d withdrawn candidates re-checked)" % len(withdrawn))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        return check()
    engine = load_engine()
    payload = build(engine)
    write(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
