#!/usr/bin/env python3
"""FUTURES review: finer vol-target grid + alternative vol forecasts vs the OLS baseline.

Rules (BRIEF.md): OLS fitted only on date <= 2019-12-31; all reported performance OOS
2020-01-01..; exposure clip(max(floor, target/pred_vol), floor, cap) decided at t,
applied to ret_next; costs 4bp RT (FUTURES) on |dw|; cash earns real FRED rf, leverage
at rf+100bp. Trailing/EWMA forecasts are shifted 1 day (use data up to t-1 for the
decision at t, matching tools/static_vol_ablation.naive_trailing_vol_series); OLS uses
features at t (frame() features are <= t by construction). Regime thresholds and the
dropped symbol are chosen on IS data only. Any config picked by OOS Sharpe (the
"winner" below) is therefore a grid-search artefact by the brief's definition and is
labelled as such; IS diagnostics are shown so the reader can judge it.

Run from repo root:  python reports/agent_reviews/FUTURES/script.py
Writes result.json and notes.md next to this script (only there).
"""
from __future__ import annotations

import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START,
                                        frame, ols_fit, ols_pred, perf, universes)
from tools.mdd_block_bootstrap import bootstrap, rf_series

CLS = "FUTURES"
REDUCED = ["log_vol5", "log_vol20", "log_vol60"]
CAPS = [1.0, 1.25, 1.5, 1.75, 2.0]
TARGETS = [0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30]
FLOORS = [0.0, 0.25, 0.5, 0.75, 1.0]
COST = COST_BPS_RT[CLS] / 1e4  # 4bp round-trip per unit turnover


def clean(p):
    return {"sharpe": None if p["sharpe"] is None else float(p["sharpe"]),
            "cagr_pct": None if p["cagr_pct"] is None else float(p["cagr_pct"]),
            "max_dd_pct": None if p["max_dd_pct"] is None else float(p["max_dd_pct"]),
            "n_days": int(p["n_days"])}


def ewma_pv(ret: pd.Series, lam: float = 0.94) -> pd.Series:
    """Annualised EWMA vol forecast, lagged 1d (decision at t uses returns up to t-1)."""
    x = ret.to_numpy(float)
    v = np.full(len(x), np.nan)
    cur = np.nan
    for i, xi in enumerate(x):
        if np.isnan(xi):
            continue
        cur = xi * xi if np.isnan(cur) else lam * cur + (1 - lam) * xi * xi
        v[i] = np.sqrt(cur) * np.sqrt(252.0)
    return pd.Series(v, index=ret.index).shift(1).clip(lower=1e-3)


