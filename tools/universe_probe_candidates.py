#!/usr/bin/env python3
"""Point-in-time / broader-universe probe for six hub candidates.

WHY THIS EXISTS
---------------
Six hub rows were filed on hand-picked, hindsight-friendly universes:

    ETF-SWEEP-1 / ETF-SWEEP-2   5 ETFs  (SPY, QQQ, GLD, TLT, IWM)
    HEN-TAC-EQ-RSI2             3 stocks (AAPL, MSFT, NVDA)
    HRV-EQU-1                   5 names (NVDA, MSFT, AAPL, SPY, QQQ)
    HERMES-N02                  3 coins (BTC, ETH, SOL)
    R3-MIMO                     6 coins (BTC, ETH, SOL, LTC, XRP, BNB)

Those are the biggest winners of the sample. The earlier
tools/universe_survivorship_probe.py showed that MOM12 and DONCH55 did not
survive a point-in-time re-run. This probe asks the same question of the six
rows that were still listed as the best paper candidates on 2026-12-27.

WHAT RUNS
---------
For each row the SAME rule, parameters and cost are run twice:

  filed        the universe the ledger actually traded
  point_in_time  the tracked panel the repo holds, with each symbol eligible
                 only from its own first tracked bar (no symbol admitted on
                 later performance, none dropped retroactively)

Stock / ETF rows use daily OHLC. Crypto rows use daily closes only, because
the tracked 56-symbol crypto panel (data/binance_perp_daily) carries
openTime+close only: the crypto arms keep the signal, hold and cost, use a
next-close entry, and drop the intrabar ATR stop. That deviation is declared
in every crypto result and makes the crypto arms a universe test, not a
re-run of the filed ledger. The exact filed rule is still reproduced on
BTC-USD and ETH-USD (the two coins with tracked OHLC) to show engine fidelity.

DECISION RULE (declared before the numbers were read)
-----------------------------------------------------
A candidate KEEPS ITS EDGE on the point-in-time panel only when all of these
hold on that panel:

  1. mean net %/trade > 0 and >= 50% of the same-mechanics baseline mean
     (the magnitude must survive, not just the sign);
  2. entry-date clustered t >= 2.0 (same-day cross-sectional entries count
     once - these rules fire on many symbols on the same bar);
  3. greedy non-overlapping mean > 0 (one position at a time);
  4. 70/30 chronological OOS split mean > 0 (last 30% of the
     non-overlapping subset).

Otherwise the row FAILS (edge not kept), and the failed conditions are listed.
These are screening bars, not proof: snapshot replay is in-sample only.

USAGE
    python tools/universe_probe_candidates.py
Writes docs/strategy_hub/reports/universe_probe_candidates.{json,md}.
"""
from __future__ import annotations

import glob
import importlib.util
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OHLCV = os.path.join(REPO, "docs", "research", "asset-class-strategies", "data_ohlcv")
HUB_SCAN = os.path.join(REPO, "data", "cache", "hub_scan")
PERP = os.path.join(REPO, "data", "binance_perp_daily")
ENGINE = os.path.join(REPO, "docs", "code", "tools", "ta_candle_sweep.py")
HUB = os.path.join(REPO, "docs", "strategies_hub.json")
OUT_JSON = os.path.join(REPO, "docs", "strategy_hub", "reports", "universe_probe_candidates.json")
OUT_MD = os.path.join(REPO, "docs", "strategy_hub", "reports", "universe_probe_candidates.md")

# ----------------------------------------------------------------- universes
U_SWEEP = ["SPY", "QQQ", "GLD", "TLT", "IWM"]
U_RSI2 = ["AAPL", "MSFT", "NVDA"]
U_HRV_EQU = ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]
U_HERMES_N02 = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
U_R3 = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "LTCUSDT", "XRPUSDT", "BNBUSDT"]

# ----------------------------------------------------------------- loaders
def load_scan(sym):
    f = os.path.join(HUB_SCAN, f"{sym}_1d.csv")
    d = pd.read_csv(f)
    d.columns = [c.strip().lower() for c in d.columns]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).set_index("date").sort_index()
    for c in ("open", "high", "low", "close", "volume"):
        d[c] = pd.to_numeric(d.get(c), errors="coerce")
    d = d.dropna(subset=["open", "high", "low", "close"])
    return d[~d.index.duplicated(keep="last")]


