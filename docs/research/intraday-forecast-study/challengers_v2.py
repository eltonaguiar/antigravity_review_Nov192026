#!/usr/bin/env python3
"""Challenger battery v2 vs verified baselines (paper research only).

Baselines to beat (repo-verified, audit3 ledger 2026-12-09T12:40Z classes surface):
CRYPTO PF 0.8118 (n=7525), EQUITY 1.0418 (n=972), ETF 0.9868 (n=593),
FOREX 0.6758 (n=217), BOND 0.6434 (n=36), COMMODITY 3.872 (n=5).
Peer-claimed intrabar surface (Hermes, UNVERIFIED against artifacts checked
2026-12-13): CRYPTO PF 1.028 n=3990, EQUITY 1.146 n=431, FUTURES 1.286 n=101,
COMMODITY 1.066 n=255, FOREX 0.629 n=710, ETF 0.080 n=75, money_ready 0/10.

E1 Confidence gating (pre-registered): for ETH15m/HGB, BTC15m/LogReg, ETH5m/HGB,
BTC5m/LogReg (same folds/features/data as results_walkforward.json), split pooled
OOS decisions by |p-0.5| decile; gated subset = top quartile confidence.
Pass: gated gross > ungated gross AND gated net@11bp > 0 pooled AND > 0 in
>= 3/5 folds. Costs charged per TAKEN decision only (11/25bp RT).

E2 ETH 180m multi-year: Binance 5m 2024-01-01 -> 2026-12-13, HGB+XGB at H=36,
expanding train (2024 -> test 2025; 2024-25 -> test 2026), purge+embargo=H.
Pass: gross > 11 bp/decision in BOTH test years. CSV not committed (17MB);
results JSON records SHA-256 + fetch params for reproduction.
"""
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from sklearn.metrics import roc_auc_score

import walkforward_horizons as wf

ROOT = Path(__file__).resolve().parent
E1_CELLS = (("ETHUSDT", 3, "hgb"), ("BTCUSDT", 3, "logreg"),
            ("ETHUSDT", 1, "hgb"), ("BTCUSDT", 1, "logreg"))


def decisions_with_probs(df, horizon, model_name):
    feats = wf.build_features(df)
    dec = wf.make_decisions(df, feats, horizon)
    m = len(dec)
    edges = [int(round(f * m)) for f in wf.FOLD_EDGES]
    rows = []
    for k in range(5):
        lo, hi = edges[k], edges[k + 1]
        te = dec.iloc[lo:hi]
        tr = dec.iloc[:lo][wf.train_mask(dec.iloc[:lo], te.decision.iloc[0], horizon)]
        score, prob, _ = wf.predict_cell(model_name, None, tr, te)
        part = pd.DataFrame({
            "fold": k, "y": te.y.to_numpy(), "fwd_ret": te.fwd_ret.to_numpy(),
            "p": np.asarray(prob, dtype=float), "vol36": te.vol36.to_numpy(),
        })
        rows.append(part)
    return pd.concat(rows, ignore_index=True)


def e1():
    out = []
    cache = {}
    for symbol, horizon, model_name in E1_CELLS:
        if symbol not in cache:
            df = pd.read_csv(ROOT / f"walkforward_{symbol}_5m.csv", parse_dates=["open_time"])
            cache[symbol] = df
        d = decisions_with_probs(cache[symbol], horizon, model_name)
        d["sig"] = np.where(d.p >= 0.5, 1, -1)
        d["gross_bps"] = d.sig * d.fwd_ret * 10000.0
        d["conf"] = (d.p - 0.5).abs()
        q75 = d.conf.quantile(0.75)
        gated = d[d.conf >= q75]
        cell = {
            "symbol": symbol, "horizon_minutes": horizon * 5, "model": model_name,
            "n_all": int(len(d)), "n_gated_top_quartile": int(len(gated)),
            "coverage": round(len(gated) / len(d), 4),
            "auc_all": round(float(roc_auc_score(d.y, d.p)), 4),
            "gross_bps_all": round(float(d.gross_bps.mean()), 3),
            "gross_bps_gated": round(float(gated.gross_bps.mean()), 3),
            "net@11bp_gated": round(float(gated.gross_bps.mean() - 11), 3),
            "net@25bp_gated": round(float(gated.gross_bps.mean() - 25), 3),
            "gross_bps_decile_means": [
                round(float(g.gross_bps.mean()), 2)
                for _, g in d.groupby(pd.qcut(d.conf, 10, duplicates="drop"), observed=True)],
            "folds_gated_net11_positive": int(sum(
                1 for _, g in gated.groupby("fold") if g.gross_bps.mean() - 11 > 0)),
            "folds_gated_gross_positive": int(sum(
                1 for _, g in gated.groupby("fold") if g.gross_bps.mean() > 0)),
            "vol_tercile_gross_bps": [
                round(float(g.gross_bps.mean()), 2)
                for _, g in d.groupby(pd.qcut(d.vol36, 3, duplicates="drop"), observed=True)],
        }
        cell["pass_e1"] = bool(cell["gross_bps_gated"] > cell["gross_bps_all"]
                               and cell["net@11bp_gated"] > 0
                               and cell["folds_gated_net11_positive"] >= 3)
        out.append(cell)
        print(f"E1 {symbol} {horizon*5}m {model_name}: gated gross={cell['gross_bps_gated']:.2f} "
              f"(all {cell['gross_bps_all']:.2f}) net@11={cell['net@11bp_gated']:.2f} "
              f"foldsNet11+={cell['folds_gated_net11_positive']}/5 PASS={cell['pass_e1']}")
    return out


