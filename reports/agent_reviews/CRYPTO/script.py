#!/usr/bin/env python3
"""CRYPTO reviewer sweep: finer (cap,target,floor) grid x vol-forecast families,
regime / inverse-vol / drop-worst-IS variants, 2x cost stress, paired bootstrap.

Honesty rules (BRIEF.md): OLS fits and regime thresholds and the drop-worst choice
use ONLY dates <= 2019-12-31. All performance is OOS >= 2020-01-01. Exposure at t
uses information up to t and earns ret_next (t+1). Costs 20bp RT on |dw|.
Cash earns real FRED rf; leverage costs rf+1%/252. Any config *selected* by OOS
performance (best-Sharpe, dominating, balanced) is a grid-search artefact and is
labelled as such in the output. Run from repo root or anywhere:
    python reports/agent_reviews/CRYPTO/script.py
Writes result.json and notes.md next to this script. Nothing else is modified.
"""
from __future__ import annotations
import itertools, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START,
                                        frame, ols_fit, ols_pred, perf, universes)
from tools.mdd_block_bootstrap import bootstrap, rf_series

CLS = "CRYPTO"
CAPS = [1.0, 1.25, 1.5, 1.75, 2.0]
TARGETS = [0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30]
FLOORS = [0.0, 0.25, 0.5, 0.75, 1.0]
FEATS = {"ols_full": FEATURES,
         "ols_reduced": ["log_vol5", "log_vol20", "log_vol60"],
         "ols_2feat": ["log_vol20", "log_vol60"]}
FAMS = list(FEATS) + ["trail20", "trail60", "ewma94",
                     "blend_ols_trail20", "blend_log_trail20"]

# ---------------------------------------------------------------- build panels
frames = [(s, frame(s)) for s in universes()[CLS]]
frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
SYMS = [s for s, _ in frames]; N = len(frames)
allf = pd.concat([f for _, f in frames]).sort_index()
is_m = allf.index <= IS_END
MODELS = {k: ols_fit(allf.loc[is_m, v].to_numpy(float),
                     allf.loc[is_m, "y_log"].to_numpy(float)) for k, v in FEATS.items()}
rf = rf_series(); COST0 = COST_BPS_RT[CLS] / 1e4
idx = pd.DatetimeIndex(sorted(set().union(
    *[f.index[f.index >= OOS_START] for _, f in frames])))
T = len(idx)
R = np.full((T, N), np.nan)
PV = {k: np.full((T, N), np.nan) for k in FAMS}
IS90 = {k: {} for k in FAMS}; pooled_is = {k: [] for k in FAMS}
is_cagr = {}
for j, (s, f) in enumerate(frames):
    pos = idx.get_indexer(f.index); ok = pos >= 0
    ii = np.asarray(f.index <= IS_END)
    rs = pd.Series(f["ret"].to_numpy(float), index=f.index); pvs = {}
    for name, feats in FEATS.items():
        pvs[name] = np.exp(ols_pred(MODELS[name], f[feats].to_numpy(float)))
    pvs["trail20"] = (rs.rolling(20).std() * np.sqrt(252)).to_numpy(float)
    pvs["trail60"] = (rs.rolling(60).std() * np.sqrt(252)).to_numpy(float)
    pvs["ewma94"] = (np.sqrt(rs.ewm(alpha=0.06, adjust=False).var())
                     * np.sqrt(252)).to_numpy(float)
    pvs["blend_ols_trail20"] = 0.5 * pvs["ols_full"] + 0.5 * pvs["trail20"]
    pvs["blend_log_trail20"] = np.exp(0.5 * np.log(pvs["ols_full"])
                                      + 0.5 * np.log(pvs["trail20"]))
    R[pos[ok], j] = f["ret_next"].to_numpy(float)[ok]
    is_cagr[s] = perf(f.loc[ii, "ret"])["cagr_pct"]
    for k, v in pvs.items():
        PV[k][pos[ok], j] = v[ok]
        m = ii & ~np.isnan(v); pooled_is[k].append(v[m])
        IS90[k][s] = float(np.percentile(v[m], 90)) if m.sum() > 50 else np.nan