def load_ohlcv(name):
    d = pd.read_csv(os.path.join(OHLCV, f"{name}_ohlcv.csv"))
    d["Date"] = pd.to_datetime(d["ts"], unit="s")
    d = d.set_index("Date").sort_index()
    d = d[~d.index.duplicated(keep="last")]
    return d[["open", "high", "low", "close", "volume"]].astype(float)


def load_perp(sym):
    d = pd.read_csv(os.path.join(PERP, f"{sym}.csv"))
    d["Date"] = pd.to_datetime(d["openTime"], unit="ms")
    d = d.set_index("Date").sort_index()
    s = pd.Series(pd.to_numeric(d["close"], errors="coerce").values, index=d.index).dropna()
    return s[~s.index.duplicated(keep="last")]


def etf_panel():
    names = [os.path.basename(f)[:-10] for f in sorted(glob.glob(os.path.join(OHLCV, "*_ohlcv.csv")))]
    names = [n for n in names if n not in ("BTC_USD", "ETH_USD")]
    return {n: load_ohlcv(n) for n in names}


def perp_panel():
    syms = sorted(os.path.basename(f)[:-4] for f in glob.glob(os.path.join(PERP, "*.csv")))
    return syms, pd.DataFrame({s: load_perp(s) for s in syms}).sort_index()


