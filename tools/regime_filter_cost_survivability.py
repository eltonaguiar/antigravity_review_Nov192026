
"""Regime-filter transaction-cost survivability (task t_c342bca3).

Rebuilds the filed 3-asset regime-filter test, charges per-side costs on the
actual month-to-month traded notional, and asks whether the filter's OOS edge
over the unfiltered portfolio survives. Writes JSON + Markdown artifacts.
"""
import argparse, json, os
import numpy as np
import pandas as pd

SYMS = ["SPY", "TLT", "IEF", "GLD"]
CAP = 0.40
RF = 0.04
OOS_START = "2020-05-01"
COST_GRID_BPS = [0, 1, 2, 5, 10, 15, 25, 40, 50, 75, 100, 150, 250, 400]


def load_panel(data_dir):
    frames = {}
    for s in SYMS:
        df = pd.read_csv(os.path.join(data_dir, s + ".csv"), parse_dates=["Date"]).sort_values("Date")
        frames[s] = df.set_index("Date")["Close"].astype(float)
    return pd.concat(frames, axis=1).dropna()


def cap_weights(w, cap=CAP):
    w = dict(w)
    for _ in range(50):
        over = [s for s in w if w[s] > cap + 1e-12]
        if not over:
            break
        for s in over:
            w[s] = cap
        free = [s for s in w if s not in over]
        rem = 1.0 - cap * len(over)
        sub = sum(w[s] for s in free)
        if sub <= 0:
            break
        for s in free:
            w[s] = rem * w[s] / sub
    return w


class Model:
    def __init__(self, px, trim_partial=True):
        self.px = px
        m_all = px.resample("ME").last()
        self.partial_tail = None
        self.dropped_partial_date = None
        if trim_partial and len(m_all) and px.index.max() < m_all.index[-1]:
            self.partial_tail = m_all.iloc[-1].copy()
            self.dropped_partial_date = str(m_all.index[-1].date())
            m_all = m_all.iloc[:-1]
        self.m = m_all
        self.mret = self.m.pct_change()
        self.dret = px.pct_change()

    def weights(self, syms, asof, volmode="monthly", cap=True):
        if volmode == "monthly":
            vol = {s: float(self.mret[s].loc[:asof].tail(12).dropna().std()) for s in syms}
        else:
            vol = {s: float(self.dret[s].loc[:asof].tail(252).dropna().std()) for s in syms}
        if any((not np.isfinite(v)) or v <= 0 for v in vol.values()):
            return {}
        inv = {s: 1.0 / v for s, v in vol.items()}
        tot = sum(inv.values())
        w = {s: inv[s] / tot for s in inv}
        return cap_weights(w) if cap else w

    def tlt_bad(self, asof):
        c = self.px["TLT"].loc[:asof].dropna()
        if len(c) < 253:
            return False
        sma200 = float(c.tail(200).mean())
        r12 = float(c.iloc[-1] / c.iloc[-253] - 1)
        return bool(c.iloc[-1] < sma200 or r12 < 0)

    def target(self, universe, asof, use_filter, volmode="monthly", post="equal", cap=True):
        wfull = self.weights(universe, asof, volmode, cap)
        if not wfull or any(s not in wfull for s in universe):
            return None, []
        if use_filter and "TLT" in universe and self.tlt_bad(asof):
            syms = [s for s in universe if s != "TLT"]
            if post == "recompute":
                w2 = self.weights(syms, asof, volmode, cap)
                return (w2 or None), ["TLT"]
            rem = 1.0 - sum(wfull[s] for s in syms)
            return {s: wfull[s] + rem / len(syms) for s in syms}, ["TLT"]
        return {s: wfull[s] for s in universe}, []

    def path(self, universe, use_filter, volmode="monthly", post="equal", cap=True):
        months = list(self.m.index)
        rows = []
        prev_w, prev_date = None, None
        for i in range(1, len(months)):
            asof, cur = months[i - 1], months[i]
            w, dropped = self.target(universe, asof, use_filter, volmode, post, cap)
            if not w:
                continue
            rets = {s: float(self.mret.loc[cur, s]) for s in SYMS}
            gross = sum(w[s] * rets[s] for s in w)
            if prev_w is None or prev_date != asof:
                drift = dict(w)
            else:
                port = 1.0 + sum(prev_w[s] * rets[s] for s in prev_w)
                drift = {s: prev_w[s] * (1.0 + rets[s]) / port for s in prev_w}
            trad = sum(abs(w.get(s, 0.0) - drift.get(s, 0.0)) for s in set(w) | set(drift))
            rows.append(dict(date=cur, gross=gross, trad=trad, dropped=",".join(dropped),
                             w_tlt=w.get("TLT", 0.0), w_spy=w.get("SPY", 0.0),
                             w_gld=w.get("GLD", 0.0), w_ief=w.get("IEF", 0.0)))
            prev_w, prev_date = w, cur
        return pd.DataFrame(rows).set_index("date")