for k in FAMS:  # pooled IS 90th pct for symbols listed after 2019 (SOL, SHIB)
    p90 = float(np.percentile(np.concatenate(pooled_is[k]), 90))
    for s in SYMS:
        if np.isnan(IS90[k][s]): IS90[k][s] = p90
WORST_IS = min((s for s in SYMS if is_cagr[s] is not None), key=lambda s: is_cagr[s])
rfv = rf.reindex(idx.normalize()).ffill().bfill().to_numpy(float)
HOLD = pd.Series(np.nanmean(R, axis=1), index=idx)
HP = perf(HOLD)

def strat_series(pv, cap, target, floor, costmult=1.0, thr=None, drop=None,
                 weight="eq", ret_w=False):
    w = np.clip(np.maximum(floor, target / np.where(pv > 0, pv, np.nan)), floor, cap)
    if thr is not None:
        w = np.where(pv > thr[None, :], w * 0.5, w)
    wp = pd.DataFrame(w).ffill().shift(1).to_numpy(float)  # last-present w (gap days skipped, as in per-symbol code)
    dw = np.abs(w - np.where(np.isnan(wp), 0.0, wp))   # entry from 0 on listing
    dw = np.where(np.isnan(w), 0.0, dw)
    carry = np.where(w < 1, (1 - w) * rfv[:, None],
                     -(w - 1) * (rfv[:, None] + 0.01 / 252))
    out = w * R - dw * COST0 * costmult + carry
    out = np.where(np.isnan(w) | np.isnan(R), np.nan, out)
    if drop is not None: out[:, drop] = np.nan
    if weight == "eq":
        s = np.nanmean(out, axis=1)
    else:  # inverse-vol portfolio weights, renormalised daily over present names
        wt = np.where(np.isnan(out), 0.0, 1 / np.where(pv > 0, pv, np.nan))
        wt = np.where(np.isnan(wt), 0.0, wt); den = wt.sum(axis=1)
        s = np.nansum(np.where(np.isnan(out), 0, out) * wt, axis=1) / np.where(den == 0, np.nan, den)
    s = pd.Series(s, index=idx)
    return (s, w, dw) if ret_w else s

def P(pv, cap, tg, fl, **kw):
    return perf(strat_series(pv, float(cap), float(tg), float(fl), **kw))

def clean(p):
    return {"cagr_pct": None if p["cagr_pct"] is None else float(p["cagr_pct"]),
            "max_dd_pct": None if p["max_dd_pct"] is None else float(p["max_dd_pct"]),
            "sharpe": None if p["sharpe"] is None else float(p["sharpe"]),
            "n_days": int(p["n_days"])}

def dom(p): return bool(p["cagr_pct"] > HP["cagr_pct"] and p["max_dd_pct"] > HP["max_dd_pct"])

# ------------------------------------------------------------------- full sweep
rows = []
for fam, pv in PV.items():
    for cap, tg, fl in itertools.product(CAPS, TARGETS, FLOORS):
        if fl > cap: continue
        p = P(pv, cap, tg, fl)
        rows.append(dict(fam=fam, cap=cap, target=tg, floor=fl, **clean(p), dominates=dom(p)))
SW = pd.DataFrame(rows)
def best_sr(g):
    return g.sort_values(["sharpe", "cagr_pct", "cap", "target", "floor"],
                         ascending=[False, False, True, True, True]).iloc[0]
fam_best = {f: best_sr(g) for f, g in SW.groupby("fam")}
dom_rows = SW[SW.dominates]
dom_best = dom_rows.sort_values(["cagr_pct", "max_dd_pct", "cap"],
                                ascending=[False, False, True]).iloc[0] if len(dom_rows) else None