def fetch_range(symbol, start, end, cache_name):
    path = ROOT / cache_name
    if path.exists():
        df = pd.read_csv(path, parse_dates=["open_time"])
        return df, hashlib.sha256(path.read_bytes()).hexdigest()
    rows = []
    t = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    last_err = None
    session = requests.Session()
    while t < end_ms:
        batch = None
        for base in wf.BASES:
            try:
                r = session.get(base, params={"symbol": symbol, "interval": "5m",
                                              "startTime": t, "endTime": end_ms - 1,
                                              "limit": 1000}, timeout=30)
                r.raise_for_status()
                batch = r.json()
                break
            except Exception as exc:
                last_err = exc
        if not batch:
            raise ValueError(f"{symbol}: empty batch at {t}: {last_err}")
        rows.extend(batch)
        t = int(batch[-1][0]) + 300000
    df = pd.DataFrame({
        "open_time": pd.to_datetime([r[0] for r in rows], unit="ms", utc=True),
        "close": [float(r[4]) for r in rows],
        "volume": [float(r[5]) for r in rows],
    })
    expected = pd.date_range(start, end - wf.STEP, freq=wf.STEP)
    if not pd.DatetimeIndex(df.open_time).equals(expected[: len(df)]):
        raise ValueError(f"{symbol}: non-consecutive bars in range fetch")
    df.to_csv(path, index=False, float_format="%.8f")
    return df, hashlib.sha256(path.read_bytes()).hexdigest()


def e2():
    symbol, horizon = "ETHUSDT", 36
    start = pd.Timestamp("2024-01-01T00:00:00Z")
    end = pd.Timestamp("2026-12-13T00:00:00Z")
    df, digest = fetch_range(symbol, start, end, "multiyear_ETHUSDT_5m.csv")
    feats = wf.build_features(df)
    dec = wf.make_decisions(df, feats, horizon)
    dec["year"] = pd.DatetimeIndex(dec.decision).year
    results = {"symbol": symbol, "horizon_minutes": 180, "bars": int(len(df)),
               "csv_sha256": digest, "models": {}}
    for model_name in ("hgb", "xgb"):
        years = []
        for test_year in (2025, 2026):
            te = dec[dec.year == test_year]
            tr_all = dec[dec.year < test_year]
            tr = tr_all[wf.train_mask(tr_all, te.decision.iloc[0], horizon)]
            score, prob, _ = wf.predict_cell(model_name, None, tr, te)
            sig = np.where(np.asarray(prob) >= 0.5, 1, -1)
            gross = sig * te.fwd_ret.to_numpy() * 10000.0
            years.append({
                "train_years": f"<{test_year}", "test_year": test_year,
                "n_train": int(len(tr)), "n_test": int(len(te)),
                "auc": round(float(roc_auc_score(te.y, prob)), 4),
                "hit_rate": round(float(np.mean(sig == np.where(te.y.to_numpy() == 1, 1, -1))), 4),
                "base_up_rate": round(float(te.y.mean()), 4),
                "gross_bps_decision": round(float(np.mean(gross)), 3),
                "net@11bp": round(float(np.mean(gross) - 11), 3),
                "net@25bp": round(float(np.mean(gross) - 25), 3),
            })
        results["models"][model_name] = years
        results["models"][model_name + "_pass_e2"] = bool(
            all(y["gross_bps_decision"] > 11 for y in years))
        for y in years:
            print(f"E2 ETH 180m {model_name} test{y['test_year']}: AUC={y['auc']:.4f} "
                  f"gross={y['gross_bps_decision']:.2f} net@11={y['net@11bp']:.2f} n={y['n_test']}")
    return results


def main():
    t0 = time.time()
    result = {
        "baselines_verified_audit3_2026-12-09T12:40Z": {
            "CRYPTO": {"pf": 0.8118, "wr": 0.3957, "n": 7525},
            "EQUITY": {"pf": 1.0418, "wr": 0.4465, "n": 972},
            "ETF": {"pf": 0.9868, "wr": 0.4351, "n": 593},
            "FOREX": {"pf": 0.6758, "wr": 0.3456, "n": 217},
            "BOND": {"pf": 0.6434, "wr": 0.3889, "n": 36},
            "COMMODITY": {"pf": 3.872, "wr": 0.6, "n": 5},
        },
        "peer_claimed_unverified_hermes_intrabar": {
            "CRYPTO": {"pf": 1.028, "wr": 0.360, "n": 3990},
            "EQUITY": {"pf": 1.146, "wr": 0.578, "n": 431},
            "FUTURES": {"pf": 1.286, "wr": 0.416, "n": 101},
            "COMMODITY": {"pf": 1.066, "n": 255},
            "FOREX": {"pf": 0.629, "n": 710},
            "ETF": {"pf": 0.080, "n": 75},
            "money_ready": "empty 0/10 (claimed)",
        },
        "e1_confidence_gating": e1(),
        "e2_eth180_multiyear": e2(),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    (ROOT / "results_challengers_v2.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("E1 passes:", [f"{c['symbol']}{c['horizon_minutes']}m:{c['model']}" for c in result["e1_confidence_gating"] if c["pass_e1"]])
    print("E2 pass hgb/xgb:", result["e2_eth180_multiyear"]["models"].get("hgb_pass_e2"),
          result["e2_eth180_multiyear"]["models"].get("xgb_pass_e2"))
    print(f"wrote results_challengers_v2.json in {result['runtime_seconds']}s")


if __name__ == "__main__":
    main()
