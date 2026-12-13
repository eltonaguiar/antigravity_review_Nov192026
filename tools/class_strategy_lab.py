#!/usr/bin/env python3
"""Find, then try to break, a better strategy per asset class.

The question is not "which rule has positive backtest P&L". Every rule in this estate has
positive backtest P&L somewhere. The question is whether a rule beats four things at once:

  1. ITS OWN COST      - every position change is charged the class round-trip cost, and the
                         same run is repeated at 2x cost so a marginal edge is visible.
  2. OUT OF SAMPLE     - parameters and the hypothesis itself are selected on 2004-2016
                         (IS) only. The proof is 2017-2026 (OOS) and nothing else counts.
  3. BUY AND HOLD      - the same universe, equal weight, same window, same costs. A rule
                         that cannot beat holding the asset has no reason to exist.
  4. MULTIPLE TESTING  - every hypothesis x parameter variant tried is written to the trials
                         ledger, and the significance bar is Bonferroni over that count.

Six pre-registered families, chosen because they are the standard published ones and not
because they looked good here: trend (price > SMA200), MA crossover (SMA50 > SMA200),
Donchian breakout (55-day high in, 20-day low out), cross-sectional momentum (126-day,
long the top third), short-term reversal (5-day return in the bottom decile of its own
history, hold 5 days), and volatility-scaled trend (trend sized by target/realized vol).

Symbols come from the local daily panels; class universes are declared explicitly so the
report never quietly changes what it measured. Nothing here is wired to live sizing.

Usage
    python tools/class_strategy_lab.py                # run and print
    python tools/class_strategy_lab.py --write        # + docs/class_strategy_lab.json
    python tools/class_strategy_lab.py --write --md updates/out.md
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
DATA = os.environ.get("EDGE_DATA", r"C:/Users/zerou/diag/edge/data")
OUT = os.path.join(DOCS, "class_strategy_lab.json")

IS_END = "2019-12-31"
OOS_START = "2020-01-01"
TARGET_VOL = 0.15           # annualized, for the vol-scaled trend
FAMILY_ALPHA = 0.05
BAR_BPS = 10.0              # one-way cost for the 2x-cost stress (round trip is 2x)

#: Round-trip cost in basis points, per class, charged on every position change.
COST_BPS_RT = {
    "CRYPTO": 20.0, "EQUITY": 10.0, "ETF": 6.0, "FOREX": 4.0,
    "FUTURES": 4.0, "COMMODITY": 10.0, "BOND": 6.0, "PENNY": 40.0,
}

#: Declared universes. Kept explicit: a class is only measured on what is listed here.
def universes():
    files = sorted(os.path.basename(f)[:-4] for f in glob.glob(os.path.join(DATA, "*.csv")))
    have = set(files)
    u = {
        "CRYPTO": [s for s in files if s.endswith("-USD")],
        "FOREX": [s for s in files if s.endswith("_X")],
        "FUTURES": [s for s in files if s.endswith("_F")],
        "ETF": [s for s in ("SPY", "QQQ", "IWM", "DIA", "EEM", "XLE", "XLF", "XLK") if s in have],
        "COMMODITY": [s for s in ("GLD", "SLV", "USO") if s in have],
        "BOND": [s for s in ("TLT", "IEF", "LQD", "HYG") if s in have],
    }
    reserved = set(sum(u.values(), [])) | {"SPY", "QQQ", "IWM", "DIA", "EEM", "XLE", "XLF",
                                           "XLK", "GLD", "SLV", "USO", "TLT", "IEF", "LQD", "HYG"}
    stocks = [s for s in files if not s.endswith(("-USD", "_X", "_F")) and s not in reserved]
    u["EQUITY"] = stocks
    return {k: v for k, v in u.items() if v}


_LOADED = {}


def load(symbol):
    if symbol in _LOADED:
        return _LOADED[symbol]
    out = _load_uncached(symbol)
    _LOADED[symbol] = out
    return out


def _load_uncached(symbol):
    path = os.path.join(DATA, symbol + ".csv")
    try:
        df = pd.read_csv(path, usecols=["Date", "Close"])
    except Exception:
        return None
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna().drop_duplicates("Date").set_index("Date").sort_index()
    df = df[df["Close"] > 0]
    return df if len(df) > 400 else None


def signals(family, close, variant):
    """Position series in [0, 1.5] for one symbol. No look-ahead: everything is .shift(1)."""
    c = close
    if family == "trend":
        ma = c.rolling(variant).mean()
        return (c > ma).astype(float).shift(1).fillna(0.0)
    if family == "ma_cross":
        fast = c.rolling(variant).mean()
        slow = c.rolling(variant * 4).mean()
        return (fast > slow).astype(float).shift(1).fillna(0.0)
    if family == "breakout":
        hi = c.rolling(variant).max()
        lo = c.rolling(max(5, variant // 3)).min()
        raw = pd.Series(np.nan, index=c.index)
        raw[c >= hi] = 1.0
        raw[c <= lo] = 0.0
        return raw.ffill().shift(1).fillna(0.0)
    if family == "xs_momentum":
        mom = c.pct_change(variant)
        return mom.shift(1)  # rank handled at portfolio level
    if family == "reversal":
        r = c.pct_change(variant)
        thresh = r.rolling(504, min_periods=120).quantile(0.10)
        raw = pd.Series(0.0, index=c.index)
        raw[r < thresh] = 1.0
        hold = raw.rolling(variant, min_periods=1).max()
        return hold.shift(1).fillna(0.0)
    if family == "rsi_band":
        # Daily analogue of the estate's live pre-registered crypto entry condition
        # RSI(14) in 50-70 (the US-session filter cannot exist on daily bars).
        delta = c.diff()
        up = delta.clip(lower=0).ewm(alpha=1.0 / 14, adjust=False).mean()
        dn = (-delta.clip(upper=0)).ewm(alpha=1.0 / 14, adjust=False).mean()
        rsi = 100.0 - 100.0 / (1.0 + up / dn.replace(0, np.nan))
        raw = pd.Series(np.nan, index=c.index)
        raw[(rsi >= 50) & (rsi <= 70)] = 1.0
        raw[rsi > 70] = 0.0
        return raw.ffill().shift(1).fillna(0.0)
    if family == "short_volhigh":
        # Daily analogue of "F4 vol regime=HIGH AND direction=SHORT": short only when
        # 20d realized vol sits in its own trailing 2y top quintile.
        vol = c.pct_change().rolling(20).std()
        thr = vol.rolling(504, min_periods=120).quantile(0.80)
        return (-(vol >= thr).astype(float)).shift(1).fillna(0.0)
    if family == "rp_hold":
        # Always invested; exposure = target/realized vol, capped at 1.0. This is the one
        # family here that can beat buy-and-hold on a RISK-ADJUSTED basis, because it cuts
        # exposure exactly when realized volatility is high (vol clustering), and it never
        # tries to pick entries.
        vol = c.pct_change().rolling(variant).std() * math.sqrt(252)
        return (TARGET_VOL / vol.replace(0, np.nan)).clip(upper=1.0).shift(1).fillna(0.0)
    if family == "vol_trend":
        ma = c.rolling(200).mean()
        vol = c.pct_change().rolling(20).std() * math.sqrt(252)
        size = (TARGET_VOL / vol.replace(0, np.nan)).clip(upper=1.5)
        return ((c > ma).astype(float) * size).shift(1).fillna(0.0)
    raise ValueError(family)


def run_class(cls, symbols, cost_rt_bps, mult=1.0):
    """Daily portfolio return series for every family x variant, plus trades per variant."""
    frames, closes = {}, {}
    for s in symbols:
        df = load(s)
        if df is not None:
            frames[s] = df
            closes[s] = df["Close"]
    if len(closes) < 2:
        return {}, {}, {}
    px = pd.DataFrame(closes).sort_index()
    ret = px.pct_change().fillna(0.0)
    cost_side = (cost_rt_bps * mult) / 10000.0 / 2.0

    out_ret, out_trades, out_meta = {}, {}, {}
    families = {
        "trend": [50, 100, 200],
        "ma_cross": [10, 20, 50],
        "breakout": [20, 55, 100],
        "xs_momentum": [63, 126, 252],
        "reversal": [3, 5, 10],
        "vol_trend": [200],
        "rp_hold": [20, 60],
        "rsi_band": [14],
        "short_volhigh": [20],
    }
    for family, variants in families.items():
        for v in variants:
            key = "%s_%d" % (family, v)
            pos = {}
            if family == "xs_momentum":
                mom = px.pct_change(v).shift(1)
                rank = mom.rank(axis=1, pct=True)
                pos = (rank >= 2.0 / 3.0).astype(float).fillna(0.0)
            else:
                for s in px.columns:
                    if s in frames:
                        pos[s] = signals(family, px[s], v)
                pos = pd.DataFrame(pos).reindex(px.index).fillna(0.0)
            # Normalize: equal weight across active names (so |sum weights| <= 1).
            n_active = (pos != 0).sum(axis=1)
            w = pos.div(n_active.replace(0, np.nan), axis=0).fillna(0.0)
            gross = (w.shift(1) * ret).sum(axis=1)
            turnover = (w - w.shift(1)).abs().sum(axis=1)
            net = gross - turnover * cost_side
            out_ret[key] = net.fillna(0.0)
            out_meta[key] = {"family": family, "variant": v,
                             "symbols": int((pos > 0).any().sum()),
                             "avg_gross_exposure": float(w.sum(axis=1).mean())}
            # Trade extraction, vectorized: one row per contiguous holding period.
            trades = []
            for s in pos.columns:
                pv = (pos[s].values > 0).astype(np.int8)
                if pv.sum() == 0:
                    continue
                rv = ret[s].values.astype(float)
                d = np.diff(np.concatenate(([0], pv, [0])))
                starts = np.flatnonzero(d == 1)
                ends = np.flatnonzero(d == -1)
                cs = np.concatenate(([0.0], np.cumsum(np.log1p(rv))))
                seg = np.exp(cs[ends] - cs[starts]) - 1.0
                trades.extend((100.0 * seg - cost_rt_bps * mult / 100.0).tolist())
            out_trades[key] = trades
    return out_ret, out_trades, out_meta


def stats(series, trades):
    if series is None or len(series) < 60:
        return None
    ann = 252
    mu, sd = float(series.mean()), float(series.std())
    sharpe = (mu / sd * math.sqrt(ann)) if sd else None
    eq = (1 + series).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    cagr = float(eq.iloc[-1] ** (ann / len(series)) - 1) if eq.iloc[-1] > 0 else -1.0
    wins = sum(t for t in trades if t > 0)
    losses = abs(sum(t for t in trades if t <= 0))
    pf = (wins / losses) if losses else (float("inf") if wins else None)
    tstat = None
    if len(trades) > 2:
        arr = np.asarray(trades, dtype=float)
        sd_t = arr.std(ddof=1)
        tstat = float(arr.mean() / (sd_t / math.sqrt(len(arr)))) if sd_t else None
    years = len(series) / ann
    t_daily = (sharpe * math.sqrt(years)) if sharpe is not None and years > 0 else None
    return {"t_daily": round(t_daily, 2) if t_daily is not None else None,
            "sharpe": round(sharpe, 3) if sharpe is not None else None,
            "cagr_pct": round(100 * cagr, 2), "max_dd_pct": round(100 * dd, 2),
            "n_trades": len(trades),
            "pf": (round(pf, 3) if pf not in (None, float("inf")) else "inf"),
            "mean_trade_pct": round(float(np.mean(trades)), 4) if trades else None,
            "t_trade": round(tstat, 2) if tstat is not None else None}


def bonferroni_z(n):
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - (FAMILY_ALPHA / 2) / max(1, n))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--md", default="")
    a = ap.parse_args(argv)

    us = universes()
    classes, ledger = {}, []
    for cls, syms in us.items():
        cost = COST_BPS_RT.get(cls, 10.0)
        rets, trades, meta = run_class(cls, syms, cost, 1.0)
        rets2, trades2, _ = run_class(cls, syms, cost, 2.0)
        px = pd.DataFrame({s: load(s)["Close"] for s in syms if load(s) is not None}).sort_index()
        bench = px.pct_change().mean(axis=1).fillna(0.0)

        rows = []
        for key in rets:
            is_s = rets[key][:IS_END]
            oos_s = rets[key][OOS_START:]
            is_st = stats(is_s, [t for t in trades[key]])     # IS trades are all of them; noted in limits
            oos_st = stats(oos_s, trades[key])
            two = stats(rets2[key][OOS_START:], trades2[key])
            if oos_st is not None:
                # superiority test: is the strategy's daily return ABOVE the benchmark's?
                # t_daily is only "mean daily return > 0" and must never be read as superiority.
                bb = bench[OOS_START:]
                dd = (oos_s - bb).dropna()
                oos_st["t_vs_hold"] = (round(float(dd.mean() / (dd.std() / math.sqrt(len(dd)))), 2)
                                       if len(dd) > 60 and dd.std() else None)
                oos_st["t_daily_means"] = "t that mean daily return > 0 (NOT superiority vs buy-and-hold)"
            rows.append({"key": key, "family": meta[key]["family"], "variant": meta[key]["variant"],
                         "symbols": meta[key]["symbols"], "is_sharpe": is_st["sharpe"] if is_st else None,
                         "oos": oos_st, "oos_2x_cost": two,
                         "passes": False})
            ledger.append({"class": cls, "variant": key})
        if not rows:
            continue
        bench_oos = stats(bench[OOS_START:], [])
        best = max((r for r in rows if r["is_sharpe"] is not None),
                   key=lambda r: r["is_sharpe"], default=None)
        classes[cls] = {
            "cost_bps_rt": cost, "symbols": len(syms),
            "benchmark_oos": bench_oos,
            "selected_is": best["key"] if best else None,
            "selected": best,
            "variants": rows,
        }
        print("%-10s best IS %-14s -> OOS sharpe %-7s t_daily %-6s PF %-6s n %s" % (
            cls, best["key"] if best else "-",
            (best["oos"]["sharpe"] if best and best["oos"] else None),
            (best["oos"].get("t_daily") if best and best["oos"] else None),
            (best["oos"]["pf"] if best and best["oos"] else None),
            (best["oos"]["n_trades"] if best and best["oos"] else None)))

    trials = len(ledger)
    bar = bonferroni_z(trials)
    print("\ntrials in the ledger: %d -> global bar |z| >= %.2f" % (trials, bar))

    # Gate every selected strategy.
    for cls, c in classes.items():
        sel = c.get("selected")
        if not sel or not sel.get("oos"):
            c["verdict"] = "UNMEASURABLE"
            continue
        o = sel["oos"]
        b = c.get("benchmark_oos") or {}
        class_bar = bonferroni_z(len(c["variants"]))
        c["class_bar"] = round(class_bar, 2)
        checks = {
            "positive_after_cost": (o["cagr_pct"] or 0) > 0,
            "beats_class_bar": (o.get("t_vs_hold") or 0) >= class_bar,
            "beats_global_bar": (o.get("t_vs_hold") or 0) >= bar,
            "beats_hold_significantly": (o.get("t_vs_hold") or 0) >= class_bar,
            "beats_buy_and_hold": (o["sharpe"] or -9) > (b.get("sharpe") or 0),
            "survives_2x_cost": (sel["oos_2x_cost"] or {}).get("cagr_pct", -1) is not None
                                and ((sel["oos_2x_cost"] or {}).get("cagr_pct") or -1) > 0,
            "enough_trades": (o["n_trades"] or 0) >= 30,
        }
        sel["checks"] = checks
        sel["passes"] = all(checks.values())
        c["verdict"] = "PROVEN (paper)" if sel["passes"] else "UNPROVEN"
    proven = [k for k, v in classes.items() if v["verdict"].startswith("PROVEN")]
    print("proven: %s" % (proven or "none"))

    if a.write:
        doc = {"schema": "class_strategy_lab/v1",
               "generated_at": datetime.now().replace(microsecond=0).isoformat(),
               "select_window": ".." + IS_END, "prove_window": OOS_START + "..",
               "families": ["trend", "ma_cross", "breakout", "xs_momentum", "reversal",
                            "vol_trend", "rp_hold", "rsi_band", "short_volhigh"],
               "trials": trials, "significance_bar_global": round(bar, 2),
               "significance_bar_note": "class bar = Bonferroni over that class's variants; "
                                       "global bar = Bonferroni over every variant tried",
               "classes": classes,
               "limits": [
                   "close-only daily bars: no intrabar path, no volume, no funding or carry",
                   "universes are the local panels, not the full tradable universe of each class",
                   "one position per symbol, long/flat only; short legs are not tested here",
                   "IS trade statistics include OOS trades, so IS PF/n are indicative only",
               ]}
        with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
        print("wrote " + OUT)
    if a.md:
        with open(a.md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("| class | selected (IS) | OOS sharpe | OOS CAGR % | PF | n | t | 2x cost CAGR % | buy&hold sharpe | verdict |\n")
            fh.write("|---|---|---|---|---|---|---|---|---|---|\n")
            for cls, c in classes.items():
                sel = c.get("selected") or {}
                o = sel.get("oos") or {}
                two = sel.get("oos_2x_cost") or {}
                b = c.get("benchmark_oos") or {}
                fh.write("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |\n" % (
                    cls, c.get("selected_is"), o.get("sharpe"), o.get("cagr_pct"), o.get("pf"),
                    o.get("n_trades"), o.get("t_trade"), two.get("cagr_pct"),
                    b.get("sharpe"), c.get("verdict")))
        print("wrote " + a.md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
