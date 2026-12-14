#!/usr/bin/env python3
"""FOREX per-class review: finer grid + alternative vol forecasts vs equal-weight hold.

Honesty rules (BRIEF.md): OLS fitted only on date <= 2019-12-31; all headline
performance OOS >= 2020-01-01; costs 4bps RT (x2 stress reported); real FRED rf;
cash earns rf when w<1, borrowing at rf+1%/252 when w>1; no new data.
Configs picked by IS Sharpe are honest preselections; configs picked by OOS
Sharpe are flagged grid-search artefacts.
Writes result.json next to this script. Run from repo root.
"""
from __future__ import annotations
import json, os, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # reports/agent_reviews/FOREX -> ar62
sys.path.insert(0, str(ROOT))
from tools.class_vol_prediction import COST_BPS_RT, FEATURES, IS_END, OOS_START, frame, ols_fit, ols_pred, perf, universes
from tools.mdd_block_bootstrap import bootstrap, rf_series

CLS = "FOREX"; DAYS = 252.0; LEVER = 0.01 / 252.0
COST = COST_BPS_RT[CLS] / 1e4
REDUCED = ["log_vol5", "log_vol20", "log_vol60"]

def main():
    rf = rf_series()
    syms = universes()[CLS]
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    names = [s for s, _ in frames]
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    m_full = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    m_red = ols_fit(allf.loc[is_m, REDUCED].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))

    idx = pd.DatetimeIndex(sorted(set().union(*[set(f.index) for _, f in frames])))
    n = len(idx); k = len(frames)
    R = np.full((n, k), np.nan); RF = np.zeros((n, k))
    PV = {fam: np.full((n, k), np.nan) for fam in ["ols", "reduced", "trail20", "trail60", "ewma", "blend"]}
    for j, (s, f) in enumerate(frames):
        pos = idx.get_indexer(f.index.normalize())
        # idx built from raw index; frames share DatetimeIndex midnight-normalised timestamps
        pos = idx.get_indexer(f.index)
        R[pos, j] = f["ret_next"].to_numpy(float)
        RF[pos, j] = rf.reindex(f.index.normalize()).ffill().bfill().to_numpy(float)
        pv_ols = np.exp(ols_pred(m_full, f[FEATURES].to_numpy(float)))
        pv_red = np.exp(ols_pred(m_red, f[REDUCED].to_numpy(float)))
        pv_t20 = np.exp(f["log_vol20"].to_numpy(float)) * np.sqrt(DAYS)
        pv_t60 = np.exp(f["log_vol60"].to_numpy(float)) * np.sqrt(DAYS)
        ewma_var = (f["ret"].fillna(0.0) ** 2).ewm(alpha=0.06, adjust=False).mean().shift(1)
        pv_ew = (np.sqrt(ewma_var) * np.sqrt(DAYS)).bfill().to_numpy(float)
        PV["ols"][pos, j] = pv_ols; PV["reduced"][pos, j] = pv_red
        PV["trail20"][pos, j] = pv_t20; PV["trail60"][pos, j] = pv_t60
        PV["ewma"][pos, j] = pv_ew
        PV["blend"][pos, j] = np.sqrt(np.maximum(pv_ols, 1e-6) * np.maximum(pv_t20, 1e-6))
    for fam in PV:  # ffill/bfill gaps per symbol
        PV[fam] = pd.DataFrame(PV[fam]).ffill().bfill().to_numpy(float)
    oos = np.asarray(idx >= OOS_START); ism = np.asarray(idx <= IS_END)

    def book(pv, cap, target, floor, costmult=1.0, regime=False, cols=None, weights=None, period="oos"):
        cols = list(range(k)) if cols is None else cols
        P = pv[:, cols]
        W = np.clip(np.maximum(floor, target / np.maximum(P, 1e-6)), floor, cap)
        if regime:  # halve exposure when pv > IS 90th pct (per symbol, IS only)
            q90 = np.nanpercentile(P[ism], 90, axis=0)
            W = W * np.where(P > q90, 0.5, 1.0)
        pmask = oos if period == "oos" else ism
        W = np.where(pmask[:, None], W, 0.0)
        prev = np.vstack([np.zeros((1, len(cols))), W[:-1]])
        carry = np.where(W < 1.0, (1 - W) * RF[:, cols], -(W - 1) * (RF[:, cols] + LEVER))
        S = W * np.nan_to_num(R[:, cols]) - np.abs(W - prev) * COST * costmult + carry
        S = np.where(np.isnan(R[:, cols]), np.nan, S);        Wm = np.where(pmask[:, None], W, np.nan)
        if weights is None:
            port = np.nanmean(S, axis=1)
        else:
            wv = np.asarray(weights, float)[cols]; port = np.nansum(S * wv, axis=1) / np.nansum(np.where(np.isnan(S), 0, wv), axis=1)
        return pd.Series(port, index=idx), pd.Series(np.nanmean(Wm, axis=1), index=idx)

    hold_mat = pd.Series(np.nanmean(np.where(oos[:, None], R, np.nan), axis=1), index=idx)
    hold_oos = hold_mat[oos]; hold_perf = perf(hold_oos)

    def seg(series, mask):
        return perf(series[mask])

    def cand(name, desc, fam, cap, target, floor, regime=False, cols=None, weights=None, params_extra=None):
        s, wser = book(PV[fam], cap, target, floor, regime=regime, cols=cols, weights=weights)
        s2, _ = book(PV[fam], cap, target, floor, costmult=2.0, regime=regime, cols=cols, weights=weights)
        p = seg(s, oos); p2 = seg(s2, oos)
        dom = bool(p["cagr_pct"] > hold_perf["cagr_pct"] and p["max_dd_pct"] > hold_perf["max_dd_pct"])
        params = {"family": fam, "cap": cap, "target_vol": target, "floor": floor}
        if regime: params["regime"] = "halve if pv>IS90"
        if params_extra: params.update(params_extra)
        return {"name": name, "description": desc, "params": params,
                "cagr_pct": p["cagr_pct"], "max_dd_pct": p["max_dd_pct"], "sharpe": p["sharpe"],
                "dominates_hold": dom, "avg_exposure_oos": round(float(wser[oos].mean()), 3),
                "cost_stress_x2": {kk: p2[kk] for kk in ("cagr_pct", "max_dd_pct", "sharpe")},
                "notes": "", "_series": s[oos]}

    candidates = []
    # --- replicate original best grid point (cap1 tgt0.15 floor0, OLS) ---
    candidates.append(cand("orig_best_grid", "Original best-Sharpe grid point replicated", "ols", 1.0, 0.15, 0.0))
    # --- finer OLS grid (200 configs): IS-selected (honest) and OOS-best (artefact) ---
    grid_rows = []
    caps = [1.0, 1.25, 1.5, 1.75, 2.0]; targets = [0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30]; floors = [0.0, 0.25, 0.5, 0.75, 1.0]
    for cap in caps:
        for tg in targets:
            for fl in floors:
                s, _ = book(PV["ols"], cap, tg, fl)
                s_is, _ = book(PV["ols"], cap, tg, fl, period="is")
                po, pi = seg(s, oos), seg(s_is, ism)
                grid_rows.append({"cap": cap, "target": tg, "floor": fl, "oos": po, "is": pi})
    def best_of(key_seg, key): return max(grid_rows, key=lambda r: (r[key_seg][key] if r[key_seg][key] is not None else -9))
    g_is, g_oos = best_of("is", "sharpe"), best_of("oos", "sharpe")
    dom_grid = [r for r in grid_rows if r["oos"]["cagr_pct"] > hold_perf["cagr_pct"] and r["oos"]["max_dd_pct"] > hold_perf["max_dd_pct"]]
    c_is = cand("ols_finegrid_ISselected", "Finer OLS grid config with best IS Sharpe (honest preselection)", "ols", g_is["cap"], g_is["target"], g_is["floor"])
    c_is["notes"] = f"IS Sharpe {g_is['is']['sharpe']} (IS CAGR {g_is['is']['cagr_pct']}%, IS DD {g_is['is']['max_dd_pct']}%)"
    candidates.append(c_is)
    c_oos = cand("ols_finegrid_OOSbest", "Finer OLS grid config with best OOS Sharpe — GRID-SEARCH ARTEFACT", "ols", g_oos["cap"], g_oos["target"], g_oos["floor"])
    c_oos["notes"] = "Selected on OOS; treat as artefact, not evidence."
    candidates.append(c_oos)
    if dom_grid:
        gd = max(dom_grid, key=lambda r: r["oos"]["sharpe"])
        candidates.append(cand("ols_finegrid_best_dominating", "Best-Sharpe dominating config in fine OLS grid (OOS-selected)", "ols", gd["cap"], gd["target"], gd["floor"]))
    # --- alternative forecast families: IS-selected within a small grid each ---
    for fam, nm in [("trail20", "trail20_ISselected"), ("trail60", "trail60_ISselected"),
                    ("ewma", "ewma_ISselected"), ("blend", "blend50_OLS_trail20_ISselected"),
                    ("reduced", "reducedOLS_ISselected")]:
        best = None
        for cap in [1.0, 1.5]:
            for tg in targets:
                for fl in [0.0, 0.5]:
                    s, _ = book(PV[fam], cap, tg, fl, period="is")
                    pi = seg(s, ism)
                    if best is None or (pi["sharpe"] or -9) > (best[0]["sharpe"] or -9):
                        best = (pi, cap, tg, fl)
        c = cand(nm, f"{fam} forecast, IS-Sharpe-selected small-grid config", fam, best[1], best[2], best[3])
        c["notes"] = f"IS Sharpe {best[0]['sharpe']} at selection."
        candidates.append(c)
    # --- regime / weighting / drop-worst variants on the IS-selected OLS config ---
    icfg = (g_is["cap"], g_is["target"], g_is["floor"])
    candidates.append(cand("ols_regime_halve", "IS-selected OLS + exposure halved when pv>IS90", "ols", *icfg, regime=True))
    inv_w = 1.0 / np.nanmean(PV["ols"][ism], axis=0); inv_w = inv_w / inv_w.sum()
    candidates.append(cand("ols_invvol_weight", "IS-selected OLS, static inverse-vol (IS) symbol weights", "ols", *icfg, weights=inv_w))
    # worst IS symbol by IS hold CAGR (ret_next, IS slice)
    is_hold_cagr = {}
    for j, nm_ in enumerate(names):
        ser = pd.Series(R[ism, j], index=idx[ism]).dropna()
        is_hold_cagr[nm_] = perf(ser)["cagr_pct"]
    worst = min(is_hold_cagr, key=lambda x: is_hold_cagr[x])
    cols_keep = [j for j, nm_ in enumerate(names) if nm_ != worst]
    candidates.append(cand("ols_drop_worstIS", f"IS-selected OLS, drop worst-IS symbol ({worst})", "ols", *icfg, cols=cols_keep,
                           params_extra={"dropped_symbol_is_worst": worst}))
    # --- static matched-vol blend diagnostic (ex-post, not a tradable candidate) ---
    s_win_pre, _ = book(PV["ols"], *icfg)
    candidates.append(cand("orig_best_grid_x2ref", "placeholder removed", "ols", 1.0, 0.15, 0.0))
    candidates.pop()  # drop placeholder; static blend added below after winner choice

    # per-symbol decomposition (hold, costless ret_next)
    per_sym = {}
    for j, nm_ in enumerate(names):
        so = pd.Series(R[oos, j], index=idx[oos]).dropna(); si = pd.Series(R[ism, j], index=idx[ism]).dropna()
        per_sym[nm_] = {"is": perf(si), "oos": perf(so)}

    # winner: max OOS Sharpe among eligible (exclude static diagnostic added later)
    elig = [c for c in candidates if not c["name"].startswith("static")]
    doms = [c for c in elig if c["dominates_hold"]]
    winner = max(doms, key=lambda c: c["sharpe"]) if doms else max(elig, key=lambda c: c["sharpe"])
    # static blend matched to winner vol (diagnostic)
    rf_oos = rf.reindex(hold_oos.index.normalize()).ffill().bfill()
    wstar = float(winner["_series"].std() / hold_oos.std()) if hold_oos.std() > 0 else 1.0
    static_s = wstar * fill_hold(hold_oos) + (1 - wstar) * rf_oos.to_numpy(float)
    sp = perf(pd.Series(static_s, index=hold_oos.index))
    static_c = {"name": "static_blend_matchedvol_DIAGNOSTIC", "description": "w*hold+(1-w*)rf, w*=sd(winner)/sd(hold) OOS — ex-post diagnostic, not tradable",
                "params": {"w_star": round(wstar, 3)}, "cagr_pct": sp["cagr_pct"], "max_dd_pct": sp["max_dd_pct"],
                "sharpe": sp["sharpe"], "dominates_hold": bool(sp["cagr_pct"] > hold_perf["cagr_pct"] and sp["max_dd_pct"] > hold_perf["max_dd_pct"]),
                "cost_stress_x2": {kk: sp[kk] for kk in ("cagr_pct", "max_dd_pct", "sharpe")},
                "notes": "If this matches/beats winner, winner is cash dilution, not timing skill."}
    candidates.append(static_c)

    boot = bootstrap(winner["_series"].dropna(), hold_oos.dropna().reindex(winner["_series"].dropna().index), 2000, 20, seed=20261214)
    orig_best = next(c for c in candidates if c["name"] == "orig_best_grid")
    for c in candidates: c.pop("_series", None)
    winner_pub = {kk: winner[kk] for kk in winner if kk != "_series"}
    result = {
        "class": CLS, "cost_bps_rt": COST_BPS_RT[CLS], "rf": "FRED DGS3MO daily (real)",
        "baseline": {"hold": hold_perf, "best_grid_sharpe_original": {"cap": 1.0, "target_vol": 0.15, "floor": 0.0,
                     "cagr_pct": 0.45, "max_dd_pct": -5.3, "sharpe": 0.181, "dominates_hold": False},
                     "n_dominating_original_grid": 0, "replicated_orig_best": {kk: orig_best[kk] for kk in ("cagr_pct", "max_dd_pct", "sharpe", "dominates_hold")}},
        "fine_grid_ols": {"n_configs": len(grid_rows), "n_dominating_oos": len(dom_grid),
                          "is_selected": {"cap": g_is["cap"], "target": g_is["target"], "floor": g_is["floor"], "is": g_is["is"], "oos": g_is["oos"]},
                          "oos_best": {"cap": g_oos["cap"], "target": g_oos["target"], "floor": g_oos["floor"], "oos": g_oos["oos"]}},
        "per_symbol_hold": per_sym,
        "candidates": candidates, "winner": winner_pub,
        "delta_vs_baseline": {"vs_hold": {"cagr_pp": round(winner["cagr_pct"] - hold_perf["cagr_pct"], 2),
                                          "dd_pp": round(winner["max_dd_pct"] - hold_perf["max_dd_pct"], 1),
                                          "sharpe": round(winner["sharpe"] - hold_perf["sharpe"], 3)},
                              "vs_orig_best_grid": {"cagr_pp": round(winner["cagr_pct"] - orig_best["cagr_pct"], 2),
                                                    "dd_pp": round(winner["max_dd_pct"] - orig_best["max_dd_pct"], 1),
                                                    "sharpe": round(winner["sharpe"] - orig_best["sharpe"], 3)}},
        "winner_bootstrap_paired": boot,
        "verdict": "" }
    result["verdict"] = ("Dominates hold in-window" if winner["dominates_hold"] else "Does not dominate hold") + \
        f"; winner={winner['name']} Sharpe {winner['sharpe']} vs orig best 0.181. " + \
        (f"Matched-vol static blend (w*={round(wstar,3)}) Sharpe {sp['sharpe']}, CAGR {sp['cagr_pct']}% — " +
         ("BEATS winner: dominance is cash dilution at rf>FX drift, not vol-timing skill." if sp["sharpe"] > winner["sharpe"] else "does not beat winner.")
         ) + " Winner picked by OOS Sharpe among candidates (selection bias); *_ISselected rows are IS-preselected within family."
    with open(HERE / "result.json", "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)
    print(json.dumps({"hold": hold_perf, "finegrid_is": result["fine_grid_ols"]["is_selected"],
                      "finegrid_oosbest": result["fine_grid_ols"]["oos_best"], "n_dom_grid": len(dom_grid),
                      "candidates": [{kk: c.get(kk) for kk in ("name", "cagr_pct", "max_dd_pct", "sharpe", "dominates_hold", "avg_exposure_oos")} for c in candidates],
                      "winner": winner_pub["name"], "static": sp, "boot": boot, "worst_is": worst, "per_sym_oos": {k: v["oos"] for k, v in per_sym.items()}}, indent=1, default=str))

def fill_hold(s):
    return s.fillna(0.0).to_numpy(float)

if __name__ == "__main__":
    main()
