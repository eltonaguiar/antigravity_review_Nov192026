"""Is low-vol alpha, or only de-risking? A long-short test answers it.

Every lane now reports the same thing: a low-volatility tilt on commodity (and ETF, and crypto)
beats buy-and-hold, and every lane says the gain is "de-risking, not alpha". Nobody has tested
that sentence. This file does, with one design change:

    long-only low-vol  = the same bet with market exposure        -> can be de-risking
    long low-vol MINUS short high-vol, dollar neutral             -> market exposure cancels,
                                                                     so what is left is alpha

If the long-short book earns nothing, the effect really is de-risking and no further low-vol work
is worth doing. If it earns a positive Sharpe with a shift-null p below 0.05 and DSR above 0.95, the
low-vol factor is a return source and deserves a forward test.

Declared before the run, per class:
    signal   trailing 60-bar realised vol, ranked across the class at each month end
    long     bottom third by vol,  0.5 gross total, equal weight inside
    short    top third by vol,     0.5 gross total, equal weight inside
    entry    weight fixed at the month end, applied from the next bar (t+1)
    cost     class cost of record on |weight change|, ladder at 1x / 2x / 4x
    gates    60 % select / 40 % confirm, 24-month seal, luck bar over 3 variants,
             circular-shift null (300 draws), DSR > 0.95 as a rejection device

    python lowvol_ls.py --cls commodity --seal-months 24 --null-draws 300
    python lowvol_ls.py --summary

Writes results/lowvol_ls/<class>.json. Paper only.
"""
from __future__ import annotations

import argparse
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

from class_hunt import COST_OF_RECORD
from stats_gate import dsr, series_quality

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "results", "cache_wide")
OUT = os.path.join(HERE, "results", "lowvol_ls")
os.makedirs(OUT, exist_ok=True)
SPLIT = 0.6
VARIANTS = ("ls_lowvol", "lo_lowvol", "ls_lowvol_21d")
MIN_NAMES = 5


def panel(cls: str) -> pd.DataFrame:
    for name in (f"{cls}_yf.csv", f"{cls}_binance.csv"):
        fp = os.path.join(CACHE, name)
        if os.path.exists(fp):
            df = pd.read_csv(fp, index_col=0, parse_dates=True).sort_index()
            return df.dropna(axis=1, how="all")
    return pd.DataFrame()


def align(df: pd.DataFrame, min_rows: int = 700, keep_share: float = 0.85) -> pd.DataFrame:
    d = df.dropna(axis=1, how="all")
    target = max(min_rows, int(keep_share * int(d.notna().sum().max())))
    while d.shape[1] > 2:
        common = d.dropna(how="any")
        if len(common) >= target:
            return common
        d = d.drop(columns=[d.notna().sum().idxmin()])
    return d.dropna(how="any")