def load_engine():
    spec = importlib.util.spec_from_file_location("ta_candle_sweep_probe", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ----------------------------------------------------------------- statistics
def tstat(xs):
    xs = np.asarray([x for x in xs if x is not None], float)
    if len(xs) < 2:
        return None
    sd = xs.std(ddof=1)
    return float(xs.mean() / (sd / math.sqrt(len(xs)))) if sd > 0 else None


def clustered_t(trades, key="net_pct"):
    if not trades:
        return None
    s = pd.Series([t[key] for t in trades], index=[str(t["entry_ts"])[:10] for t in trades])
    m = s.groupby(level=0).mean()
    return tstat(m.values)


def greedy_nonoverlap(trades):
    out, last = [], None
    for t in sorted(trades, key=lambda x: (x["entry_ts"], x["exit_ts"])):
        if last is None or t["entry_ts"] >= last:
            out.append(t)
            last = t["exit_ts"]
    return out


def summarise(trades, key="net_pct"):
    if not trades:
        return {"n": 0}
    vals = [t[key] for t in trades]
    non = greedy_nonoverlap(trades)
    nv = [t[key] for t in non]
    cut = int(len(nv) * 0.7)
    pos = sum(x for x in vals if x > 0)
    neg = abs(sum(x for x in vals if x <= 0))
    return {
        "n": len(vals),
        "mean_pct": round(float(np.mean(vals)), 3),
        "t_iid": round(tstat(vals), 2) if tstat(vals) is not None else None,
        "t_entry_clustered": round(clustered_t(trades), 2) if clustered_t(trades) is not None else None,
        "pf": round(pos / neg, 2) if neg > 0 else None,
        "win_pct": round(100 * sum(1 for x in vals if x > 0) / len(vals), 1),
        "n_nonoverlap": len(nv),
        "mean_nonoverlap_pct": round(float(np.mean(nv)), 3) if nv else None,
        "t_nonoverlap": round(tstat(nv), 2) if tstat(nv) is not None else None,
        "oos_split_n": len(nv) - cut,
        "oos_split_mean_pct": round(float(np.mean(nv[cut:])), 3) if len(nv) > cut else None,
        "oos_split_t": round(tstat(nv[cut:]), 2) if len(nv) - cut >= 2 and tstat(nv[cut:]) is not None else None,
        "window": [min(t["entry_ts"] for t in trades), max(t["exit_ts"] for t in trades)],
        "symbols_traded": len({t["symbol"] for t in trades}),
    }


def decide(pit, baseline_mean, key_required=True):
    """Apply the declared decision rule. Returns (verdict, failed list)."""
    failed = []
    if not pit or pit.get("n", 0) < 30:
        return "FAILS_EDGE", ["fewer than 30 trades on the point-in-time panel"]
    if not (pit["mean_pct"] > 0):
        failed.append("mean %/trade <= 0")
    elif pit["mean_pct"] < 0.5 * baseline_mean:
        failed.append("mean retention %.0f%% < 50%% of baseline" % (100 * pit["mean_pct"] / baseline_mean))
    if pit.get("t_entry_clustered") is None or pit["t_entry_clustered"] < 2.0:
        failed.append("entry-date clustered t %s < 2.0" % pit.get("t_entry_clustered"))
    if pit.get("mean_nonoverlap_pct") is None or pit["mean_nonoverlap_pct"] <= 0:
        failed.append("greedy non-overlap mean <= 0")
    if pit.get("oos_split_mean_pct") is None or pit["oos_split_mean_pct"] <= 0:
        failed.append("70/30 OOS split mean <= 0")
    return ("KEEPS_EDGE" if not failed else "FAILS_EDGE"), failed


# ----------------------------------------------------------------- rules
def sweep_engine(frames, lookback, skip, topn=3, hold_days=42, step=21, cost=8):
    """Exact rules of docs/code/tools/etf_momentum_sweep.py:topn_momentum
    (all universe members present; same rebalance loop and signal bar)."""
    cal = frames["SPY"]
    r = {s: d["close"].pct_change(lookback).shift(skip) for s, d in frames.items()}
    R = pd.DataFrame(r).dropna()
    out = []
    for i in range(0, len(cal) - hold_days - 2, step):
        pos = R.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        top = R.iloc[pos].nlargest(topn).index
        for s in top:
            df = frames[s]
            p = df.index.searchsorted(cal.index[i])
            if p >= len(df) - hold_days - 1:
                continue
            e = float(df["open"].iloc[p]); x = float(df["open"].iloc[p + hold_days])
            g = (x / e - 1) * 100
            out.append(dict(symbol=s, entry_ts=str(df.index[p].date()), exit_ts=str(df.index[p + hold_days].date()),
                            gross_pct=round(g, 4), net_pct=round(g - cost / 100, 4)))
    return out


def sweep_pit(frames, lookback, skip, topn=3, hold_days=42, step=21, cost=8, since=None):
    """Same top-N momentum rule on a point-in-time universe: at each rebalance
    the ranking is taken over the symbols that already have their own
    lookback+skip history at the previous tracked bar. No symbol is admitted on
    later performance and none is dropped retroactively."""
    cal = frames["SPY"]
    mom = pd.DataFrame({s: d["close"].pct_change(lookback).shift(skip) for s, d in frames.items()})
    out = []
    for i in range(0, len(cal) - hold_days - 2, step):
        sig_date = cal.index[i]
        pos = mom.index.searchsorted(sig_date) - 1
        if pos < 0:
            continue
        row = mom.iloc[pos].dropna()
        if len(row) < topn:
            continue
        for s in row.nlargest(topn).index:
            df = frames[s]
            p = df.index.searchsorted(sig_date)
            if p <= 0 or p >= len(df) - hold_days - 1:
                continue
            if since and str(df.index[p].date()) < since:
                continue
            e = float(df["open"].iloc[p]); x = float(df["open"].iloc[p + hold_days])
            g = (x / e - 1) * 100
            out.append(dict(symbol=s, entry_ts=str(df.index[p].date()), exit_ts=str(df.index[p + hold_days].date()),
                            gross_pct=round(g, 4), net_pct=round(g - cost / 100, 4)))
    return out


def rsi2_arm(eng, frames, cost=10):
    tr = []
    for s, d in frames.items():
        x = eng.indicators(d)
        tr += eng.backtest(d, x, lambda d, x: x["rsi2"] < 10, 1, 5, 2.0, cost, s)
    return tr


def replay_time_exit(df, sig, cost_bps, hold, name, start=None):
    """Next-open entry, close exit at hold bars, no stop (HRV-EQU-1 rule)."""
    if start:
        df = df[df.index >= start]
    o, c = df["open"], df["close"]
    sig = pd.Series(sig).reindex(df.index).fillna(False).astype(bool)
    tr, pos = [], None
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and bool(sig.get(t, False)):
            pos = dict(ei=i, ets=df.index[i], epx=float(o.iloc[i])); continue
        if pos is None:
            continue
        if i >= pos["ei"] + hold:
            px = float(c.iloc[i]); g = (px / pos["epx"] - 1) * 100
            tr.append(dict(symbol=name, entry_ts=str(pos["ets"].date()), exit_ts=str(df.index[i].date()),
                           gross_pct=round(g, 4), net_pct=round(g - cost_bps / 100, 4)))
            pos = None
    return tr


def sma(s, n):
    return s.rolling(n).mean()


def rvolf(df, n=20):
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)


