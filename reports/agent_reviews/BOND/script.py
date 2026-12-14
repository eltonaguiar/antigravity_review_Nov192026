#!/usr/bin/env python3
"""BOND reviewer sweep: finer grid, alt vol forecasts, regime, weighting variants, 2x cost.

Rules (BRIEF.md): OLS models fitted only on date <= 2019-12-31; performance OOS >= 2020-01-01;
exposure decided at t (data up to t) earns ret_next (t+1); costs COST_BPS_RT on |dw|;
cash (1-w) earns FRED DGS3MO daily rate, borrowing costs rf+1%/252. No new data.
Any 'best' config below is selected by looking at OOS inside its sweep: a grid artefact,
reported as such. Run from the repo root; writes result.json + notes.md next to this file.
"""
from __future__ import annotations
import json, os, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                      # reports/agent_reviews/BOND -> repo root
sys.path.insert(0, str(ROOT))
from tools.class_vol_prediction import COST_BPS_RT, FEATURES, IS_END, OOS_START, frame, ols_fit, ols_pred, perf, universes  # noqa: E402
from tools.mdd_block_bootstrap import bootstrap, rf_series  # noqa: E402

CLS = "BOND"
DAYS = 252.0
LEVER_SPREAD = 0.01
REDUCED = ["log_vol5", "log_vol20", "log_vol60"]
CAPS = [1.0, 1.25, 1.5, 1.75, 2.0]
TARGETS = [0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30]
FLOORS = [0.0, 0.25, 0.5, 0.75, 1.0]
COST = COST_BPS_RT[CLS] / 1e4

# ---------------------------------------------------------------- data / models
rf = rf_series()
syms = universes()[CLS]
frames = [(s, frame(s)) for s in syms]
frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
SYMBOLS = [s for s, _ in frames]
allf = pd.concat([f for _, f in frames]).sort_index()
is_m = allf.index <= IS_END
model_full = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
model_red = ols_fit(allf.loc[is_m, REDUCED].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))

common_oos = pd.DatetimeIndex(sorted(set().union(*[set(f.index[f.index >= OOS_START]) for _, f in frames])))
rf_oos = rf.reindex(common_oos.normalize()).ffill().bfill().to_numpy(float)

# per-symbol full-history predicted-vol series per family (uses data up to t only)
pv_full = {s: {} for s in SYMBOLS}
for s, f in frames:
    pv_full[s]["ols_full"] = pd.Series(np.exp(ols_pred(model_full, f[FEATURES].to_numpy(float))), index=f.index)
    pv_full[s]["ols_reduced"] = pd.Series(np.exp(ols_pred(model_red, f[REDUCED].to_numpy(float))), index=f.index)
    pv_full[s]["trail20"] = np.exp(f["log_vol20"]) * np.sqrt(DAYS)  # log_vol20 is daily vol; annualise
    pv_full[s]["trail60"] = np.exp(f["log_vol60"]) * np.sqrt(DAYS)
    ewma_var = f["ret"].pow(2).ewm(alpha=1 - 0.94, adjust=False).mean()
    pv_full[s]["ewma94"] = (np.sqrt(ewma_var.clip(lower=0)) * np.sqrt(DAYS)).clip(lower=1e-4)
    pv_full[s]["blend50"] = 0.5 * pv_full[s]["ols_full"] + 0.5 * pv_full[s]["trail20"]
FAMILIES = ["ols_full", "ols_reduced", "trail20", "trail60", "ewma94", "blend50"]

PV = {fam: np.vstack([pv_full[s][fam].reindex(common_oos).to_numpy(float) for s in SYMBOLS]) for fam in FAMILIES}
R = np.vstack([f["ret_next"].reindex(common_oos).to_numpy(float) for _, f in frames])
# IS 90th pct of OLS predicted vol per symbol (regime threshold, IS-only)
THR = np.array([pv_full[s]["ols_full"][lambda d: d.index <= IS_END].quantile(0.90) for s in SYMBOLS])
# IS inverse-vol weights and IS worst-Sharpe symbol (both IS-only choices)
is_vol = np.array([f.loc[f.index <= IS_END, "ret"].std() * np.sqrt(DAYS) for _, f in frames])
INV_W = (1.0 / is_vol); INV_W = INV_W / INV_W.sum()
is_sharpe = np.array([f.loc[f.index <= IS_END, "ret"].mean() / f.loc[f.index <= IS_END, "ret"].std() * np.sqrt(DAYS) for _, f in frames])
DROP_IDX = int(np.argmin(is_sharpe)); DROP_SYM = SYMBOLS[DROP_IDX]