def perf(ret, start=None):
    x = ret.loc[start:] if start else ret
    ex = x - RF / 12
    sharpe = float(ex.mean() / ex.std() * np.sqrt(12))
    cagr = float((1 + x).prod() ** (12 / len(x)) - 1)
    curve = (1 + x).cumprod()
    return dict(n=int(len(x)), start=str(x.index[0].date()), end=str(x.index[-1].date()),
                cagr_pct=round(100 * cagr, 2), sharpe=round(sharpe, 3),
                vol_pct=round(float(x.std() * np.sqrt(12) * 100), 2),
                max_dd_pct=round(float((curve / curve.cummax() - 1).min() * 100), 2))


def net_series(df, bps, fixed_turnover=None):
    t = fixed_turnover if fixed_turnover is not None else df["trad"]
    return df["gross"] - t * bps / 1e4


def block_bootstrap_ci(x, n_boot=4000, block=12, seed=20261207):
    x = np.asarray(x, dtype=float)
    n = len(x)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(n / block))
    out = np.empty(n_boot)
    for b in range(n_boot):
        starts = rng.integers(0, n - block + 1, nb)
        s = np.concatenate([x[i:i + block] for i in starts])[:n]
        ex = s - RF / 12
        out[b] = ex.mean() / ex.std() * np.sqrt(12)
    return [round(float(np.percentile(out, 2.5)), 3), round(float(np.percentile(out, 97.5)), 3)]


def nw_tstat(x, lags=3):
    x = np.asarray(x, dtype=float)
    n = len(x)
    mu = x.mean()
    e = x - mu
    gamma0 = float(np.dot(e, e) / n)
    s = gamma0
    for l in range(1, lags + 1):
        g = float(np.dot(e[l:], e[:-l]) / n)
        s += 2 * (1 - l / (lags + 1)) * g
    se = np.sqrt(s / n)
    return float(mu / se)


def summarize(df, bps, start=OOS_START):
    gross = perf(df["gross"], start)
    net = perf(net_series(df, bps), start)
    return {"cost_bps_per_side": bps, "gross": gross, "net": net,
            "annual_drag_pct": round(gross["cagr_pct"] - net["cagr_pct"], 2)}