bal = SW[(SW.max_dd_pct > -30) & (SW.floor < 1.0)]
bal_best = bal.sort_values(["cagr_pct", "sharpe"], ascending=False).iloc[0]
_one = SW[(SW.floor == 1.0) & (SW.max_dd_pct == HP["max_dd_pct"])]
near1 = _one.sort_values(["cagr_pct", "sharpe"], ascending=False).iloc[0] if len(_one) else None  # closest to dominating

# ------------------------------------------------------------- variant sweeps
SUB = [(c, t, f) for c, t, f in itertools.product(
    [1.0, 1.5, 2.0], [0.05, 0.1, 0.15, 0.2, 0.3], [0.0, 0.25, 0.5, 1.0]) if f <= c]
def variant_best(fam, **kw):
    best = None
    for cap, tg, fl in SUB:
        p = P(PV[fam], cap, tg, fl, **kw)
        key = (p["sharpe"], p["cagr_pct"], -cap)
        if best is None or key > best[0]: best = (key, p, cap, tg, fl)
    return best[1], best[2], best[3], best[4]
thr60 = np.array([IS90["trail60"][s] for s in SYMS])
var_specs = {
    "regime_trail60_best": dict(fam="trail60", regime=True),
    "invvol_trail60_best": dict(fam="trail60", weight="invvol"),
    "dropworst_trail60_best": dict(fam="trail60", drop=SYMS.index(WORST_IS)),
}
var_best = {}
for name, sp in var_specs.items():
    kw = {}
    if sp.get("regime"): kw["thr"] = thr60
    if "weight" in sp: kw["weight"] = sp["weight"]
    if "drop" in sp: kw["drop"] = sp["drop"]
    var_best[name] = (sp["fam"],) + variant_best(sp["fam"], **kw) + (kw.get("thr") is not None,
                       kw.get("weight", "eq"), kw.get("drop"))

# ------------------------------------------------------------------ candidates
def make(name, desc, fam, cap, tg, fl, thr=None, drop=None, weight="eq", extra=""):
    p = clean(P(PV[fam], cap, tg, fl, thr=thr, drop=drop, weight=weight))
    p2 = clean(P(PV[fam], cap, tg, fl, costmult=2.0, thr=thr, drop=drop, weight=weight))
    bs = bootstrap(strat_series(PV[fam], cap, tg, fl, thr=thr, drop=drop, weight=weight),
                   HOLD, samples=2000, block_mean=20, seed=20261214)
    return {"name": name, "description": desc,
            "params": {"family": fam, "cap": float(cap), "target_vol": float(tg),
                       "floor": float(fl), "regime_halve_above_IS_p90": bool(thr is not None),
                       "portfolio_weight": weight,
                       "dropped_symbol": (SYMS[drop] if drop is not None else None),
                       "cost_bps_rt": COST0 * 1e4},
            "cagr_pct": p["cagr_pct"], "max_dd_pct": p["max_dd_pct"], "sharpe": p["sharpe"],
            "dominates_hold": dom(p), "cost_stress_x2": p2,
            "bootstrap_paired_2000_block20": {k: (round(v, 4) if isinstance(v, float) else v)
                                              for k, v in bs.items()},
            "notes": extra}

def fb(fam):  # row -> (cap,tg,fl)
    r = fam_best[fam]; return float(r.cap), float(r.target), float(r.floor)
cands = []
cands.append(make("baseline_best_sharpe_replication",
    "Published best-Sharpe grid point replicated with this matrix code (ols_full cap1.0/tgt0.10/fl0).",
    "ols_full", 1.0, 0.10, 0.0, extra="Sanity check vs docs: CAGR/sharpe should match 10.88/1.068."))