# portfolio-level trailing vol (EW hold return series over full history, then OOS slice)
port_ret_full = pd.DataFrame({s: f["ret"] for s, f in frames}).mean(axis=1).sort_index()
port_pv_oos = (port_ret_full.rolling(20).std() * np.sqrt(DAYS)).reindex(common_oos).to_numpy(float)
port_ret_oos = port_ret_full.reindex(common_oos).to_numpy(float)

def agg_rows(mat, idx, weights=None):
    sub = mat[idx]
    if weights is None:
        return np.nanmean(sub, axis=0)
    w = np.asarray(weights, float)[idx][:, None]
    ok = ~np.isnan(sub)
    denom = np.nansum(np.where(ok, w, 0.0), axis=0)
    return np.nansum(np.where(ok, w * sub, 0.0), axis=0) / np.where(denom == 0, np.nan, denom)

def eval_spec(spec, cost=COST):
    """spec keys: family, cap, target, floor, regime(bool), agg(ew|invvol|drop|portfolio)"""
    if spec["agg"] == "portfolio":
        pv = np.clip(port_pv_oos, 1e-4, None)
        w = np.clip(np.maximum(spec["floor"], spec["target"] / pv), spec["floor"], spec["cap"])
        dw = np.abs(np.diff(w, prepend=0.0))
        carry = np.where(w < 1, (1 - w) * rf_oos, -(w - 1) * (rf_oos + LEVER_SPREAD / DAYS))
        out = w * np.nan_to_num(port_ret_oos) - dw * cost + np.where(np.isnan(port_ret_oos), 0.0, carry)
        return pd.Series(out, index=common_oos), float(np.nanmean(w)), float(dw.sum())
    pv = PV[spec["family"]]
    w = np.clip(np.maximum(spec["floor"], spec["target"] / pv), spec["floor"], spec["cap"])
    if spec.get("regime"):
        w = np.where(pv > THR[:, None], w * 0.5, w)   # halved in high-vol regime; overrides floor there
    dw = np.abs(np.diff(w, axis=1, prepend=np.zeros((w.shape[0], 1))))
    carry = np.where(w < 1, (1 - w) * rf_oos[None, :], -(w - 1) * (rf_oos[None, :] + LEVER_SPREAD / DAYS))
    strat = w * R - dw * cost + carry
    if spec["agg"] == "ew":
        idx, weights = list(range(len(SYMBOLS))), None
    elif spec["agg"] == "invvol":
        idx, weights = list(range(len(SYMBOLS))), INV_W
    elif spec["agg"] == "drop":
        idx, weights = [i for i in range(len(SYMBOLS)) if i != DROP_IDX], None
    else:
        raise ValueError(spec["agg"])
    return pd.Series(agg_rows(strat, idx, weights), index=common_oos), float(np.nanmean(w[idx])), float(np.nanmean(dw[idx].sum(axis=1)))

def hold_series(agg="ew"):
    if agg == "ew":
        return pd.Series(np.nanmean(R, axis=0), index=common_oos)
    if agg == "invvol":
        return pd.Series(agg_rows(R, list(range(len(SYMBOLS))), INV_W), index=common_oos)
    idx = [i for i in range(len(SYMBOLS)) if i != DROP_IDX]
    return pd.Series(np.nanmean(R[idx], axis=0), index=common_oos)

def dom(p, h):
    return bool(p["cagr_pct"] is not None and p["cagr_pct"] > h["cagr_pct"] and p["max_dd_pct"] > h["max_dd_pct"])

hold = hold_series("ew"); HP = perf(hold)
print("hold", HP, "rf_oos_mean_ann", round(float(rf_oos.mean() * DAYS), 4), "drop_is_worst", DROP_SYM)