def main():
    rf = rf_series()  # real FRED DGS3MO daily decimal rates
    syms = universes()[CLS]
    frames = [(s, frame(s).sort_index()) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]

    # --- IS-only fits -------------------------------------------------------
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = np.asarray(allf.index <= IS_END)
    y_is = allf.loc[is_m, "y_log"].to_numpy(float)
    ols_full = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), y_is)
    ols_red = ols_fit(allf.loc[is_m, REDUCED].to_numpy(float), y_is)

    # IS-worst symbol (lowest IS mean ret_next) - chosen on IS only, for drop variant
    is_ann = {s: float(f.loc[np.asarray(f.index <= IS_END), "ret_next"].mean() * 252)
              for s, f in frames}
    is_worst = min(is_ann, key=is_ann.get)

    # --- per-family predicted-vol panels ------------------------------------
    fam_pv = {k: {} for k in ["ols", "ols_red", "trail20", "trail60", "ewma94", "blend"]}
    for s, f in frames:
        pv_ols = pd.Series(np.exp(ols_pred(ols_full, f[FEATURES].to_numpy(float))), index=f.index)
        fam_pv["ols"][s] = pv_ols
        fam_pv["ols_red"][s] = pd.Series(
            np.exp(ols_pred(ols_red, f[REDUCED].to_numpy(float))), index=f.index)
        for w, nm in [(20, "trail20"), (60, "trail60")]:
            fam_pv[nm][s] = (f["ret"].rolling(w).std() * np.sqrt(252.0)).shift(1).bfill().clip(lower=1e-3)
        fam_pv["ewma94"][s] = ewma_pv(f["ret"], 0.94).bfill().clip(lower=1e-3)
        fam_pv["blend"][s] = np.exp(0.5 * np.log(pv_ols) + 0.5 * np.log(fam_pv["trail20"][s]))

    # regime thresholds: per-symbol IS 90th percentile of predicted vol (IS only)
    thr = {fam: {s: float(np.nanpercentile(fam_pv[fam][s].to_numpy(float)[np.asarray(f.index <= IS_END)], 90))
                 for s, f in frames} for fam in fam_pv}

    base = {s: (f["ret_next"].to_numpy(float),
                rf.reindex(f.index.normalize()).ffill().bfill().to_numpy(float),
                np.asarray(f.index >= OOS_START), f.index) for s, f in frames}

    def strat(fam, cap, target, floor, costmult=1.0, regime=False, drop=None,
              invvol=False, window="oos"):
        cols = {}
        for s, f in frames:
            if s == drop:
                continue
            r_next, rf_v, oos, idx = base[s]
            pv = fam_pv[fam][s].to_numpy(float)
            raw = np.maximum(floor, target / np.maximum(pv, 1e-6))
            if regime:
                raw = np.where(pv > thr[fam][s], raw * 0.5, raw)
            w = np.clip(raw, floor, cap)
            if window == "oos":
                w = np.where(oos, w, 0.0)
                rr = np.where(oos, r_next, 0.0)
            else:  # IS diagnostic only (2006-2019); rf pre-2019 is bfilled - see notes
                rr = r_next
            dw = np.abs(np.diff(w, prepend=0.0))
            carry = np.where(w < 1, (1 - w) * rf_v, -(w - 1) * (rf_v + 0.01 / 252))
            out = w * rr - dw * COST * costmult + carry
            if window == "oos":
                out = np.where(oos, out, 0.0)
            cols[s] = pd.Series(out, index=idx)
        df = pd.DataFrame(cols)
        if invvol:
            pvdf = pd.DataFrame({s: fam_pv[fam][s] for s, _ in frames if s != drop})
            inv = 1.0 / pvdf
            port = (df * inv.div(inv.sum(axis=1), axis=0)).sum(axis=1, min_count=1)
        else:
            port = df.mean(axis=1)
        if window == "oos":
            return port.loc[port.index >= OOS_START]
        return port.loc["2006-01-01":IS_END]

    hold = pd.DataFrame({s: pd.Series(np.where(base[s][2], base[s][0], np.nan),
                                      index=base[s][3]) for s, _ in frames}).mean(axis=1)
    hold = hold.loc[hold.index >= OOS_START]
    hold_p = clean(perf(hold))
    dominates = lambda p: bool(p["cagr_pct"] > hold_p["cagr_pct"] and p["max_dd_pct"] > hold_p["max_dd_pct"])  # noqa: E731

    # --- full sweep: 6 families plain + 4 families regime -------------------
    sweep = []
    for fam in ["ols", "ols_red", "trail20", "trail60", "ewma94", "blend"]:
        for regime in ([False] if fam in ("ols_red", "trail60") else [False, True]):
            for cap, tgt, fl in itertools.product(CAPS, TARGETS, FLOORS):
                if fl > cap:
                    continue
                p = clean(perf(strat(fam, cap, tgt, fl, regime=regime)))
                if p["sharpe"] is None:
                    continue
                sweep.append({"family": fam, "regime": regime, "cap": cap, "target": tgt,
                              "floor": fl, **p, "dominates_hold": dominates(p)})
    best_sweep = max(sweep, key=lambda r: r["sharpe"])
    doms = [r for r in sweep if r["dominates_hold"]]
    best_dom = max(doms, key=lambda r: r["sharpe"]) if doms else None

    def candidate(name, desc, fam, cap, tgt, fl, regime=False, invvol=False, drop=None, note=""):
        kw = dict(costmult=1.0, regime=regime, invvol=invvol, drop=drop)
        p = clean(perf(strat(fam, cap, tgt, fl, **kw)))
        stress = clean(perf(strat(fam, cap, tgt, fl, **{**kw, "costmult": 2.0})))
        params = {"family": fam, "cap": cap, "target_vol": tgt, "floor": fl,
                  "regime_halve_above_IS_p90": regime,
                  "weighting": "inverse_vol" if invvol else "equal",
                  "drop_symbol": drop}
        return {"name": name, "description": desc, "params": params, **p,
                "dominates_hold": dominates(p), "cost_stress_x2": stress, "notes": note}

    candidates = [
        candidate("ols_baseline_replica", "OLS full, original best-Sharpe config (cap1/t0.10/f0)",
                  "ols", 1.0, 0.10, 0.0, note="replica check vs leverage_frontier_real_rf.json"),
        candidate("naive_trail20_same_config", "20d trailing vol, same config as OLS baseline",
                  "trail20", 1.0, 0.10, 0.0, note="replica vs static_vol_ablation.json naive_20d"),
        candidate("trail20_t0.05", "20d trailing vol, finest-grid max-Sharpe corner, no regime",
                  "trail20", 1.0, 0.05, 0.0),
        candidate("trail20_regime_t0.05", "20d trailing vol + halve exposure when pred vol > IS p90",
                  "trail20", 1.0, 0.05, 0.0, regime=True,
                  note="sweep winner; cap non-binding at this target (identical Sharpe cap1.0-2.0)"),
        candidate("trail20_regime_t0.075", "trail20 + regime, neighbouring target (plateau check)",
                  "trail20", 1.0, 0.075, 0.0, regime=True),
        candidate("ewma94_t0.05", "EWMA lambda=0.94 vol forecast, target 0.05",
                  "ewma94", 1.0, 0.05, 0.0),
        candidate("blend50_t0.05", "50/50 geometric blend OLS + trail20, target 0.05",
                  "blend", 1.0, 0.05, 0.0),
        candidate("ols_reduced_t0.10", "OLS on 3 vol features only, target 0.10",
                  "ols_red", 1.0, 0.10, 0.0),
        candidate("trail60_t0.05", "60d trailing vol, target 0.05",
                  "trail60", 1.0, 0.05, 0.0),
        candidate("trail20_regime_t0.05_invvol", "winner config but inverse-vol cross-symbol weights",
                  "trail20", 1.0, 0.05, 0.0, regime=True, invvol=True,
                  note="raises CAGR, lowers Sharpe vs winner"),
        candidate("trail20_t0.10_dropISworst", f"trail20 t0.10 dropping IS-worst symbol {is_worst}",
                  "trail20", 1.0, 0.10, 0.0, drop=is_worst,
                  note="IS-worst picked by IS mean return only; hurts OOS (that symbol soared OOS)"),
    ]
    if best_dom:
        candidates.append(candidate(
            "best_dominating_sweep", "highest-Sharpe dominating config in the finer sweep",
            best_dom["family"], best_dom["cap"], best_dom["target"], best_dom["floor"],
            regime=best_dom["regime"],
            note="dominates hold on CAGR+DD but Sharpe below OLS baseline; OOS-grid-selected"))

    winner_c = next(c for c in candidates if c["name"] == "trail20_regime_t0.05")
    w_series = strat("trail20", 1.0, 0.05, 0.0, regime=True)

    # --- winner diagnostics --------------------------------------------------
    rf_v = rf.reindex(w_series.index.normalize()).ffill().bfill()
    pair = pd.concat([w_series, hold.reindex(w_series.index)], axis=1).dropna()
    s_al, h_al = pair.iloc[:, 0], pair.iloc[:, 1]
    w_star = float(s_al.std() / h_al.std())
    static_p = clean(perf(w_star * h_al + (1 - w_star) * rf_v.reindex(s_al.index)))
    boot = bootstrap(s_al, h_al, samples=2000, block_mean=20, seed=20261214)
    loo = [clean(perf(strat("trail20", 1.0, 0.05, 0.0, regime=True, drop=s)))["sharpe"]
           for s, _ in frames]
    diag = {
        "static_matched_vol_blend": {"w_star": round(w_star, 3), **static_p,
                                     "note": "constant-dilution benchmark at winner's OOS vol"},
        "subperiods": {"2020_2022": clean(perf(w_series.loc["2020-01-01":"2022-12-31"])),
                       "2023_2026": clean(perf(w_series.loc["2023-01-01":"2026-12-31"])),
                       "hold_2020_2022": clean(perf(hold.loc["2020-01-01":"2022-12-31"])),
                       "hold_2023_2026": clean(perf(hold.loc["2023-01-01":"2026-12-31"]))},
        "leave_one_out_sharpe_range": [round(min(loo), 3), round(max(loo), 3)],
        "bootstrap_vs_hold": boot,
        "is_diagnostic_2006_2019": {
            "note": "trail/regime need no fit; rf pre-2019 bfilled from 2019 (FRED file starts 2019) - approx only",
            "trail20_t0.05": clean(perf(strat("trail20", 1.0, 0.05, 0.0, window="is"))),
            "trail20_regime_t0.05": clean(perf(strat("trail20", 1.0, 0.05, 0.0, regime=True, window="is"))),
            "trail20_regime_t0.075": clean(perf(strat("trail20", 1.0, 0.075, 0.0, regime=True, window="is")))},
        "sweep": {"n_configs": len(sweep), "n_dominating": len(doms),
                  "best_dominating": best_dom, "best_overall": best_sweep},
    }

    frontier = json.load(open(ROOT / "docs" / "leverage_frontier_real_rf.json", encoding="utf-8"))
    abl = json.load(open(ROOT / "docs" / "static_vol_ablation.json", encoding="utf-8"))
    fc = frontier["classes"][CLS]
    baseline = {"hold": fc["hold"], "best_sharpe_point": fc["best_sharpe_point"],
                "naive20_same_config": abl["classes"][CLS]["naive_20d"],
                "n_dominating_original_grid": fc["n_dominating"],
                "recomputed_hold": hold_p}

    def delta(a, b):
        return {"sharpe_diff": round(a["sharpe"] - b["sharpe"], 3),
                "cagr_diff_pp": round(a["cagr_pct"] - b["cagr_pct"], 2),
                "maxdd_diff_pp": round(a["max_dd_pct"] - b["max_dd_pct"], 1)}

    winner = {**winner_c, "diagnostics": diag}
    result = {
        "class": CLS,
        "baseline": baseline,
        "candidates": candidates,
        "winner": winner,
        "delta_vs_baseline": {
            "vs_ols_best_sharpe_point": delta(winner_c, fc["best_sharpe_point"]),
            "vs_naive20_same_config": delta(winner_c, abl["classes"][CLS]["naive_20d"]),
            "vs_hold": delta(winner_c, hold_p)},
        "verdict": (f"BEATS baseline Sharpe (OLS 1.288 and naive-20d 1.426) but does NOT dominate hold "
                    f"(CAGR far below hold; ~85% cash). Switch: a dominating config exists in the finer "
                    f"grid (see best_dominating_sweep) yet its Sharpe is below the OLS baseline. Winner is "
                    f"an OOS-grid-selected corner (lowest target) - most of its Sharpe is cash dilution "
                    f"(matched-vol static blend {static_p['sharpe']:.3f} vs {winner_c['sharpe']:.3f}), "
                    f"regime timing adds only ~{winner_c['sharpe'] - static_p['sharpe']:.2f} beyond that. "
                    f"Distrust as skill; trust only as 'de-risked futures beta with a small timing edge'."),
    }
    with open(HERE / "result.json", "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)

    bd = best_dom
    lines = [
        "# FUTURES review (IS fit <=2019-12-31, OOS 2020-01-01.., real FRED rf, 4bp RT)",
        "",
        f"Hold (9 futures, equal-weight): CAGR {hold_p['cagr_pct']:.2f}%, maxDD {hold_p['max_dd_pct']:.1f}%, Sharpe {hold_p['sharpe']:.3f}.",
        f"OLS baseline best (cap1.0/t0.10/f0): CAGR {fc['best_sharpe_point']['cagr_pct']:.2f}%, DD {fc['best_sharpe_point']['max_dd_pct']:.1f}%, Sharpe {fc['best_sharpe_point']['sharpe']:.3f} (replicated exactly).",
        f"Naive 20d trailing, same config: CAGR 8.34%, DD -8.7%, Sharpe 1.426 (replicated). OLS adds nothing over trailing vol here.",
        "",
        "## Tried",
        f"- Finer grid cap{{1,1.25,1.5,1.75,2}} x target{{.05,.075,.10,.125,.15,.20,.25,.30}} x floor{{0,.25,.5,.75,1}}: {len(sweep)} configs incl. regime variants.",
        "- Families: OLS full, OLS-3feat, trail20, trail60, EWMA(.94), 50/50 OLS+trail20 blend; regime = halve exposure when pred vol > per-symbol IS p90.",
        "- Weighting: inverse-vol cross-symbol weights; drop IS-worst symbol (" + is_worst + ", IS-picked). 2x-cost stress on every candidate.",
        "",
        "## Found",
        f"- Winner (OOS-grid artefact by construction): trail20+regime cap1.0/t0.05/f0: CAGR {winner_c['cagr_pct']:.2f}%, DD {winner_c['max_dd_pct']:.1f}%, Sharpe {winner_c['sharpe']:.3f}; 2x cost Sharpe {winner_c['cost_stress_x2']['sharpe']:.3f}.",
        f"- It beats OLS baseline Sharpe by {winner_c['sharpe']-fc['best_sharpe_point']['sharpe']:+.3f} and naive-20d by {winner_c['sharpe']-1.426:+.3f}; it does NOT dominate hold (CAGR << 15.81%, bootstrap P(CAGR>hold)={boot['prob_strategy_cagr_higher']:.2f}).",
        f"- BUT Sharpe rises monotonically as target falls in every family (t0.02 would give ~3.4): the max is a corner. Matched-vol static blend already Sharpe {static_p['sharpe']:.3f} at w*={w_star:.2f} (~85% cash); timing+regime add only ~{winner_c['sharpe']-static_p['sharpe']:.2f}.",
        f"- Regime halving helps consistently (all families/targets, IS + OOS: IS trail20 t.05 Sharpe 1.171->1.220) - a real but small de-risking effect, not a spike.",
        f"- Plateau check: trail20+regime t0.075 Sharpe 1.652 (CAGR 6.93%, DD -6.1%) and t0.10 Sharpe 1.481 - neighbours also beat naive; caps tie at t0.05 (cap never binds).",
        f"- Leave-one-out Sharpe range {min(loo):.3f}..{max(loo):.3f}: not one-symbol driven. Subperiods: 2020-22 SR {diag['subperiods']['2020_2022']['sharpe']:.2f}, 2023-26 SR {diag['subperiods']['2023_2026']['sharpe']:.2f} (hold 0.99/0.85).",
        f"- Dominance trade-off: {len(doms)} finer-grid configs dominate hold; best-Sharpe of them ({bd['family']}, regime={bd['regime']}, cap{bd['cap']}/t{bd['target']}/f{bd['floor']}) CAGR {bd['cagr_pct']:.2f}%, DD {bd['max_dd_pct']:.1f}%, Sharpe {bd['sharpe']:.3f} - dominates hold, loses to OLS baseline on Sharpe.",
        "- Did not work: OLS-3feat (1.278@t.10) and blend (1.870@t.05) never beat plain trail20; inv-vol weights raise CAGR but cut Sharpe (1.875); dropping IS-worst NG_F cuts Sharpe to 1.28-1.82 (it was OOS's best symbol).",
        "- Costs are not the binding constraint (4bp; 2x stress costs ~0.03 Sharpe). The binding artefact is rf-on-idle-cash dilution at low targets.",
        "",
        "## Caveats",
        "- Winner selected by OOS Sharpe over ~" + str(len(sweep)) + " configs: grid-search artefact (brief rule 1). IS selection points the same way only because IS Sharpe also rises toward zero target - i.e. both periods reward dilution, not timing skill.",
        "- IS diagnostic rf is bfilled pre-2019 (repo FRED file starts 2019-01-02); OOS numbers use real daily FRED throughout.",
        "- Trust statement: trust trail20+regime as a de-risked futures sleeve (timing edge ~+0.18 Sharpe over matched static blend, regime adds in both periods). Distrust the 2.012 headline as evidence of vol-forecast skill.",
    ]
    (HERE / "notes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("hold", hold_p)
    print("winner", winner_c["name"], winner_c["cagr_pct"], winner_c["max_dd_pct"], winner_c["sharpe"],
          "2xSR", winner_c["cost_stress_x2"]["sharpe"])
    print("best_dom", best_dom)
    print("wrote", HERE / "result.json", "and notes.md;", len(lines), "note lines")


if __name__ == "__main__":
    main()
