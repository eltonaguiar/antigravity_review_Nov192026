"""Per-class portfolio hunt: does an ENSEMBLE of rules beat holding the class?

Why this file exists. The single-cell hunt (class_hunt.py) picked one rule out of
21 and lost every class to its luck bar. Two things were wrong with that test,
not with the market:

  1. One rule is a high-variance estimate. Averaging several trend votes is the
     same information used better: the votes are sticky, so turnover and cost
     fall, and the noise of any one cell cancels.
  2. The random-entry null could not judge a WEIGHTING rule (inverse vol has no
     entry days), so vol-targeting was never testable.

Fixes here, all pre-declared before the run:
  * The unit is the CLASS PORTFOLIO, not the symbol. You trade the class, so the
    class is what gets a verdict. Gross exposure is capped at 1.0 for every rule.
  * K = 7 composites when the class has >= 5 symbols (5 time-series + 2 cross-
    sectional), K = 5 otherwise. K is reported, and the luck bar uses it.
  * The null is a CIRCULAR SHIFT of the whole weight matrix (>= 30 days, < n-30),
    recomputed on the same confirm window. A shift keeps each rule's exposure,
    holding length and cross-asset correlation and destroys only the alignment
    with returns. This is a valid null for continuous weights, which a
    random-entry null is not. p = (1 + #(null >= observed)) / (B + 1).
  * Deflated Sharpe (stats_gate.dsr) is applied as a REJECTION device: DSR <= 0.95
    throws the candidate out, it never promotes one.

A class is CANDIDATE only when, on the confirm window, the composite picked on
the select window clears all four: luck bar, basket buy-and-hold, shift null
(p < 0.05), DSR > 0.95. Anything else is NOISE or WEAK. Nothing here sizes.

    python portfolio_hunt.py --cls equity --seal-months 24
    python portfolio_hunt.py --summary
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

from class_hunt import COST_OF_RECORD, MIN_BARS, load_class, luck_bar
from sweep import families
from stats_gate import dsr, block_bootstrap_ci, series_quality

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results", "portfolio")
CACHE = os.path.join(HERE, "results", "cache")
os.makedirs(RESULTS, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)
SPLIT = 0.6

# Pre-declared composites. Each maps to a set of cells in sweep.families whose
# 0/1 (or continuous) weights are averaged. No cell is added after this run.
TREND = ["tsmom63", "tsmom126", "xover50_200", "above_sma200", "channel_100_22", "donch55_20"]
REV = ["rsi2_trend", "boll20_2", "zscore20_rev"]


def panel(cls: str) -> pd.DataFrame:
    series = load_class(cls)
    cols = {}
    for sym, s in series:
        if s is None or len(s) < MIN_BARS:
            continue
        fp = os.path.join(CACHE, f"{cls}_{sym}.csv")
        cols[sym] = s
    if not cols:
        return pd.DataFrame()
    df = pd.DataFrame(cols).sort_index()
    df = df.dropna(how="any")                      # common history only
    return df


def ts_rules(s: pd.Series) -> dict[str, pd.Series]:
    fam = families(s)
    vol = fam["voltarget15"]
    out = {}
    out["ens_trend6"] = sum(fam[k] for k in TREND) / len(TREND)
    out["ens_trend6_vol15"] = out["ens_trend6"] * vol
    out["ens_trend6_vol25"] = out["ens_trend6"] * (0.25 / (s.pct_change().rolling(20).std()
                                                          * math.sqrt(252)).replace(0, np.nan)).clip(0, 1)
    out["ens_rev3"] = sum(fam[k] for k in REV) / len(REV)
    out["ens_all"] = sum(fam.values()) / len(fam)
    return out


def xs_mom(px: pd.DataFrame) -> pd.DataFrame:
    """12-1 cross-sectional momentum, top third, monthly, equal weight (gross 1)."""
    me = px.resample("ME").last()
    score = me.pct_change(12).shift(1)
    w = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    k = max(1, int(round(px.shape[1] / 3)))
    for dt, row in score.iterrows():
        ok = row.dropna()
        if len(ok) < 2:
            continue
        picks = ok.nlargest(k).index
        w.loc[dt, picks] = 1.0 / len(picks)
    return w.reindex(px.index, method="ffill").fillna(0.0)


def xs_lowvol(px: pd.DataFrame) -> pd.DataFrame:
    """Low-volatility tilt: long the bottom third of 60-day realised vol, monthly."""
    rv = px.pct_change().rolling(60).std().resample("ME").last()
    w = pd.DataFrame(0.0, index=rv.index, columns=rv.columns)
    k = max(1, int(round(px.shape[1] / 3)))
    for dt, row in rv.iterrows():
        ok = row.dropna()
        if len(ok) < 2:
            continue
        picks = ok.nsmallest(k).index
        w.loc[dt, picks] = 1.0 / len(picks)
    return w.reindex(px.index, method="ffill").fillna(0.0)


def panel_net(W: pd.DataFrame, R: pd.DataFrame, cost_bps: float) -> pd.Series:
    p = W.shift(1).fillna(0.0)                     # held during day t
    turn = p.diff().abs().sum(axis=1).fillna(p.abs().sum(axis=1))
    return (p * R).sum(axis=1) - turn * (cost_bps / 1e4)


def sh(x) -> float:
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 20 or a.std(ddof=1) == 0:
        return 0.0
    return float(a.mean() / a.std(ddof=1) * math.sqrt(252.0))


def shift_null(W: pd.DataFrame, R: pd.DataFrame, cost: float, obs: float,
               draws: int, seed: int = 4243) -> dict:
    """Circular shift of the weight matrix. Keeps exposure and holdings, breaks timing."""
    rng = np.random.default_rng(seed)
    n = len(W)
    lo, hi = 30, n - 30
    if hi <= lo:
        return {"draws": 0, "p_value": None, "why": "series too short for a shift null"}
    vals = []
    Wv = W.to_numpy()
    for _ in range(draws):
        k = int(rng.integers(lo, hi))
        s = pd.DataFrame(np.roll(Wv, k, axis=0), index=W.index, columns=W.columns)
        v = sh(panel_net(s, R, cost).to_numpy())
        if np.isfinite(v):
            vals.append(v)
    if not vals:
        return {"draws": 0, "p_value": None}
    arr = np.array(vals)
    p = float((1 + int((arr >= obs).sum())) / (len(arr) + 1))
    return {"draws": len(vals), "p05": round(float(np.percentile(arr, 5)), 3),
            "p50": round(float(np.percentile(arr, 50)), 3),
            "p95": round(float(np.percentile(arr, 95)), 3),
            "p_value": round(p, 4), "beats_null": bool(p < 0.05),
            "null": "circular shift of the weight matrix, 30..n-30 days"}


def run(cls: str, seal_months: int, draws: int, px: pd.DataFrame | None = None,
        out_dir: str | None = None, tag: str = "") -> dict | None:
    if px is None:
        px = panel(cls)
    dest = out_dir or RESULTS
    os.makedirs(dest, exist_ok=True)
    if px.empty or px.shape[1] < 2:
        print(f"{cls}: no usable panel")
        return None
    if seal_months > 0:
        cut = px.index[-1] - pd.DateOffset(months=seal_months)
        px = px.loc[px.index <= cut]
        if len(px) < MIN_BARS:
            print(f"{cls}: nothing left after sealing")
            return None
    cost = COST_OF_RECORD[cls]

    q = series_quality(px.mean(axis=1).to_numpy())
    if not q["ok"]:
        print(f"{cls}: feed rejected ({q['why']}, share {q['identical_share']})")

    R = px.pct_change()
    n = px.shape[1]

    # weight matrices, gross capped at 1.0
    W: dict[str, pd.DataFrame] = {}
    per_sym = {sym: ts_rules(px[sym]) for sym in px.columns}
    for name in ("ens_trend6", "ens_trend6_vol15", "ens_trend6_vol25", "ens_rev3", "ens_all"):
        W[name] = pd.DataFrame({s: per_sym[s][name] for s in px.columns}) / n
    if n >= 5:
        W["xs_mom12"] = xs_mom(px)
        W["xs_lowvol"] = xs_lowvol(px)
    k = len(W)

    basket = pd.DataFrame(1.0 / n, index=px.index, columns=px.columns)
    b_net = panel_net(basket, R, cost)
    cut = int(len(px) * SPLIT)

    res = {"cls": cls, "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "cost_bps_round_trip": cost, "n_symbols": n, "symbols": list(px.columns),
           "start": str(px.index[0].date()), "end": str(px.index[-1].date()),
           "seal_months": seal_months, "trials": k,
           "feed_quality": q, "rules": {}, "basket": {}}

    for seg, sl in (("select", slice(0, cut)), ("confirm", slice(cut, None))):
        res["basket"][seg] = round(sh(b_net.iloc[sl].to_numpy()), 3)
    years = len(b_net.iloc[cut:]) / 252.0
    bar = luck_bar(k, years)
    res.update({"years_confirm": round(years, 2), "luck_bar": bar})

    sel, con, con_raw = {}, {}, {}
    for name, wm in W.items():
        net = panel_net(wm, R, cost)
        a = sh(net.iloc[:cut].to_numpy())
        b = sh(net.iloc[cut:].to_numpy())
        sel[name], con[name] = round(a, 3), round(b, 3)
        # DSR needs per-period Sharpes; `con` is annualised, so keep the raw one too
        seg = net.iloc[cut:].dropna().to_numpy()
        con_raw[name] = (float(np.nanmean(seg) / np.nanstd(seg, ddof=1))
                         if len(seg) > 30 and np.nanstd(seg, ddof=1) else 0.0)
        res["rules"][name] = {"select": round(a, 3), "confirm": round(b, 3),
                              "turnover_per_year": round(float(
                                  wm.shift(1).diff().abs().sum(axis=1).iloc[cut:].sum()
                                  / max(years, 0.1)), 2)}
    pick = max(sel, key=sel.get)
    res["picked"] = pick
    res["picked_select_sharpe"] = sel[pick]
    res["picked_confirm_sharpe"] = con[pick]
    res["picked_edge_vs_basket"] = round(con[pick] - res["basket"]["confirm"], 3)

    # null, DSR, bootstrap and cost ladder for the picked composite
    wm = W[pick]
    net = panel_net(wm, R, cost)
    con_r = net.iloc[cut:].dropna()
    res["null"] = shift_null(wm, R, cost, con[pick], draws)
    res["dsr"] = dsr(con_r.to_numpy(), trial_sharpes=list(con_raw.values()), n_trials=k)
    res["dsr"]["units"] = "per-day Sharpes for both the candidate and the trials"
    res["bootstrap"] = block_bootstrap_ci(con_r.to_numpy(), lambda a: sh(a), block=20, draws=1000)
    res["cost_ladder"] = {}
    for mult in (1.0, 2.0, 4.0):
        res["cost_ladder"][f"x{mult:g}"] = round(
            sh(panel_net(wm, R, cost * mult).iloc[cut:].to_numpy()), 3)

    beats_bar = con[pick] > bar
    beats_bh = con[pick] > res["basket"]["confirm"]
    null_ok = bool(res["null"].get("beats_null"))
    dsr_ok = bool(res["dsr"].get("passes_dsr"))
    if beats_bar and beats_bh and null_ok and dsr_ok:
        verdict = "CANDIDATE"
    elif beats_bar and beats_bh:
        verdict = "WEAK"
    else:
        verdict = "NOISE"
    res["verdict"] = verdict
    res["why"] = {"beats_luck_bar": bool(beats_bar), "beats_basket": bool(beats_bh),
                  "beats_shift_null": null_ok, "dsr_ok": dsr_ok}
    res["rules_confirm_ranked"] = {k2: con[k2] for k2 in sorted(con, key=con.get, reverse=True)}

    with open(os.path.join(dest, f"{tag}{cls}.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print(f"{cls}: n={n} K={k} pick={pick} sel={sel[pick]} con={con[pick]} "
          f"basket={res['basket']['confirm']} bar={bar} "
          f"null_p={res['null'].get('p_value')} dsr={res['dsr'].get('dsr')} -> {verdict}",
          flush=True)
    return res


def summary(directory: str | None = None) -> None:
    """BH across the class verdicts. p is the shift-null p on the confirm window."""
    src = directory or RESULTS
    rows = []
    for fn in sorted(os.listdir(src)):
        if not fn.endswith(".json"):
            continue
        r = json.load(open(os.path.join(src, fn), encoding="utf-8"))
        p = r.get("null", {}).get("p_value")
        rows.append({"cls": r["cls"], "pick": r["picked"],
                     "select": r["picked_select_sharpe"],
                     "confirm": r["picked_confirm_sharpe"],
                     "basket": r["basket"]["confirm"], "bar": r["luck_bar"],
                     "null_p": p, "dsr": r.get("dsr", {}).get("dsr"),
                     "verdict": r["verdict"], "why": r.get("why", {})})
    testable = [x for x in rows if x["null_p"] is not None]
    m = len(testable)
    ranked = sorted(testable, key=lambda x: x["null_p"])
    for i, x in enumerate(ranked, 1):
        x["bh_threshold"] = round(0.05 * i / m, 4)
        x["bh_pass"] = bool(x["null_p"] <= x["bh_threshold"])
    rej = 0
    for x in ranked:
        if x["bh_pass"]:
            rej = max(rej, ranked.index(x) + 1)
    for i, x in enumerate(ranked, 1):
        x["bh_pass"] = bool(i <= rej)

    lines = ["| class | pick | select | confirm | basket | bar | null p | DSR | BH | verdict |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for x in rows:
        bhx = next((y.get("bh_threshold") for y in ranked if y["cls"] == x["cls"]), None)
        lines.append(f"| {x['cls']} | `{x['pick']}` | {x['select']:.3f} | {x['confirm']:.3f} | "
                     f"{x['basket']:.3f} | {x['bar']:.3f} | {_p(x['null_p'])} | "
                     f"{_n(x['dsr'])} | {'yes' if x in ranked and x.get('bh_pass') else 'no'} | "
                     f"**{x['verdict']}** |")
    md = "\n".join(lines) + "\n"
    open(os.path.join(src, "summary.md"), "w", encoding="utf-8").write(md)
    json.dump({"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "classes": rows, "bh_m": m, "bh_rejections": rej},
              open(os.path.join(src, "summary.json"), "w", encoding="utf-8"), indent=1)
    print(md)
    print(f"BH across {m} classes: {rej} rejection(s) at FDR 5%")


def _p(v) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def _n(v) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cls")
    ap.add_argument("--seal-months", type=int, default=24)
    ap.add_argument("--null-draws", type=int, default=300)
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args()
    if args.summary:
        summary()
        return
    if not args.cls:
        ap.error("--cls or --summary is required")
    run(args.cls, args.seal_months, args.null_draws)


if __name__ == "__main__":
    main()