# ---------------------------------------------------------------- sweeps
def sweep(family, regime=False):
    rows = []
    for cap in CAPS:
        for tgt in TARGETS:
            for fl in FLOORS:
                spec = {"family": family, "cap": cap, "target": tgt, "floor": fl, "regime": regime, "agg": "ew"}
                s, mw, to = eval_spec(spec)
                p = perf(s)
                if p["cagr_pct"] is None: continue
                rows.append({"cap": cap, "target": tgt, "floor": fl, **p, "dominates_hold": dom(p, HP), "mean_w": round(mw, 3)})
    return rows

sweeps, sweep_summary = {}, {}
for fam in FAMILIES:
    sweeps[fam] = sweep(fam)
sweeps["ols_full_regime"] = sweep("ols_full", regime=True)

def best(rows, key, reverse=True):
    return sorted(rows, key=lambda r: (r[key] is None, r[key]), reverse=reverse)[0] if reverse else sorted(rows, key=lambda r: (r[key] is None, -r[key]))[0]

for fam, rows in sweeps.items():
    bs, bc = best(rows, "sharpe"), best(rows, "cagr_pct")
    sweep_summary[fam] = {"n_configs": len(rows), "n_dominating": sum(r["dominates_hold"] for r in rows),
                          "best_sharpe": {k: bs[k] for k in ("cap", "target", "floor", "cagr_pct", "max_dd_pct", "sharpe", "dominates_hold", "mean_w")},
                          "best_cagr": {k: bc[k] for k in ("cap", "target", "floor", "cagr_pct", "max_dd_pct", "sharpe", "dominates_hold", "mean_w")}}
    print(fam, sweep_summary[fam])

# OOS log-vol R2 per forecast family (diagnostic only; models themselves are IS-fitted / unfitted)
r2diag = {}
y_oos = np.concatenate([f.loc[f.index >= OOS_START, "y_log"].to_numpy(float) for _, f in frames])
for fam in FAMILIES:
    pv = np.concatenate([pv_full[s][fam].reindex(f.index[f.index >= OOS_START]).to_numpy(float) for s, f in frames])
    ok = np.isfinite(pv) & np.isfinite(y_oos) & (pv > 0)
    pred = np.log(pv[ok]); y = y_oos[ok]
    r2diag[fam] = round(float(1 - np.sum((y - pred) ** 2) / np.sum((y - y.mean()) ** 2)), 4)
print("r2_log_oos", r2diag)

# ---------------------------------------------------------------- candidates
def mk(name, desc, spec, note, params_extra=None, own_agg=None):
    s, mw, to = eval_spec(spec)
    p = perf(s)
    s2, _, _ = eval_spec(spec, cost=COST * 2)
    c = {"name": name, "description": desc,
         "params": {"family": spec.get("family"), "cap": spec["cap"], "target_vol": spec["target"], "floor": spec["floor"],
                    "regime_halve_above_is_p90": bool(spec.get("regime")), "agg": spec["agg"],
                    "mean_exposure_oos": round(mw, 3), "mean_total_turnover_per_sym": round(to, 2), **(params_extra or {})},
         "cagr_pct": p["cagr_pct"], "max_dd_pct": p["max_dd_pct"], "sharpe": p["sharpe"],
         "dominates_hold": dom(p, HP),
         "cost_stress_x2": {k: perf(s2)[k] for k in ("cagr_pct", "max_dd_pct", "sharpe")},
         "notes": note}
    if own_agg:
        op = perf(hold_series(own_agg))
        c["own_weighting_hold"] = op
        c["dominates_own_hold"] = dom(p, op)
    c["_spec"] = spec; c["_series"] = s
    return c

cands = []
cands.append(mk("replication_repo_best", "Repo grid best-Sharpe point replicated: OLS full, cap 1.0 / target 0.20 / floor 0",
                {"family": "ols_full", "cap": 1.0, "target": 0.20, "floor": 0.0, "agg": "ew"},
                "Replication check vs docs/leverage_frontier_real_rf.json BOND best_sharpe_point."))
seen = {(c["_spec"].get("family"), c["_spec"]["cap"], c["_spec"]["target"], c["_spec"]["floor"], c["_spec"]["agg"], bool(c["_spec"].get("regime"))) for c in cands}
fam_label = {"ols_full": "OLS full (IS)", "ols_reduced": "OLS reduced 3 feats (IS)", "trail20": "trailing20 zero-fit",
             "trail60": "trailing60 zero-fit", "ewma94": "EWMA vol lambda=0.94 zero-fit", "blend50": "50/50 OLS + trail20 (level)"}