for fam, nm in [("trail60", "trail60_best_sharpe"), ("ewma94", "ewma94_best_sharpe"),
                ("ols_full", "ols_full_best_sharpe_finergrid"),
                ("ols_reduced", "ols_reduced_best_sharpe"),
                ("trail20", "trail20_best_sharpe"),
                ("blend_ols_trail20", "blend_best_sharpe")]:
    c, t, f = fb(fam)
    cands.append(make(nm, f"Best Sharpe in {fam} family over finer grid "
                          f"(cap{CAPS} x target{TARGETS} x floor{FLOORS}); OOS-selected artefact.",
                      fam, c, t, f))
if dom_best is not None:
    cands.append(make("dominating_best_cagr",
        "Highest-CAGR config that dominates hold (CAGR>hold AND DD shallower) over all "
        "8 families x 200 grid; OOS-selected, near-hold floor=1 degeneracy (see notes).",
        dom_best.fam, float(dom_best.cap), float(dom_best.target), float(dom_best.floor),
        extra=f"{int(SW.dominates.sum())} of {len(SW)} sweep configs dominate hold; all are floor=1.0 variants."))
cands.append(make("balanced_maxCAGR_DDgt-30",
    "Max CAGR among sweep configs with maxDD>-30% and floor<1 (rule-based OOS selection).",
    bal_best.fam, float(bal_best.cap), float(bal_best.target), float(bal_best.floor)))
for name, (fam, p, c, t, f, isreg, wt, dr) in var_best.items():
    kw = dict(thr=thr60 if isreg else None, drop=dr, weight=wt)
    cands.append(make(name, f"Best Sharpe for trail60 variant '{name}' over subset grid; "
                            f"OOS-selected artefact.", fam, c, t, f, **kw,
                      extra="Regime threshold = per-symbol IS(<=2019) p90 of trail60 vol, "
                            "pooled p90 for SHIB/SOL." if isreg else
                            ("Dropped symbol = worst IS CAGR (IS-only choice)." if dr is not None else "")))

pool = [c for c in cands if c["name"] != "baseline_best_sharpe_replication"]
winner = max(pool, key=lambda c: c["sharpe"])

# winner diagnostics: exposure, turnover, matched-vol static blend, subperiods
wf = winner["params"]["family"]
wthr = thr60 if winner["params"]["regime_halve_above_IS_p90"] else None
wdrop = SYMS.index(winner["params"]["dropped_symbol"]) if winner["params"]["dropped_symbol"] else None
ws, wmat, dwmat = strat_series(PV[wf], winner["params"]["cap"], winner["params"]["target_vol"],
                               winner["params"]["floor"], thr=wthr, drop=wdrop,
                               weight=winner["params"]["portfolio_weight"], ret_w=True)
wstar = float(ws.std() / HOLD.std())
static_blend = clean(perf(wstar * HOLD + (1 - wstar) * pd.Series(rfv, index=idx)))
mean_w = float(np.nanmean(wmat)); mean_dw = float(np.nanmean(dwmat))
drag2x_bpsyr = float(np.nanmean(dwmat) * COST0 * 252 * 1e4)
sub = {}
for lab, m in [("2020-2022", np.asarray(idx <= "2022-12-31")),
               ("2023-2026", np.asarray(idx >= "2023-01-01"))]:
    sub[lab] = {"strategy": clean(perf(ws[m])), "hold": clean(perf(HOLD[m]))}

frontier = json.load(open(ROOT / "docs" / "leverage_frontier_real_rf.json"))
fc = frontier["classes"][CLS]
baseline = {"hold": fc["hold"], "best_sharpe_point": fc["best_sharpe_point"],
            "n_dominating_published": fc["n_dominating"],
            "replicated_baseline_cfg": {k: cands[0][k] for k in
                                        ("params", "cagr_pct", "max_dd_pct", "sharpe")},
            "sweep_n_configs": int(len(SW)), "sweep_n_dominating": int(SW.dominates.sum()),
            "symbols": SYMS, "hold_symbols_note": "SHIB listed 2021, SOL 2020-06: no IS data, enter OOS panel on listing (as in published code)."}