def hrv_arm(frames, cost=10, start="2012-01-01"):
    tr = []
    for s, df in frames.items():
        d = df[df.index >= start]
        rv = rvolf(d, 20)
        thr = rv.rolling(252).quantile(0.20)
        sig = (rv < thr) & (d["close"] > sma(d["close"], 100)) & (d["close"] > d["close"].shift(1))
        tr += replay_time_exit(df, sig, cost, 30, s, start=start)
    return tr


def atr_rolling(df, n=14):
    hh, ll, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr_ = pd.concat([hh - ll, (hh - pc).abs(), (ll - pc).abs()], axis=1).max(axis=1)
    return tr_.rolling(n).mean()


def n02_ohlc(df, name, hold=20, atr_mult=2.0, cost_bps=20):
    """Exact HERMES-N02 rule from docs/code/tools/lab_hermes_edge_final.py."""
    a = atr_rolling(df)
    o, hi, lo, c = df["open"], df["high"], df["low"], df["close"]
    sig = (c > sma(c, 50)).fillna(False).astype(bool)
    ss = set(sig[sig].index)
    tr, pos = [], None
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in ss:
            e = float(o.iloc[i])
            stop = e - atr_mult * a.iloc[i - 1] if not math.isnan(a.iloc[i - 1]) else None
            pos = dict(ei=i, ets=df.index[i], epx=e, stop=stop); continue
        if pos is None:
            continue
        exit_i = reason = px = None
        if pos["stop"] is not None and lo.iloc[i] <= pos["stop"]:
            exit_i, reason, px = i, "STOP", pos["stop"]
        if exit_i is None and i >= pos["ei"] + hold:
            exit_i, reason, px = i, "TIME", float(c.iloc[i])
        if exit_i is not None:
            g = (px / pos["epx"] - 1) * 100
            tr.append(dict(symbol=name, entry_ts=str(pos["ets"].date()), exit_ts=str(df.index[exit_i].date()),
                           exit_reason=reason, gross_pct=round(g, 4), net_pct=round(g - cost_bps / 100, 4)))
            pos = None
    return tr


def n02_close_pit(px, syms, hold=20, cost_bps=20):
    """HERMES-N02 on daily closes only: close > SMA50, enter next close, exit
    close at +20 bars, no intrabar stop. One position per symbol."""
    out = []
    for s in syms:
        c = px[s].dropna()
        sig = c > c.rolling(50).mean()
        busy_until = -1
        for i in range(len(c) - 1):
            if not bool(sig.iloc[i]):
                continue
            j = i + 1
            if j <= busy_until or j + hold >= len(c):
                continue
            g = (c.iloc[j + hold] / c.iloc[j] - 1) * 100
            out.append(dict(symbol=s, entry_ts=str(c.index[j].date()), exit_ts=str(c.index[j + hold].date()),
                            gross_pct=round(g, 4), net_pct=round(g - cost_bps / 100, 4)))
            busy_until = j + hold
    return out