for fam in FAMILIES + ["ols_full_regime"]:
    b = sweep_summary[fam]["best_sharpe"]
    regime = fam == "ols_full_regime"; base = "ols_full" if regime else fam
    key = (base, b["cap"], b["target"], b["floor"], "ew", regime)
    if key in seen: continue
    seen.add(key)
    cands.append(mk(f"best_sharpe_{fam}", f"Best-Sharpe of 200-config finer grid: {fam_label.get(base, base)}" + (" + halve exposure when OLS pv > IS p90 per symbol" if regime else ""),
                    {"family": base, "cap": b["cap"], "target": b["target"], "floor": b["floor"], "regime": regime, "agg": "ew"},
                    "OOS-selected within its family sweep (grid artefact); IS fit only for OLS families."))
for tgt in (0.10, 0.20):
    cands.append(mk(f"invvol_is_weights_t{tgt}", f"IS inverse-vol fixed weights, OLS full per-symbol sizing, cap 1.0 / target {tgt} / floor 0",
                    {"family": "ols_full", "cap": 1.0, "target": tgt, "floor": 0.0, "agg": "invvol"},
                    "Weights from IS vol only: " + ", ".join(f"{s}={w:.2f}" for s, w in zip(SYMBOLS, INV_W)) + ". Compared vs EW hold (primary) and invvol own-hold.",
                    {"is_invvol_weights": {s: round(float(w), 3) for s, w in zip(SYMBOLS, INV_W)}}, own_agg="invvol"))
    cands.append(mk(f"drop_{DROP_SYM}_is_worst_t{tgt}", f"Drop {DROP_SYM} (worst IS Sharpe {is_sharpe[DROP_IDX]:.2f}, IS-only choice), OLS full, cap 1.0 / target {tgt} / floor 0",
                    {"family": "ols_full", "cap": 1.0, "target": tgt, "floor": 0.0, "agg": "drop"},
                    f"Dropped symbol chosen on IS Sharpe only. Compared vs EW 4-symbol hold (primary) and 3-symbol own-hold.",
                    {"dropped_symbol": DROP_SYM, "is_sharpe_by_symbol": {s: round(float(v), 3) for s, v in zip(SYMBOLS, is_sharpe)}}, own_agg="drop"))
    cands.append(mk(f"portfolio_level_trail20_t{tgt}", f"Single portfolio-level exposure from EW-hold trailing20 vol, cap 1.0 / target {tgt} / floor 0",
                    {"family": "trail20_portfolio", "cap": 1.0, "target": tgt, "floor": 0.0, "agg": "portfolio"},
                    "One sleeve: cost/carry on the single portfolio weight; forecast is the hold portfolio's own trailing vol."))

for c in cands:
    print(c["name"], c["cagr_pct"], c["max_dd_pct"], c["sharpe"], "dom", c["dominates_hold"], "x2", c["cost_stress_x2"])

winner_c = max(cands, key=lambda c: c["sharpe"] if c["sharpe"] is not None else -99)
ws = winner_c["_series"]

# diagnostics for winner: matched-vol static blend + paired bootstrap (conditional on selection)
w_star = float(ws.std() / hold.std()) if hold.std() else 0.0
static = w_star * hold + (1 - w_star) * pd.Series(rf_oos, index=common_oos)
boot = bootstrap(ws, hold, samples=2000, block_mean=20, seed=20261214)
repo = json.load(open(ROOT / "docs" / "leverage_frontier_real_rf.json"))["classes"]["BOND"]
repo_best = repo["best_sharpe_point"]

def delta(p):
    return {"cagr_pp_vs_hold": round(p["cagr_pct"] - HP["cagr_pct"], 2),
            "max_dd_pp_vs_hold": round(p["max_dd_pct"] - HP["max_dd_pct"], 1),
            "sharpe_vs_hold": round(p["sharpe"] - HP["sharpe"], 3),
            "cagr_pp_vs_repo_best_sharpe": round(p["cagr_pct"] - repo_best["cagr_pct"], 2),
            "sharpe_vs_repo_best_sharpe": round(p["sharpe"] - repo_best["sharpe"], 3)}

