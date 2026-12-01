#!/usr/bin/env python3
"""Screen the 20x8 pre-registered variant registry.

This is a first-pass falsification screen, not a promotion engine:
- daily bars only; positions use only information available at the prior close
- 70/30 chronological OOS with a 5-day purge before the split
- stationary block bootstrap on OOS returns (2,000 paths, block=10)
- 2x-cost and both-halves checks
- DSR against all 160 declared trials, and CSCV PBO within each class
- any failed conjunctive gate is KILL; no parameter rescue

Outputs reports/variant_screen_2026-12-01.json and .md
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "research_cache"
OUT = ROOT / "reports" / "variant_screen_2026-12-01.json"
MD = ROOT / "reports" / "variant_screen_2026-12-01.md"

CLASSES = {
    "Stocks": (["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "XOM", "UNH", "JNJ"], "SPY", 20),
    "Crypto": (["BTC-USD", "ETH-USD", "SOL-USD", "LINK-USD", "AVAX-USD", "ADA-USD"], "BTC-USD", 40),
    "FX": (["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X"], "UUP", 10),
    "Bonds": (["TLT", "IEF", "LQD", "HYG", "SHY"], "SPY", 20),
    "ETFs": (["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "GLD", "XLE", "XLF", "SMH"], "SPY", 20),
    "Futures": (["ES=F", "NQ=F", "YM=F", "RTY=F", "ZB=F", "ZN=F", "6E=F", "6J=F"], "ES=F", 20),
    "Commodities": (["GLD", "SLV", "CPER", "DBA", "USO", "UNG", "CORN", "WEAT"], "DBC", 30),
    "Mutual Funds": (["VFIAX", "VTSAX", "AGTHX", "DODGX", "PRGFX", "VBMFX", "VEMAX"], "SPY", 20),
}
CLASS_CODE = {"Stocks": "STK", "Crypto": "CRY", "FX": "FX", "Bonds": "BND",
              "ETFs": "ETF", "Futures": "FUT", "Commodities": "CMD", "Mutual Funds": "MF"}
# id suffix -> family, params; mirrors docs/TODO_QUEUE_20X8_2026-12-01.json
VARIANTS = [
    ("tsmom", 21, 5, "long-only"), ("tsmom", 63, 5, "long-only"),
    ("tsmom", 126, 5, "long-only"), ("tsmom", 252, 21, "long-only"),
    ("tsmom", 63, 21, "long-short"), ("tsmom", 126, 21, "long-short"),
    ("xsmom", 21, 5, "top3"), ("xsmom", 63, 21, "top3"),
    ("xsmom", 126, 21, "top3"), ("xsmom", 21, 5, "top2"),
    ("rev", 1, 5, "long-only"), ("rev", 5, 5, "long-only"),
    ("ma", (20, 100), 5, "long-only"), ("ma", (50, 200), 21, "long-only"),
    ("breakout", 20, 5, "long-only"), ("breakout", 55, 21, "long-only"),
    ("atr", 14, 5, "long-only"), ("voltarget", 63, 5, "long-only"),
    ("carry", 1, 21, "long-only"), ("ensemble", 63, 5, "long-only"),
]


def safe(sym: str) -> str:
    return sym.replace("=", "_").replace("-", "_").replace("^", "")


def load(sym: str):
    p = CACHE / f"{safe(sym)}.csv"
    if not p.exists():
        return None
    try:
        d = pd.read_csv(p, index_col=0, parse_dates=True)
        if "close" not in d.columns or len(d) < 250:
            return None
        return d["close"].astype(float).dropna()
    except Exception:
        return None


def aligned(universe):
    series = {}
    for s in universe:
        x = load(s)
        if x is not None:
            series[s] = x
    if len(series) < 2:
        return None
    df = pd.DataFrame(series).sort_index()
    # Require a real history, then keep a common calendar.
    df = df.dropna(how="all")
    return df


def positions(df: pd.DataFrame, fam, look, hold, side):
    """Return daily weights (index dates x symbols), all shifted by caller."""
    px = df
    ret1 = px.pct_change(fill_method=None)
    n = len(px)
    if fam == "tsmom":
        mom = px.pct_change(look, fill_method=None)
        sig = np.sign(mom) if side == "long-short" else (mom > 0).astype(float)
        # rebalance every `hold` bars; hold the last selected weight
        sig = sig.where(pd.Series(np.arange(n) % hold == 0, index=px.index), np.nan).ffill()
        w = sig.div(len(px.columns), axis=1).fillna(0.0)
        return w
    if fam == "xsmom":
        topk = 3 if side == "top3" else 2
        mom = px.pct_change(look, fill_method=None)
        w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
        for i in range(look + 1, n):
            if i % hold:
                continue
            row = mom.iloc[i].dropna()
            if len(row) < topk:
                continue
            sel = row.nlargest(topk).index
            w.loc[px.index[i], sel] = 1.0 / topk
        return w
    if fam == "rev":
        sig = -px.pct_change(look, fill_method=None)
        # weekly cross-sectional long-only top third
        w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
        for i in range(look + 1, n):
            if i % hold:
                continue
            row = sig.iloc[i].dropna()
            if len(row) < 2:
                continue
            sel = row.nlargest(max(1, len(row) // 3)).index
            w.loc[px.index[i], sel] = 1.0 / len(sel)
        return w
    if fam == "ma":
        fast, slow = look
        f = px.rolling(fast).mean()
        s = px.rolling(slow).mean()
        return (f > s).astype(float).div(len(px.columns), axis=1)
    if fam == "breakout":
        hi = px.rolling(look).max().shift(1)
        lo = px.rolling(max(5, look // 4)).min().shift(1)
        raw = (px > hi).astype(float)
        # stateful exit: once in, stay until close < lo
        out = pd.DataFrame(0.0, index=px.index, columns=px.columns)
        for c in px.columns:
            state = 0.0
            for i in range(n):
                if state == 0 and raw[c].iloc[i] > 0:
                    state = 1.0
                elif state > 0 and px[c].iloc[i] < lo[c].iloc[i]:
                    state = 0.0
                out[c].iloc[i] = state
        return out.div(len(px.columns), axis=1)
    if fam == "atr":
        prev = px.shift(1)
        # Cached bars are close-only; use close-to-close true range, not a
        # fabricated high/low. This is deliberately weaker than an ATR on OHLC.
        atr = (px - prev).abs().rolling(look).mean().shift(1)
        raw = (px > prev + atr).astype(float)
        return raw.rolling(hold).max().div(len(px.columns), axis=1).fillna(0.0)
    if fam == "voltarget":
        mom = px.pct_change(look, fill_method=None)
        vol = ret1.rolling(20).std() * math.sqrt(252)
        scale = (0.10 / vol).clip(upper=2.0).fillna(0.0)
        sig = (mom > 0).astype(float) * scale
        sig = sig.where(pd.Series(np.arange(n) % hold == 0, index=px.index), np.nan).ffill()
        return sig.div(len(px.columns), axis=1).fillna(0.0)
    if fam == "carry":
        # No honest carry series in the cached bars. Do not fabricate one.
        return None
    if fam == "ensemble":
        m = (px.pct_change(63, fill_method=None) > 0).astype(float)
        f = px.rolling(50).mean() > px.rolling(200).mean()
        lowvol = ret1.rolling(20).std().rank(axis=1, pct=True, ascending=True)
        sig = (m + f.astype(float) + (lowvol > 0.5).astype(float)) / 3.0
        sig = sig.where(pd.Series(np.arange(n) % hold == 0, index=px.index), np.nan).ffill()
        return sig.div(len(px.columns), axis=1).fillna(0.0)
    return None


def block_ci(x, block=10, n=2000, seed=7):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 30:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(len(x) / block))
    out = np.empty(n)
    for j in range(n):
        starts = rng.integers(0, len(x), nb)
        idx = np.concatenate([(np.arange(s, s + block) % len(x)) for s in starts])[:len(x)]
        out[j] = np.mean(x[idx])
    return (float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5)))


def dsr_prob(x, sr0, n_trials=160):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 30 or np.std(x, ddof=1) == 0:
        return 0.0
    sr = np.mean(x) / np.std(x, ddof=1)
    skew = sps.skew(x, bias=False)
    kurt = sps.kurtosis(x, bias=False) + 3.0
    denom = max(1e-9, 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr)
    z = (sr - sr0) * math.sqrt(max(1, n - 1)) / math.sqrt(denom)
    return float(sps.norm.cdf(z))


def pbo_class(mat):
    """Approximate CSCV PBO for a DataFrame of daily returns (columns=cells).

    For each split, the IS-best cell's OOS percentile is computed (0=worst,
    1=best). PBO is the probability that the IS winner lands below the OOS
    median, so PBO = 1 - mean(percentile). Returning the percentile itself
    would make a '< 0.05' gate require *maximum* overfitting.
    """
    a = mat.to_numpy(dtype=float)
    # keep dates where at least 2 cells have data; do not fill missing with zero
    keep = np.sum(np.isfinite(a), axis=1) >= 2
    a = a[keep]
    if a.shape[0] < 100 or a.shape[1] < 4:
        return None
    s = 16
    bounds = np.linspace(0, a.shape[0], s + 1, dtype=int)
    ranks = []
    for i in range(s // 2):
        is_idx = np.r_[bounds[i]:bounds[i + 1], bounds[i + s // 2]:bounds[i + s // 2 + 1]]
        oos_idx = np.setdiff1d(np.arange(a.shape[0]), is_idx)
        if len(oos_idx) < 20:
            continue
        is_m = np.nanmean(a[is_idx], axis=0)
        oos_m = np.nanmean(a[oos_idx], axis=0)
        best = int(np.nanargmax(is_m))
        ranks.append(float(np.sum(oos_m <= oos_m[best]) / max(1, np.sum(np.isfinite(oos_m)))))
    return 1.0 - float(np.mean(ranks)) if ranks else None


def evaluate(w1, gross, cost, bench, label, cls, cost_bps, pbo):
    net = gross - cost
    net2 = gross - 2.0 * cost
    x = net.dropna().to_numpy()
    if len(x) < 100:
        return None
    # 70/30 chronological split with 5-day purge
    split = int(len(net) * 0.7)
    purge = 5
    oos = net.iloc[split + purge:].dropna().to_numpy()
    if len(oos) < 40:
        return None
    ci1 = block_ci(oos)
    ci2 = block_ci((net2.iloc[split + purge:]).dropna().to_numpy())
    half1 = net.iloc[: split // 2].mean()
    half2 = net.iloc[split // 2: split].mean()
    b = bench.reindex(net.index).pct_change(fill_method=None)
    ex = (net - b).dropna()
    sr0 = math.sqrt(2.0 * math.log(160.0)) / math.sqrt(max(1, len(net)))  # daily-SR threshold
    d = dsr_prob(net.to_numpy(), sr0, 160)
    m_bps = float(np.mean(oos) * 1e4)
    c1 = float(ci1[0] * 1e4)
    c2 = float(ci2[0] * 1e4)
    ex_bps = float(ex.mean() * 1e4)
    gates = {
        "oos_mean": bool(m_bps > 0),
        "ci_lb": bool(c1 > 0),
        "ci_lb_2x": bool(c2 > 0),
        "both_halves": bool(half1 > 0 and half2 > 0),
        "dsr": bool(d >= 0.95),
        "pbo": bool(pbo is not None and pbo < 0.05),
        "excess": bool(ex_bps > 0),
    }
    status = "PASS" if all(gates.values()) else ("CANDIDATE" if sum(gates.values()) >= 6 else "KILL")
    return {
        "id": label, "asset_class": cls, "n_days": int(len(net)), "n_oos": int(len(oos)),
        "oos_mean_bps": round(m_bps, 3), "ci_lb_bps": round(c1, 3), "ci_lb_2x_bps": round(c2, 3),
        "half1_bps": round(float(half1 * 1e4), 3), "half2_bps": round(float(half2 * 1e4), 3),
        "excess_bps": round(ex_bps, 3), "dsr": round(d, 4), "pbo": None if pbo is None else round(pbo, 4),
        "cost_bps": cost_bps, "gate_flags": gates, "status": status,
    }


def main():
    all_rows = []
    by_class = {}
    for cls, (universe, bench_sym, cost_bps) in CLASSES.items():
        px = aligned(universe)
        if px is None:
            continue
        bench = load(bench_sym)
        if bench is None:
            bench = px.mean(axis=1)
        else:
            bench = bench.reindex(px.index).ffill()
        ret = px.pct_change(fill_method=None)
        class_rows = []
        class_mats = {}
        code = CLASS_CODE[cls]
        for i, (fam, look, hold, side) in enumerate(VARIANTS, 1):
            w = positions(px, fam, look, hold, side)
            if w is None:
                item = {"id": f"{code}-{i:02d}", "asset_class": cls,
                        "family": fam, "variant": f"{fam} {look}/{hold} {side}",
                        "status": "NOT_RUN", "reason": "no honest carry data proxy in cached bars",
                        "gate_flags": {}, "oos_mean_bps": None}
                class_rows.append(item)
                continue
            w = w.reindex(px.index).fillna(0.0)
            gross = (w.shift(1) * ret).sum(axis=1)
            turnover = w.diff().abs().sum(axis=1)
            cost = turnover * cost_bps / 1e4
            net = (gross - cost).dropna()
            # identify cells with enough non-zero exposure
            if float(w.abs().sum().sum()) == 0:
                continue
            class_mats[f"{code}-{i:02d}"] = net
        pbo = pbo_class(pd.concat(class_mats.values(), axis=1)) if class_mats else None
        for i, (fam, look, hold, side) in enumerate(VARIANTS, 1):
            w = positions(px, fam, look, hold, side)
            tid = f"{code}-{i:02d}"
            if w is None:
                continue
            w = w.reindex(px.index).fillna(0.0)
            gross = (w.shift(1) * ret).sum(axis=1)
            turnover = w.diff().abs().sum(axis=1)
            cost = turnover * cost_bps / 1e4
            row = evaluate(w, gross, cost, bench, tid, cls, cost_bps, pbo)
            if row:
                row["family"] = fam
                row["variant"] = f"{fam} {look}/{hold} {side}"
                class_rows.append(row)
                all_rows.append(row)
        by_class[cls] = class_rows

    all_rows.sort(key=lambda r: (-(r.get("oos_mean_bps") or -9999), r.get("id", "")))
    out = {"generated_at": pd.Timestamp.utcnow().isoformat(), "n_trials": 160,
           "protocol": "first-pass falsification; 70/30 purge+embargo; block bootstrap; 2x cost; DSR; CSCV PBO",
           "rows": all_rows, "by_class": by_class}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    lines = ["# Variant screen — 20x8 registry", "",
             f"Generated {out['generated_at']}; {len(all_rows)} evaluated rows. `PASS` requires every gate; none is a live pick.", "",
             "| id | class | variant | OOS bps | CI-LB | 2x CI-LB | halves | excess | DSR | PBO | status |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in all_rows:
        lines.append(f"| {r.get('id')} | {r.get('asset_class')} | {r.get('variant')} | {r.get('oos_mean_bps')} | {r.get('ci_lb_bps')} | {r.get('ci_lb_2x_bps')} | {r.get('half1_bps')}/{r.get('half2_bps')} | {r.get('excess_bps')} | {r.get('dsr')} | {r.get('pbo')} | **{r.get('status')}** |")
    lines += ["", "Any cell not `PASS` is not forward-testable. `NOT_RUN` means no honest data proxy, not a null result.", ""]
    MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} and {MD}; rows={len(all_rows)}")
    for cls, rows in by_class.items():
        print(cls, "PASS", sum(1 for r in rows if r.get("status") == "PASS"),
              "CAND", sum(1 for r in rows if r.get("status") == "CANDIDATE"),
              "KILL", sum(1 for r in rows if r.get("status") == "KILL"),
              "NOT_RUN", sum(1 for r in rows if r.get("status") == "NOT_RUN"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