delta = {"vs_baseline_best_sharpe": {
             "cagr_pp": round(winner["cagr_pct"] - fc["best_sharpe_point"]["cagr_pct"], 2),
             "max_dd_pp": round(winner["max_dd_pct"] - fc["best_sharpe_point"]["max_dd_pct"], 1),
             "sharpe": round(winner["sharpe"] - fc["best_sharpe_point"]["sharpe"], 3)},
         "vs_hold": {"cagr_pp": round(winner["cagr_pct"] - HP["cagr_pct"], 2),
                     "max_dd_pp": round(winner["max_dd_pct"] - HP["max_dd_pct"], 1),
                     "sharpe": round(winner["sharpe"] - HP["sharpe"], 3)},
         "winner_mean_exposure": round(mean_w, 3),
         "winner_mean_abs_dw_per_symbol_day": round(mean_dw, 4)}
_domtxt = (f"{int(SW.dominates.sum())}/{len(SW)} floor=1 near-hold configs dominate on rounded metrics by noise-level margins "
           f"(best CAGR {dom_best.cagr_pct:.2f}% DD {dom_best.max_dd_pct:.1f}%, Sharpe {dom_best.sharpe:.3f} below baseline best), so treat dominance as nil."
           if dom_best is not None else "No config dominates hold.")
verdict = ("Winner beats published best Sharpe but does NOT dominate hold (CAGR far below hold); "
           "it is an OOS-grid-selected artefact, largely a low-exposure/cash-yield effect "
           f"(see static blend in notes), so distrust it as a live config without fresh OOS. {_domtxt}"
           if not winner["dominates_hold"] else
           "Winner dominates hold and beats baseline Sharpe, but is OOS-grid-selected; see caveats.")
out = {"class": CLS, "baseline": baseline, "candidates": cands, "winner": winner,
       "delta_vs_baseline": delta,
       "winner_diagnostics": {"mean_exposure": round(mean_w, 3),
                              "mean_abs_dw_per_symbol_day": round(mean_dw, 4),
                              "extra_cost_drag_at_2x_bps_yr": round(drag2x_bpsyr, 1),
                              "matched_vol_static_blend": static_blend, "w_star": round(wstar, 3),
                              "subperiods": sub},
       "worst_is_symbol": {"symbol": WORST_IS, "is_cagr_pct": is_cagr[WORST_IS],
                           "is_cagr_all": {k: v for k, v in is_cagr.items()}},
       "verdict": verdict}