winner = {k: winner_c[k] for k in ("name", "description", "params", "cagr_pct", "max_dd_pct", "sharpe", "dominates_hold", "cost_stress_x2", "notes")}
if "own_weighting_hold" in winner_c:
    winner["own_weighting_hold"] = winner_c["own_weighting_hold"]; winner["dominates_own_hold"] = winner_c["dominates_own_hold"]
winner["static_matched_vol_blend"] = {"w_star": round(w_star, 3), **perf(static),
    "note": "w~*hold+(1-w~)*rf at winner's OOS vol, no turnover; ex-post vol matched, diagnostic only (not a candidate)."}
winner["bootstrap_vs_hold"] = boot
winner["bootstrap_note"] = "Paired stationary bootstrap (block 20, 2000 samples), conditional on the OOS-selected winner; does not correct selection."

for c in cands:
    c.pop("_spec", None); c.pop("_series", None)

static_better_sharpe = (perf(static)["sharpe"] or -99) > (winner["sharpe"] or -99)
if winner["dominates_hold"]:
    verdict = (f"Winner {winner['name']} dominates EW hold on both CAGR and maxDD in 2020-2026, but it is OOS-selected from "
               f"{sum(v['n_configs'] for v in sweep_summary.values())} swept configs, so treat as a grid artefact until proven live. "
               f"Matched-vol static blend Sharpe {perf(static)['sharpe']} vs winner {winner['sharpe']}: "
               + ("static blend is at least as good, so vol timing adds nothing over constant cash dilution." if static_better_sharpe
                  else "winner edges the static blend, but bootstrap P(dominates)=" + str(round(boot['prob_dominates'], 3)) + " conditional on selection is the honest uncertainty."))
else:
    verdict = (f"Nothing honestly beats hold: winner {winner['name']} (best candidate Sharpe) does not dominate EW hold on both criteria. "
               f"2020-2026 bonds went nowhere vs cash; any low-target 'win' is cash dilution/selection, not timing skill "
               f"(static matched-vol blend Sharpe {perf(static)['sharpe']}).")