def r3_close_pit(px, syms, hold=20, cost_bps=40, gate_sym="BTCUSDT"):
    """R3-MIMO on daily closes only: close > prior 20d high and close > SMA50,
    gated by BTC close > its 200d SMA, enter next close, hold 20 bars."""
    btc = px[gate_sym].dropna()
    gate = btc > btc.rolling(200).mean()
    out = []
    for s in syms:
        c = px[s].dropna()
        hi20 = c.rolling(20).max().shift(1)
        g = gate.reindex(c.index).fillna(False).astype(bool)
        sig = (c > hi20) & (c > c.rolling(50).mean()) & g
        busy_until = -1
        for i in range(len(c) - 1):
            if not bool(sig.iloc[i]):
                continue
            j = i + 1
            if j <= busy_until or j + hold >= len(c):
                continue
            gain = (c.iloc[j + hold] / c.iloc[j] - 1) * 100
            out.append(dict(symbol=s, entry_ts=str(c.index[j].date()), exit_ts=str(c.index[j + hold].date()),
                            gross_pct=round(gain, 4), net_pct=round(gain - cost_bps / 100, 4)))
            busy_until = j + hold
    return out


# ----------------------------------------------------------------- main
def main():
    hub = json.load(open(HUB, encoding="utf-8"))
    rows = {r["id"]: r for r in hub.get("strategies") or []}
    eng = load_engine()
    etfs = etf_panel()
    eq = {s: load_scan(s) for s in U_RSI2}
    all38 = {**eq, **etfs}
    perp_syms, PX = perp_panel()

    out = {
        "schema": "universe-probe-candidates/v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "question": ("Do ETF-SWEEP-1/2, HEN-TAC-EQ-RSI2, HRV-EQU-1, HERMES-N02 and R3-MIMO keep "
                     "their measured edge on a point-in-time / broader universe?"),
        "decision_rule": {
            "KEEPS_EDGE_if": ("on the point-in-time arm: mean > 0 and >= 50% of baseline mean; "
                             "entry-date clustered t >= 2.0; greedy non-overlap mean > 0; "
                             "70/30 OOS split mean > 0"),
            "note": "screening bars, not proof; snapshot replay is in-sample only",
        },
        "method": {
            "stock_and_etf_panels": {
                "etf_ohlc": "docs/research/asset-class-strategies/data_ohlcv/*_ohlcv.csv (35 ETFs, tracked)",
                "equity_ohlc": "data/cache/hub_scan/{AAPL,MSFT,NVDA}_1d.csv (tracked)",
                "point_in_time_rule": "a symbol is eligible only from its own first tracked bar; indicators use only data up to the signal bar",
            },
            "crypto_panel": {
                "data": "data/binance_perp_daily/<SYM>.csv (56 symbols, daily close only, 2021-01-01..2026-12-14)",
                "deviation": ("daily closes only: next-close entry, no intrabar ATR stop; signal, hold and cost unchanged. "
                              "The crypto arms therefore test universe selection, not the exact filed ledger."),
                "exact_rule_reproduction": "HERMES-N02 exact OHLC rule reproduced on BTC-USD and ETH-USD from data_ohlcv",
            },
        },
        "universes": {
            "filed_etf_5": U_SWEEP,
            "pit_etf_35": list(etfs.keys()),
            "filed_equity_3": U_RSI2,
            "pit_equity_etf_38": list(all38.keys()),
            "filed_hrv_5": U_HRV_EQU,
            "filed_crypto_3": U_HERMES_N02,
            "filed_crypto_6": U_R3,
            "pit_crypto_56": perp_syms,
        },
        "candidates": {},
    }

    # ---------------- ETF-SWEEP-1 / -2
    fr5 = {s: load_ohlcv(s) for s in U_SWEEP}
    for cid, lb, sk, since in [("ETF-SWEEP-1", 126, 21, "2005-06-30"),
                               ("ETF-SWEEP-2", 231, 0, "2005-10-28")]:
        filed = sweep_engine(fr5, lb, sk)
        pit_same = sweep_pit(etfs, lb, sk, since=since)
        pit_full = sweep_pit(etfs, lb, sk)
        sf, ps, pf_ = summarise(filed), summarise(pit_same), summarise(pit_full)
        v, failed = decide(ps, sf["mean_pct"])
        ev = rows[cid]["evidence"]
        out["candidates"][cid] = {
            "rule": rows[cid]["rule"], "cost_bps_rt": rows[cid]["cost_bps_rt"],
            "filed_ledger_published": {k: ev.get(k) for k in ("n", "mean_net_pct", "t_iid", "t", "pf", "window")},
            "reproduction_filed_5etf": sf,
            "point_in_time": {
                "primary_same_window_etf35": {**ps, "since": since},
                "full_history_etf35": pf_,
            },
            "decision": {"verdict": v, "failed": failed,
                         "primary_arm": "point_in_time.primary_same_window_etf35"},
            "reproduction_note": ("current tracked ETF panel ends 2026-12-11 vs the filed ledger's 2026-12-14; "
                                  "the last 3 rebalance trades are missing, so n is 765/753 vs 768/756 and the mean "
                                  "differs by 0.04pp"),
            "caveats": ("35-ETF tracked panel includes bond, FX, commodity and sector ETFs; top-3 of 35 is a "
                        "stronger selection than top-3 of 5. Non-overlap t is reported for transparency; a "
                        "3-position portfolio does not map one-to-one to one position at a time."),
        }

    # ---------------- HEN-TAC-EQ-RSI2
    filed = rsi2_arm(eng, eq)
    pit = rsi2_arm(eng, all38)
    sf, sp = summarise(filed), summarise(pit)
    v, failed = decide(sp, sf["mean_pct"])
    ev = rows["HEN-TAC-EQ-RSI2"]["evidence"]
    out["candidates"]["HEN-TAC-EQ-RSI2"] = {
        "rule": rows["HEN-TAC-EQ-RSI2"]["rule"], "cost_bps_rt": 10,
        "filed_ledger_published": {k: ev.get(k) for k in ("n", "mean_net_pct", "t", "t_iid", "pf", "win_pct", "window_ledger")},
        "reproduction_filed_3eq": sf,
        "point_in_time": {"pit_equity_etf_38": sp},
        "decision": {"verdict": v, "failed": failed},
        "caveats": ("no delisting-inclusive daily equity panel exists in the repo; the broad arm is the 3 "
                    "equities plus 35 tracked ETFs (mostly ETFs, lower-vol than single stocks). The engine "
                    "(docs/code/tools/ta_candle_sweep.py) is imported, not re-implemented."),
    }

    # ---------------- HRV-EQU-1
    filed = hrv_arm({s: load_scan(s) for s in U_HRV_EQU})
    pit = hrv_arm(all38)
    pit_etf = hrv_arm(etfs)
    sf, sp, spe = summarise(filed), summarise(pit), summarise(pit_etf)
    v, failed = decide(sp, sf["mean_pct"])
    ev = rows["HRV-EQU-1"]["evidence"]
    out["candidates"]["HRV-EQU-1"] = {
        "rule": rows["HRV-EQU-1"]["rule"], "cost_bps_rt": 10,
        "filed_ledger_published": {k: ev.get(k) for k in ("n", "mean_net_pct", "t", "t_clustered", "pf", "win_pct", "window")},
        "reproduction_filed_5name": sf,
        "point_in_time": {"pit_equity_etf_38": sp, "pit_etf_35": spe},
        "decision": {"verdict": v, "failed": failed},
        "caveats": ("filed ledger starts 2012-01-01 (data-window artifact); both arms slice at the same start. "
                    "Row cost_bps_rt is 10 (ledger uses 10bps per cost restatement; rule text says 5bps)."),
    }

    # ---------------- HERMES-N02
    filed_n02 = [t for t in rows["HERMES-N02"]["evidence"]["trades"]]
    btc = load_ohlcv("BTC_USD"); eth = load_ohlcv("ETH_USD")
    repro_btc = n02_ohlc(btc, "BTC-USD"); repro_eth = n02_ohlc(eth, "ETH-USD")
    f_btc = [t for t in filed_n02 if t["symbol"] == "BTC-USD"]
    f_eth = [t for t in filed_n02 if t["symbol"] == "ETH-USD"]
    base = n02_close_pit(PX, U_HERMES_N02)
    pit = n02_close_pit(PX, perp_syms)
    sb, sp = summarise(base), summarise(pit)
    v, failed = decide(sp, sb["mean_pct"])
    ev = rows["HERMES-N02"]["evidence"]
    out["candidates"]["HERMES-N02"] = {
        "rule": rows["HERMES-N02"]["rule"], "cost_bps_rt": 20,
        "filed_ledger_published": {k: ev.get(k) for k in ("n", "mean_net_pct", "t", "t_iid", "t_clustered", "pf", "win_rate", "window")},
        "exact_rule_reproduction_ohlc": {
            "BTC-USD": {"repro_n": len(repro_btc), "repro_mean_pct": round(float(np.mean([t["net_pct"] for t in repro_btc])), 3),
                        "filed_n": len(f_btc), "filed_mean_pct": round(float(np.mean([t["net_pct"] for t in f_btc])), 3)},
            "ETH-USD": {"repro_n": len(repro_eth), "repro_mean_pct": round(float(np.mean([t["net_pct"] for t in repro_eth])), 3),
                        "filed_n": len(f_eth), "filed_mean_pct": round(float(np.mean([t["net_pct"] for t in f_eth])), 3)},
            "SOL-USD": "no tracked OHLC series; exact rule not reproduced for SOL",
        },
        "reproduction_filed_3coin_close_only_2021plus": sb,
        "point_in_time": {"pit_crypto_56_close_only": sp},
        "decision": {"verdict": v, "failed": failed},
        "caveats": ("the 56-symbol panel starts 2021-01-01 and carries closes only, so this arm cannot "
                    "replay the filed 2014-2026 ledger; it compares 3 coins vs 56 coins over the same "
                    "2021-2026 window with the same close-only mechanics."),
    }

    # ---------------- R3-MIMO
    base = r3_close_pit(PX, U_R3)
    pit = r3_close_pit(PX, perp_syms)
    sb, sp = summarise(base), summarise(pit)
    v, failed = decide(sp, sb["mean_pct"])
    ev = rows["R3-MIMO"]["evidence"]
    out["candidates"]["R3-MIMO"] = {
        "rule": rows["R3-MIMO"]["rule"], "cost_bps_rt": 40,
        "filed_ledger_published": {k: ev.get(k) for k in ("n", "mean_net_pct", "t", "t_iid", "pf", "oos_t", "oos_mean_net_pct", "window")},
        "reproduction_filed_6coin_close_only_2021plus": sb,
        "point_in_time": {"pit_crypto_56_close_only": sp},
        "decision": {"verdict": v, "failed": failed},
        "caveats": ("the 56-symbol panel starts 2021-01-01 and carries closes only; the signal, BTC regime "
                    "gate, 20-bar hold and 40bps cost are kept, next-open entry becomes next-close, no stop "
                    "is used by this rule anyway. Compares 6 coins vs 56 coins over the same window."),
    }

    out["summary"] = {
        cid: {"verdict": c["decision"]["verdict"], "failed": c["decision"]["failed"]}
        for cid, c in out["candidates"].items()
    }
    out["keeps_edge"] = [cid for cid, c in out["candidates"].items() if c["decision"]["verdict"] == "KEEPS_EDGE"]

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    write_md(out)
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    for cid, c in out["candidates"].items():
        print(cid, c["decision"]["verdict"], "|", "; ".join(c["decision"]["failed"]) or "all bars passed")


