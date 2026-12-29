#!/usr/bin/env python3
"""Forward paper ledger, per-slot. Each slot is its own pre-registered claim and file.

Slot 1 (FUTURES, registered 2026-11-19): RSI(14) 50-70 long entry sized by target/predicted
volatility cuts max drawdown >=35% vs equal-weight buy-and-hold at <=50% return cost.

Slot 2 (COMMODITY, registered 2026-12-13): exposure = 0.20/predicted_vol capped at 1.5 cuts max
drawdown >=25% (-48.6% -> -33.8% in sample) while the daily return difference vs holding stays
above -0.10%/day. COMMODITY earned this slot because correcting the leverage cap and the zero cash
yield produced the project's only dominance result there; the paired t on its return difference was
-0.34, so the drawdown cut is the claim and the return cost is what needs watching forward.

Slot 3 (COMMODITY trail20, registered 2026-12-14): the same exposure rule as slot 2 but the
predicted volatility is the parameter-free 20-day trailing realised vol instead of the 5-feature
OLS. On the 2020-2026 panel this cuts max drawdown -48.6% -> -30.7% (36.8%) at a mean daily return
difference of -0.0097%/day (t -0.58), so the claim is again the drawdown cut. Registered as its own
slot because a registered claim is never edited; slot 2 stays open and untouched.

Slot 4 (EQUITY_ETF xsmom, registered 2026-12-14): long-only top-8 of the 25-name pre-registered
ETF universe by trailing 252-day return, weekly rebalance. Passed the pre-registered dominance rule
vs equal-weight hold out of sample (2019-2026: CAGR 13.82% vs 12.28%, maxDD -22.64% vs -34.32%,
Sharpe 0.85 vs 0.78). Candidate only, settled by the forward marks.

Slot 5 (CRYPTO crypto_funding_carry, registered 2026-12-15): delta-neutral perpetual funding
carry on BTC/ETH/BNB/XRP equal weight, monthly; per asset long spot + short perp only while the
trailing 30-day mean Binance perp funding is > 0, otherwise cash; 20 bps round-trip per
position-month. Registered from the pre-registered family's excess-vs-cash result (IS n=47 mean
+103.4bps/mo SR 0.578, DSR 1.000 at N=45/60; OOS n=35 mean +26.4bps/mo) - SUPERSEDED 2026-12-19:
independent replication (child_structural_premia.md) REFUTED those figures; replicated @20bp RT
(prereg split): IS +74.3bps/mo (n=36), OOS -4.3bps/mo (n=36), DSR 0.56/0.007 at N=45/60; year
anatomy 2021 +229.8, 2022 -4.1, 2023 -2.9, 2024 +24.0, 2025 -16.5, 2026 -20.3bps/mo. See
docs/risk_product_spec_crypto_funding_carry.json correction_note. excess-vs-BTC-buy-hold
failed (DSR 0.000) and is recorded INFORMATIONAL ONLY because the book is delta-neutral.

Slot 6 (EQUITY_ETF etf_sweep2, registered 2026-12-28): monthly rebalance, long the top-3
of the point-in-time ETF panel by 231-day momentum (skip 0), hold 42 trading days, 8 bps
round trip - the exact rule of hub row ETF-SWEEP-2 (top3_mom231_skip0_hold42) and of the
PIT probe in tools/universe_probe_candidates.py. The probe measured, on the 35-ETF PIT
panel over the same window: n 753, mean +1.371%/trade, entry-clustered t 2.44, PF 1.45 -
and, on greedily de-overlapped trades, mean +1.059% with t 0.84 (full history t 1.88). The
clustered t is the filed number; the non-overlap t is the honest single-count estimate,
and the registration records both: overlapping 42-day holds share their exit window, so
2.44 must never be quoted as if the trades were independent. Candidate only - the forward
marks settle it.

Rules that make the slots worth anything:
  * the volatility model is fitted once on data <= 2019-12-31 and frozen at registration;
  * one mark per calendar date, idempotent;
  * a new slot never edits an existing registration or ledger - separate files, separate spec;
  * every row carries a code fingerprint.

Usage
    python tools/risk_product_ledger.py --slot futures --append
    python tools/risk_product_ledger.py --slot commodity --append
    python tools/risk_product_ledger.py --slot etf_sweep2 --append
    python tools/risk_product_ledger.py --report
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import FEATURES, IS_END, TARGET_VOL, VOL_CAP, frame, load, ols_fit, ols_pred, universes

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

SLOTS = {
    "futures": {
        "asset_class": "FUTURES", "cap": 1.0, "target": TARGET_VOL, "floor": 0.0, "use_rsi": True,
        "model": "ols", "bar_z": 2.50,
        "claim": ("RSI(14) 50-70 long entry with exposure = 0.15/predicted_vol (cap 1.0) on the "
                  "declared 9 FUTURES panels reduces max drawdown by >=35% vs equal-weight "
                  "buy-and-hold, at a return cost of <=50%."),
        "promotion": ("promote only if, at n>=60 marks, mean daily return of the sized book is not "
                      "below hold by more than 50% of hold's mean AND max drawdown improves >=35%, "
                      "with |z|>=2.5 on the drawdown ratio"),
        "kill": "kill if forward drawdown improvement < 15% at n>=60",
        "ledger": os.path.join(ROOT, "docs", "risk_product_forward.jsonl"),
        "spec": os.path.join(ROOT, "docs", "risk_product_spec.json"),
        "registered": "2026-11-19",
    },
    "commodity": {
        "asset_class": "COMMODITY", "cap": 1.5, "target": 0.20, "floor": 0.0, "use_rsi": False,
        "model": "ols", "bar_z": 2.50,
        "claim": ("Exposure = 0.20/predicted_vol capped at 1.5 on the declared COMMODITY panels "
                  "reduces max drawdown by >=25% vs equal-weight buy-and-hold (-48.6% -> -33.8% in "
                  "sample) while the daily return difference vs holding stays above -0.10%/day."),
        "promotion": ("promote only if, at n>=60 marks, drawdown improvement is >=25% and the mean "
                      "daily return difference vs hold is above -0.10%/day with |z|>=2.5"),
        "kill": "kill if forward drawdown improvement < 10% at n>=60",
        "ledger": os.path.join(ROOT, "docs", "risk_product_forward_commodity.jsonl"),
        "spec": os.path.join(ROOT, "docs", "risk_product_spec_commodity.json"),
        "registered": "2026-12-13",
    },
    "commodity_trail20": {
        "asset_class": "COMMODITY", "cap": 1.5, "target": 0.20, "floor": 0.0, "use_rsi": False,
        "model": "trail20", "bar_z": 2.50,
        "claim": ("Exposure = 0.20/20-day trailing realised vol capped at 1.5 on the declared "
                  "COMMODITY panels reduces max drawdown by >=25% vs equal-weight buy-and-hold "
                  "(-48.6% -> -30.7% in sample) while the mean daily return difference vs holding "
                  "stays above -0.10%/day (-0.0097%/day in sample, t -0.58)."),
        "promotion": ("promote only if, at n>=60 marks, drawdown improvement is >=25% and the mean "
                      "daily return difference vs hold is above -0.10%/day with |z|>=2.5"),
        "kill": "kill if forward drawdown improvement < 10% at n>=60",
        "ledger": os.path.join(ROOT, "docs", "risk_product_forward_commodity_trail20.jsonl"),
        "spec": os.path.join(ROOT, "docs", "risk_product_spec_commodity_trail20.json"),
        "registered": "2026-12-14",
    },
    "etf_xsmom": {
        "asset_class": "EQUITY_ETF", "model": "xsmom", "lookback": 252, "k": 8,
        "cap": 1.0, "target": 0.0, "floor": 0.0, "use_rsi": False, "bar_z": 2.50,
        "claim": ("Long-only top-8 of the 25-name pre-registered ETF universe by trailing 252-day "
                  "return, weekly rebalance, dominates equal-weight hold on CAGR, max drawdown and "
                  "Sharpe over the forward window (2019-2026 OOS: 13.82% vs 12.28% CAGR, -22.64% vs "
                  "-34.32% maxDD, Sharpe 0.85 vs 0.78)."),
        "promotion": ("FROZEN 2026-12-14 (gate written before any forward return). PROMOTE only if "
                      "(a) beats equal-weight hold net of 5 bps one-way costs over the forward window, "
                      "AND (b) beta-neutral alpha vs hold has t>2 and the top5-vs-bottom5 trailing-252d "
                      "spread has OOS/forward Sharpe>0 (beta/bottom-5 cannot explain the excess), "
                      "AND (c) full-grid deflated Sharpe > 0.5 computed on EXCESS returns vs hold and SPY across the 11 pre-registered configs; "
                      "evaluated at n>=60 weekly marks. No tuning, no new parameters."),
        "kill": ("KILL if forward excess-vs-hold 95% CI includes 0 after 2 quarters (>=26 weekly marks), "
                 "OR forward max drawdown converges to hold (|slot DD - hold DD| <= 3pp), OR forward "
                 "CAGR <= hold CAGR at n>=60 marks"),
        "ledger": os.path.join(ROOT, "docs", "risk_product_forward_etf_xsmom.jsonl"),
        "spec": os.path.join(ROOT, "docs", "risk_product_spec_etf_xsmom.json"),
        "registered": "2026-12-14",
    },
    "etf_sweep2": {
        "asset_class": "EQUITY_ETF", "model": "sweep2", "lookback": 231, "skip": 0,
        "topn": 3, "hold_days": 42, "step": 21, "cost_bps_rt": 8.0,
        "cap": 1.0, "target": 0.0, "floor": 0.0, "use_rsi": False, "bar_z": 2.50,
        "claim": ("Monthly rebalance, long the top-3 of the point-in-time ETF panel by "
                  "231-day momentum (skip 0), hold 42 trading days, 8 bps round trip, beats "
                  "equal-weight panel hold and SPY net of cost over the entry window. PIT probe "
                  "(35-ETF panel): n 753, mean +1.371%/trade, entry-clustered t 2.44, PF 1.45; "
                  "greedy non-overlap mean +1.059%, t 0.84; full-history non-overlap t 1.88. The "
                  "clustered t is filed with the non-overlap t because overlapping 42-day holds "
                  "are NOT independent observations."),
        "promotion": ("FROZEN 2026-12-28 (gate written before any forward mark). PROMOTE only if, "
                      "at n >= 12 monthly marks or the resolution date, mean monthly net (8 bps RT) "
                      "> 0 with 95% CI excluding 0, AND it beats equal-weight panel hold and SPY "
                      "over the same window net of cost, AND the non-overlap estimate is also "
                      "positive (the clustered t alone is not enough). No tuning, no new parameters."),
        "kill": ("KILL if at n >= 6 marks the mean monthly net is negative AND the excess-vs-hold "
                 "95% CI includes 0, OR if the non-overlap estimate turns negative at n >= 6, OR "
                 "on the data-integrity kill (a missing or stale panel file invalidates the mark)."),
        "resolution": "2027-06-30",
        "baselines": ["equal-weight hold of the same PIT panel", "SPY buy-and-hold"],
        "ledger": os.path.join(ROOT, "docs", "risk_product_forward_etf_sweep2.jsonl"),
        "spec": os.path.join(ROOT, "docs", "risk_product_spec_etf_sweep2.json"),
        "registered": "2026-12-28",
    },
    "crypto_funding_carry": {
        "asset_class": "CRYPTO", "model": "funding_carry",
        "universe": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT"],
        "lookback_days": 30, "fee_rt_bps": 20.0, "bar_z": 2.50,
        "claim": ("Delta-neutral crypto perpetual funding carry: equal-weight BTC/ETH/BNB/XRP, "
                  "monthly rebalance; per asset long spot + short perp only while the trailing "
                  "30-day mean Binance perp funding is > 0, otherwise cash. 20 bps round-trip per "
                  "position-month. Backtest excess-vs-cash (replicated 2026-12-19, 20bp RT, prereg "
                  "split): IS n=36 mean +74.3bps/mo, OOS n=36 mean -4.3bps/mo; DSR 0.56/0.007 at "
                  "N=45/60. Year anatomy (bps/mo): 2021 +229.8, 2022 -4.1, 2023 -2.9, 2024 +24.0, "
                  "2025 -16.5, 2026 -20.3. Superseded claim (2026-12-15): IS n=47 +103.4bps/mo SR "
                  "0.578 (DSR 1.000 at N=45/60), OOS n=35 +26.4bps/mo - REFUTED. excess-vs-BTC-buy-hold "
                  "DSR 0.000 (recorded, INFORMATIONAL ONLY - the book is delta-neutral)."),
        "promotion": ("REGISTERED 2026-12-15 (PR #2347). PROMOTE only if: (a) forward excess-vs-cash "
                      "mean > 0 AND 95% CI excludes 0 after >= 12 monthly marks; (b) cash-excess DSR "
                      "at N>=45 stays >= 0.95; (c) funding income per month >= fees every month."),
        "kill": ("KILL if (any): forward excess-vs-cash 95% CI includes 0 after 12 months; trailing "
                 "3-mo funding income < fees; any leg realized funding negative 2 consecutive "
                 "months (structural carry break)."),
        "ledger": os.path.join(ROOT, "docs", "risk_product_forward_crypto_funding_carry.jsonl"),
        "spec": os.path.join(ROOT, "docs", "risk_product_spec_crypto_funding_carry.json"),
        "registered": "2026-12-15",
    },
}


def xsmom_marks(cfg):
    """Cross-sectional momentum mark: rank the frozen 25-ETF universe by trailing return, top-k."""
    uni = json.load(open(os.path.join(ROOT, "docs", "etf_forward_universe.json"), encoding="utf-8"))
    names = uni["universe"]
    px = {}
    for s in names:
        d = pd.read_csv(os.path.join(ROOT, "data", "etf_daily", s + ".csv"), parse_dates=["date"])
        px[s] = d.set_index("date")["adjclose"].astype(float)
    P = pd.DataFrame(px).sort_index().ffill().dropna(how="all")
    last = P.index[-1]
    sig = P.iloc[-1] / P.iloc[-1 - cfg["lookback"]] - 1.0
    picks = set(sig.sort_values(ascending=False).index[:cfg["k"]])
    marks = [{"symbol": s, "hold_weight": round(1.0 / len(names), 6),
              "sized_weight": round(1.0 / cfg["k"], 6) if s in picks else 0.0,
              "trail252_ret": round(float(sig.get(s)), 4), "gate_on": bool(s in picks),
              "pred_vol_ann": round(float(P[s].pct_change().tail(20).std() * np.sqrt(252.0)), 4)}
             for s in names]
    return last.date().isoformat(), marks


def sweep2_marks(cfg):
    """Slot-6 mark: PIT top-N momentum, the exact rule of hub ETF-SWEEP-2.

    The universe at the signal bar is every panel member that already has its own
    lookback+skip history - no symbol admitted on later performance and none dropped
    retroactively, the same admission as tools/universe_probe_candidates.py:sweep_pit.
    The signal bar is the most recent monthly rebalance the hold window can complete.
    """
    d = os.path.join(ROOT, "docs", "research", "asset-class-strategies", "data_ohlcv")
    frames = {}
    for f in sorted(glob.glob(os.path.join(d, "*_ohlcv.csv"))):
        name = os.path.basename(f)[:-10]
        if name in ("BTC_USD", "ETH_USD"):
            continue
        df = pd.read_csv(f)
        df["date"] = pd.to_datetime(df["ts"], unit="s").dt.normalize()
        df = df.set_index("date").sort_index()
        df = df[~df.index.duplicated(keep="last")]
        frames[name] = df["close"].astype(float)
    if "SPY" not in frames:
        raise ValueError("etf_sweep2: SPY missing from the PIT panel - cannot set the calendar")
    cal = frames["SPY"]
    px = pd.DataFrame(frames).sort_index()
    mom = px.pct_change(cfg["lookback"]).shift(cfg["skip"])
    # the most recent monthly rebalance: the book held today (the backtest loop stops
    # earlier only because it needs a completed exit; the book itself rebalances monthly)
    i_now = ((len(cal) - 1) // cfg["step"]) * cfg["step"]
    if i_now <= cfg["lookback"]:
        raise ValueError("etf_sweep2: not enough history for one ranked rebalance")
    sig_date = cal.index[i_now]
    pos = mom.index.searchsorted(sig_date) - 1
    if pos < cfg["lookback"]:
        raise ValueError("etf_sweep2: no ranked bar before the signal date")
    row = mom.iloc[pos].dropna()
    picks = sorted(row.nlargest(cfg["topn"]).index)
    el = sorted(row.index)
    n = len(el)
    # exact books: rounded weights plus the remainder on the last name, so the
    # published weights sum to 1.0 (1/35 or 1/3 round short otherwise)
    hw = {s: round(1.0 / n, 6) for s in el[:-1]}
    hw[el[-1]] = round(1.0 - sum(hw.values()), 6)
    sw = {s: round(1.0 / cfg["topn"], 6) for s in picks[:-1]}
    sw[picks[-1]] = round(1.0 - sum(sw.values()), 6)
    marks = []
    for s in sorted(px.columns):
        m = row.get(s)
        marks.append({"symbol": s, "eligible": bool(pd.notna(m)),
                      "momentum_231d": None if m is None or pd.isna(m) else round(float(m), 4),
                      "hold_weight": hw.get(s, 0.0),
                      "sized_weight": sw.get(s, 0.0),
                      "gate_on": bool(s in set(picks)),
                      "last_close": round(float(px[s].dropna().iloc[-1]), 4)})
    return str(pd.Timestamp(sig_date).date()), marks


def funding_carry_panel(cfg):
    """Frozen inputs for slot 5: daily summed perp funding + spot/perp daily close per asset.

    Files (this repo): data/binance_funding/{SYM}.csv (fundingTime,fundingRate),
    data/binance_klines/{SYM}_spot.csv and {SYM}_perp.csv (openTime,close). Index = UTC date.
    """
    fund, s_close, p_close = {}, {}, {}
    for s in cfg["universe"]:
        f = pd.read_csv(os.path.join(ROOT, "data", "binance_funding", s + ".csv"))
        f["date"] = pd.to_datetime(f["fundingTime"], unit="ms", utc=True).dt.tz_convert(None).dt.normalize()
        fund[s] = f.groupby("date")["fundingRate"].sum()
        for side, d in (("spot", s_close), ("perp", p_close)):
            k = pd.read_csv(os.path.join(ROOT, "data", "binance_klines", "%s_%s.csv" % (s, side)))
            k["date"] = pd.to_datetime(k["openTime"], unit="ms", utc=True).dt.tz_convert(None).dt.normalize()
            d[s] = k.set_index("date")["close"].astype(float)
    F = pd.DataFrame(fund).sort_index()
    S = pd.DataFrame(s_close).sort_index()
    P = pd.DataFrame(p_close).sort_index()
    idx = F.index.intersection(S.index).intersection(P.index)
    return F.loc[idx], S.loc[idx], P.loc[idx]


def funding_carry_marks(cfg):
    """Slot-5 mark: per asset trailing-30d mean perp funding > 0 -> carry on (long spot, short perp).

    Equal weight 1/len(universe) per asset when on, else cash (0). No fitted parameters.
    """
    F, S, P = funding_carry_panel(cfg)
    lb = int(cfg["lookback_days"])
    if len(F) < lb:
        raise ValueError("crypto_funding_carry: need %d days of data, have %d" % (lb, len(F)))
    sig = F.rolling(lb).mean().iloc[-1]
    n = len(cfg["universe"])
    marks = []
    for s in cfg["universe"]:
        fm = float(sig[s])
        gate = bool(fm > 0.0)
        marks.append({"symbol": s, "funding_mean_30d": round(fm, 8),
                      "funding_ann_pct": round(fm * 365.0 * 100.0, 2),
                      "gate_on": gate, "hold_weight": round(1.0 / n, 6),
                      "sized_weight": round(1.0 / n, 6) if gate else 0.0})
    return F.index[-1].date().isoformat(), marks


def code_fingerprint():
    h = hashlib.sha256()
    for rel in ("tools/risk_product_ledger.py", "tools/class_vol_prediction.py"):
        with open(os.path.join(ROOT, rel), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:12]


def rsi_pos(close, lo=50.0, hi=70.0, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1.0 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1.0 / n, adjust=False).mean()
    rsi = 100.0 - 100.0 / (1.0 + up / dn.replace(0, np.nan))
    raw = pd.Series(np.nan, index=close.index)
    raw[(rsi >= lo) & (rsi <= hi)] = 1.0
    raw[rsi > hi] = 0.0
    return raw.ffill().shift(1).fillna(0.0)


def frozen_model(asset_class):
    """Fit on <=IS_END only. Frozen at registration; never refit by this script."""
    frames = [(s, frame(s)) for s in universes()[asset_class]]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    return model, frames


def current_marks(slot):
    cfg = SLOTS[slot]
    model_kind = cfg.get("model", "ols")
    if model_kind == "xsmom":
        return xsmom_marks(cfg)
    if model_kind == "funding_carry":
        return funding_carry_marks(cfg)
    if model_kind == "sweep2":
        return sweep2_marks(cfg)
    if model_kind == "trail20":
        # parameter-free: 20-day trailing realised vol annualised, no fitting, full history usable
        frames = [(s, load(s)) for s in universes()[cfg["asset_class"]]]
        frames = [(s, d) for s, d in frames if d is not None and len(d) > 400]
        model = None
    else:
        model, frames = frozen_model(cfg["asset_class"])
    out, asof = [], None
    for sym, f in frames:
        f = f.sort_index()
        gate = 1.0
        if model_kind == "trail20":
            pv = float(f["Close"].pct_change().rolling(20).std().iloc[-1] * np.sqrt(252.0))
        else:
            pv = float(np.exp(ols_pred(model, f[FEATURES].tail(1).to_numpy(float))[0]))
            if cfg["use_rsi"]:
                r = f["ret"].fillna(0.0).to_numpy(float)
                c = pd.Series(np.cumprod(1.0 + r) * 100.0, index=f.index)
                gate = float(rsi_pos(c).iloc[-1] > 0)
        w = float(np.clip(max(cfg["floor"], cfg["target"] / pv), cfg["floor"], cfg["cap"]))
        out.append({"symbol": sym, "pred_vol_ann": round(pv, 4),
                    "hold_weight": round(1.0 / len(frames), 6),
                    "sized_weight": round(w * gate / len(frames), 6),
                    "gate_on": bool(gate)})
        d = f.index[-1].date().isoformat()
        asof = d if asof is None else max(asof, d)
    return asof, out


def append_mark(slot):
    cfg = SLOTS[slot]
    asof, m = current_marks(slot)
    os.makedirs(os.path.dirname(cfg["ledger"]), exist_ok=True)
    existing = []
    if os.path.isfile(cfg["ledger"]):
        with open(cfg["ledger"], encoding="utf-8") as fh:
            existing = [json.loads(l) for l in fh if l.strip()]
    if any(r.get("asof") == asof for r in existing):
        print("%s: already marked for %s (%d rows)" % (slot, asof, len(existing)))
        return
    mk = cfg.get("model", "ols")
    if mk == "xsmom":
        params = {"lookback_days": cfg["lookback"], "k": cfg["k"], "universe_size": len(m)}
        fit_win = "n/a (no fitted parameters)"
    elif mk == "funding_carry":
        params = {"universe": cfg["universe"], "lookback_days": cfg["lookback_days"],
                  "fee_rt_bps": cfg["fee_rt_bps"]}
        fit_win = "n/a (no fitted parameters)"
    elif mk == "sweep2":
        params = {"lookback": cfg["lookback"], "skip": cfg["skip"], "topn": cfg["topn"],
                  "hold_days": cfg["hold_days"], "step": cfg["step"],
                  "cost_bps_rt": cfg["cost_bps_rt"], "resolution": cfg.get("resolution"),
                  "baselines": cfg.get("baselines"),
                  "universe_size_eligible": sum(1 for x in m if x.get("eligible"))}
        fit_win = "n/a (no fitted parameters)"
    else:
        params = {"cap": cfg["cap"], "target_vol": cfg["target"], "floor": cfg["floor"],
                  "rsi_gate": cfg["use_rsi"]}
        fit_win = ".." + IS_END
    row = {"slot": slot, "asset_class": cfg["asset_class"], "asof": asof,
           "recorded_at_utc": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
           "code": code_fingerprint(), "claim": cfg["claim"],
           "params": params, "vol_model": mk,
           "model_fit_window": fit_win, "marks": m}
    with open(cfg["ledger"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    if not os.path.isfile(cfg["spec"]):     # never rewrite an existing registration
        with open(cfg["spec"], "w", encoding="utf-8") as fh:
            json.dump({"slot": slot, "asset_class": cfg["asset_class"], "claim": cfg["claim"],
                       "params": row["params"], "vol_model": cfg.get("model", "ols"),
                       "bar_z": cfg["bar_z"],
                       "registered": cfg["registered"], "code": row["code"],
                       "promotion_rule": cfg["promotion"], "kill_rule": cfg["kill"]},
                      fh, indent=1, sort_keys=True)
    print("%s: appended %s (%d symbols)" % (slot, asof, len(m)))


def report():
    for slot, cfg in SLOTS.items():
        p = cfg["ledger"]
        if not os.path.isfile(p):
            print("%s: no ledger yet" % slot)
            continue
        rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
        rows.sort(key=lambda r: r["asof"])
        print("%s: %d marks, %s .. %s" % (slot, len(rows), rows[0]["asof"], rows[-1]["asof"]))
        if len(rows) < 2:
            print("   need >=2 marks; nothing to measure yet (honest state)")


# ---------------------------------------------------------------------------------------------
# R7 (2026-12-15): slot-4 weekly columns. Definitions also live in
# docs/risk_product_spec_etf_xsmom.json under "weekly_columns". The OVERALL tracker Section 2
# row-15 header carries the same five column names.
XF_SECTORS = {
    "SPY": "US broad", "IWM": "US small-cap", "QQQ": "Technology", "EEM": "International equity",
    "GLD": "Gold", "XLF": "Financials", "EFA": "International equity", "GDX": "Gold miners",
    "XLE": "Energy", "TLT": "Treasuries", "DIA": "US broad", "FXI": "International equity",
    "XLI": "Industrials", "VWO": "International equity", "EWZ": "International equity",
    "IYR": "Real estate", "XLV": "Health care", "MDY": "US broad", "XLU": "Utilities",
    "XOP": "Energy", "XLY": "Consumer discretionary", "XLK": "Technology", "USO": "Energy",
    "HYG": "High-yield credit", "XLP": "Consumer staples",
}
WEEKLY_SECTOR_FLAG_PCT = 30.0
WEEKLY_COLUMNS = ["excess_vs_hold_ci95", "dsr_on_excess_hold", "dsr_on_excess_spy",
                  "bottom5_random8_sign", "sector_exposure_top8"]


def sector_exposure(marks):
    """Top-8 sector exposure from the sized weights of one mark."""
    by = {}
    for m in marks:
        w = float(m.get("sized_weight") or 0.0)
        if w <= 0:
            continue
        sec = XF_SECTORS.get(m["symbol"], "Other")
        e = by.setdefault(sec, {"weight": 0.0, "symbols": []})
        e["weight"] += w
        e["symbols"].append(m["symbol"])
    out = {}
    for sec, e in sorted(by.items(), key=lambda kv: -kv[1]["weight"]):
        out[sec] = {"weight_pct": round(e["weight"] * 100.0, 1),
                    "n": len(e["symbols"]), "symbols": e["symbols"]}
    return out


def bottom5_random8(marks, n_draws=10000, seed=20261215):
    """Sign check at one mark: top-8 trailing-252 mean vs bottom-5 mean and a random-8 null."""
    rets = {m["symbol"]: float(m["trail252_ret"]) for m in marks}
    top = [m["trail252_ret"] for m in marks if m.get("gate_on")]
    ordered = sorted(rets.values())
    bottom5 = ordered[:5]
    top8_mean = float(np.mean(top))
    bottom5_mean = float(np.mean(bottom5))
    rng = np.random.default_rng(seed)
    vals = np.array(ordered)
    pick = rng.random((n_draws, len(vals))).argsort(axis=1)[:, :8]
    means = vals[pick].mean(axis=1)
    p_ge = float((means >= top8_mean).mean())
    bot_reversed = bottom5_mean > top8_mean
    return {
        "top8_mean_trail252_pct": round(top8_mean * 100.0, 2),
        "bottom5_mean_trail252_pct": round(bottom5_mean * 100.0, 2),
        "top8_minus_bottom5_pct": round((top8_mean - bottom5_mean) * 100.0, 2),
        "bottom5_sign_reversed": bool(bot_reversed),
        "random8_mean_pct": round(float(means.mean()) * 100.0, 2),
        "random8_p05_pct": round(float(np.percentile(means, 5)) * 100.0, 2),
        "random8_p95_pct": round(float(np.percentile(means, 95)) * 100.0, 2),
        "p_random8_ge_top8": round(p_ge, 4),
        "n_draws": n_draws,
        "sign_check": ("bottom-5 sign NOT reversed" if not bot_reversed
                       else "bottom-5 sign REVERSED (beta explains the spread)"),
    }


def weekly_columns(slot="etf_xsmom", ledger_path=None):
    """Slot-4 weekly diagnostic columns, computed from the ledger's latest mark."""
    cfg = SLOTS[slot]
    path = ledger_path or cfg["ledger"]
    if not os.path.isfile(path):
        return {"slot": slot, "status": "no ledger yet"}
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    rows.sort(key=lambda r: r["asof"])
    latest = rows[-1]
    n_marks = len(rows)
    marks = latest["marks"]
    # excess-vs-hold CI: needs >= 2 marks carrying a NAV / return; holdings alone cannot give it
    navs = [r.get("nav") for r in rows if r.get("nav") is not None]
    if n_marks < 2:
        ci = "n=%d: no CI yet (first CI at n>=2 weekly marks; kill review at n>=26)" % n_marks
    elif len(navs) >= 2:
        rets = np.diff(np.array(navs, dtype=float)) / np.array(navs[:-1], dtype=float)
        se = float(rets.std(ddof=1) / np.sqrt(len(rets)))
        ci = "mean %.4f%% 95%% CI [%.4f%%, %.4f%%] n=%d" % (
            rets.mean() * 100, (rets.mean() - 1.96 * se) * 100, (rets.mean() + 1.96 * se) * 100, len(rets))
    else:
        ci = "n=%d marks: CI needs mark NAVs (ledger stores holdings only); not computable" % n_marks
    gc_path = os.path.join(ROOT, "docs", "etf_xsmom_gate_checks.json")
    gc = json.load(open(gc_path, encoding="utf-8")) if os.path.isfile(gc_path) else {}
    dex = (gc.get("dsr_excess") or {})
    bt = []
    for key, label in (("dsr_excess_vs_hold", "dsr_on_excess_hold"),
                       ("dsr_excess_vs_spy", "dsr_on_excess_spy")):
        v = dex.get(key) or {}
        bt.append((label, v.get("dsr"), v.get("n_trials")))
    bt_map = {k: "backtest OOS full-grid %.3f (N trials %s); forward n=%d n/a" % (v, ntr, n_marks)
              if v is not None else "n/a (not in gate checks)"
              for k, v, ntr in bt}
    sig = bottom5_random8(marks)
    sec = sector_exposure(marks)
    top_sec = next(iter(sec.items())) if sec else (None, {})
    flag_txt = ""
    flagged = bool(top_sec[1] and top_sec[1]["weight_pct"] > WEEKLY_SECTOR_FLAG_PCT)
    if flagged:
        flag_txt = "FLAG: %s %d/8 = %.1f%% sector concentration (>%.0f%% threshold) - flagged, not a gate trigger" % (
            top_sec[0].upper(), top_sec[1]["n"], top_sec[1]["weight_pct"], WEEKLY_SECTOR_FLAG_PCT)
    alpha = gc.get("alpha_vs_hold") or {}
    status = "WATCH: promote only if beats hold net AND beta/bottom-5 check cannot explain AND full-grid DSR on EXCESS returns moves >0.5; kill if forward excess CI includes 0 after 2 quarters or DD converges to hold."
    if gc:
        hv = (dex.get("dsr_excess_vs_hold") or {}).get("dsr")
        sv = (dex.get("dsr_excess_vs_spy") or {}).get("dsr")
        status = ("NO PROMOTION (backtest gate FAIL: excess-vs-hold DSR %.3f, excess-vs-SPY DSR %.3f, alpha t=%s, beta=%s). "
                  % (hv, sv, alpha.get("alpha_t"), alpha.get("beta"))) + \
                 "PROMOTE only if beats hold net AND beta/bottom-5 check cannot explain AND full-grid DSR on EXCESS returns moves >0.5; kill if forward excess CI includes 0 after 2 quarters (>=26 marks) or DD converges to hold."
    if flag_txt:
        status += " " + flag_txt
    return {
        "slot": slot, "asof": latest["asof"], "n_marks": n_marks,
        "columns": {
            "excess_vs_hold_ci95": ci,
            "dsr_on_excess_hold": bt_map["dsr_on_excess_hold"],
            "dsr_on_excess_spy": bt_map["dsr_on_excess_spy"],
            "bottom5_random8_sign": sig,
            "sector_exposure_top8": {
                "by_sector": sec,
                "top_sector": top_sec[0], "top_sector_pct": top_sec[1].get("weight_pct"),
                "flag_threshold_pct": WEEKLY_SECTOR_FLAG_PCT, "flagged": flagged, "flag": flag_txt,
            },
        },
        "promote_kill_status": status,
        "source": "tools/risk_product_ledger.py weekly_columns(); spec docs/risk_product_spec_etf_xsmom.json:weekly_columns",
    }



def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="all", choices=list(SLOTS) + ["all"])
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--weekly", action="store_true", help="print the slot-4 weekly diagnostic columns as JSON")
    ap.add_argument("--write-weekly", action="store_true", help="write docs/etf_xsmom_weekly_columns.json")
    a = ap.parse_args(argv)
    if a.weekly or a.write_weekly:
        out = weekly_columns("etf_xsmom")
        if a.write_weekly:
            with open(os.path.join(ROOT, "docs", "etf_xsmom_weekly_columns.json"), "w", encoding="utf-8", newline="\n") as fh:
                json.dump(out, fh, indent=1, sort_keys=True); fh.write("\n")
        print(json.dumps(out, indent=1, sort_keys=True))
        return
    slots = list(SLOTS) if a.slot == "all" else [a.slot]
    if a.append:
        for s in slots:
            append_mark(s)
    if a.report or not a.append:
        report()


if __name__ == "__main__":
    main()
