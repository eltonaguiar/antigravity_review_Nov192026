#!/usr/bin/env python3
"""Cross-class books: does combining the seven sleeves beat equal-weighting them?

The external critics' third point was that every test compared one class against its own
buy-and-hold, and that the free lunch is combining uncorrelated sleeves. The leverage frontier
already measured an equal-weight book and found no dominance. This tests the two standard fixes:

  A. EQUAL-WEIGHT   each class gets 1/7. What the leverage frontier used.
  B. INVERSE-VOL    each class gets weight proportional to 1/trailing 60d volatility, rebalanced
                    monthly, capped so no class exceeds 40%. The classic "risk parity" answer.
  C. INVERSE-VOL WITHIN CLASS TOO  B, but each class sleeve is the volatility-sized version from
                    the frontier (cap 1.5, target 0.20) instead of buy-and-hold.

Benchmark is equal-weight buy-and-hold of all seven classes. Dominance criterion unchanged:
higher CAGR AND smaller max drawdown. Costs are charged inside each sleeve; the cross-class
rebalance itself is charged at 5bps per unit of weight changed, which is deliberately punitive.

Missing-bar / calendar policy (2026-12-14 correction)
----------------------------------------------------
An absent bar is a closed market or a missed print, never a liquidation. The enforced policy is
HOLD_THROUGH_ABSENCE:

  * a class with no bar on date t keeps its position - weights are NOT redistributed - and is
    marked at its last price, so its return that day is 0;
  * the books and the benchmark use the same rule, so on every date they are the same bet;
  * the weights actually held therefore ARE the nominal weights, and MAX_CLASS_W is checked
    against the weights actually held, not against a nominal row that is later rescaled;
  * the book is evaluated only from the first date on which every sleeve has an observation, so
    a sleeve that did not exist yet is never handed capital.

The previous version renormalised each row over the classes that had a bar. Against the
H.mean(axis=1) benchmark that read a crypto-only Saturday as "100% crypto", and to match it a
book had to sell every closed sleeve and buy more crypto at a price no closed market can print.
It also made the single printing class' effective weight 100%, silently far above the advertised
40% cap, and because costs were charged on the nominal weight change only, those daily
reallocations were free.

RENORMALIZE_PRESENT keeps the old behaviour for cross-checking only. It is labelled
NON_TRADABLE: it is an analytic normalisation, not a portfolio anyone could have held, and no
reported book uses it.

Usage: python tools/class_risk_parity.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (COST_BPS_RT, FEATURES, IS_END, OOS_START, frame,
                                        ols_fit, ols_pred, perf, universes)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "class_risk_parity.json")

REBAL_COST = 5.0 / 1e4
MAX_CLASS_W = 0.40
VOL_LOOKBACK = 60

HOLD_THROUGH_ABSENCE = "hold_through_absence"
RENORMALIZE_PRESENT = "renormalize_present"
MISSING_POLICY = HOLD_THROUGH_ABSENCE
NON_TRADABLE = {RENORMALIZE_PRESENT: "analytic normalisation only: assumes a free daily "
                                     "reallocation out of closed markets"}


def cap_weights_row(w, cap=MAX_CLASS_W, tol=1e-12, max_iter=200):
    """Return (weights, feasible) with every weight <= cap and the row summing to 1.

    The published method clipped at ``cap`` and then divided by the row sum, which
    rescales the clipped weights straight back above the cap: the constraint the docstring
    advertises was never enforced. This redistributes the clipped excess across the
    weights that are still below the cap (water-filling) until none exceeds it.

    ``feasible`` is False when ``cap * n_available < 1``: no allocation of n positive
    weights can both sum to 1 and respect the cap. That case falls back to equal weight,
    the allocation closest to the cap, and says so instead of silently violating it.
    """
    w = np.asarray(w, dtype=float)
    mask = np.isfinite(w) & (w > 0)
    n = int(mask.sum())
    out = np.zeros_like(w)
    if n == 0:
        return out, True
    if cap * n < 1.0 - tol:
        out[mask] = 1.0 / n
        return out, False
    v = w[mask]
    v = v / v.sum()
    for _ in range(max_iter):
        over = v > cap + tol
        if not over.any():
            break
        excess = float((v[over] - cap).sum())
        v[over] = cap
        free = ~over
        if not free.any():
            break
        v[free] += excess * (v[free] / v[free].sum())
    v = np.minimum(v, cap)
    v = v / v.sum()
    out[mask] = v
    return out, True


def _label(x):
    """Index label as text, without assuming it is a timestamp."""
    try:
        return str(x.date())
    except AttributeError:
        return str(x)


def cap_weights(df, cap=MAX_CLASS_W):
    """Row-wise :func:`cap_weights_row`; NaN rows stay NaN so the caller can fill them.

    Feasibility is recorded on ``attrs`` so a caller cannot enforce the cap and then lose
    the fact that on some rows it could not be met. ``book_returns`` re-checks the cap on
    the weights actually held, which is the property that matters.
    """
    if df.empty:
        return df
    rows, flags, npos, nbad = [], [], [], None
    for _, row in df.iterrows():
        vals = row.to_numpy(dtype=float)
        if not np.isfinite(vals).any():
            rows.append(vals)
            flags.append(True)
            npos.append(0)
            continue
        fixed, feasible = cap_weights_row(vals, cap)
        rows.append(fixed)
        flags.append(feasible)
        n = int(np.isfinite(vals).sum())
        npos.append(n)
        if not feasible and nbad is None:
            nbad = n
    out = pd.DataFrame(rows, index=df.index, columns=df.columns)
    bad = [d for d, f in zip(out.index, flags) if not f]
    out.attrs["cap"] = float(cap)
    out.attrs["cap_feasible"] = bool(all(flags))
    out.attrs["cap_infeasible_rows"] = len(bad)
    out.attrs["cap_infeasible_first"] = _label(bad[0]) if bad else None
    out.attrs["min_classes_per_row"] = int(min(npos)) if npos else 0
    out.attrs["cap_infeasible_classes"] = nbad
    return out


def class_series(cls, syms, cap, target, floor, rf_daily):
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    if not frames:
        return None
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4
    cols = {}
    for sym, f in frames:
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        w = np.clip(np.maximum(floor, target / pv), floor, cap)
        r = f["ret_next"].to_numpy(float)
        oos = np.asarray(f.index >= OOS_START)
        w = np.where(oos, w, 0.0)
        r = np.where(oos, r, 0.0)
        prev, out = 0.0, np.zeros(len(f))
        for i in range(len(f)):
            wi = w[i]
            carry = (1 - wi) * rf_daily if wi < 1 else -(wi - 1) * (rf_daily + 0.01 / 252)
            out[i] = wi * r[i] - abs(wi - prev) * cost + carry
            prev = wi
        cols[sym] = pd.Series(out, index=f.index)
    df = pd.DataFrame(cols)
    return df.loc[df.index >= OOS_START].mean(axis=1)


def inv_vol_weights(R):
    vol = R.rolling(VOL_LOOKBACK, min_periods=20).std()
    w = (1.0 / vol.replace(0, np.nan))
    w = w.div(w.sum(axis=1), axis=0)
    capped = cap_weights(w, MAX_CLASS_W)
    diag = dict(capped.attrs)
    w = capped.fillna(0.0)
    # monthly rebalance, forward-filled
    w = w.resample("ME").last().reindex(R.index, method="ffill").shift(1).fillna(0.0)
    w.attrs.update(diag)
    return w


def book_returns(wmat, R, rebal_cost=REBAL_COST, policy=MISSING_POLICY):
    """Net daily return of a weight matrix on a return panel, under one exposure rule.

    ``wmat`` are nominal portfolio weights; ``R`` the per-class returns with NaN where a
    class has no bar. Under the enforced ``HOLD_THROUGH_ABSENCE`` policy an absent bar means
    the position is held and marked at its last price: the return is 0 and the weight is not
    redistributed, so the weights actually held equal the nominal weights and the cap holds
    on them. ``RENORMALIZE_PRESENT`` is the old daily renormalisation, kept for cross-checks
    only and labelled NON_TRADABLE.

    Costs are charged on the change in the weights actually held, so any modelled
    reallocation is paid for - including the daily ones the old policy assumed for free.

    Returns net, gross, turnover, cost, live exposure and the weights actually used.
    """
    if policy not in (HOLD_THROUGH_ABSENCE, RENORMALIZE_PRESENT):
        raise ValueError("unknown missing-bar policy: %r" % (policy,))
    w = wmat.reindex(index=R.index, columns=R.columns).fillna(0.0)
    present = R.notna().astype(float)
    Rz = R.fillna(0.0)
    if policy == HOLD_THROUGH_ABSENCE:
        eff = w.copy()
    else:
        raw = w * present
        denom = raw.sum(axis=1)
        eff = raw.div(denom.where(denom > 0.0), axis=0).fillna(0.0)
    gross = (eff * Rz).sum(axis=1)
    turn = eff.diff().abs().sum(axis=1).fillna(0.0)
    cost = turn * rebal_cost
    return {"net": gross - cost, "gross": gross, "turnover": turn, "cost": cost,
            "exposure": (w * present).sum(axis=1), "weights": eff, "policy": policy}


def eval_window(R, warmup=0):
    """Trim a panel to the first date on which every sleeve is usable.

    ``warmup`` is the number of observations a sleeve needs before it can carry weight (the
    volatility estimate). Without it the first rows had one or two sleeves weighted, so a
    single sleeve was 100% of the book and the 40% cap was genuinely infeasible - an artefact
    of the warm-up, not a property of the book.
    """
    first, need = {}, {}
    start = None
    for c in R.columns:
        s = R[c].dropna()
        if s.empty:
            raise SystemExit("sleeve %r has no observations; cannot form a book" % (c,))
        first[c] = s.index[0]
        d = s.index[min(max(int(warmup), 0), len(s) - 1)]
        need[c] = d
        if start is None or d > start:
            start = d
    return R.loc[R.index >= start], start, {k: str(v.date()) for k, v in sorted(first.items())}


def cap_report(wmat, cap=MAX_CLASS_W, tol=1e-9):
    """The cap check that counts: measured on the weights actually held, in the eval window."""
    live = wmat[wmat.sum(axis=1) > 0.0] if len(wmat) else wmat
    if not len(live):
        return {"rows": 0, "max_weight": 0.0, "rows_over_cap": 0, "min_classes": 0,
                "feasible": True}
    mx = float(live.to_numpy().max())
    over = live[(live > cap + tol).any(axis=1)]
    return {"rows": int(len(live)), "max_weight": round(mx, 6),
            "rows_over_cap": int(len(over)),
            "min_classes": int((live > 0.0).sum(axis=1).min()),
            "feasible": bool(len(over) == 0)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--rf", type=float, default=0.04)
    a = ap.parse_args(argv)
    rf_daily = a.rf / 252

    hold, sized = {}, {}
    for cls, syms in universes().items():
        h = class_series(cls, syms, 1.0, 0.0, 1.0, rf_daily)
        s = class_series(cls, syms, 1.5, 0.20, 0.0, rf_daily)
        if h is None:
            continue
        hold[cls] = h
        if s is not None:
            sized[cls] = s
    F_H = pd.DataFrame(hold).dropna(how="all")
    F_S = pd.DataFrame(sized).dropna(how="all")
    # weights are estimated on the FULL history (the volatility needs 20 observations), and
    # only the evaluation is trimmed to the date every sleeve is usable
    H, start, first_obs = eval_window(F_H, VOL_LOOKBACK)
    S, start_s, _ = eval_window(F_S, VOL_LOOKBACK)
    ih = inv_vol_weights(F_H)
    isz = inv_vol_weights(F_S)

    out = {"prove_window": OOS_START + "..", "rebalance_cost_bps": 5.0,
           "max_class_weight": MAX_CLASS_W, "vol_lookback_days": VOL_LOOKBACK,
           "missing_bar_policy": MISSING_POLICY,
           "non_tradable_modes": dict(NON_TRADABLE),
           "eval_start": str(start.date()), "eval_bars": int(len(H)),
           "eval_start_sized": str(start_s.date()),
           "eval_warmup_days": VOL_LOOKBACK,
           "sleeve_first_obs": first_obs,
           "criterion": "dominates = CAGR > hold AND max drawdown > hold", "books": {}}

    eq = H.fillna(0.0).mean(axis=1)      # same hold rule as the books
    b = perf(eq)

    def book(name, wmat, R):
        res = book_returns(wmat, R)
        st = perf(res["net"])
        rep = cap_report(res["weights"])
        yrs = max(len(res["net"]) / 252.0, 1e-9)
        dom = (st["cagr_pct"] > (b["cagr_pct"] or 0) and st["max_dd_pct"] > (b["max_dd_pct"] or 0))
        out["books"][name] = {
            "stats": st,
            "dominates_equal_weight_hold": bool(dom),
            "avg_weight": round(float(wmat.mean().mean()), 4),
            "max_effective_weight": rep["max_weight"],
            "rows_over_cap": rep["rows_over_cap"],
            "cap_respected": rep["feasible"],
            "min_classes_with_weight": rep["min_classes"],
            "cap_rows": rep["rows"],
            "avg_live_exposure": round(float(res["exposure"].mean()), 4),
            "turnover_per_year": round(float(res["turnover"].sum() / yrs), 3),
            "cost_paid_pct": round(100.0 * float(res["cost"].sum()), 4),
        }
        print("%-24s CAGR %-7s DD %-7s sharpe %-6s maxW %-7s capOK=%-5s dominates=%s" % (
            name, st["cagr_pct"], st["max_dd_pct"], st["sharpe"], rep["max_weight"],
            rep["feasible"], bool(dom)))
        if not rep["feasible"]:
            print("   WARNING %s: %d of %d reported bars hold above the %.0f%% cap (max %.4f, "
                  "%d class(es) carrying weight)"
                  % (name, rep["rows_over_cap"], rep["rows"], 100 * MAX_CLASS_W,
                     rep["max_weight"], rep["min_classes"]))
        return st

    out["benchmark_equal_weight_hold"] = b
    print("%-24s CAGR %-7s DD %-7s sharpe %-6s" % ("equal-weight hold", b["cagr_pct"],
                                                   b["max_dd_pct"], b["sharpe"]))
    book("equal_weight_sized", pd.DataFrame(1.0 / len(S.columns), index=S.index, columns=S.columns), S)
    book("inverse_vol_hold", ih, H)
    book("inverse_vol_sized", isz, S)

    if a.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
        print("wrote", OUT)
    return out


if __name__ == "__main__":
    main()