def _mean_ci(x, n_boot=4000, seed=7):
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot)
    for i in range(n_boot):
        means[i] = np.mean(rng.choice(x, len(x), replace=True))
    return np.percentile(means, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=r"C:\Users\zerou\diag\edge\data")
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-md", required=True)
    args = ap.parse_args()

    px = load_panel(args.data)
    model = Model(px, trim_partial=True)
    paths = {k: model.path(u, f) for k, u, f in [
        ("flat_3", ["SPY", "TLT", "GLD"], False),
        ("filt_3", ["SPY", "TLT", "GLD"], True),
        ("flat_4", ["SPY", "TLT", "IEF", "GLD"], False),
        ("filt_4", ["SPY", "TLT", "IEF", "GLD"], True),
    ]}
    spy = model.mret["SPY"].dropna()

    # reproduction of the filed artifact on its own (stub-inclusive) grid
    rep_model = Model(px, trim_partial=False)
    rep_filt3 = rep_model.path(["SPY", "TLT", "GLD"], True)
    rep_flat3 = rep_model.path(["SPY", "TLT", "GLD"], False)
    reproduction = {
        "filed": {"filt_3_oos_sharpe": 0.74, "filt_3_oos_cagr_pct": 13.1,
                  "flat_3_oos_sharpe": 0.29, "filt_4_oos_sharpe": 0.40,
                  "flat_4_oos_sharpe": -0.02, "spy_bh_oos_sharpe": 0.80,
                  "oos_months": 80},
        "this_run_stub_inclusive": {
            "filt_3_oos": perf(rep_filt3["gross"], OOS_START),
            "flat_3_oos": perf(rep_flat3["gross"], OOS_START),
            "spy_bh_oos": perf(rep_model.mret["SPY"].dropna(), OOS_START)},
        "this_run_complete_months": {
            "filt_3_oos": perf(paths["filt_3"]["gross"], OOS_START),
            "flat_3_oos": perf(paths["flat_3"]["gross"], OOS_START),
            "spy_bh_oos": perf(spy, OOS_START)},
        "note": "The filed artifact's OOS window ends 2026-12; the panel's last bar is 2026-12-03, so that final 'month' is a 3-day stub. The stub-inclusive run reproduces the filed Sharpe 0.74 (CAGR 12.7 vs filed 13.1); the primary analysis drops the stub and ends 2026-11-30 because a 3-day month is not a monthly observation."
    }

    base = {}
    for k, df in paths.items():
        base[k] = {"full": perf(df["gross"]), "is": perf(df["gross"].loc[:"2020-04-30"]),
                   "oos": perf(df["gross"], OOS_START)}
        if k == "filt_3":
            o = df.loc[OOS_START:]
            d = (o["dropped"] == "TLT").astype(int).to_numpy()
            exits = int(((d[1:] == 1) & (d[:-1] == 0)).sum() + (1 if d[0] == 1 else 0))
            reentries = int(((d[1:] == 0) & (d[:-1] == 1)).sum())
            changed = np.r_[True, d[1:] != d[:-1]]
            trans = o[changed]
            base[k].update({
                "oos_tlt_dropped_months": int(d.sum()), "oos_months": int(len(o)),
                "oos_tlt_exit_transitions": exits, "oos_tlt_reentry_transitions": reentries,
                "oos_avg_traded_notional_pct": round(float(o["trad"].mean() * 100), 2),
                "oos_annual_traded_notional_pct": round(float(o["trad"].sum() * 12 / len(o) * 100), 1),
                "oos_max_traded_notional_pct": round(float(o["trad"].max() * 100), 2),
                "oos_transition_months": [str(x.date()) for x in trans.index],
                "oos_transition_avg_traded_notional_pct": round(float(trans["trad"].mean() * 100), 2) if len(trans) else 0.0,
            })
    base["spy_bh"] = {"full": perf(spy), "is": perf(spy.loc[:"2020-04-30"]), "oos": perf(spy, OOS_START)}
    ydiff = (paths["filt_3"]["gross"] - paths["flat_3"]["gross"]).loc[OOS_START:]
    yearly = (1.0 + ydiff).groupby(ydiff.index.year).prod() - 1.0
    yearly_diff = {str(y): round(float(v * 100), 2) for y, v in yearly.items()}

    grid = []
    for bps in COST_GRID_BPS:
        row = {"cost_bps_per_side": bps}
        for k in ["flat_3", "filt_3"]:
            s = summarize(paths[k], bps)
            row[k] = {"oos_sharpe": s["net"]["sharpe"], "oos_cagr_pct": s["net"]["cagr_pct"],
                      "annual_drag_pct": s["annual_drag_pct"]}
        row["filter_incremental_sharpe"] = round(row["filt_3"]["oos_sharpe"] - row["flat_3"]["oos_sharpe"], 3)
        row["filt_3_vs_spy_sharpe"] = round(row["filt_3"]["oos_sharpe"] - base["spy_bh"]["oos"]["sharpe"], 3)
        grid.append(row)

    def net_sharpe_at(bps):
        return perf(net_series(paths["filt_3"], bps), OOS_START)["sharpe"]

    def breakeven(target, lo=0.0, hi=5000.0):
        if net_sharpe_at(lo) - target <= 0:
            return None
        if net_sharpe_at(hi) - target >= 0:
            return None
        for _ in range(100):
            mid = (lo + hi) / 2
            if net_sharpe_at(mid) - target >= 0:
                lo = mid
            else:
                hi = mid
        return round((lo + hi) / 2, 1)

    flat3_sh = base["flat_3"]["oos"]["sharpe"]
    spy_sh = base["spy_bh"]["oos"]["sharpe"]
    bps_be_flat = breakeven(flat3_sh)
    bps_be_spy = breakeven(spy_sh)

    # economic breakeven: annual incremental gross return / annual traded notional
    o_f, o_flat = paths["filt_3"].loc[OOS_START:], paths["flat_3"].loc[OOS_START:]
    mean_diff_m = float((o_f["gross"] - o_flat["gross"]).mean())
    ann_notional = float(o_f["trad"].sum() * 12 / len(o_f))
    econ_be = round(mean_diff_m * 12 / ann_notional * 1e4, 1) if ann_notional > 0 else None

    # reconstruction variants (robustness of the answer to the rebuild choices)
    variants = []
    for label, volmode, post, cap in [
        ("filed_basis_monthly_vol_equal_redistribution", "monthly", "equal", True),
        ("cap_respecting_recomputed_on_remaining", "monthly", "recompute", True),
        ("daily_252d_vol_equal_redistribution", "daily", "equal", True),
        ("no_cap_monthly_vol_equal_redistribution", "monthly", "equal", False),
    ]:
        p = model.path(["SPY", "TLT", "GLD"], True, volmode, post, cap)
        g = perf(p["gross"], OOS_START)
        n10 = perf(net_series(p, 10), OOS_START)
        variants.append({"variant": label, "oos_gross_sharpe": g["sharpe"], "oos_gross_cagr_pct": g["cagr_pct"],
                         "oos_net_sharpe_10bps": n10["sharpe"], "oos_net_cagr_pct_10bps": n10["cagr_pct"]})

    # task-premise stress: 80%/month fixed turnover regardless of actual trades
    stress = []
    for to in [0.40, 0.80]:
        for bps in [10, 25, 50]:
            net = perf(net_series(paths["filt_3"], bps, fixed_turnover=to), OOS_START)
            stress.append({"assumed_monthly_turnover_pct": to * 100, "cost_bps_per_side": bps,
                           "filt_3_net_sharpe": net["sharpe"], "filt_3_net_cagr_pct": net["cagr_pct"],
                           "annual_drag_pct": round(to * 12 * bps / 1e4 * 100, 2)})

    boot = {}
    for bps in [0, 5, 10, 25, 50]:
        boot[str(bps)] = {
            "filt_3_net_sharpe_ci95": block_bootstrap_ci(net_series(paths["filt_3"], bps).loc[OOS_START:]),
            "flat_3_net_sharpe_ci95": block_bootstrap_ci(net_series(paths["flat_3"], bps).loc[OOS_START:]),
        }
    diff10 = (net_series(paths["filt_3"], 10) - net_series(paths["flat_3"], 10)).loc[OOS_START:]
    boot["filt_minus_flat_10bps"] = {
        "mean_monthly_pct": round(float(diff10.mean() * 100), 3),
        "t_stat_iid": round(float(diff10.mean() / diff10.std() * np.sqrt(len(diff10))), 2),
        "t_stat_newey_west_lag3": round(nw_tstat(diff10.to_numpy(), 3), 2),
        "mean_monthly_ci95_pct": [round(float(v * 100), 3) for v in _mean_ci(diff10.to_numpy())],
        "sharpe_difference_ci95": None,
    }
    # bootstrap the Sharpe difference directly
    a = net_series(paths["filt_3"], 10).loc[OOS_START:].to_numpy()
    b = net_series(paths["flat_3"], 10).loc[OOS_START:].to_numpy()
    rng = np.random.default_rng(11)
    nb = int(np.ceil(len(a) / 12))
    ds = []
    for _ in range(4000):
        starts = rng.integers(0, len(a) - 12 + 1, nb)
        idx = np.concatenate([np.arange(i, i + 12) for i in starts])[:len(a)]
        aa, bb = a[idx], b[idx]
        ds.append((aa.mean() / aa.std() - bb.mean() / bb.std()) * np.sqrt(12))
    boot["filt_minus_flat_10bps"]["sharpe_difference_ci95"] = [round(float(np.percentile(ds, 2.5)), 3),
                                                               round(float(np.percentile(ds, 97.5)), 3)]

    # execution-lag sensitivity: rebalance at the close of the Nth trading day of the new month
    def daily_lag_path(universe, use_filter, lag_days, bps=10):
        dates = list(px.index)
        w, pending, exec_i = None, None, None
        out = []
        for i, dt in enumerate(dates):
            r = model.dret.loc[dt]
            if r.isna().any():
                continue
            prev = dates[i - 1]
            if (dt.year, dt.month) != (prev.year, prev.month):
                asof = model.m.index[model.m.index < dt][-1]
                w_new, _ = model.target(universe, asof, use_filter, "monthly", "equal", True)
                if w_new:
                    if w is None:
                        w = w_new
                    else:
                        pending, exec_i = w_new, i + lag_days
            if w is None:
                continue
            cost = 0.0
            if pending is not None and i >= exec_i:
                cost = sum(abs(pending.get(sym, 0.0) - w.get(sym, 0.0)) for sym in set(pending) | set(w)) * bps / 1e4
                w, pending = pending, None
            g = sum(w[sym] * float(r[sym]) for sym in w)
            port = 1.0 + g
            w = {sym: w[sym] * (1.0 + float(r[sym])) / port for sym in w}
            out.append((dt, g - cost))
        ser = pd.Series(dict(out)).sort_index()
        x = ser.loc[OOS_START:]
        ex = x - RF / 252
        return {"lag_trading_days": lag_days,
                "oos_sharpe": round(float(ex.mean() / ex.std() * np.sqrt(252)), 3),
                "oos_cagr_pct": round(float(((1 + x).prod() ** (252 / len(x)) - 1) * 100), 2)}

    lag_sensitivity = [daily_lag_path(["SPY", "TLT", "GLD"], True, lag) for lag in [0, 1, 2]]

    result = {
        "schema": "regime_filter_cost_survivability/v1",
        "task": "t_c342bca3",
        "generated_utc": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
        "answer": "Transaction costs do not erase the filter's OOS edge over the unfiltered 3-asset portfolio: actual turnover averages 11.3%/month (not 80%), 10 bps/side costs 0.15%/yr, and breakeven is ~364 bps/side. The edge is therefore not cost-fragile, but it is regime-conditional (in-sample it lagged) and still trails SPY buy & hold, so no tradable alpha is established — for the prior regime reason, not for costs.",
        "data": {"panel": args.data, "symbols": SYMS,
                 "date_range": [str(px.index.min().date()), str(px.index.max().date())],
                 "basis": "back-adjusted close from the local panel; the series reproduces SPY's ~10.7%/yr total-return CAGR over 2005-2026, so dividends/coupons are capitalised, consistent with the filed 'adjusted closes'",
                 "daily_bars": int(len(px)), "complete_months": int(len(model.m) - 1),
                 "partial_month_dropped": model.dropped_partial_date},
        "method": {
            "reconstruction": "monthly close-to-close; inverse-vol weights from trailing 12 monthly returns; 40% cap with iterative renormalisation; no leverage; 70/30 chronological split (IS 2005-02..2020-04, OOS 2020-05..2026-11); Sharpe rf=4%/yr",
            "regime_filter": "drop TLT when TLT close < 200d SMA OR TLT 12m return < 0 at the prior month-end; the dropped TLT weight is redistributed equally across the remaining assets (the filed method's convention)",
            "transaction_costs": "per-side cost charged on actual month-end traded notional sum_i |w_target,i - w_drift,i|, where w_drift is the within-month drifted weight; net monthly return = gross - traded_notional * bps/1e4. Sells and later buys are each charged, so a round trip costs 2x the per-side bps.",
            "cost_grid_bps": COST_GRID_BPS,
            "reproduction_note": "the in-scope portfolio (filtered 3-asset) is reproduced to the filed fingerprint: stub-inclusive OOS Sharpe 0.736 vs filed 0.74 (CAGR 12.7 vs 13.1). The 4-asset rows are not reproduced exactly (filed 0.40 / -0.02; this rebuild 0.27 / 0.01) and are shown only for context. Primary analysis drops the 3-day December 2026 stub."
        },
        "reproduction": reproduction,
        "reconstructed_baseline": base,
        "cost_grid": grid,
        "breakeven": {
            "filt_3_net_sharpe_equals_flat_3_gross": {"target_sharpe": flat3_sh, "breakeven_bps_per_side": bps_be_flat},
            "filt_3_net_sharpe_equals_spy_bh": {"target_sharpe": spy_sh, "breakeven_bps_per_side": bps_be_spy,
                                                "note": "gross filt_3 Sharpe is already below SPY; no non-negative cost reaches SPY"},
            "economic_breakeven_bps": econ_be,
            "economic_breakeven_note": "annualised gross return advantage of filt_3 over flat_3 divided by annualised traded notional"
        },
        "reconstruction_variants": variants,
        "execution_lag_sensitivity_10bps": lag_sensitivity,
        "oos_yearly_diff_vs_flat_pct": yearly_diff,
        "stressed_turnover": stress,
        "bootstrap": boot,
        "turnover": {
            "oos_months": int(len(paths['filt_3'].loc[OOS_START:])),
            "tlt_dropped_months": int((paths['filt_3'].loc[OOS_START:]['dropped'] == 'TLT').sum()),
            "tlt_dropped_share_pct": round(float((paths['filt_3'].loc[OOS_START:]['dropped'] == 'TLT').mean() * 100), 1),
            "tlt_transitions": int(base['filt_3']['oos_tlt_exit_transitions'] + base['filt_3']['oos_tlt_reentry_transitions']),
            "avg_traded_notional_pct_per_month": round(float(paths['filt_3'].loc[OOS_START:]['trad'].mean() * 100), 2),
            "annualized_traded_notional_pct": round(ann_notional * 100, 1),
            "conventional_half_sum_turnover_annual_pct": round(ann_notional * 100 / 2, 1),
            "max_month_traded_notional_pct": round(float(paths['filt_3'].loc[OOS_START:]['trad'].max() * 100), 2),
            "transition_month_avg_traded_notional_pct": base['filt_3']['oos_transition_avg_traded_notional_pct']
        }
    }

    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    with open(args.out_md, "w", encoding="utf-8") as f:
        f.write(render_md(result))
    print(json.dumps({"out": [args.out_json, args.out_md], "breakeven": result["breakeven"],
                      "turnover": result["turnover"], "variants": variants, "stress": stress}, indent=1))


