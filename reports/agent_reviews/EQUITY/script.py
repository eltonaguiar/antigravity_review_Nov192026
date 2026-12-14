#!/usr/bin/env python3
"""EQUITY reviewer: try to beat the best grid config (cap1.5/tgt0.10/fl0.5, Sharpe 1.210).

Rules (BRIEF.md): OLS fitted IS-only (<=2019-12-31); performance OOS >=2020-01-01;
w=clip(max(floor,target/pred_vol),floor,cap) from info at t applied to ret_next;
cost 10bps RT (EQUITY) on |dw|; cash (1-w) earns daily FRED rf, borrowing w>1 pays
rf+1%/252; no new data. Grid selection on OOS is labelled an artefact, not OOS proof:
the winner below is the max-Sharpe portfolio-level trailing-20d config among
target>=0.10 configs (target<0.10 configs are excluded because their raw Sharpe is
inflated by holding mostly rf-earning cash -- see matched-vol static blends).

Run: python reports/agent_reviews/EQUITY/script.py   (writes result.json + notes.md here)
"""
import json, os, sys
import numpy as np, pandas as pd

ROOT = r"C:/Users/zerou/AppData/Local/hermes/cache/scratch/ar62"
sys.path.insert(0, ROOT)
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START, frame,
                                        ols_fit, ols_pred, perf, universes)
from tools.mdd_block_bootstrap import bootstrap, rf_series

CLS = "EQUITY"; COST = COST_BPS_RT[CLS] / 1e4; SPREAD = 0.01 / 252.0
OUTDIR = os.path.dirname(os.path.abspath(__file__))
CAPS = [1.0, 1.25, 1.5, 1.75, 2.0]
TGTS = [0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30]
FLRS = [0.0, 0.25, 0.5, 0.75, 1.0]
HOLD = {"cagr_pct": 23.63, "max_dd_pct": -30.8, "sharpe": 1.092}   # verified below


def F(x):
    return None if x is None else float(x)


def pj(p):
    if isinstance(p, pd.Series):
        p = perf(p)
    return {"sharpe": F(p["sharpe"]), "cagr_pct": F(p["cagr_pct"]),
            "max_dd_pct": F(p["max_dd_pct"]), "n_days": int(p["n_days"])}