def _fmt_row(cid, arm, s):
    return "| %s | %s | %d | %+.3f | %s | %s | %s | %+.3f | %s | %+.3f | %d |" % (
        cid, arm, s["n"], s["mean_pct"], s.get("t_iid"), s.get("t_entry_clustered"),
        s.get("pf"), s.get("mean_nonoverlap_pct"), s.get("t_nonoverlap"),
        s.get("oos_split_mean_pct") if s.get("oos_split_mean_pct") is not None else float("nan"),
        s.get("symbols_traded", 0))


def write_md(out):
    lines = [
        "# Universe probe - six hub candidates (point-in-time / broader universe)",
        "",
        "Generated %s by `tools/universe_probe_candidates.py`." % out["generated_utc"],
        "",
        "## Question",
        "",
        out["question"],
        "",
        "## Decision rule (declared before reading the numbers)",
        "",
        "A candidate KEEPS ITS EDGE only when, on the point-in-time arm:",
        "",
        "1. mean net %/trade > 0 and >= 50% of the same-mechanics baseline mean;",
        "2. entry-date clustered t >= 2.0 (same-day cross-sectional entries count once);",
        "3. greedy non-overlapping mean > 0 (one position at a time);",
        "4. 70/30 chronological OOS split mean > 0.",
        "",
        "These are screening bars, not proof. Snapshot replay is in-sample only.",
        "",
        "## Result",
        "",
        "| candidate | arm | n | mean % | t iid | t clustered | PF | non-ovl mean % | t non-ovl | OOS split mean % | symbols |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cid, c in out["candidates"].items():
        if "reproduction_filed_5etf" in c:
            lines.append(_fmt_row(cid, "filed 5 ETFs (repro)", c["reproduction_filed_5etf"]))
            lines.append(_fmt_row(cid, "PIT 35 ETFs, same window", c["point_in_time"]["primary_same_window_etf35"]))
            lines.append(_fmt_row(cid, "PIT 35 ETFs, full history", c["point_in_time"]["full_history_etf35"]))
        elif "reproduction_filed_3eq" in c:
            lines.append(_fmt_row(cid, "filed 3 equities (repro)", c["reproduction_filed_3eq"]))
            lines.append(_fmt_row(cid, "PIT 38 OHLC", c["point_in_time"]["pit_equity_etf_38"]))
        elif "reproduction_filed_5name" in c:
            lines.append(_fmt_row(cid, "filed 5 names (repro)", c["reproduction_filed_5name"]))
            lines.append(_fmt_row(cid, "PIT 38 OHLC", c["point_in_time"]["pit_equity_etf_38"]))
            lines.append(_fmt_row(cid, "PIT 35 ETFs only", c["point_in_time"]["pit_etf_35"]))
        elif "reproduction_filed_3coin_close_only_2021plus" in c:
            lines.append(_fmt_row(cid, "filed 3 coins, close-only 2021+", c["reproduction_filed_3coin_close_only_2021plus"]))
            lines.append(_fmt_row(cid, "PIT 56 coins, close-only 2021+", c["point_in_time"]["pit_crypto_56_close_only"]))
        elif "reproduction_filed_6coin_close_only_2021plus" in c:
            lines.append(_fmt_row(cid, "filed 6 coins, close-only 2021+", c["reproduction_filed_6coin_close_only_2021plus"]))
            lines.append(_fmt_row(cid, "PIT 56 coins, close-only 2021+", c["point_in_time"]["pit_crypto_56_close_only"]))
    lines += ["", "## Verdicts", ""]
    for cid, c in out["candidates"].items():
        d = c["decision"]
        lines.append("- **%s** - %s%s" % (
            cid, "KEEPS ITS EDGE" if d["verdict"] == "KEEPS_EDGE" else "FAILS (edge not kept)",
            "" if not d["failed"] else ": " + "; ".join(d["failed"])))
    lines += [
        "",
        "## What changed between the filed and point-in-time arms",
        "",
    ]
    for cid, c in out["candidates"].items():
        lines.append("- **%s**: %s" % (cid, c.get("caveats", "")))
    lines += [
        "",
        "## Limitations",
        "",
        "- No delisting-inclusive instrument is in any tracked panel. Symbol selection is no longer",
        "  performance-selected; closure survivorship (instruments that stopped trading) remains untested.",
        "- The crypto broad arm uses a 56-symbol daily close-only panel starting 2021-01-01; it cannot",
        "  replay the filed 2014+ ledger or the intrabar ATR stop. It compares 3/6 coins vs 56 coins over",
        "  the same window with the same close-only mechanics.",
        "- The stock/ETF broad arm uses the 35 tracked ETFs plus the 3 tracked equities; a wider daily",
        "  equity panel is not in the repo.",
        "- The probe measures rules as filed; a changed parameter or universe rule would be a new test.",
        "",
    ]
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))


if __name__ == "__main__":
    main()