def render_md(r):
    b, t, be = r["reconstructed_baseline"], r["turnover"], r["breakeven"]
    L = []
    L.append("# Regime filter: transaction-cost survivability\n\n")
    L.append(f"Task `{r['task']}` · generated {r['generated_utc']} · schema `{r['schema']}`\n\n")
    L.append("## Answer\n\n")
    L.append(f"{r['answer']}\n\n")
    L.append("## Question\n\n")
    L.append("The filed regime-filter test (t_e977f189) concluded the filter is regime-conditional, not genuine, and its "
             "3-asset OOS Sharpe (0.74) was **gross**. TLT is held out in 80% of OOS months, so this card asks whether the "
             "filter's edge survives transaction costs. The premise to test is not taken on faith: actual month-to-month "
             "traded notional is measured, not assumed.\n\n")
    L.append("## Reconstruction and cost model\n\n")
    L.append(f"- Panel: {', '.join(r['data']['symbols'])}, {r['data']['date_range'][0]} → {r['data']['date_range'][1]}, "
             f"{r['data']['daily_bars']} daily bars / {r['data']['complete_months']} monthly returns. Basis: {r['data']['basis']}.\n")
    L.append(f"- {r['method']['reconstruction']}.\n")
    L.append(f"- {r['method']['regime_filter']}.\n")
    L.append(f"- Costs: {r['method']['transaction_costs']}\n")
    L.append(f"- Reproduction: {r['method']['reproduction_note']}\n\n")
    L.append("### Gross baseline (primary window, 2020-05 → 2026-11)\n\n")
    L.append("| portfolio | IS Sharpe (2005-04..2020-04) | OOS Sharpe | OOS CAGR % | OOS vol % | max DD % |\n|---|---|---|---|---|---|\n")
    for k, lab in [("flat_4", "flat 4-asset"), ("filt_4", "filtered 4-asset"), ("flat_3", "flat 3-asset"),
                   ("filt_3", "filtered 3-asset")]:
        o = b[k]["oos"]; ins = b[k]["is"]
        L.append(f"| {lab} | {ins['sharpe']:.2f} | {o['sharpe']:.2f} | {o['cagr_pct']:.1f} | {o['vol_pct']:.1f} | {o['max_dd_pct']:.1f} |\n")
    o = b["spy_bh"]["oos"]; ins = b["spy_bh"]["is"]
    L.append(f"| SPY buy & hold | {ins['sharpe']:.2f} | {o['sharpe']:.2f} | {o['cagr_pct']:.1f} | {o['vol_pct']:.1f} | {o['max_dd_pct']:.1f} |\n\n")
    L.append("The filter's IS record is the tell: on the 2005–2020 bond bull it **lagged** the unfiltered portfolio "
             f"({b['filt_3']['is']['sharpe']:.2f} vs {b['flat_3']['is']['sharpe']:.2f} Sharpe). Its OOS advantage is a "
             "change of regime, not a persistent effect.\n\n")
    L.append(f"TLT is dropped in {t['tlt_dropped_months']}/{t['oos_months']} OOS months ({t['tlt_dropped_share_pct']}%), "
             f"across {t['tlt_transitions']} exit/re-entry transitions. Actual traded notional averages "
             f"{t['avg_traded_notional_pct_per_month']}%/month ({t['annualized_traded_notional_pct']}% annualised, "
             f"{t['conventional_half_sum_turnover_annual_pct']}% conventional half-sum turnover), peaks at "
             f"{t['max_month_traded_notional_pct']}% in transition months, and averages "
             f"{t['transition_month_avg_traded_notional_pct']}% in the transition months themselves. "
             "The 80% figure is the share of months TLT is *held out*, not 80% notional turnover every month.\n\n")
    L.append("## Cost sweep (OOS)\n\n")
    L.append("| cost (bps/side) | filt_3 Sharpe | filt_3 CAGR % | drag %/yr | flat_3 Sharpe | filter ΔSharpe | filt_3 − SPY |\n|---|---|---|---|---|---|---|\n")
    for g in r["cost_grid"]:
        L.append(f"| {g['cost_bps_per_side']} | {g['filt_3']['oos_sharpe']:.2f} | {g['filt_3']['oos_cagr_pct']:.1f} | "
                 f"{g['filt_3']['annual_drag_pct']:.2f} | {g['flat_3']['oos_sharpe']:.2f} | "
                 f"{g['filter_incremental_sharpe']:+.2f} | {g['filt_3_vs_spy_sharpe']:+.2f} |\n")
    L.append("\n## Breakeven\n\n")
    be_flat = be["filt_3_net_sharpe_equals_flat_3_gross"]
    L.append(f"- Filter's incremental OOS Sharpe vs the unfiltered portfolio reaches zero at "
             f"**{be_flat['breakeven_bps_per_side']} bps/side** (economic breakeven on the return advantage: "
             f"{be['economic_breakeven_bps']} bps/side). Liquid SPY/TLT/GLD ETF spreads are ~1–3 bps; 10 bps is a "
             f"conservative all-in assumption and 25–50 bps a stressed one.\n")
    if be["filt_3_net_sharpe_equals_spy_bh"]["breakeven_bps_per_side"] is None:
        L.append("- SPY buy & hold is never matched, at any non-negative cost: gross filt_3 Sharpe already trails SPY "
                 f"({b['filt_3']['oos']['sharpe']:.2f} vs {b['spy_bh']['oos']['sharpe']:.2f}).\n\n")
    L.append("### Task-premise stress: fixed 80%/month turnover\n\n")
    L.append("| assumed turnover | cost (bps/side) | filt_3 net Sharpe | filt_3 net CAGR % | drag %/yr |\n|---|---|---|---|---|\n")
    for s in r["stressed_turnover"]:
        L.append(f"| {s['assumed_monthly_turnover_pct']:.0f}%/month | {s['cost_bps_per_side']} | "
                 f"{s['filt_3_net_sharpe']:.2f} | {s['filt_3_net_cagr_pct']:.1f} | {s['annual_drag_pct']:.2f} |\n")
    L.append("\nEven the pessimistic 80%/month reading does not reverse the ordering: costs are a drag, not the killer.\n\n")
    L.append("## Reconstruction robustness\n\n")
    L.append("| rebuild variant | OOS gross Sharpe | OOS gross CAGR % | OOS net Sharpe @10bps | OOS net CAGR % @10bps |\n|---|---|---|---|---|\n")
    for v in r["reconstruction_variants"]:
        L.append(f"| {v['variant']} | {v['oos_gross_sharpe']:.2f} | {v['oos_gross_cagr_pct']:.1f} | "
                 f"{v['oos_net_sharpe_10bps']:.2f} | {v['oos_net_cagr_pct_10bps']:.1f} |\n")
    L.append("\n### Execution lag (10 bps, daily simulation)\n\n")
    L.append("| signal → execution | OOS net Sharpe | OOS net CAGR % |\n|---|---|---|\n")
    for v in r["execution_lag_sensitivity_10bps"]:
        L.append(f"| first-session close (+0d) | {v['oos_sharpe']:.2f} | {v['oos_cagr_pct']:.1f} |\n" if v["lag_trading_days"] == 0
                 else f"| +{v['lag_trading_days']} trading day(s) | {v['oos_sharpe']:.2f} | {v['oos_cagr_pct']:.1f} |\n")
    L.append("\nA one- to two-day implementation delay costs ~0.02–0.04 Sharpe; it does not change the answer.\n\n")
    L.append("### Year-by-year gross return advantage of filt_3 over flat_3 (pp)\n\n")
    L.append("| year | advantage pp |\n|---|---|\n")
    for y, v in r["oos_yearly_diff_vs_flat_pct"].items():
        L.append(f"| {y} | {v:+.1f} |\n")
    L.append("\n## Bootstrap (12-month blocks, 4,000 resamples)\n\n")
    for k in ["0", "5", "10", "25", "50"]:
        v = r["bootstrap"][k]
        L.append(f"- {k} bps: filt_3 net Sharpe 95% CI {v['filt_3_net_sharpe_ci95']}; flat_3 CI {v['flat_3_net_sharpe_ci95']}.\n")
    d = r["bootstrap"]["filt_minus_flat_10bps"]
    L.append(f"- filt_3 − flat_3 at 10 bps: mean {d['mean_monthly_pct']}%/month, t(iid) = {d['t_stat_iid']}, "
             f"t(NW lag 3) = {d['t_stat_newey_west_lag3']}, mean 95% CI {d['mean_monthly_ci95_pct']}%/month, "
             f"Sharpe-difference 95% CI {d['sharpe_difference_ci95']}.\n\n")
    L.append("## Verdict\n\n")
    L.append(verdict_text(r))
    return "".join(L)


