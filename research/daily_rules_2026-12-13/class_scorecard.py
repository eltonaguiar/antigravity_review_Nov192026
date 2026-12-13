"""Per-asset-class scorecard: which class has a strategy that survives cost?

Daily bars, one position per day, cost charged on turnover at the measured
per-class cost of record. Every strategy is judged out-of-sample only: the
first 60% of each series is never scored, and the ML challenger refits on an
expanding window with its label purged by the horizon.

Strategies
  C1 buy & hold (the baseline that matters)
  C3 momentum  (long when close > SMA200)
  C4 RSI2 reversion (long when RSI2 < 10, exit when RSI > 50)
  C6 50/200 cross
  ML logistic challenger (1-day and 5-day direction)

Class cost of record (round trip, from docs/COST_OF_RECORD.md in the audit repo):
  equity 12.07 bp, ETF 6.71 bp, bond ETF 0.61 bp, FX 7.53 bp,
  crypto 20 bp (lower bound of the 20-52 bp band), futures 8 bp (proxy).

Writes results/class_scorecard.json + results/class_ledger.jsonl
"""
from __future__ import annotations

import json
import math
import os
import time

# CPU guards (2026-12-13 incident): one thread, idle priority.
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

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)

HOME = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
COST = {"equity": 12.07, "etf": 6.71, "bond_etf": 0.61, "fx": 7.53,
        "crypto": 20.0, "futures": 8.0, "commodity": 12.0, "meme": 40.0}

LOCAL = {
    "equity": [("SPY", "results/SPY_daily.csv"), ("QQQ", "results/QQQ_daily.csv")],
    "crypto": [("BTC", "data/crypto/BTC_USD.csv"), ("ETH", "data/crypto/ETH_USD.csv"),
               ("SOL", "data/crypto/SOL_USD.csv"), ("BNB", "data/crypto/BNB_USD.csv")],
    "fx": [("EURUSD", "data/forex/EURUSD.csv"), ("USDJPY", "data/forex/USDJPY.csv"),
           ("GBPUSD", "data/forex/GBPUSD.csv")],
    "futures": [("ES", "data/futures/ES=F.csv"), ("NQ", "data/futures/NQ=F.csv")],
    "commodity": [("GC", "data/commodity/GC.csv"), ("CL", "data/commodity/CL.csv"),
                  ("SI", "data/commodity/SI.csv")],
    "meme": [("DOGE", "data/meme-coin/DOGE_USD.csv"), ("SHIB", "data/meme-coin/SHIB_USD.csv")],
}
YF = {"bond_etf": ["TLT", "IEF", "LQD", "HYG"]}


def load_series(fp: str, col_hint: str | None = None) -> pd.Series | None:
    path = fp if os.path.isabs(fp) else os.path.join(HOME, fp)
    if not os.path.exists(path) and not os.path.isabs(fp):
        alt = os.path.join(HOME, "edgeml_repo", fp)   # repo-local results/ live here
        if os.path.exists(alt):
            path = alt
    if not os.path.exists(path):
        print(f"  [skip] missing file: {path}", flush=True)
        return None
    df = pd.read_csv(path)
    date_col = next((c for c in df.columns if c.lower() in ("date", "timestamp", "datetime")), df.columns[0])
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce", utc=True).dt.tz_localize(None)
    df = df.dropna(subset=[date_col]).set_index(date_col).sort_index()
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not num:
        return None
    col = col_hint if col_hint in num else ("close" if "close" in num else num[0])
    s = df[col].astype(float).replace([np.inf, -np.inf], np.nan).dropna()
    return s[~s.index.duplicated(keep="last")]


def yf_series(t: str) -> pd.Series | None:
    try:
        import yfinance as yf
        d = yf.download(t, start="2005-01-01", progress=False, auto_adjust=True)
        if d is None or d.empty:
            return None
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        s = d["Close"].dropna()
        s.index = pd.to_datetime(s.index).tz_localize(None)
        return s
    except Exception:
        return None


def sharpe(r: np.ndarray, ann: float = 252.0) -> float:
    if len(r) < 20 or r.std(ddof=1) == 0:
        return 0.0
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ann))


