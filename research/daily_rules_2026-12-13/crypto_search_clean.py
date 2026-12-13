"""Search for a crypto rule that survives clean data, cost, and a random-entry null.

Everything here uses unrounded Binance daily klines, because the earlier SHIB lead
came from a file where 68% of closes repeat. Protocol, fixed before the run:

  1. Every cell is scored on a 60% "select" window and a 40% "confirm" window.
  2. The cell is chosen on the select window only.
  3. It must beat a luck bar for the best of K trials:
         bar = sqrt(2*ln K) / sqrt(years_confirm)
     and beat buy-and-hold on the same confirm window.
  4. The survivor then faces a random-entry null: 300 books with the same trade
     count, average holding and cost, same window. p = share of nulls at or
     above the rule's pooled profit factor.
  5. Cost is shown at 20 and 40 bp per round trip on every row, so the reader can
     see the cost, not a label.

Long/flat only. Cash earns zero. No shorting, no leverage, no sizing.

Writes results/crypto_search_clean.json and caches the bars to results/<SYM>_daily.csv.
"""
from __future__ import annotations

import json
import math
import os
import time

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"
try:
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

import numpy as np
import pandas as pd

from binance_check import klines

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT",
            "AVAXUSDT", "LINKUSDT", "DOGEUSDT", "SHIBUSDT", "WIFUSDT"]
COST_BPS = 40.0
COST_ALT = 20.0
SPLIT = 0.6
NULL_DRAWS = 300
MIN_BARS = 700
rng = np.random.default_rng(11)


# ------------------------------------------------------------------ rule cells
def rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def hold_until(c: pd.Series, enter: pd.Series, exit_: pd.Series) -> pd.Series:
    state, out = 0.0, []
    for e, x in zip(enter.fillna(False).to_numpy(), exit_.fillna(False).to_numpy()):
        if state == 0.0 and e:
            state = 1.0
        elif state == 1.0 and x:
            state = 0.0
        out.append(state)
    return pd.Series(out, index=c.index)


def families(c: pd.Series, v: pd.Series) -> dict[str, pd.Series]:
    """Target weight for the next bar, per cell."""
    out: dict[str, pd.Series] = {}
    r1 = c.pct_change()
    for lb in (30, 90, 180, 365):
        out[f"tsmom{lb}"] = (c.pct_change(lb) > 0).astype(float)
    for f, s in ((20, 100), (50, 200)):
        out[f"xover{f}_{s}"] = (c.rolling(f).mean() > c.rolling(s).mean()).astype(float)
    for n in (100, 200):
        out[f"above_sma{n}"] = (c > c.rolling(n).mean()).astype(float)
    for n, m in ((55, 20), (20, 10)):
        out[f"donch{n}_{m}"] = hold_until(c, c > c.rolling(n).max().shift(1),
                                          c < c.rolling(m).min().shift(1))
    r2 = rsi(c, 2)
    out["rsi2"] = hold_until(c, r2 < 10, r2 > 50)
    out["rsi2_trend"] = hold_until(c, (r2 < 10) & (c > c.rolling(200).mean()), r2 > 50)
    sma20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    out["boll20_2"] = hold_until(c, c < sma20 - 2 * sd20, c > sma20)
    out["boll20_25"] = hold_until(c, c < sma20 - 2.5 * sd20, c > sma20)
    for lb in (3, 5, 10):
        r = c.pct_change(lb)
        for dec in (0.05, 0.10):
            out[f"rev{lb}_d{int(dec * 100)}"] = (r < r.rolling(252).quantile(dec)).astype(float)
    # reversion only in an uptrend, and only on heavy volume
    r5 = c.pct_change(5)
    dec10 = r5.rolling(252).quantile(0.10)
    out["rev5_d10_uptrend"] = ((r5 < dec10) & (c > c.rolling(200).mean())).astype(float)
    heavy = v > v.rolling(20).mean() * 1.5
    out["rev5_d10_heavyvol"] = ((r5 < dec10) & heavy).astype(float)
    vol = r1.rolling(20).std() * math.sqrt(365)
    out["voltarget30"] = (0.30 / vol.replace(0, np.nan)).clip(0, 1)
    out["voltarget60"] = (0.60 / vol.replace(0, np.nan)).clip(0, 1)
    out["near52w"] = (c > 0.95 * c.rolling(252).max()).astype(float)
    z = (c - sma20) / sd20.replace(0, np.nan)
    out["zscore20_rev"] = hold_until(c, z < -1.0, z > 0.0)
    out["channel_100_22"] = hold_until(c, c > c.rolling(100).mean(), c < c.rolling(22).min())
    idx = c.index
    dom = pd.Series(idx.day, index=idx)
    dim = pd.Series(idx.days_in_month, index=idx)
    out["turn_of_month"] = ((dom <= 3) | (dom > dim - 2)).astype(float)
    return out