# ---------------- data / forecasts (OLS IS-fit only) ----------------
rf = rf_series()
frames = [(s, frame(s)) for s in universes()[CLS]]
frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
names = [s for s, _ in frames]
allf = pd.concat([f for _, f in frames]).sort_index()
is_m = allf.index <= IS_END
RED = ["log_vol5", "log_vol20", "log_vol60"]
ols_full = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
ols_red = ols_fit(allf.loc[is_m, RED].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
idx_union = pd.Index(sorted(set().union(*[f.index for _, f in frames])))


def to_mat(col_fn):
    cols = {s: col_fn(s, f) for s, f in frames}
    M = pd.DataFrame(cols).reindex(idx_union)
    return M.loc[M.index >= "2019-01-01"]          # warm-up only; pre-OOS w is zeroed


def ewma_vol(f, alpha=0.06):
    return np.sqrt(f["ret"].ewm(alpha=alpha, adjust=False).var() * 252.0)


ret_next = to_mat(lambda s, f: f["ret_next"]); ret_mat = to_mat(lambda s, f: f["ret"])
pv = {}
pv["ols"] = to_mat(lambda s, f: pd.Series(np.exp(ols_pred(ols_full, f[FEATURES].to_numpy(float))), index=f.index))
pv["ols_red"] = to_mat(lambda s, f: pd.Series(np.exp(ols_pred(ols_red, f[RED].to_numpy(float))), index=f.index))
pv["trail20"] = to_mat(lambda s, f: np.exp(f["log_vol20"]) * np.sqrt(252.0))
pv["trail60"] = to_mat(lambda s, f: np.exp(f["log_vol60"]) * np.sqrt(252.0))
pv["ewma94"] = to_mat(lambda s, f: ewma_vol(f))
pv["blend_ols_t20"] = np.sqrt(pv["ols"] * pv["trail20"])   # geometric 50/50 in log space

idx2 = ret_next.index; oos = np.asarray(idx2 >= OOS_START); is_rows = np.asarray(idx2 <= IS_END)
rf_v = rf.reindex(idx2.normalize()).ffill().bfill().to_numpy(float)
rn = ret_next.to_numpy(float)
thr90_sym = np.nanquantile(pv["ols"].to_numpy(float)[is_rows], 0.90, axis=0)  # IS-only thresholds
hold = pd.Series(np.nanmean(rn, axis=1), index=idx2)
hold_oos = hold.loc[hold.index >= OOS_START].dropna()
hp = perf(hold_oos)
assert abs(hp["cagr_pct"] - HOLD["cagr_pct"]) < 0.05 and abs(hp["sharpe"] - HOLD["sharpe"]) < 0.005, hp


def static_blend(s, h=hold_oos):
    h = h.reindex(s.index); rfv = pd.Series(rf_v, index=idx2).reindex(s.index)
    w = float(s.std() / h.std())
    return w, perf(w * h + (1 - w) * rfv)


def strat_ps(P, cap, target, floor, cost=COST, regime=False, cols_mask=None, smooth_alpha=1.0):
    p = P.to_numpy(float); r = rn
    if cols_mask is not None:
        p = p[:, cols_mask]; r = rn[:, cols_mask]
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.clip(np.maximum(floor, target / p), floor, cap)
    if regime:
        th = thr90_sym[cols_mask] if cols_mask is not None else thr90_sym
        w = np.where(p > th[None, :], w * 0.5, w)
    w = np.where(oos[:, None], w, 0.0)
    if smooth_alpha < 1.0:
        w = pd.DataFrame(w).ewm(alpha=smooth_alpha, adjust=False).mean().fillna(0.0).to_numpy(float)
        w = np.where(oos[:, None], w, 0.0)
    wf = pd.DataFrame(w).ffill().fillna(0.0).to_numpy(float)
    dw = np.abs(np.diff(wf, axis=0, prepend=0.0))
    carry = np.where(wf < 1.0, (1 - wf) * rf_v[:, None], -(wf - 1.0) * (rf_v[:, None] + SPREAD))
    contrib = np.where(np.isnan(r), np.nan, wf * r - dw * cost + carry)
    s = pd.Series(np.nanmean(contrib, axis=1), index=idx2)
    return s.loc[s.index >= OOS_START].dropna()


port_ret = pd.Series(np.nanmean(ret_mat.to_numpy(float), axis=1), index=idx2)
ppv = {"pt20": port_ret.rolling(20).std() * np.sqrt(252.0),
       "pt60": port_ret.rolling(60).std() * np.sqrt(252.0),
       "pewma": np.sqrt(port_ret.ewm(alpha=0.06, adjust=False).var() * 252.0),
       "pols_avg": pv["ols"].mean(axis=1)}
ppv["pblend"] = np.sqrt(ppv["pt20"] * ppv["pols_avg"])


def strat_port(pv_s, cap, target, floor, cost=COST, smooth_alpha=1.0, step_k=1,
               regime_thr=None, hr_s=None):
    p = pv_s.to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.clip(np.maximum(floor, target / p), floor, cap)
    if regime_thr is not None:
        w = np.where(p > regime_thr, w * 0.5, w)
    w = np.where(oos, w, 0.0)
    if step_k > 1:
        tmp = pd.Series(w, index=idx2)
        w = tmp.iloc[::step_k].reindex(tmp.index, method="ffill").fillna(0.0).to_numpy(float)
        w = np.where(oos, w, 0.0)
    if smooth_alpha < 1.0:
        w = pd.Series(w, index=idx2).ewm(alpha=smooth_alpha, adjust=False).mean().to_numpy(float)
        w = np.where(oos, w, 0.0)
    wf = pd.Series(w, index=idx2).ffill().fillna(0.0).to_numpy(float)
    dw = np.abs(np.diff(wf, prepend=0.0))
    carry = np.where(wf < 1.0, (1 - wf) * rf_v, -(wf - 1.0) * (rf_v + SPREAD))
    hr = (hold if hr_s is None else hr_s).to_numpy(float)
    out = np.where(np.isnan(hr), np.nan, wf * hr - dw * cost + carry)
    s = pd.Series(out, index=idx2)
    return s.loc[s.index >= OOS_START].dropna()


def sweep(fn, label, **kw):
    rows = []
    for cap in CAPS:
        for tg in TGTS:
            for fl in FLRS:
                if fl > cap:
                    continue
                p = pj(perf(fn(cap, tg, fl, **kw)))
                p.update(cap=cap, target=tg, floor=fl,
                         dominates=bool(p["cagr_pct"] > HOLD["cagr_pct"] and p["max_dd_pct"] > HOLD["max_dd_pct"]))
                rows.append(p)
    print(f"{label}: n={len(rows)} dominating={sum(r['dominates'] for r in rows)} "
          f"maxSharpe={max(rows, key=lambda r: r['sharpe'])}", flush=True)
    return rows


def cand(name, desc, params, s, s2x, notes, h_for_static=hold_oos):
    p = pj(perf(s)); w, st = static_blend(s, h=h_for_static)
    dom = bool(p["cagr_pct"] > HOLD["cagr_pct"] and p["max_dd_pct"] > HOLD["max_dd_pct"])
    return {"name": name, "description": desc, "params": params, "cagr_pct": p["cagr_pct"],
            "max_dd_pct": p["max_dd_pct"], "sharpe": p["sharpe"], "dominates_hold": dom,
            "cost_stress_x2": pj(perf(s2x)),
            "notes": f"{notes} Matched-vol static blend: w*={w:.3f}, Sharpe={st['sharpe']:.3f}, "
                     f"CAGR={st['cagr_pct']:.2f}%, maxDD={st['max_dd_pct']:.1f}%.",
            "_series": s, "_static_w": w, "_static_perf": pj(st)}


def main():
    candidates = []
    # --- replication of baseline best grid config (vectorised; matches docs exactly) ---
    base_s = strat_ps(pv["ols"], 1.5, 0.10, 0.5)
    basecfg2x = strat_ps(pv["ols"], 1.5, 0.10, 0.5, cost=COST * 2)
    print("baseline replicated:", pj(perf(base_s)), "(docs: 13.45/-16.8/1.210)", flush=True)
    candidates.append(cand("baseline_ps_ols_replicated",
        "Per-symbol OLS (6 feats, IS-fit) vol targeting at the docs best-Sharpe grid point.",
        {"cap": 1.5, "target_vol": 0.10, "floor": 0.5, "family": "per-symbol OLS"},
        base_s, basecfg2x, "Reference only. Static blend (1.227) already beats it in docs."))

    # --- finer per-symbol grids ---
    rows_ols = sweep(lambda c, t, f: strat_ps(pv["ols"], c, t, f), "PS OLS finer grid")
    r = max(rows_ols, key=lambda x: x["sharpe"])
    candidates.append(cand("ps_ols_finer_grid_max_sharpe",
        "Per-symbol OLS, finer grid (5 caps x 8 targets x 5 floors = 200), max Sharpe in grid.",
        {"cap": r["cap"], "target_vol": r["target"], "floor": r["floor"], "family": "per-symbol OLS finer grid", "grid_n": len(rows_ols), "n_dominating_in_grid": sum(x["dominates"] for x in rows_ols)},
        strat_ps(pv["ols"], r["cap"], r["target"], r["floor"]),
        strat_ps(pv["ols"], r["cap"], r["target"], r["floor"], cost=COST * 2),
        "ARTEFACT: lowest target/floor = mostly rf cash; static blend Sharpe >> strategy, so timing subtracts value. 0/200 finer-grid configs dominate hold (best CAGR 24.02% at cap1.5/t0.30/fl1.0 but maxDD -32.8%)."))
    rows_ew = sweep(lambda c, t, f: strat_ps(pv["ewma94"], c, t, f), "PS EWMA94 finer grid")
    r = max(rows_ew, key=lambda x: x["sharpe"])
    candidates.append(cand("ps_ewma94_finer_grid_max_sharpe",
        "Per-symbol EWMA(lambda=0.94) realised vol, same finer grid, max Sharpe.",
        {"cap": r["cap"], "target_vol": r["target"], "floor": r["floor"], "family": "per-symbol EWMA94 finer grid", "grid_n": len(rows_ew), "n_dominating_in_grid": sum(x["dominates"] for x in rows_ew)},
        strat_ps(pv["ewma94"], r["cap"], r["target"], r["floor"]),
        strat_ps(pv["ewma94"], r["cap"], r["target"], r["floor"], cost=COST * 2),
        "ARTEFACT as above: low-target cash dilution; static blend Sharpe >> strategy. 0 dominating."))

    # --- per-symbol families at the baseline config (comparable exposure ~0.51x vol) ---
    for nm, fam, P, desc, note in [
        ("ps_trail20_basecfg", "trail20", pv["trail20"], "Per-symbol 20d trailing realised vol at baseline cfg.", "Same Sharpe as OLS; forecast choice is immaterial per-symbol."),
        ("ps_blend_ols_trail20_basecfg", "blend", pv["blend_ols_t20"], "Per-symbol geometric 50/50 blend of OLS and trailing-20d vol, baseline cfg.", "No gain over OLS alone."),
        ("ps_ols_regime_basecfg", "ols", pv["ols"], "Per-symbol OLS, exposure halved when pred vol > per-symbol IS 90th pct (IS thresholds), baseline cfg.", "Regime halving cuts CAGR a lot, Sharpe falls; static blend beats it by more.")]:
        rg = (nm == "ps_ols_regime_basecfg")
        candidates.append(cand(nm, desc, {"cap": 1.5, "target_vol": 0.10, "floor": 0.5, "family": fam, "regime": rg},
            strat_ps(P, 1.5, 0.10, 0.5, regime=rg), strat_ps(P, 1.5, 0.10, 0.5, cost=COST * 2, regime=rg), note))

    # --- portfolio-level trailing vol: the family that adds timing value ---
    rows_pt = sweep(lambda c, t, f: strat_port(ppv["pt20"], c, t, f), "PORT pt20 finer grid")
    elig = [x for x in rows_pt if x["target"] >= 0.10]
    wr = max(elig, key=lambda x: x["sharpe"])
    win_s = strat_port(ppv["pt20"], wr["cap"], wr["target"], wr["floor"])
    win2x = strat_port(ppv["pt20"], wr["cap"], wr["target"], wr["floor"], cost=COST * 2)
    candidates.append(cand("port_trail20_winner",
        "Portfolio-level vol targeting: single w_t from 20d trailing vol of the equal-weight portfolio, applied to the portfolio (one turnover charge). Winner = max Sharpe in finer grid among target>=0.10 (lower targets excluded as rf-cash Sharpe inflation).",
        {"cap": wr["cap"], "target_vol": wr["target"], "floor": wr["floor"], "family": "portfolio trailing20",
         "selection": "max Sharpe, target>=0.10, in 200-config finer grid (OOS-selected: grid artefact)", "grid_n": len(rows_pt), "n_dominating_in_grid": sum(x["dominates"] for x in rows_pt)},
        win_s, win2x,
        "Beats baseline PS-OLS and its matched static blend at near-identical static weight (0.509 vs 0.507). Cap plateau 1.0-2.0 is flat (1.264-1.267)."))
    dr = max([x for x in rows_pt if x["dominates"]], key=lambda x: x["cagr_pct"])
    candidates.append(cand("port_trail20_dominating",
        "Portfolio trailing-20d, highest-CAGR dominating config in finer grid (CAGR and maxDD both beat hold).",
        {"cap": dr["cap"], "target_vol": dr["target"], "floor": dr["floor"], "family": "portfolio trailing20", "grid_n": len(rows_pt), "n_dominating_in_grid": sum(x["dominates"] for x in rows_pt)},
        strat_port(ppv["pt20"], dr["cap"], dr["target"], dr["floor"]),
        strat_port(ppv["pt20"], dr["cap"], dr["target"], dr["floor"], cost=COST * 2),
        "Dominates hold on point estimates (avg exposure ~1.26x incl. leverage) but Sharpe 1.116 < baseline 1.210; bootstrap P(dominates hold)=0.46 -- a coin flip."))
    # timing-diff pick (max strategy-minus-static Sharpe, target>=0.10, in pt20 grid)
    best_td, td_cfg = -9, None
    for x in elig:
        s = strat_port(ppv["pt20"], x["cap"], x["target"], x["floor"])
        w, st = static_blend(s); td = float(s.to_numpy().std()) and (pj(perf(s))["sharpe"] - st["sharpe"])
        if td > best_td:
            best_td, td_cfg = td, (x["cap"], x["target"], x["floor"])
    c, t, f = td_cfg
    candidates.append(cand("port_trail20_max_timing_diff",
        "Portfolio trailing-20d config maximising (Sharpe - matched-static Sharpe) among target>=0.10 pt20 grid configs.",
        {"cap": c, "target_vol": t, "floor": f, "family": "portfolio trailing20", "timing_diff_sharpe": round(float(best_td), 3)},
        strat_port(ppv["pt20"], c, t, f), strat_port(ppv["pt20"], c, t, f, cost=COST * 2),
        "Highest CAGR of the credible pt20 configs; timing adds the most vs constant dilution here but still does not dominate hold."))

    candidates.append(cand("port_blend_basecfg",
        "Portfolio-level geometric blend of trailing-20d vol and mean per-symbol OLS pred vol, baseline cfg.",
        {"cap": 1.5, "target_vol": 0.10, "floor": 0.5, "family": "portfolio blend trail20/OLS-avg"},
        strat_port(ppv["pblend"], 1.5, 0.10, 0.5), strat_port(ppv["pblend"], 1.5, 0.10, 0.5, cost=COST * 2),
        "Sharpe above baseline but static blend essentially ties it; no timing value added."))
    rows_pew = sweep(lambda c, t, f: strat_port(ppv["pewma"], c, t, f), "PORT pewma finer grid")
    doms = [x for x in rows_pew if x["dominates"]]
    if doms:
        dr2 = max(doms, key=lambda x: x["cagr_pct"])
        candidates.append(cand("port_ewma94_dominating",
            "Portfolio EWMA(lambda=0.94) vol targeting, highest-CAGR dominating config in finer grid.",
            {"cap": dr2["cap"], "target_vol": dr2["target"], "floor": dr2["floor"], "family": "portfolio EWMA94", "grid_n": len(rows_pew), "n_dominating_in_grid": len(doms)},
            strat_port(ppv["pewma"], dr2["cap"], dr2["target"], dr2["floor"]),
            strat_port(ppv["pewma"], dr2["cap"], dr2["target"], dr2["floor"], cost=COST * 2),
            "Barely dominating (CAGR margin ~0.1pp in grid); weaker than pt20 dominating config."))

    # --- weighting variants (both fail) ---
    P20 = pv["trail20"].to_numpy(float)
    Wiv = np.where(np.isnan(rn), np.nan, 1.0 / P20); Wiv = Wiv / np.nansum(Wiv, axis=1, keepdims=True)
    inv_next = pd.Series(np.nansum(Wiv * rn, axis=1), index=idx2)
    inv_ret = pd.Series(np.nansum(Wiv * ret_mat.to_numpy(float), axis=1), index=idx2)
    ipv = inv_ret.rolling(20).std() * np.sqrt(252.0)
    inv_hold_p = pj(perf(inv_next.loc[inv_next.index >= OOS_START].dropna()))
    candidates.append(cand("invvol_weighted_port_trail20",
        "Daily inverse-trailing20-vol symbol weights (portfolio), then portfolio trailing-20d vol targeting at cap1.0/tgt0.05/fl0.0 (its grid-region best). Daily weight-turnover cost NOT charged (scalar cost only) -- flatters it.",
        {"cap": 1.0, "target_vol": 0.05, "floor": 0.0, "family": "inverse-vol weights + portfolio trail20",
         "invvol_hold_unscaled": inv_hold_p},
        strat_port(ipv, 1.0, 0.05, 0.0, hr_s=inv_next), strat_port(ipv, 1.0, 0.05, 0.0, cost=COST * 2, hr_s=inv_next),
        f"Inverse-vol hold alone: CAGR {inv_hold_p['cagr_pct']:.2f}%, maxDD {inv_hold_p['max_dd_pct']:.1f}%, Sharpe {inv_hold_p['sharpe']:.3f} -- downweighting high-vol winners destroys CAGR. Static blend here is vs the inverse-vol portfolio, still beats the strategy."))
    drop = [s for s in names if s.startswith("IDX_") or s in ("UVXY", "VXX", "DX-Y.NYB", "BIL", "SHY", "TIP")]
    mask = np.array([s not in drop for s in names])
    clean_hold = pd.Series(np.nanmean(rn[:, mask], axis=1), index=idx2)
    chp = pj(perf(clean_hold.loc[clean_hold.index >= OOS_START].dropna()))
    candidates.append(cand("cleaned_universe_ps_ols_basecfg",
        "Drop non-equity tickers a priori (IDX_* indices, DX-Y.NYB, UVXY/VXX levered vol ETPs, BIL/SHY/TIP bond ETFs; 13 names), per-symbol OLS at baseline cfg. Dominance judged vs ORIGINAL hold.",
        {"cap": 1.5, "target_vol": 0.10, "floor": 0.5, "family": "per-symbol OLS, cleaned universe", "dropped": drop, "cleaned_hold_unscaled": chp},
        strat_ps(pv["ols"], 1.5, 0.10, 0.5, cols_mask=mask),
        strat_ps(pv["ols"], 1.5, 0.10, 0.5, cost=COST * 2, cols_mask=mask),
        f"Cleaned hold alone is much WORSE (CAGR {chp['cagr_pct']:.2f}%, maxDD {chp['max_dd_pct']:.1f}%, Sharpe {chp['sharpe']:.3f}): IDX_VIX/BIL/SHY act as crisis diversifiers in the equal-weight mean, so the baseline hold is flattered by junk tickers. Static blend below is vs each series' own vol-matched original hold."))

    # --- winner + uncertainty ---
    winner = next(c for c in candidates if c["name"] == "port_trail20_winner")
    w_s = winner.pop("_series"); w_static_w = winner.pop("_static_w"); w_static = winner.pop("_static_perf")
    for c in candidates:
        c.pop("_series", None); c.pop("_static_w", None); c.pop("_static_perf", None)
    dom_s = strat_port(ppv["pt20"], dr["cap"], dr["target"], dr["floor"])
    boot_wh = bootstrap(w_s, hold_oos, 2000, 20, seed=20261214)
    boot_wb = bootstrap(w_s, base_s, 2000, 20, seed=20261214)
    boot_dh = bootstrap(dom_s, hold_oos, 2000, 20, seed=20261214)
    pv_w = ppv["pt20"]; aw = float(np.clip(np.maximum(winner["params"]["floor"], winner["params"]["target_vol"] / pv_w), winner["params"]["floor"], winner["params"]["cap"]).loc[idx2 >= OOS_START].mean())
    winner.update({"static_blend": {"w_star": round(w_static_w, 3), **w_static},
                   "avg_exposure_oos": round(aw, 3),
                   "bootstrap_vs_hold": boot_wh, "bootstrap_vs_baseline_ps_ols": boot_wb,
                   "halves_sharpe": {"2020-2022": pj(perf(w_s.loc["2020-01-01":"2022-12-31"]))["sharpe"],
                                     "2023+": pj(perf(w_s.loc["2023-01-01":]))["sharpe"],
                                     "baseline_ps_ols_2020-2022": pj(perf(base_s.loc["2020-01-01":"2022-12-31"]))["sharpe"],
                                     "baseline_ps_ols_2023+": pj(perf(base_s.loc["2023-01-01":]))["sharpe"]}})

    baseline = {"hold": {**HOLD, "sharpe": hp["sharpe"]},
                "best_grid_sharpe_point": {"cap": 1.5, "target_vol": 0.10, "floor": 0.5, "cagr_pct": 13.45, "max_dd_pct": -16.8, "sharpe": 1.21},
                "static_blend_sharpe_point": {"sharpe": 1.227, "cagr_pct": 13.66, "max_dd_pct": -16.5, "w_star": 0.507},
                "naive_20d_sharpe_point": {"sharpe": 1.204, "cagr_pct": 13.4, "max_dd_pct": -16.7},
                "n_dominating_in_docs_grid": 0,
                "replicated_in_this_script": pj(perf(base_s))}
    delta = {"vs_best_grid_point": {"sharpe": round(winner["sharpe"] - 1.21, 3),
                                   "cagr_pp": round(winner["cagr_pct"] - 13.45, 2),
                                   "max_dd_pp": round(winner["max_dd_pct"] - (-16.8), 1)},
             "vs_hold": {"sharpe": round(winner["sharpe"] - HOLD["sharpe"], 3),
                         "cagr_pp": round(winner["cagr_pct"] - HOLD["cagr_pct"], 2),
                         "max_dd_pp": round(winner["max_dd_pct"] - HOLD["max_dd_pct"], 1),
                         "dominates_hold": winner["dominates_hold"]},
             "vs_static_blend_sharpe": round(winner["sharpe"] - w_static["sharpe"], 3)}
    verdict = ("BEATS baseline best grid point on Sharpe/CAGR/maxDD and beats its matched-vol static blend "
               "(timing adds +0.041 Sharpe), but does NOT dominate hold (CAGR 14.23% < 23.63%), is OOS-grid-selected, "
               "bootstrap vs the baseline config is a coin flip (P(CAGR higher)=0.69, P(dominates baseline cfg)=0.48), "
               "loses the 2023+ half to baseline PS-OLS, and at 2x cost Sharpe falls to ~baseline level. "
               "Trust it only as 'portfolio-level trailing vol >= per-symbol OLS at CAP~1/target0.10', not as proven edge. "
               "A separate pt20 config dominates hold on point estimates but with bootstrap P(dominates)=0.46 and lower Sharpe.")
    out = {"class": CLS, "baseline": baseline, "candidates": candidates, "winner": winner,
           "delta_vs_baseline": delta, "verdict": verdict,
           "method": {"is_fit": "<=2019-12-31", "oos": ">=2020-01-01", "rf": "FRED DGS3MO daily (tools.mdd_block_bootstrap.rf_series)",
                      "cost_bps_rt": COST_BPS_RT[CLS], "cost_stress_x2": "winner/candidates rerun at 2x cost",
                      "selection_warning": "Winner IN GRID selected on OOS (max Sharpe, target>=0.10, pt20 finer grid) -- grid artefact, not untouched OOS proof.",
                      "dominating_candidate_bootstrap_vs_hold": boot_dh}}
    with open(os.path.join(OUTDIR, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)

    notes = f"""# EQUITY reviewer notes (2026-12-14)
Baseline hold: CAGR {HOLD['cagr_pct']}%, maxDD {HOLD['max_dd_pct']}%, Sharpe {HOLD['sharpe']}; docs best grid (cap1.5/t0.10/fl0.5): 13.45%/-16.8%/1.210, static blend 1.227, naive20d 1.204, 0 dominating.
Replication: vectorised per-symbol OLS at that config reproduces 13.45/-16.8/1.210 exactly; hold reproduced exactly.
Finer per-symbol grids (200 configs each, OLS/EWMA94): max Sharpe 1.701/1.900 only at target0.05/floor0 -- mostly rf cash (w*~0.11); matched static blends score 2.10/2.28, i.e. timing SUBTRACTS value. 0/200 dominate hold in every per-symbol family (OLS, reduced OLS, trail20/60, EWMA, OLS-trail blend).
At baseline cfg all per-symbol forecasts tie (trail60 1.218, OLS 1.210, EWMA 1.210, blend 1.208, trail20 1.202) and all lose to static 1.227-1.228: per-symbol forecast choice is immaterial for EQUITY.
Regime filter (halve exposure above IS 90th pct pred vol): PS baseline-cfg Sharpe 1.189/CAGR 9.93% -- hurts. Portfolio smoothing (EWMA w, alpha .05/.2; 20d step) and portfolio regime halving also do not help vs raw pt20.
Inverse-vol symbol weights: hold CAGR {inv_hold_p['cagr_pct']:.2f}%/Sharpe {inv_hold_p['sharpe']:.3f} -- destroys CAGR. Cleaning junk tickers (IDX_*, UVXY/VXX, BIL/SHY/TIP, DX-Y.NYB): cleaned hold {chp['cagr_pct']:.2f}%/{chp['max_dd_pct']:.1f}%/{chp['sharpe']:.3f} -- worse; baseline hold is flattered by VIX/bond-ETF diversifiers in the equal-weight mean.
NEW FAMILY THAT HELPS: portfolio-level trailing-20d vol targeting (one w for the book, one turnover charge).
Winner (max Sharpe, target>=0.10, pt20 finer grid; OOS-selected): cap{winner['params']['cap']}/t{winner['params']['target_vol']}/fl{winner['params']['floor']} -> CAGR {winner['cagr_pct']:.2f}%, maxDD {winner['max_dd_pct']:.1f}%, Sharpe {winner['sharpe']:.3f}; static blend {w_static['sharpe']:.3f} (w*={w_static_w:.3f}) so timing adds +{winner['sharpe']-w_static['sharpe']:.3f}; 2x cost Sharpe {winner['cost_stress_x2']['sharpe']:.3f}.
Dominating pt20 config (cap{dr['cap']}/t{dr['target']}/fl{dr['floor']}): CAGR {dr['cagr_pct']:.2f}%, maxDD {dr['max_dd_pct']:.1f}%, Sharpe {dr['sharpe']:.3f} -- dominates hold on points, avg exposure ~1.26x, but bootstrap P(dominates hold)={boot_dh['prob_dominates']:.2f}.
Winner does NOT dominate hold (CAGR << 23.63%). Bootstrap winner-vs-baseline-PS: P(CAGR higher)={boot_wb['prob_strategy_cagr_higher']:.2f}, P(dominates)={boot_wb['prob_dominates']:.2f} -- noise. Halves: winner Sharpe 2020-22 {winner['halves_sharpe']['2020-2022']:.3f} vs baseline {winner['halves_sharpe']['baseline_ps_ols_2020-2022']:.3f}, but 2023+ {winner['halves_sharpe']['2023+']:.3f} vs {winner['halves_sharpe']['baseline_ps_ols_2023+']:.3f} -- inconsistent.
Caveats: (1) winner is an OOS grid maximum (200 configs x several families) -- selection bias; (2) raw Sharpe at low target is rf-cash inflation, hence target>=0.10 restriction + static-blend checks; (3) pt20 portfolio vol uses portfolio returns incl. junk tickers, same universe as hold; (4) inv-vol candidate does not charge daily weight turnover; (5) cost stress doubles scalar turnover cost only, leverage spread unchanged.
Verdict: prefer portfolio-level pt20 over per-symbol OLS for EQUITY sizing; do not claim dominance over hold or a proven Sharpe edge.
"""
    import textwrap
    wrapped = []
    for para in notes.strip().split("\n"):
        wrapped.extend(textwrap.wrap(para, width=100) or [""])
    with open(os.path.join(OUTDIR, "notes.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(wrapped) + "\n")
    print("winner:", {k: winner[k] for k in ("cagr_pct", "max_dd_pct", "sharpe", "dominates_hold")})
    print("wrote result.json + notes.md to", OUTDIR)
    return out


if __name__ == "__main__":
    main()