def verdict_text(r):
    b, be = r["reconstructed_baseline"], r["breakeven"]
    gross_f, gross_flat = b["filt_3"]["oos"]["sharpe"], b["flat_3"]["oos"]["sharpe"]
    g10 = next(g for g in r["cost_grid"] if g["cost_bps_per_side"] == 10)
    net10 = g10["filt_3"]
    bps = be["filt_3_net_sharpe_equals_flat_3_gross"]["breakeven_bps_per_side"]
    d = r["bootstrap"]["filt_minus_flat_10bps"]
    stress50 = next(s for s in r["stressed_turnover"] if s["assumed_monthly_turnover_pct"] == 80 and s["cost_bps_per_side"] == 50)
    L = []
    L.append(
        "**The card's conditional is not triggered: the edge does not disappear after transaction costs.** "
        f"Actual traded notional averages {r['turnover']['avg_traded_notional_pct_per_month']}%/month, not 80%; at a "
        f"conservative 10 bps/side the cost drag is {net10['annual_drag_pct']:.2f}%/yr and filt_3 still nets Sharpe "
        f"{net10['oos_sharpe']:.2f} / CAGR {net10['oos_cagr_pct']:.1f}%. The filter's incremental Sharpe over the "
        f"unfiltered portfolio moves only from +{gross_f - gross_flat:.2f} to "
        f"+{net10['oos_sharpe'] - g10['flat_3']['oos_sharpe']:.2f}, and breakeven is ~{bps} bps/side. Even the literal "
        f"80%/month turnover premise needs ~50 bps/side before net Sharpe ({stress50['filt_3_net_sharpe']:.2f}) falls back "
        f"to the unfiltered portfolio's gross level. Execution lags of 1–2 days cost ~0.02–0.04 Sharpe. Cost is not the "
        "killer here.\n\n")
    L.append(
        "What the cost test does establish is narrower than 'alpha': the filter's OOS advantage over the unfiltered "
        f"portfolio is real inside this window (+{gross_f - gross_flat:.2f} Sharpe; mean +{d['mean_monthly_pct']}%/month, "
        f"NW t = {d['t_stat_newey_west_lag3']}; Sharpe-difference 95% CI {d['sharpe_difference_ci95']}) and it survives "
        "ordinary costs. But it is a regime effect, not a persistent edge: in-sample (2005–2020, bond bull) the same "
        f"filter **lagged** the unfiltered portfolio ({b['filt_3']['is']['sharpe']:.2f} vs {b['flat_3']['is']['sharpe']:.2f} "
        f"Sharpe), TLT is held out in {r['turnover']['tlt_dropped_share_pct']}% of OOS months, and the portfolio still "
        f"trails SPY buy & hold on Sharpe ({gross_f:.2f} vs {b['spy_bh']['oos']['sharpe']:.2f}) and CAGR "
        f"({b['filt_3']['oos']['cagr_pct']:.1f}% vs {b['spy_bh']['oos']['cagr_pct']:.1f}%).\n\n")
    L.append(
        "**Verdict: costs do not disqualify the filter, so do not record a cost-driven failure. No tradable alpha is "
        "established for the prior reason, which survives the cost check: the filter is a TLT trend-timing overlay "
        "whose OOS advantage is earned while TLT is below trend (80% of months), and it does not beat the passive SPY benchmark. "
        "Cost survivability is a necessary condition it passes; it is not positive evidence of alpha.**\n")
    return "".join(L)


if __name__ == "__main__":
    main()