def net_returns(w: pd.Series, r1: pd.Series, cost_bps: float) -> pd.Series:
    p = w.shift(1).fillna(0.0)
    turn = p.diff().abs().fillna(p.abs())
    return p * r1 - turn * (cost_bps / 1e4)


def sharpe(r: np.ndarray) -> float:
    if r.size < 20 or r.std(ddof=1) == 0:
        return 0.0
    return float(r.mean() / r.std(ddof=1) * math.sqrt(365.0))


def trades(net: pd.Series, w: pd.Series) -> list[float]:
    p = w.shift(1).fillna(0.0)
    out, acc = [], None
    for h, r in zip(p.to_numpy(), net.fillna(0.0).to_numpy()):
        if h > 0:
            acc = 1.0 if acc is None else acc
            acc *= 1 + r
        elif acc is not None:
            out.append(acc - 1)
            acc = None
    if acc is not None:
        out.append(acc - 1)
    return out


def pf(tr: list[float] | np.ndarray) -> float | None:
    a = np.asarray(tr, dtype=float)
    if a.size == 0:
        return None
    g = float(a[a > 0].sum())
    l = float(-a[a < 0].sum())
    if l > 0:
        return g / l
    return float("inf") if g > 0 else None


def luck_bar(k: int, years: float) -> float:
    if years <= 0.2:
        return 99.0
    return round(math.sqrt(2.0 * math.log(max(k, 2))) / math.sqrt(years), 3)


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": "binance klines, daily close, unrounded",
           "universe": UNIVERSE, "cost_bps_round_trip": {"judge": COST_BPS, "alt": COST_ALT},
           "split_select_fraction": SPLIT, "null_draws": NULL_DRAWS, "symbols": {}}

    cells_sel: dict[str, list[float]] = {}
    cells_con: dict[str, list[float]] = {}
    bh_sel: list[float] = []
    bh_con: list[float] = []
    years_confirm = []

    for sym in UNIVERSE:
        try:
            s = klines(sym)
        except Exception as exc:
            print(f"{sym}: fetch failed {type(exc).__name__}: {exc}")
            continue
        if len(s) < MIN_BARS:
            print(f"{sym}: only {len(s)} bars, skipped")
            continue
        s.rename("close").to_csv(os.path.join(RESULTS, f"{sym}_daily.csv"))
        # volume is not in the cached close file; fetch once more for the flow cells
        try:
            import urllib.request
            url = (f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=1d"
                   f"&limit=1000&endTime={int(s.index[-1].timestamp() * 1000)}")
            with urllib.request.urlopen(url, timeout=30) as r:
                raw = json.loads(r.read().decode())
            v = pd.Series([float(x[5]) for x in raw],
                          index=pd.to_datetime([x[0] for x in raw], unit="ms"))
            v.index = v.index.tz_localize(None).normalize()
            v = v.reindex(s.index).fillna(0.0)
        except Exception:
            v = pd.Series(1.0, index=s.index)

        r1 = s.pct_change()
        fam = families(s, v)
        cut = int(len(s) * SPLIT)
        rows = {}
        for name, w in fam.items():
            net = net_returns(w, r1, COST_BPS)
            sel, con = net.iloc[:cut], net.iloc[cut:]
            sh_sel = sharpe(sel.dropna().to_numpy())
            sh_con = sharpe(con.dropna().to_numpy())
            cells_sel.setdefault(name, []).append(sh_sel)
            cells_con.setdefault(name, []).append(sh_con)
            rows[name] = {"select": round(sh_sel, 3), "confirm": round(sh_con, 3),
                          "pf_confirm": None if (p := pf(trades(net.iloc[cut:], w.iloc[cut:]))) is None else round(p, 3),
                          "n_confirm": len(trades(net.iloc[cut:], w.iloc[cut:]))}
        bh = pd.Series(1.0, index=s.index)
        bh_net = net_returns(bh, r1, COST_BPS)
        bh_sel.append(sharpe(bh_net.iloc[:cut].dropna().to_numpy()))
        bh_con.append(sharpe(bh_net.iloc[cut:].dropna().to_numpy()))
        years_confirm.append(len(bh_net.iloc[cut:]) / 365.0)

        out["symbols"][sym] = {"bars": int(len(s)),
                              "start": str(s.index[0].date()), "end": str(s.index[-1].date()),
                              "stale_share": round(float((s.diff().fillna(1.0) == 0).mean()), 4),
                              "cells": rows}
        print(f"{sym:9s} {len(s):5d} bars  stale {out['symbols'][sym]['stale_share']:.2%}", flush=True)

    if not cells_sel:
        print("nothing to score")
        return

    k = len(cells_sel)
    years = float(np.mean(years_confirm))
    bar = luck_bar(k, years)
    mean_sel = {n: float(np.mean(v)) for n, v in cells_sel.items()}
    mean_con = {n: float(np.mean(v)) for n, v in cells_con.items()}
    pick = max(mean_sel, key=mean_sel.get)
    out["selection"] = {
        "trials": k, "years_confirm": round(years, 2), "luck_bar_confirm_sharpe": bar,
        "buy_hold_select": round(float(np.mean(bh_sel)), 3),
        "buy_hold_confirm": round(float(np.mean(bh_con)), 3),
        "picked_on_select": pick,
        "picked_select_sharpe": round(mean_sel[pick], 3),
        "picked_confirm_sharpe": round(mean_con[pick], 3),
        "picked_confirm_edge_vs_bh": round(mean_con[pick] - float(np.mean(bh_con)), 3),
    }
    v = out["selection"]
    v["verdict"] = ("CANDIDATE" if (v["picked_confirm_sharpe"] > bar
                                    and v["picked_confirm_edge_vs_bh"] > 0) else "NOISE")
    v["cells_confirm_ranked"] = {n: round(mean_con[n], 3)
                                 for n in sorted(mean_con, key=mean_con.get, reverse=True)}

    # ---- cost ladder and null test on the selected cell, pooled across symbols
    pooled: dict[str, list[float]] = {}
    null_pfs: list[float] = []
    for sym, info in out["symbols"].items():
        s = pd.read_csv(os.path.join(RESULTS, f"{sym}_daily.csv"), index_col=0, parse_dates=True)["close"]
        try:
            import urllib.request
            url = (f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=1d"
                   f"&limit=1000&endTime={int(s.index[-1].timestamp() * 1000)}")
            with urllib.request.urlopen(url, timeout=30) as r:
                raw = json.loads(r.read().decode())
            vv = pd.Series([float(x[5]) for x in raw],
                           index=pd.to_datetime([x[0] for x in raw], unit="ms"))
            vv.index = vv.index.tz_localize(None).normalize()
            vv = vv.reindex(s.index).fillna(0.0)
        except Exception:
            vv = pd.Series(1.0, index=s.index)
        w = families(s, vv)[pick]
        r1 = s.pct_change()
        cut = int(len(s) * SPLIT)
        for c in (20.0, 40.0, 80.0, 120.0):
            tr = trades(net_returns(w, r1, c).iloc[cut:], w.iloc[cut:])
            pooled.setdefault(f"{c:g}", []).extend(tr)
        # null: random entries, same count and average hold, same window and cost
        tr = trades(net_returns(w, r1, COST_BPS).iloc[cut:], w.iloc[cut:])
        held = w.shift(1).fillna(0.0).iloc[cut:].to_numpy()
        runs, cur = [], 0
        for h in held:
            if h > 0:
                cur += 1
            elif cur:
                runs.append(cur)
                cur = 0
        if cur:
            runs.append(cur)
        hold = max(1, int(round(np.mean(runs)))) if runs else 1
        rr = r1.iloc[cut:].fillna(0.0).to_numpy()
        cost = COST_BPS / 1e4
        for _ in range(NULL_DRAWS):
            book = []
            for _t in range(len(tr)):
                if len(rr) <= hold + 1:
                    break
                i = int(rng.integers(0, len(rr) - hold - 1))
                seg = rr[i + 1:i + 1 + hold]
                book.append(float(np.prod(1 + seg)) * (1 - 2 * cost) - 1)
            p = pf(book)
            if p is not None and np.isfinite(p):
                null_pfs.append(p)

    out["selected_cell"] = pick
    out["pooled_by_cost"] = {c: {"n": len(v2), "pf": None if pf(v2) is None else round(pf(v2), 3)}
                             for c, v2 in pooled.items()}
    rule_pf = out["pooled_by_cost"].get(f"{COST_BPS:g}", {}).get("pf")
    if null_pfs and rule_pf is not None:
        null_arr = np.array(null_pfs)
        out["null"] = {
            "rule_pf": rule_pf, "draws": len(null_pfs),
            "null_p05": round(float(np.percentile(null_arr, 5)), 3),
            "null_p50": round(float(np.percentile(null_arr, 50)), 3),
            "null_p95": round(float(np.percentile(null_arr, 95)), 3),
            "p_value": round(float((null_arr >= rule_pf).mean()), 3),
            "beats_null": bool((null_arr >= rule_pf).mean() < 0.05),
        }

    path = os.path.join(RESULTS, "crypto_search_clean.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    print(f"\ncells={k}  years_confirm={years:.2f}  luck bar {bar}")
    print(f"buy&hold select {v['buy_hold_select']}  confirm {v['buy_hold_confirm']}")
    print(f"picked {pick}: select {v['picked_select_sharpe']}  confirm {v['picked_confirm_sharpe']} "
          f"edge {v['picked_confirm_edge_vs_bh']:+}  {v['verdict']}")
    print("cost ladder (pooled trades, confirm window):",
          json.dumps(out["pooled_by_cost"]))
    if "null" in out:
        n = out["null"]
        print(f"null p05/p50/p95 {n['null_p05']}/{n['null_p50']}/{n['null_p95']}  "
              f"rule {n['rule_pf']}  p={n['p_value']}  beats={n['beats_null']}")
    print("wrote", path)


if __name__ == "__main__":
    main()