def maxdd(r: np.ndarray) -> float:
    eq = np.cumprod(1 + r)
    peak = np.maximum.accumulate(eq)
    return float(((eq - peak) / peak).min())


def rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def positions(s: pd.Series) -> dict[str, pd.Series]:
    c = s
    r1 = c.pct_change()
    pos = {}
    pos["C1_buy_hold"] = pd.Series(1.0, index=c.index)
    pos["C3_momentum"] = (c > c.rolling(200).mean()).astype(float)
    r2 = rsi(c, 2)
    state, out = 0.0, []
    for v in r2.fillna(50).to_numpy():
        if v < 10:
            state = 1.0
        elif v > 50:
            state = 0.0
        out.append(state)
    pos["C4_rsi2"] = pd.Series(out, index=c.index)
    pos["C6_cross"] = (c.rolling(50).mean() > c.rolling(200).mean()).astype(float)
    # 5-day reversion: long when 5-day return is in the bottom decile of the trailing year
    r5 = c.pct_change(5)
    thr = r5.rolling(252).quantile(0.10)
    pos["C4b_rev5"] = (r5 < thr).astype(float)
    return pos, r1


def ml_position(s: pd.Series, H: int) -> pd.Series:
    """Logistic challenger on causal features; expanding fit, purged labels."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline

    c = s
    f = pd.DataFrame(index=c.index)
    for n in (1, 2, 5, 10, 20, 60):
        f[f"ret{n}"] = c.pct_change(n)
    f["vol20"] = f["ret1"].rolling(20).std()
    f["rsi14"] = rsi(c, 14) / 100
    sma20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    f["bb"] = (c - sma20) / (2 * sd20.replace(0, np.nan))
    f["d_sma50"] = c / c.rolling(50).mean() - 1
    f["d_sma200"] = c / c.rolling(200).mean() - 1
    tr = pd.concat([(c - c.shift()).abs()] * 1, axis=1).max(axis=1)
    f["atr"] = tr.rolling(14).mean() / c
    f["dow"] = c.index.dayofweek.astype(float)
    fwd = c.shift(-H) / c - 1
    y = (fwd > 0).astype(float)
    ok = f.notna().all(axis=1) & fwd.notna()
    n = len(c)
    start = int(n * 0.6)
    pos = pd.Series(0.0, index=c.index)
    refit = 20
    model = None
    for i in range(start, n - H):
        if not ok.iloc[i]:
            continue
        if model is None or (i % refit == 0):
            cut = i - H - 1
            tr_idx = np.flatnonzero(ok.to_numpy()[:cut])
            if len(tr_idx) < 400:
                continue
            ytr = y.to_numpy()[tr_idx]
            if len(np.unique(ytr)) < 2:
                continue
            model = make_pipeline(StandardScaler(),
                                  LogisticRegression(C=0.05, max_iter=500))
            model.fit(f.to_numpy()[tr_idx], ytr)
        p = model.predict_proba(f.to_numpy()[i:i + 1])[0, 1]
        pos.iloc[i] = 1.0 if p > 0.55 else 0.0
    return pos


def score(pos: pd.Series, r1: pd.Series, cost_bps: float) -> dict:
    p = pos.shift(1).fillna(0.0)                 # decide on close t, hold t+1
    turn = p.diff().abs().fillna(abs(p.iloc[0]) if len(p) else 0.0)
    net = p * r1 - turn * (cost_bps / 1e4)
    start = int(len(net) * 0.6)
    seg = net.iloc[start:].dropna()              # out-of-sample only
    if seg.empty:
        return {"sharpe": 0.0, "total": 0.0, "maxdd": 0.0, "hit": 0.0,
                "exposure": 0.0, "n_days": 0}
    r = seg.to_numpy(dtype=float)
    traded = (p.reindex(seg.index) != 0).to_numpy()
    hit = float((r[traded] > 0).mean()) if traded.any() else 0.0
    return {"sharpe": round(sharpe(r), 3), "total": round(float(np.prod(1 + r) - 1), 4),
            "maxdd": round(maxdd(r), 4), "hit": round(hit, 3),
            "exposure": round(float(traded.mean()), 3), "n_days": int(len(r))}


def main() -> None:
    out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "cost_bps_round_trip": COST, "classes": {}}
    for cls, items in LOCAL.items():
        for sym, fp in items:
            s = load_series(fp)
            if s is None or len(s) < 600:
                continue
            out["classes"].setdefault(cls, {})[sym] = _run_symbol(s, COST[cls], cls)
    for cls, tickers in YF.items():
        for t in tickers:
            s = yf_series(t)
            if s is None or len(s) < 600:
                continue
            out["classes"].setdefault(cls, {})[t] = _run_symbol(s, COST[cls], cls)

    # write the raw card first, so a later failure cannot lose the scan
    with open(os.path.join(RESULTS, "class_scorecard.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    # per-class summary: best strategy vs buy & hold, and the improvement
    summary = {}
    for cls, syms in out["classes"].items():
        rows = [v for v in syms.values() if "strategies" in v]
        if not rows:
            continue
        bh_vals = [r["strategies"]["C1_buy_hold"]["sharpe"] for r in rows
                   if "sharpe" in r["strategies"]["C1_buy_hold"]]
        if not bh_vals:
            continue
        bh = np.mean(bh_vals)
        best = {}
        names = {n for r in rows for n in r["strategies"]}
        for name in names:
            if name == "C1_buy_hold":
                continue
            vals = [r["strategies"][name]["sharpe"] for r in rows
                    if "sharpe" in r["strategies"].get(name, {})]
            if vals:
                best[name] = float(np.mean(vals))
        bname = max(best, key=best.get) if best else None
        summary[cls] = {
            "n_symbols": len(rows),
            "buy_hold_mean_sharpe": round(float(bh), 3),
            "best_strategy": bname,
            "best_mean_sharpe": round(best[bname], 3) if bname else None,
            "improvement_vs_buy_hold": round(best[bname] - float(bh), 3) if bname else None,
        }
    out["summary"] = summary

    with open(os.path.join(RESULTS, "class_scorecard.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    led = os.path.join(RESULTS, "class_ledger.jsonl")
    prev = {}
    if os.path.exists(led):
        for line in open(led, encoding="utf-8"):
            try:
                row = json.loads(line)
            except Exception:
                continue
            prev[row["class"]] = row.get("best_mean_sharpe", -9e9)
    with open(led, "a", encoding="utf-8") as fh:
        for cls, sm in summary.items():
            fh.write(json.dumps({
                "ts": out["generated_utc"], "class": cls,
                "best_strategy": sm["best_strategy"],
                "best_mean_sharpe": sm["best_mean_sharpe"],
                "buy_hold_mean_sharpe": sm["buy_hold_mean_sharpe"],
                "improvement_vs_buy_hold": sm["improvement_vs_buy_hold"],
                "prev_best": None if cls not in prev else round(prev[cls], 3),
                "delta_vs_prev": None if cls not in prev else
                    round(sm["best_mean_sharpe"] - prev[cls], 3),
            }) + "\n")

    print(f"{'class':10s} {'n':>3s} {'buy&hold':>9s} {'best':>18s} {'sharp':>6s} {'impr':>6s}")
    for cls, sm in summary.items():
        print(f"{cls:10s} {sm['n_symbols']:3d} {sm['buy_hold_mean_sharpe']:9.2f} "
              f"{str(sm['best_strategy']):>18s} {sm['best_mean_sharpe']:6.2f} "
              f"{sm['improvement_vs_buy_hold']:+6.2f}")


def _run_symbol(s: pd.Series, cost_bps: float, cls: str) -> dict:
    pos, r1 = positions(s)
    res = {"start": str(s.index[0].date()), "end": str(s.index[-1].date()),
           "bars": int(len(s)), "strategies": {}}
    for name, p in pos.items():
        res["strategies"][name] = score(p, r1, cost_bps)
    for H in (1, 5):
        try:
            res["strategies"][f"ML_logit_h{H}"] = score(ml_position(s, H), r1, cost_bps)
        except Exception as exc:                     # keep the card even if ML fails
            res["strategies"][f"ML_logit_h{H}"] = {"error": f"{type(exc).__name__}: {exc}"}
    return res


if __name__ == "__main__":
    main()