result = {
    "class": CLS,
    "baseline": {"hold": HP, "repo_best_sharpe_point": repo_best, "repo_n_dominating": repo["n_dominating"],
                 "symbols": SYMBOLS, "cost_bps_rt": COST_BPS_RT[CLS], "rf_oos_mean_annual": round(float(rf_oos.mean() * DAYS), 4),
                 "is_fit": ".." + IS_END, "oos": OOS_START + ".."},
    "sweep_summary": sweep_summary,
    "forecast_r2_log_oos_diagnostic": r2diag,
    "candidates": cands,
    "winner": winner,
    "delta_vs_baseline": delta(winner),
    "verdict": verdict,
}
(HERE / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")

all_rows = [r for rows in sweeps.values() for r in rows]
n_lev_dom = sum(1 for r in all_rows if r["cap"] > 1.0 and r["dominates_hold"])
n_lev = sum(1 for r in all_rows if r["cap"] > 1.0)
best_lev = max((r for r in all_rows if r["cap"] > 1.0), key=lambda r: r["sharpe"] or -99)
best_unlev = max((r for r in all_rows if r["cap"] <= 1.0), key=lambda r: r["sharpe"] or -99)

lines = [
    "# BOND reviewer notes (2026-12-14)",
    f"Hold (EW TLT/IEF/LQD/HYG, OOS): CAGR {HP['cagr_pct']}%, maxDD {HP['max_dd_pct']}%, Sharpe {HP['sharpe']}. Repo best grid point (cap1.0/t0.20/f0): {repo_best['cagr_pct']}% / {repo_best['max_dd_pct']}% / {repo_best['sharpe']}; 0 dominating.",
    f"Method: IS fit <=2019-12-31 only; OOS 2020-01-01..; FRED DGS3MO cash/borrow (rf+1%/252); cost {COST_BPS_RT[CLS]:.0f}bps RT on |dw|; exposure at t earns ret_next. OOS rf mean {float(rf_oos.mean()*DAYS):.4f}/yr.",
    f"Swept {sum(v['n_configs'] for v in sweep_summary.values())} configs: 7 families x 200 (caps 1-2, targets 0.05-0.30, floors 0-1): OLS full/reduced, trail20/60, EWMA0.94, 50/50 blend, OLS+regime (halve above IS p90).",
    "Forecast OOS log-vol R2 (diagnostic): " + ", ".join(f"{k}={v}" for k, v in r2diag.items()) + ".",
    "What worked: " + ("see winner below" if winner["dominates_hold"] else "nothing dominates hold; best-Sharpe candidates only approach hold by cutting exposure toward cash."),
    f"Winner (max Sharpe among {len(cands)} shortlisted candidates, OOS-selected within sweeps): {winner['name']} CAGR {winner['cagr_pct']}%, maxDD {winner['max_dd_pct']}%, Sharpe {winner['sharpe']}, dominates_hold={winner['dominates_hold']}.",
    f"Winner 2x-cost stress: CAGR {winner['cost_stress_x2']['cagr_pct']}%, maxDD {winner['cost_stress_x2']['max_dd_pct']}%, Sharpe {winner['cost_stress_x2']['sharpe']}. Bootstrap P(dominates vs hold)={round(boot['prob_dominates'],3)} (conditional on selection).",
    f"Matched-vol static blend (w*={round(w_star,3)}): {perf(static)['cagr_pct']}% / {perf(static)['max_dd_pct']}% / {perf(static)['sharpe']} - the dilution control; timing must beat this, not just hold.",
    f"Leverage (cap>1): {n_lev_dom}/{n_lev} levered configs dominate hold; best levered Sharpe {best_lev['sharpe']} (CAGR {best_lev['cagr_pct']}%, DD {best_lev['max_dd_pct']}%) vs best cap=1 Sharpe {best_unlev['sharpe']}.",
    "Low targets (0.05-0.10) mainly buy cash: shallower DD bought with rf, but timing (cut after vol spikes, re-enter late) gave back much of it; floors >=0.5 forced spend in the bear and hurt.",
    "Best-Sharpe by family: " + ", ".join(f"{k}={v['best_sharpe']['sharpe']} (t{v['best_sharpe']['target']}/f{v['best_sharpe']['floor']}, {v['n_dominating']} dominating)" for k, v in sweep_summary.items()) + ".",
    f"Weighting variants: IS inverse-vol weights { {s: round(float(w),2) for s,w in zip(SYMBOLS, INV_W)} }; IS-worst-Sharpe symbol dropped = {DROP_SYM} (IS Sharpe {round(float(is_sharpe[DROP_IDX]),2)}). See result.json for vs-EW-hold and own-hold numbers.",
    "Portfolio-level trailing-vol sleeve: see candidates portfolio_level_trail20_* in result.json (single-weight version vs per-symbol sizing).",
    f"Regime halving above IS p90: best-Sharpe {sweep_summary['ols_full_regime']['best_sharpe']['sharpe']} vs plain OLS {sweep_summary['ols_full']['best_sharpe']['sharpe']}; {sweep_summary['ols_full_regime']['n_dominating']} vs {sweep_summary['ols_full']['n_dominating']} dominating configs.",
    "Caveats: (1) every 'best' here is picked on OOS - a grid-selection artefact by construction, bootstrap does not fix selection;",
    "(2) cash rf is real FRED, so cash-heavy configs flatter CAGR ex-post in a period when bonds returned ~0 and T-bills paid up to ~5%;",
    "(3) daily-rebalanced EW aggregation follows repo convention (no hold rebalancing cost); (4) costs are linear RT bps, no spread/impact regime change;",
    "(5) 'drop worst symbol' variants use IS-only choice, but dropping TLT also drops the worst OOS bond - do not read that as foresight.",
    "Verdict: " + verdict,
    "Files: reports/agent_reviews/BOND/{script.py,result.json,notes.md}. Script reruns the full sweep + bootstrap and rewrites result.json/notes.md.",
]
(HERE / "notes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("WINNER", winner["name"], winner["cagr_pct"], winner["max_dd_pct"], winner["sharpe"], "dom", winner["dominates_hold"])
print("static", perf(static), "boot", boot)
print("wrote", HERE / "result.json", "notes lines", len(lines))
