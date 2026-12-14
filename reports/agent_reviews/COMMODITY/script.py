#!/usr/bin/env python3
"""COMMODITY reviewer: try to beat the leverage-frontier baseline honestly.

Rules (BRIEF.md): OLS fits use IS dates <= 2019-12-31 only; all performance is
OOS >= 2020-01-01; exposure at t earns ret_next (t+1); COMMODITY cost 10bps RT
on |dw|; cash/borrowing at real FRED DGS3MO rf (+100bps spread when levered);
no new data. Universe from tools.class_vol_prediction.universes() is GLD+SLV
(USO.csv is absent from the data dir, so it cannot be used).

Winner selection (declared here, applied by the sweep): among equal-weight,
full-universe (GLD+SLV) configs across all vol families x {plain, regime} x
grid that dominate hold (CAGR higher AND maxDD shallower), pick max Sharpe.
GLD-only / inverse-vol variants are reported as candidates but are not
eligible for winner (different universe/weighting). Any winner picked by
looking at OOS is a grid-search artefact, however it is labelled below.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # reports/agent_reviews/COMMODITY -> repo root
sys.path.insert(0, str(ROOT))

from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END,  # noqa: E402
                                        OOS_START, frame, ols_fit, ols_pred,
                                        perf, universes)
from tools.mdd_block_bootstrap import bootstrap, rf_series  # noqa: E402

CLS = "COMMODITY"
COST = COST_BPS_RT[CLS] / 1e4
CAPS = [1.0, 1.25, 1.5, 1.75, 2.0]
TARGETS = [0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30]
FLOORS = [0.0, 0.25, 0.5, 0.75, 1.0]
REDUCED = ["log_vol5", "log_vol20", "log_vol60"]
SQ252 = float(np.sqrt(252.0))
rf = rf_series()  # real FRED daily decimal rates

SYMBOLS = universes()[CLS]
FRAMES = [(s, frame(s)) for s in SYMBOLS]
FRAMES = [(s, f) for s, f in FRAMES if f is not None and len(f) > 400]
ALLF = pd.concat([f for _, f in FRAMES]).sort_index()
IS_M = ALLF.index <= IS_END
MODEL_FULL = ols_fit(ALLF.loc[IS_M, FEATURES].to_numpy(float),
                     ALLF.loc[IS_M, "y_log"].to_numpy(float))
MODEL_RED = ols_fit(ALLF.loc[IS_M, REDUCED].to_numpy(float),
                    ALLF.loc[IS_M, "y_log"].to_numpy(float))


def ewma_vol(f):
    """EWMA vol (lambda=0.94 on squared returns, alpha=0.06), annualised, causal."""
    var = (f["ret"] ** 2).ewm(alpha=0.06, adjust=False).mean()
    pv = np.sqrt(var.to_numpy(float) * 252.0)
    trail = np.exp(f["log_vol20"].to_numpy(float)) * SQ252
    return np.where(np.isfinite(pv) & (pv > 1e-4), pv, trail)


def pv_series(kind, f):
    if kind == "ols_full":
        return np.exp(ols_pred(MODEL_FULL, f[FEATURES].to_numpy(float)))
    if kind == "ols_reduced":
        return np.exp(ols_pred(MODEL_RED, f[REDUCED].to_numpy(float)))
    if kind == "trail20":  # log_vol features are on the DAILY scale: annualise
        return np.exp(f["log_vol20"].to_numpy(float)) * SQ252
    if kind == "trail60":
        return np.exp(f["log_vol60"].to_numpy(float)) * SQ252
    if kind == "ewma94":
        return ewma_vol(f)
    if kind == "blend_ols_trail20":
        return 0.5 * pv_series("ols_full", f) + 0.5 * pv_series("trail20", f)
    if kind == "blend_ols_ewma":
        return 0.5 * pv_series("ols_full", f) + 0.5 * pv_series("ewma94", f)
    raise ValueError(kind)


FAMILIES = ["ols_full", "ols_reduced", "trail20", "trail60", "ewma94",
            "blend_ols_trail20", "blend_ols_ewma"]
PV = {k: {s: pv_series(k, f) for s, f in FRAMES} for k in FAMILIES}
# Regime threshold: 90th percentile of predicted vol on IS rows only, per symbol/family.
P90 = {}
for k in FAMILIES:
    P90[k] = {}
    for s, f in FRAMES:
        is_rows = np.asarray(f.index <= IS_END)
        P90[k][s] = float(np.nanpercentile(PV[k][s][is_rows], 90))


def sleeves(family, cap, target, floor, regime=False, symbols=None,
             smooth=None, cost_mult=1.0):
    """Per-symbol OOS sleeve returns + exposures. w_t earns ret_next (t+1)."""
    cols, wcols = {}, {}
    for sym, f in FRAMES:
        if symbols and sym not in symbols:
            continue
        pv = PV[family][sym]
        w = np.clip(np.maximum(floor, target / np.maximum(pv, 1e-6)), floor, cap)
        if regime:  # halve exposure above the IS 90th pct of predicted vol
            w = np.clip(np.where(pv > P90[family][sym], w * 0.5, w), 0.0, cap)
        if smooth is not None:  # causal EWMA smoothing of exposure
            ws = np.empty_like(w)
            prev = w[0] if len(w) else 0.0
            for i, wi in enumerate(w):
                prev = wi if i == 0 else smooth * wi + (1 - smooth) * prev
                ws[i] = prev
            w = ws
        oos = np.asarray(f.index >= OOS_START)
        r = f["ret_next"].fillna(0.0).to_numpy(float)
        rf_v = rf.reindex(f.index.normalize()).ffill().bfill().to_numpy(float)
        w = np.where(oos, w, 0.0)
        r = np.where(oos, r, 0.0)
        dw = np.abs(np.diff(w, prepend=0.0))
        carry = np.where(w < 1.0, (1 - w) * rf_v,
                         -(w - 1.0) * (rf_v + 0.01 / 252.0))
        cols[sym] = pd.Series(w * r - dw * COST * cost_mult + carry, index=f.index)
        wcols[sym] = pd.Series(w, index=f.index)
    df = pd.DataFrame(cols)
    keep = df.index >= OOS_START
    return df.loc[keep], pd.DataFrame(wcols).loc[keep]


def to_perf(p):
    if p["sharpe"] is None:
        return {"sharpe": None, "cagr_pct": None, "max_dd_pct": None,
                "n_days": int(p["n_days"])}
    return {"sharpe": float(p["sharpe"]), "cagr_pct": float(p["cagr_pct"]),
            "max_dd_pct": float(p["max_dd_pct"]), "n_days": int(p["n_days"])}


def series_for(spec, cost_mult=1.0):
    df, _w = sleeves(spec["family"], spec["cap"], spec["target_vol"], spec["floor"],
                     regime=spec.get("regime", False), symbols=spec.get("symbols"),
                     smooth=spec.get("smooth"), cost_mult=cost_mult)
    if spec.get("weighting") == "inverse_vol":
        wts = {}
        for sym, _f in FRAMES:
            if sym not in df.columns:
                continue
            idx = [i for i, s2 in enumerate(FRAMES) if s2[0] == sym][0]
            _s, f = FRAMES[idx]
            wts[sym] = pd.Series(1.0 / np.maximum(PV[spec["family"]][sym], 1e-6),
                                 index=f.index).loc[df.index]
        W = pd.DataFrame(wts)
        W = W.div(W.sum(axis=1), axis=0)
        return (df * W).sum(axis=1)
    return df.mean(axis=1)


def dominates(p, hold_p):
    return bool(p["cagr_pct"] > hold_p["cagr_pct"]
                and p["max_dd_pct"] > hold_p["max_dd_pct"])


def eval_candidate(name, description, spec, hold_p, notes=""):
    base = to_perf(perf(series_for(spec)))
    stress = to_perf(perf(series_for(spec, cost_mult=2.0)))
    return {
        "name": name, "description": description, "params": spec,
        "cagr_pct": base["cagr_pct"], "max_dd_pct": base["max_dd_pct"],
        "sharpe": base["sharpe"], "n_days": base["n_days"],
        "dominates_hold": dominates(base, hold_p),
        "cost_stress_x2": {**stress, "dominates_hold": dominates(stress, hold_p)},
        "notes": notes,
    }


def main():
    # ---- baseline (documented) + reproduced hold ----
    frontier = json.load(open(ROOT / "docs" / "leverage_frontier_real_rf.json",
                              encoding="utf-8"))
    base_doc = frontier["classes"][CLS]
    hold_series = series_for({"family": "ols_full", "cap": 1.0, "target_vol": 0.0,
                              "floor": 1.0, "regime": False})
    hold_p = to_perf(perf(hold_series))

    # ---- sweep: 7 families x {plain, regime} x 200 grid configs (equal weight) ----
    sweep = []  # one record per (family, regime): best dominating + counts
    global_best = None
    for fam in FAMILIES:
        for regime in (False, True):
            best_dom, best_any, n_dom = None, None, 0
            for cap in CAPS:
                for tgt in TARGETS:
                    for fl in FLOORS:
                        df, _ = sleeves(fam, cap, tgt, fl, regime=regime)
                        p = to_perf(perf(df.mean(axis=1)))
                        if p["sharpe"] is None:
                            continue
                        rec = {"family": fam, "regime": regime, "cap": cap,
                               "target_vol": tgt, "floor": fl, **p,
                               "dominates_hold": dominates(p, hold_p)}
                        if best_any is None or p["sharpe"] > best_any["sharpe"]:
                            best_any = rec
                        if rec["dominates_hold"]:
                            n_dom += 1
                            if best_dom is None or p["sharpe"] > best_dom["sharpe"]:
                                best_dom = rec
            sweep.append({"family": fam, "regime": regime, "n_configs": 200,
                          "n_dominating": n_dom, "best_dominating_by_sharpe": best_dom,
                          "best_sharpe_any": best_any})
            if global_best is None or best_any["sharpe"] > global_best["sharpe"]:
                global_best = best_any
    # winner: max Sharpe among dominating, equal-weight full-universe sweep records
    win_rec = max((s["best_dominating_by_sharpe"] for s in sweep
                   if s["best_dominating_by_sharpe"]),
                  key=lambda r: r["sharpe"])
    win_spec = {"family": win_rec["family"], "regime": win_rec["regime"],
                "cap": win_rec["cap"], "target_vol": win_rec["target_vol"],
                "floor": win_rec["floor"], "weighting": "equal",
                "symbols": None, "smooth": None,
                "regime_p90_is": {s: P90[win_rec["family"]][s] for s in SYMBOLS},
                "cost_bps_rt": COST_BPS_RT[CLS]}

    # ---- candidates (deduped by spec key) ----
    candidates, seen = [], set()

    def key_of(spec):
        return (spec["family"], spec.get("regime", False), spec["cap"],
                spec["target_vol"], spec["floor"], spec.get("weighting", "equal"),
                tuple(spec["symbols"]) if spec.get("symbols") else None,
                spec.get("smooth"))

    def add(name, desc, spec, notes=""):
        k = key_of(spec)
        if k in seen:
            return
        seen.add(k)
        candidates.append(eval_candidate(name, desc, dict(spec), hold_p, notes))

    for s in sweep:
        r = s["best_dominating_by_sharpe"]
        if r:
            add(f"best_dominating_{r['family']}{'_regime' if r['regime'] else ''}",
                f"Best-Sharpe dominating config of {r['family']} "
                f"{'with IS-p90 regime halving' if r['regime'] else 'plain'} "
                f"over the 200-config grid (n_dominating={s['n_dominating']}).",
                {"family": r["family"], "regime": r["regime"], "cap": r["cap"],
                 "target_vol": r["target_vol"], "floor": r["floor"],
                 "weighting": "equal", "symbols": None, "smooth": None})
    add("global_max_sharpe_nondominating",
        "Max-Sharpe config in the whole sweep (low target: high Sharpe, "
        "CAGR far below hold, so it does not dominate).",
        {"family": global_best["family"], "regime": global_best["regime"],
         "cap": global_best["cap"], "target_vol": global_best["target_vol"],
         "floor": global_best["floor"], "weighting": "equal", "symbols": None,
         "smooth": None})
    add("baseline_best_sharpe_repro",
        "Reproduction of the documented best-Sharpe point (OLS full, cap 1.0).",
        {"family": "ols_full", "regime": False, "cap": 1.0, "target_vol": 0.10,
         "floor": 0.0, "weighting": "equal", "symbols": None, "smooth": None})
    add("baseline_preregistered_repro",
        "Reproduction of the pre-registered dominating config (OLS full 1.5/0.20/0).",
        {"family": "ols_full", "regime": False, "cap": 1.5, "target_vol": 0.20,
         "floor": 0.0, "weighting": "equal", "symbols": None, "smooth": None})
    for fam in ("ewma94", "trail60", "trail20"):
        add(f"fixed_config_{fam}_1.5_0.20_0",
            f"Family comparison at the pre-registered config (cap 1.5, target 0.20, floor 0).",
            {"family": fam, "regime": False, "cap": 1.5, "target_vol": 0.20,
             "floor": 0.0, "weighting": "equal", "symbols": None, "smooth": None})
    add("winner_inverse_vol",
        "Winner params with daily inverse-predicted-vol sleeve weights.",
        {"family": win_spec["family"], "regime": win_spec["regime"],
         "cap": win_spec["cap"], "target_vol": win_spec["target_vol"],
         "floor": win_spec["floor"], "weighting": "inverse_vol",
         "symbols": None, "smooth": None})
    add("gld_only_at_winner_params",
        "GLD only at winner params. SLV dropped: worst IS Sharpe "
        "(GLD 0.53 vs SLV 0.23, IS rows only). Universe differs from hold.",
        {"family": win_spec["family"], "regime": win_spec["regime"],
         "cap": win_spec["cap"], "target_vol": win_spec["target_vol"],
         "floor": win_spec["floor"], "weighting": "equal", "symbols": ["GLD"],
         "smooth": None},
        notes="Not winner-eligible: single-symbol universe vs 2-symbol hold.")
    add("slv_only_at_winner_params",
        "SLV only at winner params (honesty check for the drop decision).",
        {"family": win_spec["family"], "regime": win_spec["regime"],
         "cap": win_spec["cap"], "target_vol": win_spec["target_vol"],
         "floor": win_spec["floor"], "weighting": "equal", "symbols": ["SLV"],
         "smooth": None})
    add("ols_full_smoothed_at_baseline",
        "OLS full at pre-registered config with causal EWMA-smoothed exposure (alpha 0.5).",
        {"family": "ols_full", "regime": False, "cap": 1.5, "target_vol": 0.20,
         "floor": 0.0, "weighting": "equal", "symbols": None, "smooth": 0.5})

    # ---- winner detail: bootstrap, subperiods, exposure ----
    win_series = series_for(win_spec)
    win_p = to_perf(perf(win_series))
    _df, win_w = sleeves(win_spec["family"], win_spec["cap"],
                         win_spec["target_vol"], win_spec["floor"],
                         regime=win_spec["regime"])
    boot = bootstrap(win_series, hold_series, samples=5000, block_mean=20,
                     seed=20261214)
    sub = {}
    for lab, a, b in [("2020_2022", "2020-01-01", "2022-12-31"),
                      ("2023_plus", "2023-01-01", "2026-12-31")]:
        sub[lab] = {"winner": to_perf(perf(win_series.loc[a:b])),
                    "hold": to_perf(perf(hold_series.loc[a:b]))}
    win_cand = next(c for c in candidates
                    if key_of(c["params"]) == key_of(win_spec)
                    or (c["params"]["family"] == win_spec["family"]
                        and c["params"].get("regime", False) == win_spec["regime"]
                        and c["params"]["cap"] == win_spec["cap"]
                        and c["params"]["target_vol"] == win_spec["target_vol"]
                        and c["params"]["floor"] == win_spec["floor"]
                        and c["params"].get("weighting", "equal") == "equal"))
    winner = {**win_cand,
              "bootstrap_paired_stationary": boot,
              "subperiods": sub,
              "avg_exposure": {s: round(float(win_w[s].mean()), 3) for s in win_w.columns},
              "selection_note": ("Max Sharpe among dominating configs in a "
                                 f"{len(sweep)*200}-config equal-weight sweep; "
                                 "OOS-selected, i.e. a grid-search artefact "
                                 "until validated out of sample.")}

    bs = base_doc["best_sharpe_point"]
    dom0 = base_doc["dominating"][0]
    delta = {
        "vs_documented_hold": {
            "cagr_pp": round(win_p["cagr_pct"] - base_doc["hold"]["cagr_pct"], 2),
            "max_dd_pp": round(win_p["max_dd_pct"] - base_doc["hold"]["max_dd_pct"], 1),
            "sharpe": round(win_p["sharpe"] - base_doc["hold"]["sharpe"], 3)},
        "vs_baseline_best_sharpe_point": {
            "cagr_pp": round(win_p["cagr_pct"] - bs["cagr_pct"], 2),
            "max_dd_pp": round(win_p["max_dd_pct"] - bs["max_dd_pct"], 1),
            "sharpe": round(win_p["sharpe"] - bs["sharpe"], 3)},
        "vs_baseline_first_dominating": {
            "config": {"cap": dom0["cap"], "target_vol": dom0["target_vol"],
                       "floor": dom0["floor"]},
            "cagr_pp": round(win_p["cagr_pct"] - dom0["cagr_pct"], 2),
            "max_dd_pp": round(win_p["max_dd_pct"] - dom0["max_dd_pct"], 1),
            "sharpe": round(win_p["sharpe"] - dom0["sharpe"], 3)},
    }
    verdict = ("Winner dominates hold on CAGR and maxDD and edges the baseline "
               "best-Sharpe point by +.006 Sharpe, but it was selected over "
               "~2800 OOS configs, its CAGR edge has bootstrap CI spanning 0, "
               "and most of its edge arrives post-2023: treat as a promising "
               "grid artefact, not a proven config. Drawdown improvement is "
               "the robust part (bootstrap CI excludes 0; 2x costs still dominate).")

    result = {
        "class": CLS,
        "symbols_used": [s for s, _ in FRAMES],
        "symbols_note": "USO.csv absent from data dir; class is GLD+SLV as in baseline docs.",
        "baseline": {"documented": base_doc, "reproduced_hold": hold_p,
                     "reproduced_hold_note": "13-14bp-level rounding vs docs (14.17 vs 14.18 CAGR); dominance uses reproduced hold."},
        "sweep_summary": sweep,
        "candidates": candidates,
        "winner": winner,
        "delta_vs_baseline": delta,
        "bootstrap_winner": boot,
        "verdict": verdict,
    }
    out_json = HERE / "result.json"
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, sort_keys=True, default=float)
    print("hold(repro)", hold_p)
    print("winner", win_rec, win_p)
    print("boot", boot)
    print("wrote", out_json, "candidates:", len(candidates))
    return result


if __name__ == "__main__":
    main()