def monthly_weights(px: pd.DataFrame, lookback: int = 60) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (dollar-neutral long-short, long-only low-vol), both monthly, gross <= 1."""
    rv = px.pct_change().rolling(lookback).std().resample("ME").last()
    cols = px.columns
    ls = pd.DataFrame(0.0, index=rv.index, columns=cols)
    lo = pd.DataFrame(0.0, index=rv.index, columns=cols)
    k = max(1, int(round(len(cols) / 3)))
    for dt, row in rv.iterrows():
        ok = row.dropna()
        if len(ok) < MIN_NAMES:
            continue
        order = ok.sort_values()
        low, high = order.index[:k], order.index[-k:]
        ls.loc[dt, low] = 0.5 / k
        ls.loc[dt, high] = -0.5 / k
        lo.loc[dt, low] = 1.0 / k
    return (ls.reindex(px.index, method="ffill").fillna(0.0),
            lo.reindex(px.index, method="ffill").fillna(0.0))


def net(W: pd.DataFrame, R: pd.DataFrame, cost: float) -> pd.Series:
    p = W.shift(1).fillna(0.0)
    turn = p.diff().abs().sum(axis=1).fillna(p.abs().sum(axis=1))
    return (p * R).sum(axis=1) - turn * (cost / 1e4)


def sh(x) -> float:
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 20 or a.std(ddof=1) == 0:
        return 0.0
    return float(a.mean() / a.std(ddof=1) * math.sqrt(252.0))


def shift_null(W: pd.DataFrame, R: pd.DataFrame, cost: float, obs: float, draws: int,
               seed: int = 8080) -> dict:
    rng = np.random.default_rng(seed)
    n = len(W)
    lo, hi = 30, n - 30
    if hi <= lo:
        return {"draws": 0, "p_value": None}
    vals = []
    Wv = W.to_numpy()
    for _ in range(draws):
        k = int(rng.integers(lo, hi))
        s = pd.DataFrame(np.roll(Wv, k, axis=0), index=W.index, columns=W.columns)
        v = sh(net(s, R, cost).to_numpy())
        if np.isfinite(v):
            vals.append(v)
    arr = np.array(vals)
    if arr.size == 0:
        return {"draws": 0, "p_value": None}
    p = float((1 + int((arr >= obs).sum())) / (arr.size + 1))
    return {"draws": int(arr.size), "p50": round(float(np.percentile(arr, 50)), 3),
            "p_value": round(p, 4), "beats_null": bool(p < 0.05),
            "null": "circular shift of the weight matrix, 30..n-30 bars"}


def run(cls: str, seal_months: int, draws: int) -> dict | None:
    px = align(panel(cls))
    if px.empty or px.shape[1] < MIN_NAMES:
        print(f"{cls}: panel too small ({px.shape[1] if not px.empty else 0} names)")
        return None
    if seal_months:
        cut_dt = px.index[-1] - pd.DateOffset(months=seal_months)
        px = px.loc[px.index <= cut_dt]
    cost = COST_OF_RECORD[cls]
    q = series_quality(px.mean(axis=1).to_numpy())
    R = px.pct_change()

    W: dict[str, pd.DataFrame] = {}
    W["ls_lowvol"], W["lo_lowvol"] = monthly_weights(px, 60)
    W["ls_lowvol_21d"], _ = monthly_weights(px, 21)
    basket = pd.DataFrame(1.0 / px.shape[1], index=px.index, columns=px.columns)
    b_net = net(basket, R, cost)
    cut = int(len(px) * 0.6)

    res = {"cls": cls, "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "n_symbols": px.shape[1], "symbols": list(px.columns), "bars": int(len(px)),
           "window": [str(px.index[0].date()), str(px.index[-1].date())],
           "seal_months": seal_months, "cost_bps_round_trip": cost,
           "feed_quality": q, "basket": {"select": round(sh(b_net.iloc[:cut].to_numpy()), 3),
                                         "confirm": round(sh(b_net.iloc[cut:].to_numpy()), 3)},
           "variants": {}}

    sel, con, con_raw = {}, {}, {}
    for name, Wm in W.items():
        n_ = net(Wm, R, cost)
        sel[name] = round(sh(n_.iloc[:cut].to_numpy()), 3)
        con[name] = round(sh(n_.iloc[cut:].to_numpy()), 3)
        seg = n_.iloc[cut:].dropna().to_numpy()
        con_raw[name] = (float(np.nanmean(seg) / np.nanstd(seg, ddof=1))
                         if len(seg) > 30 and np.nanstd(seg, ddof=1) else 0.0)
        res["variants"][name] = {"select": sel[name], "confirm": con[name],
                                 "total_pct": round(float((np.prod(1 + seg) - 1) * 100), 2),
                                 "avg_gross": round(float(Wm.shift(1).abs().sum(axis=1).iloc[cut:].mean()), 3),
                                 "trades_confirm": int((Wm.shift(1).diff().abs().sum(axis=1).iloc[cut:] > 0).sum())}

    pick = max(sel, key=sel.get)
    yrs = len(b_net.iloc[cut:]) / 252.0
    bar = round(math.sqrt(2 * math.log(len(W))) / math.sqrt(max(yrs, 0.2)), 3)
    Wm = W[pick]
    n_ = net(Wm, R, cost)
    con_seg = n_.iloc[cut:].dropna()
    res.update({"years_confirm": round(yrs, 2), "trials": len(W), "luck_bar": bar,
                "picked": pick, "picked_select": sel[pick], "picked_confirm": con[pick],
                "null": shift_null(Wm, R, cost, con[pick], draws),
                "dsr": dsr(con_seg.to_numpy(), trial_sharpes=list(con_raw.values()), n_trials=len(W)),
                "cost_ladder": {f"x{m:g}": round(sh(net(Wm, R, cost * m).iloc[cut:].to_numpy()), 3)
                                for m in (1.0, 2.0, 4.0)}})

    beats_bar = con[pick] > bar
    null_ok = bool(res["null"].get("beats_null"))
    dsr_ok = bool(res["dsr"].get("passes_dsr"))
    # alpha means the market-neutral book clears its OWN luck bar, not merely that it is positive.
    # A positive long-short Sharpe below the bar is a small residual, not an edge.
    alpha = con["ls_lowvol"] > bar and con["ls_lowvol"] > 0
    res["de_risking_only"] = bool(not alpha)
    res["verdict"] = ("CANDIDATE" if (beats_bar and null_ok and dsr_ok) else
                      "WEAK" if beats_bar else "NOISE")
    res["why"] = {"beats_luck_bar": bool(beats_bar), "beats_shift_null": null_ok,
                  "dsr_ok": dsr_ok,
                  "lowvol_long_short_sharpe": con["ls_lowvol"],
                  "interpretation": ("alpha: the market-neutral low-vol book earns"
                                     if alpha else
                                     "de-risking only: the market-neutral book earns ~0")}

    with open(os.path.join(OUT, f"{cls}.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print(f"{cls}: n={px.shape[1]} pick={pick} sel={sel[pick]} con={con[pick]} "
          f"LS={con['ls_lowvol']} LO={con['lo_lowvol']} basket={res['basket']['confirm']} "
          f"bar={bar} p={res['null'].get('p_value')} dsr={res['dsr'].get('dsr')} "
          f"-> {res['verdict']} ({'alpha' if alpha else 'de-risking'})", flush=True)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cls")
    ap.add_argument("--seal-months", type=int, default=24)
    ap.add_argument("--null-draws", type=int, default=300)
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    if a.summary:
        rows = []
        for fn in sorted(os.listdir(OUT)):
            if fn.endswith(".json") and fn != "summary.json":
                d = json.load(open(os.path.join(OUT, fn), encoding="utf-8"))
                rows.append(d)
        lines = ["| class | n | pick | select | confirm | LS low-vol | long-only | basket | bar | null p | DSR | read |",
                 "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for d in rows:
            c = d["variants"]
            lines.append(f"| {d['cls']} | {d['n_symbols']} | `{d['picked']}` | {d['picked_select']:.3f} | "
                         f"{d['picked_confirm']:.3f} | {c['ls_lowvol']['confirm']:.3f} | "
                         f"{c['lo_lowvol']['confirm']:.3f} | {d['basket']['confirm']:.3f} | "
                         f"{d['luck_bar']:.3f} | {d['null'].get('p_value')} | "
                         f"{d['dsr'].get('dsr')} | **{d['verdict']}**"
                         f"{' (de-risking)' if d.get('de_risking_only') else ''} |")
        md = "\n".join(lines) + "\n"
        open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8").write(md)
        print(md)
        return
    if not a.cls:
        ap.error("--cls or --summary is required")
    run(a.cls, a.seal_months, a.null_draws)


if __name__ == "__main__":
    main()
