"""FX carry: does the interest-rate differential pay, net of cost?

The review panel named this as a mechanism (a cash flow), not a price pattern.
Rules are fixed before the run:

  carry(A/B) = r_A - r_B, from FRED 3-month interbank rates (monthly).
  Each month: rank the pairs by carry, go long the top third of the non-USD
  currencies, short the bottom third (market neutral), equal notional.
  The vol filter the panel asked for: skip a pair when its 30-day realised
  volatility is above its own 1-year median.
  Cost: 7.53 bp round trip per unit of turnover (the FX class cost of record).

Judged on: full-period Sharpe, deflated Sharpe (DSR > 0.95 to pass), a
moving-block bootstrap CI, and a null that shuffles the carry ranks across
pairs each month, which destroys the ranking but keeps the exposure.

    python fx_carry_check.py [--draws 2000] [--out results/fx_carry.json]
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.request

import numpy as np
import pandas as pd

from stats_gate import dsr, block_bootstrap_ci, sharpe, empirical_p


def ann_sharpe(x) -> float:
    """Monthly returns to an annualised Sharpe."""
    s = sharpe(np.asarray(x, dtype=float))
    return 0.0 if s is None else s * (12 ** 0.5)

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL = os.path.join(HERE, "..", "..", "..", "data", "forex")

RATES = {  # FRED 3-month interbank rate, monthly, percent
    "USD": "IR3TIB01USM156N",
    "EUR": "IR3TIB01EZM156N",
    "JPY": "IR3TIB01JPM156N",
    "GBP": "IR3TIB01GBM156N",
    "AUD": "IR3TIB01AUM156N",
    "CAD": "IR3TIB01CAM156N",
    "CHF": "IR3TIB01CHM156N",
}
PAIRS = {  # name -> (base, quote); long base = long the non-USD leg
    "EURUSD": ("EUR", "USD"),
    "USDJPY": ("JPY", "USD"),   # inverted in the return calc
    "GBPUSD": ("GBP", "USD"),
    "AUDUSD": ("AUD", "USD"),
    "USDCAD": ("CAD", "USD"),   # inverted
    "USDCHF": ("CHF", "USD"),   # inverted
}
INVERTED = {"USDJPY", "USDCAD", "USDCHF"}
COST_BPS = 7.53


def fred(series: str, cache: str) -> pd.Series:
    if not os.path.exists(cache):
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Chrome/120"})
        with urllib.request.urlopen(req, timeout=30) as r:
            open(cache, "wb").write(r.read())
    df = pd.read_csv(cache)
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"])
    s = pd.to_numeric(df["value"], errors="coerce")
    s.index = df["date"]
    return s.dropna().sort_index()


def load_pair(name: str) -> pd.Series | None:
    fp = os.path.join(LOCAL, f"{name}.csv")
    if not os.path.exists(fp):
        return None
    df = pd.read_csv(fp)
    dcol = next((c for c in df.columns if "date" in c.lower()), None)
    col = next((c for c in df.columns if c.lower() in ("close", "adj close", "price")), None)
    if col is None:  # these local files name the column after the pair (e.g. "eurusd")
        col = next((c for c in df.columns if c != dcol), None)
    if not col or not dcol:
        return None
    df[dcol] = pd.to_datetime(df[dcol], errors="coerce", utc=True).dt.tz_localize(None)
    s = pd.to_numeric(df[col], errors="coerce")
    s.index = df[dcol]
    return s.dropna().sort_index()


def monthly(s: pd.Series) -> pd.Series:
    return s.resample("ME").last().dropna()


def run(draws: int, out_path: str) -> dict:
    cache = os.path.join(HERE, "results", "_fred")
    os.makedirs(cache, exist_ok=True)
    rates = {ccy: fred(sid, os.path.join(cache, sid + ".csv")) for ccy, sid in RATES.items()}

    px, vol_ok = {}, {}
    for name in PAIRS:
        s = load_pair(name)
        if s is None or len(s) < 700:
            print(f"  [skip] {name}: no local series")
            continue
        px[name] = monthly(s)
        rv = s.pct_change().rolling(30).std()
        med = rv.rolling(250).median()
        vol_ok[name] = (rv <= med)
    if len(px) < 4:
        raise SystemExit("not enough FX pairs")

    # carry in percent, monthly, forward-filled onto month ends
    carry = {}
    for name, (base, quote) in PAIRS.items():
        if name not in px:
            continue
        c = (rates[base].resample("ME").last() - rates[quote].resample("ME").last())
        carry[name] = c.reindex(px[name].index, method="ffill")

    names = sorted(px)
    idx = sorted(set().union(*[set(px[n].index) for n in names]))
    idx = pd.DatetimeIndex(idx)
    pxm = pd.DataFrame({n: px[n].reindex(idx).ffill() for n in names})
    cm = pd.DataFrame({n: carry[n].reindex(idx).ffill() for n in names})
    vm = pd.DataFrame({n: vol_ok[n].reindex(idx, method="ffill").fillna(False).astype(bool)
                       for n in names})
    rets = pxm.pct_change()
    # return of a long position in the NON-USD currency
    sign = pd.Series({n: -1.0 if n in INVERTED else 1.0 for n in names})
    ccy_ret = rets * sign

    keep = vm & cm.notna()
    cm_masked = cm.where(keep)
    rank = cm_masked.rank(axis=1, ascending=False, na_option="keep")
    n_valid = keep.sum(axis=1)
    k = np.maximum(1, (n_valid // 3))

    def weights_from(ranks: pd.DataFrame, kk: pd.Series) -> pd.DataFrame:
        long_mask = ranks.le(kk, axis=0)
        short_mask = ranks.gt(ranks.max(axis=1) - kk, axis=0)
        w = long_mask.astype(float) - short_mask.astype(float)
        gross = w.abs().sum(axis=1).replace(0, np.nan)
        return w.div(gross, axis=0).fillna(0.0)   # unit gross, market neutral

    def net_returns(w: pd.DataFrame) -> pd.Series:
        r = (w.shift(1) * ccy_ret).sum(axis=1)
        turn = (w - w.shift(1)).abs().sum(axis=1).fillna(0.0)
        return (r - turn * COST_BPS / 1e4).dropna()

    w = weights_from(rank, k)
    net = net_returns(w)
    ann = 12.0
    sh = ann_sharpe(net.to_numpy())
    years = len(net) / ann
    # 12 = 6 pairs x 2 variants (long-short, long-only) studied in this family
    d = dsr(net.to_numpy(), n_trials=12)
    ci = block_bootstrap_ci(net.to_numpy(), sharpe, block=12,
                            draws=min(2000, max(400, draws)))
    lo, hi = (ci["lo"] or 0.0) * (12 ** 0.5), (ci["hi"] or 0.0) * (12 ** 0.5)

    rng = np.random.default_rng(2026)
    null_sh = []
    for _ in range(min(draws, 800)):
        perm = rank.copy()
        for i in range(len(perm)):
            row = perm.iloc[i].to_numpy()
            ok = ~np.isnan(row)
            if ok.sum() > 1:
                perm.iloc[i, ok] = rng.permutation(row[ok])
        nw = weights_from(perm, k)
        nn = net_returns(nw)
        if len(nn) > 24:
            null_sh.append(ann_sharpe(nn.to_numpy()))
    arr = np.array(null_sh)
    p = empirical_p(arr, sh)

    long_only = net_returns(weights_from(rank, k).clip(lower=0).div(
        weights_from(rank, k).clip(lower=0).abs().sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0))

    result = {
        "generated_utc": pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pairs": names, "months": int(len(net)), "years": round(years, 2),
        "cost_bps": COST_BPS, "avg_gross": float(w.abs().sum(axis=1).mean()),
        "annual_turnover": round(float((w - w.shift(1)).abs().sum(axis=1).mean() * ann), 2),
        "long_short": {"sharpe": round(sh, 3), "total": round(float((1 + net).prod() - 1), 4),
                       "dsr": round(d["dsr"], 4), "ci95": [round(lo, 3), round(hi, 3)],
                       "null_p50": round(float(np.percentile(arr, 50)), 3) if len(arr) else None,
                       "p_value": round(p, 4), "null_draws": int(len(arr))},
        "long_only": {"sharpe": round(ann_sharpe(long_only.to_numpy()), 3),
                      "total": round(float((1 + long_only).prod() - 1), 4)},
        "null": "carry ranks permuted across pairs each month, exposure and cost unchanged",
        "verdict": ("PASS" if (d["dsr"] > 0.95 and p < 0.05 and lo > 0) else "FAIL"),
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)
    print(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=2000)
    ap.add_argument("--out", default=os.path.join(HERE, "results", "fx_carry.json"))
    a = ap.parse_args()
    run(a.draws, a.out)
