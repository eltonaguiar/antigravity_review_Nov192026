#!/usr/bin/env python3
"""Crypto perp funding carry (delta-neutral, long spot / short perp) — pre-registered family.

Reads raw Binance USD-M funding (data/binance_funding/*.csv) and daily spot/perp klines
(data/binance_klines/{SYM}_{spot,perp}.csv). Protocol: docs/PREREG_crypto_funding_carry_20261214.md.

IS = 2021-01-02..2023-12-31, OOS = 2024-01-01..2026-12-03, single look, 10 pre-registered configs.

Usage: python tools/crypto_funding_carry.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from tools.mdd_block_bootstrap import rf_series  # noqa: E402

SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT",
        "LTCUSDT", "LINKUSDT", "AVAXUSDT", "DOTUSDT", "TRXUSDT"]
IS_END = "2023-12-31"
OOS_START = "2024-01-01"
COST_ONE_WAY = 15e-4   # per unit pair notional per rebalance (covers both legs)


def _read(path):
    return pd.read_csv(path)


def load_panel(syms=SYMS):
    fund, s_close, p_close = {}, {}, {}
    for s in syms:
        f = _read(os.path.join(ROOT, "data", "binance_funding", s + ".csv"))
        f["date"] = pd.to_datetime(f["fundingTime"], unit="ms", utc=True).dt.tz_convert(None).dt.normalize()
        fund[s] = f.groupby("date")["fundingRate"].sum()
        for side, d in (("spot", s_close), ("perp", p_close)):
            k = _read(os.path.join(ROOT, "data", "binance_klines", f"{s}_{side}.csv"))
            k["date"] = pd.to_datetime(k["openTime"], unit="ms", utc=True).dt.tz_convert(None).dt.normalize()
            d[s] = k.set_index("date")["close"].astype(float)
    F = pd.DataFrame(fund).sort_index()
    S = pd.DataFrame(s_close).sort_index()
    P = pd.DataFrame(p_close).sort_index()
    idx = S.index.intersection(P.index).intersection(F.index)
    idx = idx[idx >= "2021-01-02"]
    F, S, P = F.loc[idx], S.loc[idx], P.loc[idx]
    return F, S, P


def evaluate(net, label):
    """net = daily net return Series. Returns full + IS + OOS stats."""
    def stats(x):
        if len(x) < 20:
            return {}
        eq = (1 + x).cumprod()
        yrs = len(x) / 252.0
        cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100 if yrs > 0 else 0.0
        sd = x.std()
        sharpe = (x.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0
        dd = (eq / eq.cummax() - 1).min() * 100
        return {"cagr_pct": round(float(cagr), 2), "sharpe": round(float(sharpe), 3),
                "max_dd_pct": round(float(dd), 2), "n_days": int(len(x))}

    out = {"label": label, "full": stats(net),
           "is": stats(net.loc[net.index <= IS_END]),
           "oos": stats(net.loc[net.index >= OOS_START]),
           "by_year": {str(y): round(float((1 + g).prod() - 1) * 100, 2)
                       for y, g in net.groupby(net.index.year)}}
    return out


def run_config(cfg, F, S, P, rf, cost=COST_ONE_WAY):
    """Weights decided at t close earn day t+1 return. cfg: dict with kind/k/freq."""
    idx = F.index
    sr = S.pct_change()
    pr = P.pct_change()
    basis = sr - pr                     # delta-neutral price P&L (long spot, short perp)
    gross = basis + F                    # + funding received when short perp
    reb = pd.Series(False, index=idx)
    if cfg["freq"] == "weekly":
        reb[np.asarray(idx.day_of_week) == 0] = True
    else:
        month = pd.Series(np.asarray(idx.month), index=idx)
        reb[month.ne(month.shift(1)).to_numpy()] = True
    if cfg["kind"] == "always":
        w_target = pd.DataFrame(1.0 / len(SYMS), index=idx, columns=F.columns)
    elif cfg["kind"] == "topk":
        tf = F.rolling(30).mean()
        w_target = pd.DataFrame(0.0, index=idx, columns=F.columns)
        for t in idx[reb]:
            row = tf.loc[t].dropna()
            if len(row) == 0:
                continue
            top = row.sort_values(ascending=False).index
            if cfg["k"] <= len(top) and row[top[:cfg["k"]]].mean() > 0:
                w_target.loc[t, top[:cfg["k"]]] = 1.0 / cfg["k"]
    elif cfg["kind"] == "bottomk":
        tf = F.rolling(30).mean()
        w_target = pd.DataFrame(0.0, index=idx, columns=F.columns)
        for t in idx[reb]:
            row = tf.loc[t].dropna()
            if len(row) == 0:
                continue
            bot = row.sort_values(ascending=True).index
            w_target.loc[t, bot[:cfg["k"]]] = 1.0 / cfg["k"]
    elif cfg["kind"] == "mean7":
        sig = F.rolling(7).mean().mean(axis=1)
        w_target = pd.DataFrame(0.0, index=idx, columns=F.columns)
        for t in idx[reb]:
            if sig.loc[t] > 0:
                w_target.loc[t] = 1.0 / len(SYMS)
    else:
        raise ValueError(cfg["kind"])
    # hold weights between rebalance dates (decided at t close, first applied to t+1 return)
    w = w_target.where(reb).ffill().fillna(0.0).shift(1).fillna(0.0)
    coin = (w * gross.fillna(0.0)).sum(axis=1)
    turnover = (w - w.shift(1).fillna(0.0)).abs().sum(axis=1)
    net = coin - turnover * cost
    # unallocated capital earns the T-bill rate
    cash_w = (1.0 - w.abs().sum(axis=1)).clip(lower=0.0)
    rf_d = rf.reindex(idx.normalize()).ffill().bfill().fillna(0.0)
    net = net + cash_w * rf_d
    return net, w


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    F, S, P = load_panel()
    rf = rf_series()
    configs = [{"name": "C1_all_monthly", "kind": "always", "freq": "monthly"}]
    for freq in ("weekly", "monthly"):
        for k in (2, 4, 6):
            configs.append({"name": f"C2_top{k}_{freq}", "kind": "topk", "k": k, "freq": freq})
    configs.append({"name": "C3_mean7_weekly", "kind": "mean7", "freq": "weekly"})
    for k in (2, 4):
        configs.append({"name": f"C4_bottom{k}_weekly", "kind": "bottomk", "k": k, "freq": "weekly"})

    rows = []
    for cfg in configs:
        net, w = run_config(cfg, F, S, P, rf)
        r = evaluate(net, cfg["name"])
        r["cfg"] = cfg
        r["in_market_days_pct"] = round(float((w.abs().sum(axis=1) > 0).mean() * 100), 1)
        rows.append(r)

    # cost sensitivity for the champion on 30 bps one-way
    champ = max(rows, key=lambda r: r["is"].get("sharpe", -99))
    net2, _ = run_config(champ["cfg"], F, S, P, rf, cost=30e-4)
    champ_x2 = evaluate(net2, champ["label"] + "_30bps")
    net0, _ = run_config(champ["cfg"], F, S, P, rf, cost=0.0)
    champ_0 = evaluate(net0, champ["label"] + "_0bps")

    cash_oos = float(rf.loc[OOS_START:].mean() * 252 * 100)
    o, isx = champ["oos"], champ["is"]
    passes = (o.get("sharpe", 0) >= 1.0 and o.get("cagr_pct", 0) >= cash_oos + 2.0
              and min(champ["by_year"].get(str(y), 0.0) for y in (2024, 2025, 2026)) > -5.0)
    out = {"as_of": "2026-12-14", "universe": SYMS, "n_trials": len(configs),
           "is_end": IS_END, "oos_start": OOS_START, "cost_one_way_bps": COST_ONE_WAY * 1e4,
           "cash_rate_oos_pct": round(cash_oos, 2),
           "champion_in_sample": champ["label"], "champion": champ,
           "champion_cost_30bps": champ_x2, "champion_cost_0bps": champ_0, "passes_prereg_rule": bool(passes),
           "rows": rows,
           "mean_funding_ann_pct_full": round(float(F.mean().mean() * 365 * 100), 2),
           "funding_ann_pct_by_year": {str(y): round(float(g.mean().mean() * 365 * 100), 2) for y, g in F.groupby(F.index.year)}}
    for r in rows:
        print("%-20s IS SR %6.2f CAGR %6.2f DD %7.2f | OOS SR %6.2f CAGR %6.2f DD %7.2f | inMkt %5.1f%%" % (
            r["label"], r["is"].get("sharpe", 0), r["is"].get("cagr_pct", 0), r["is"].get("max_dd_pct", 0),
            r["oos"].get("sharpe", 0), r["oos"].get("cagr_pct", 0), r["oos"].get("max_dd_pct", 0),
            r["in_market_days_pct"]))
    print("cash rate OOS %.2f%%/yr; mean raw funding %.2f%%/yr; champion %s; passes=%s" % (
        cash_oos, out["mean_funding_ann_pct_full"], champ["label"], passes))
    print("champion 30bps: OOS", champ_x2["oos"])
    if a.write:
        p = os.path.join(ROOT, "docs", "crypto_funding_carry.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", p)
    return out


if __name__ == "__main__":
    main()