with open(HERE / "result.json", "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1)

def fmt(c):
    return (f"{c['name']}: Sharpe {c['sharpe']:.3f} CAGR {c['cagr_pct']:.2f}% "
            f"DD {c['max_dd_pct']:.1f}% dom={c['dominates_hold']} "
            f"2xcost SR {c['cost_stress_x2']['sharpe']:.3f} CAGR {c['cost_stress_x2']['cagr_pct']:.2f}%")
domline = (f"dominating_best: {fmt(cands[[c['name'] for c in cands].index('dominating_best_cagr')])}"
           if dom_best is not None else
           f"no config dominates hold in {len(SW)}-config sweep")
lines = [
 "# CRYPTO agent review (2026-12-14)",
 f"Hold (OOS 2020-01-01+): CAGR {HP['cagr_pct']:.2f}% DD {HP['max_dd_pct']:.1f}% Sharpe {HP['sharpe']:.3f}.",
 f"Published best-Sharpe: cap1.0/tgt0.10/fl0 OLS -> CAGR {fc['best_sharpe_point']['cagr_pct']:.2f}% DD {fc['best_sharpe_point']['max_dd_pct']:.1f}% SR {fc['best_sharpe_point']['sharpe']:.3f}; 0 dominating.",
 f"Replication check (matrix vs published code): {fmt(cands[0])}.",
 f"Sweep: 8 vol families x 200 (capx target x floor) = {len(SW)} configs, real FRED rf, 20bp RT cost.",
 "Families: OLS full/reduced/2-feat (IS-fit <=2019 only), trail20, trail60, EWMA94, 50/50 OLS+trail20 blends.",
 "Variants retried: regime halve above per-symbol IS p90, inverse-vol weights, drop worst-IS symbol.",
 f"Worst-IS symbol dropped in variant: {WORST_IS} (IS CAGR {is_cagr[WORST_IS]:.1f}%, IS-only choice).",
 "## Results (cost_stress_x2 in result.json per candidate)",
] + [f"- {fmt(c)}" for c in cands] + [
 f"- {domline}; n_dominating={int(SW.dominates.sum())}/{len(SW)}.",
 f"Winner (max Sharpe among candidates): {fmt(winner)}.",
 f"Winner params: {winner['params']}; mean exposure {mean_w:.3f}, mean |dw|/sym/day {mean_dw:.4f}.",
 f"Winner 2x-cost stress: SR {winner['cost_stress_x2']['sharpe']:.3f} CAGR {winner['cost_stress_x2']['cagr_pct']:.2f}% DD {winner['cost_stress_x2']['max_dd_pct']:.1f}%. Extra drag ~{drag2x_bpsyr:.0f}bp/yr.",
 f"Matched-vol static blend for winner (w*={wstar:.3f}, no timing): SR {static_blend['sharpe']:.3f} CAGR {static_blend['cagr_pct']:.2f}% DD {static_blend['max_dd_pct']:.1f}%.",
 f"Subperiods winner SR: 2020-22 {sub['2020-2022']['strategy']['sharpe']:.3f} (hold {sub['2020-2022']['hold']['sharpe']:.3f}); 2023-26 {sub['2023-2026']['strategy']['sharpe']:.3f} (hold {sub['2023-2026']['hold']['sharpe']:.3f}).",
 f"Winner bootstrap (2000, block20): P(dom)={winner['bootstrap_paired_2000_block20']['prob_dominates']:.3f} P(DD smaller)={winner['bootstrap_paired_2000_block20']['prob_strategy_drawdown_smaller']:.3f}.",
 "## What worked / did not",
 "- Finer target grid (0.05) and smoother vol forecasts (trail60/EWMA) raise Sharpe mainly by cutting exposure and turnover at 20bp RT; caps rarely bind at low targets.",
 "- OLS reduced/2-feat and blends do not beat plain trail60/EWMA on Sharpe; OLS full adds ~nothing over trailing vol (known R2 delta +0.0045).",
 "- Regime/inv-vol/drop-worst variants: see candidate rows; none transforms CAGR toward hold's 48%.",
 (f"- Dominating: {int(SW.dominates.sum())}/{len(SW)} configs, all floor=1.0 near-hold (w~1.01); best CAGR {dom_best.cagr_pct:.2f}% DD {dom_best.max_dd_pct:.1f}% SR {dom_best.sharpe:.3f} - margins <=1.1pp CAGR / <=0.1pp DD vs hold = noise, Sharpe below baseline best." if dom_best is not None else "- No config dominates hold."),
 "## Caveats",
 "- ALL reported winners are selected on OOS (grid artefacts per brief rule 1); IS-only choices were OLS fit, IS p90 thresholds, worst-IS drop.",
 "- Winner Sharpe is flattered by rf on ~90% cash under real FRED rf; matched static blend above shows how much is dilution vs timing.",
 "- SHIB (2021) and SOL (2020-06) have no IS data and enter the panel on listing, exactly as published code; early-OOS panel is 8 names.",
 "- Costs are linear 20bp RT on |dw| per symbol; no slippage/spread widening in crashes. 2x stress in result.json.",
 "- Bootstrap is paired stationary (block20, 2000 samples), conditional on the selected config; it cannot undo selection bias.",
 f"Verdict: {verdict}",
]
with open(HERE / "notes.md", "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
print("\n".join(lines))
print("WROTE", HERE / "result.json", HERE / "notes.md", "lines:", len(lines))
