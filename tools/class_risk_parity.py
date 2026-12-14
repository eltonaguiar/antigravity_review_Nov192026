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

Calendar and annualisation (2026-12-14 correction)
-------------------------------------------------
Every sleeve is reported on ONE shared calendar row per calendar day. The previous build used
each symbol's own ``ret_next`` (``r.shift(-1)``) and then unioned the sleeves, so on the same
row the equity sleeve's Friday cell was the whole Friday->Monday gap (3 calendar days) while
the crypto sleeve's Friday cell was Friday->Saturday (1 day). Summing those two cells as "the
Friday return" mixes a 3-day move with a 1-day move and books the equity weekend on the wrong
date; the Sharpe and the drawdown path are then of a series that never existed.

The fix is ``aligned_one_day``: prices are forward-filled onto the shared calendar, so an
absent bar is a held position whose return is 0 and the weight decided at t-1 earns exactly
the (t-1, t] return. The Friday->Monday gap lands on Monday, where it happened.

CAGR, Sharpe and turnover are annualised on ELAPSED CALENDAR TIME (``perf_cal``), not on 252
observations/year. The union calendar carries a row per crypto weekend (~366 rows/yr), so
dividing rows by 252 treats one year as 1.45 years: CAGR comes out low and Sharpe low by
sqrt(252/366) = 0.83x. Measured on a synthetic 365-row year, ``perf`` reported 61.86% where
the elapsed-time CAGR was 101.35%.

Execution, and what this is NOT (2026-12-14, second correction)
---------------------------------------------------------------
A target weight set on row t is now only a HOLDING from that class's next actual print
(``deferred_fill``). A month-end Saturday no longer puts an equity order in on a shut market,
and the 5bps is charged at the fill on the weight actually traded. Because the target is held
and the book is rebalanced back to it, the drift-correction trade is reported separately and
charged in ``stats_charging_drift_rebalance``; the headline ``stats`` charges only the target
changes. Neither figure is claimed to be an upper bound: the sign of that difference is not
asserted, only measured.

This is still an ANALYTIC comparison, not a portfolio anyone could have run. Closes only; a flat
bps charge with no slippage or impact model; an assumed risk-free rate with no financing source;
no borrow cost; prints treated as tradable at the close. The honest limit is the panel itself: a
close-only price series cannot tell a closed exchange from a missing print, so HOLD_THROUGH_
ABSENCE is an assumption about the data, not a fact about the market. Every output therefore
carries ``tradable: false`` with its reasons, and the dominance verdict is marked analytic.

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
                                        load, ols_fit, ols_pred, perf, universes)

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


CALENDAR_POLICY = "calendar_aligned_one_day_per_row"


def periods_per_year(index):
    """Rows per calendar year implied by the index actually used."""
    if index is None or len(index) < 2:
        return 365.25
    if not isinstance(index, pd.DatetimeIndex):
        return 252.0
    years = (index[-1] - index[0]).days / 365.25
    return float(len(index) / years) if years > 0 else 365.25


def aligned_one_day(price, calendar):
    """One price change per CALENDAR row for a single instrument.

    Reindexed with ffill, an absent bar is a HELD position with no new print: the price does
    not move, so that row's return is 0 and the row stays exactly one calendar day. NaN is
    kept only before the instrument's first print, so "does not exist yet" never reads as
    "held flat".
    """
    cal = pd.DatetimeIndex(calendar)
    px = price.reindex(cal, method="ffill")
    r = px.pct_change()
    fv = r.first_valid_index()
    if fv is None:
        return pd.Series(np.nan, index=cal)
    return r.loc[fv:].fillna(0.0).reindex(cal)


def calendar_aligned_returns(prices, calendar):
    """Per-class returns on one shared calendar, every row one calendar day.

    This is the fix for the Friday/Monday defect: on a union calendar the shipped
    ``ret_next`` gives an equity sleeve the whole Friday->Monday gap on its FRIDAY row while
    the crypto sleeve's Friday row carries only Friday->Saturday. Summing those two cells as
    one portfolio day mixes a 3-day move with a 1-day move and books the equity weekend on
    the wrong date. Aligning prices to the calendar puts the equity gap on Monday, where it
    happened, and leaves Friday at one day for every sleeve.
    """
    return pd.DataFrame({k: aligned_one_day(p, calendar) for k, p in prices.items()},
                        index=pd.DatetimeIndex(calendar))


def perf_cal(daily):
    """CAGR / max drawdown / Sharpe on ELAPSED CALENDAR TIME.

    ``perf`` annualises with 252 observations/year, which is right for a daily trading-bar
    panel and wrong here: the cross-class union calendar carries a row for every crypto
    weekend, so ~366 rows fit in a year. Treating 366 rows as 366/252 = 1.45 years
    understates CAGR, and Sharpe comes out sqrt(252/366) = 0.83x too low.
    """
    d = pd.Series(daily).dropna()
    if len(d) < 60:
        return {"sharpe": None, "cagr_pct": None, "max_dd_pct": None,
                "n_days": int(len(d)), "periods_per_year": None, "years": None}
    ppy = periods_per_year(d.index)
    years = max(len(d) / ppy, 1e-9)
    mu = float(d.mean()) * ppy
    sd = float(d.std())
    sharpe = mu / (sd * np.sqrt(ppy)) if sd > 0 else 0.0
    eq = (1.0 + d).cumprod()
    cagr = float(eq.iloc[-1] ** (1.0 / years) - 1.0) * 100.0
    dd = float((eq / eq.cummax() - 1.0).min()) * 100.0
    return {"sharpe": round(sharpe, 3), "cagr_pct": round(cagr, 2),
            "max_dd_pct": round(dd, 1), "n_days": int(len(d)),
            "periods_per_year": round(ppy, 2), "years": round(years, 3)}


def may_write(published_exists, write_flag, overwrite_flag):
    """--write must not silently replace a published artifact built from a panel we lack.

    docs/class_risk_parity.json was produced from a 162-symbol EDGE_DATA cache that is not in
    this repository. Running this tool with --write would publish numbers that are NOT a
    reproduction of it, so the overwrite has to be asked for explicitly.
    """
    return bool(write_flag and (not published_exists or overwrite_flag))


def write_artifact(out, path, write=True, overwrite=False):
    """--write must FAIL (non-zero) rather than print a refusal and exit 0.

    It also must not silently replace a published artifact built from a panel this repository
    does not contain. The shipped build printed the refusal and returned normally, so a caller
    or a CI step saw success and the artifact was left untouched with no failure recorded.
    """
    if not write:
        return False
    if not may_write(os.path.exists(path), write, overwrite):
        sys.stderr.write(
            "refusing to overwrite %s: its published numbers came from a 162-symbol EDGE_DATA "
            "cache this repo does not contain, so a write here would publish figures that are "
            "not a reproduction of it. Pass --overwrite-published if you really mean it.\n" % path)
        raise SystemExit(2)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print("wrote", path)
    return True


def drift_turnover(wmat, R):
    """Diagnostic only: the daily trade needed to hold target weights constant.

    The reported book is the analytic constant-weight one, which is rebalanced back to
    target every row for free. This measures what that free rebalance would have cost so the
    omission is quantified instead of hidden. It is NOT charged to net returns.
    """
    w = wmat.reindex(index=R.index, columns=R.columns).fillna(0.0)
    r_prev = R.fillna(0.0).shift(1).fillna(0.0)
    port_prev = (w * r_prev).sum(axis=1)
    drifted = (w * (1.0 + r_prev)).div((1.0 + port_prev).replace(0.0, np.nan), axis=0)
    return (w - drifted.fillna(w)).abs().sum(axis=1)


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


def sleeve_returns(w_decided, price_ret, oos, cost, rf_daily, ppy=365.25):
    """One sleeve's net return per calendar row, NaN until the position is ELIGIBLE.

    ``w_decided`` is the weight the model chose, laid on the shared calendar, and it is NaN
    before the symbol's first usable model row. The shipped version filled that NaN with 0 and
    then applied the risk-free carry to it, so a symbol that had not been modelled yet - or had
    not listed yet - still produced a plain cash return every single day. A number, not a NaN.
    ``eval_window`` takes its start from the first non-NaN cell of each class, so an unavailable
    sleeve was counted as available and the evaluation window could open years before the sleeve
    existed, against a "cash" sleeve that was never a position.

    Nothing is produced here until the position can actually be held: a weight must exist at
    t-1 and the date must be inside the out-of-sample window. A held position with no new print
    (a closed market) still returns 0 - that is a position, not an absence - and the weight is
    not redistributed.
    """
    idx = w_decided.index
    oos = pd.Series(np.asarray(oos, dtype=bool), index=idx)
    live = w_decided.notna() & oos                      # a weight could be decided that day
    eligible = live.shift(1).fillna(False).astype(bool)  # ... and is held from the next row
    w = w_decided.where(live, 0.0).shift(1).where(eligible).fillna(0.0)
    prev = w.shift(1).fillna(0.0)
    carry = np.where(w < 1.0, (1.0 - w) * rf_daily, -(w - 1.0) * (rf_daily + 0.01 / ppy))
    out = w * price_ret - (w - prev).abs() * cost + carry
    return pd.Series(out, index=idx).where(eligible)


def class_series(cls, syms, cap, target, floor, rf_daily, calendar=None, ppy=365.25,
                 want_open=False):
    """One sleeve, expressed as ONE return per calendar row (and optionally its open mask).

    The sleeve weight is still decided on the symbol's own bars (the volatility model needs its
    own history). The RETURN is measured on the shared calendar, from the position's last
    printed price to the next row's, and the weight decided at t-1 earns the (t-1, t] return.
    That is what stops a Friday row carrying three days of equity while the crypto sleeve on the
    same row carries one day. ``want_open`` also returns, per class, whether ANY constituent
    actually printed on that row - the mask ``deferred_fill`` needs to place orders.
    """
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    if not frames:
        return None
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    cost = COST_BPS_RT.get(cls, 10.0) / 1e4
    cal = pd.DatetimeIndex(calendar) if calendar is not None else None
    cols, opens = {}, {}
    for sym, f in frames:
        pv = np.exp(ols_pred(model, f[FEATURES].to_numpy(float)))
        wraw = pd.Series(np.clip(np.maximum(floor, target / pv), floor, cap), index=f.index)
        if cal is None:                        # legacy: the symbol's own bars, own ret_next
            idx = f.index
            oos = idx >= pd.Timestamp(OOS_START)
            cols[sym] = sleeve_returns(wraw, f["ret_next"].astype(float), oos, cost,
                                       rf_daily, ppy)
            opens[sym] = pd.Series(True, index=idx)
        else:                                  # calendar-aligned: one calendar day per row
            idx = cal
            px = load(sym)["Close"]
            oos = idx >= pd.Timestamp(OOS_START)
            cols[sym] = sleeve_returns(wraw.reindex(cal, method="ffill"),
                                       aligned_one_day(px, cal), oos, cost, rf_daily, ppy)
            opens[sym] = pd.Series(px.reindex(cal).notna().to_numpy(), index=idx)
    df = pd.DataFrame(cols)
    ret = df.loc[df.index >= pd.Timestamp(OOS_START)].mean(axis=1)
    if not want_open:
        return ret
    op = pd.DataFrame(opens).any(axis=1).reindex(df.index)
    return ret, op.loc[op.index >= pd.Timestamp(OOS_START)]


def deferred_fill(target, open_mask=None):
    """Target weights become HOLDINGS only at each class's next OPEN row (causal execution).

    The shipped build changed the weight on the union-calendar row and charged the trade there,
    whatever that row was for the sleeve: a month-end Saturday put an equity order in on a day
    the equity market was shut, and charged it. Here a target set on row t takes effect at the
    first row >= t on which that class actually printed, and the cost is charged at that fill.

    Returns the weight ESTABLISHED at each row's close. ``book_returns`` then shifts it one row,
    so a weight established at t earns the (t, t+1] return and is never paid for a move it could
    not have owned.
    """
    idx = target.index
    n = len(idx)
    if n == 0:
        return target.copy()
    cols = {}
    for c in target.columns:
        tgt = target[c].to_numpy(float)
        if open_mask is not None and c in open_mask.columns:
            opens = open_mask[c].reindex(idx).fillna(False).to_numpy(bool)
        else:
            opens = np.ones(n, dtype=bool)
        filled = np.zeros(n)
        cur, pending, prev_t = 0.0, None, None
        for i in range(n):
            t = tgt[i]
            if not np.isfinite(t):
                t = cur
            if prev_t is None or t != prev_t:
                pending = t                      # a new instruction exists from row i
            prev_t = t
            if pending is not None and opens[i]:
                cur, pending = pending, None     # filled at this row's close
            filled[i] = cur
        cols[c] = filled
    return pd.DataFrame(cols, index=idx)


def inv_vol_weights(R):
    vol = R.rolling(VOL_LOOKBACK, min_periods=20).std()
    w = (1.0 / vol.replace(0, np.nan))
    w = w.div(w.sum(axis=1), axis=0)
    capped = cap_weights(w, MAX_CLASS_W)
    diag = dict(capped.attrs)
    w = capped.fillna(0.0)
    # month-end decision, forward-filled onto every row. The one-row decision lag and the
    # "only trade on a day this class actually opened" rule both live in deferred_fill(), so
    # this returns the TARGET series, not a holding series.
    w = w.resample("ME").last().reindex(R.index, method="ffill").fillna(0.0)
    w.attrs.update(diag)
    return w


def book_returns(wmat, R, rebal_cost=REBAL_COST, policy=MISSING_POLICY, open_mask=None):
    """Net daily return of a weight matrix on a return panel, under one exposure rule.

    ``wmat`` are TARGET weights decided at each row. When ``open_mask`` is supplied the change
    is not made on the deciding row: ``deferred_fill`` holds it until that class's next actual
    print, so a shut market never absorbs an order and the cost is charged at the fill on the
    weight actually traded.

    Under the enforced ``HOLD_THROUGH_ABSENCE`` policy an absent bar means the position is held
    and marked at its last price: the return is 0 and the weight is not redistributed, so the
    weights actually held equal the held target and the cap holds on them.
    ``RENORMALIZE_PRESENT`` is the old daily renormalisation, kept for cross-checks only and
    labelled NON_TRADABLE.

    Returns net, gross, turnover, cost, live exposure and the weights actually held.
    """
    if policy not in (HOLD_THROUGH_ABSENCE, RENORMALIZE_PRESENT):
        raise ValueError("unknown missing-bar policy: %r" % (policy,))
    tgt = wmat.reindex(index=R.index, columns=R.columns).fillna(0.0)
    filled = deferred_fill(tgt, open_mask) if open_mask is not None else tgt.copy()
    eff = filled.shift(1).fillna(0.0)           # established at t-1, held during row t
    present = R.notna().astype(float)
    Rz = R.fillna(0.0)
    if policy == RENORMALIZE_PRESENT:
        raw = eff * present
        denom = raw.sum(axis=1)
        eff = raw.div(denom.where(denom > 0.0), axis=0).fillna(0.0)
    gross = (eff * Rz).sum(axis=1)
    turn = filled.diff().abs().sum(axis=1)
    if len(turn):
        turn.iloc[0] = float(filled.iloc[0].abs().sum())
    cost = turn * rebal_cost
    return {"net": gross - cost, "gross": gross, "turnover": turn, "cost": cost,
            "exposure": (eff * present).sum(axis=1), "weights": eff, "policy": policy,
            "filled": filled}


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
    ap.add_argument("--overwrite-published", action="store_true",
                    help="allow --write to replace the published docs/class_risk_parity.json")
    ap.add_argument("--rf", type=float, default=0.04)
    a = ap.parse_args(argv)

    # The shared calendar is every date ANY sleeve printed, so a crypto weekend is a row.
    # Everything downstream - returns, weights, CAGR, Sharpe, turnover - is per calendar row
    # on this one calendar, and annualised on elapsed time, never on 252.
    dates = set()
    for _cls, _syms in universes().items():
        for _s in _syms:
            _d = load(_s)
            if _d is not None and len(_d) > 400:
                dates.update(_d.index)
    calendar = pd.DatetimeIndex(sorted(dates))
    ppy = periods_per_year(calendar)
    rf_daily = a.rf / ppy

    hold, sized = {}, {}
    for cls, syms in universes().items():
        h = class_series(cls, syms, 1.0, 0.0, 1.0, rf_daily, calendar=calendar, ppy=ppy,
                         want_open=True)
        s = class_series(cls, syms, 1.5, 0.20, 0.0, rf_daily, calendar=calendar, ppy=ppy,
                         want_open=True)
        if h is None:
            continue
        hold[cls] = h
        if s is not None:
            sized[cls] = s
    F_H = pd.DataFrame({k: v[0] for k, v in hold.items()}).dropna(how="all")
    F_S = pd.DataFrame({k: v[0] for k, v in sized.items()}).dropna(how="all")
    O_H = pd.DataFrame({k: v[1] for k, v in hold.items()})
    O_S = pd.DataFrame({k: v[1] for k, v in sized.items()})
    # weights are estimated on the FULL history (the volatility needs 20 observations), and
    # only the evaluation is trimmed to the date every sleeve is usable
    H, start, first_obs = eval_window(F_H, VOL_LOOKBACK)
    S, start_s, _ = eval_window(F_S, VOL_LOOKBACK)
    ih = inv_vol_weights(F_H)
    isz = inv_vol_weights(F_S)

    out = {"prove_window": OOS_START + "..", "rebalance_cost_bps": 5.0,
           "max_class_weight": MAX_CLASS_W, "vol_lookback_days": VOL_LOOKBACK,
           "missing_bar_policy": MISSING_POLICY,
           "return_calendar": {
               "policy": CALENDAR_POLICY,
               "calendar_rows": int(len(calendar)),
               "rows_per_year": round(ppy, 2),
               "note": ("one row = one calendar day for EVERY sleeve; a closed market is a held "
                        "position with a 0 return, and the weight decided at t-1 earns the "
                        "(t-1, t] return, so no row mixes a 3-day move with a 1-day move")},
           "annualization": {
               "convention": "elapsed calendar time",
               "periods_per_year": round(ppy, 2),
               "note": ("CAGR = equity^(1/elapsed_years)-1 with elapsed_years = rows/rows_per_year; "
                        "Sharpe = mean*ppy/(sd*sqrt(ppy)); turnover per year divides by elapsed "
                        "years. The union calendar carries ~366 rows/yr, so annualising on 252 "
                        "would understate CAGR and cut Sharpe by sqrt(252/366)=0.83x")},
           "execution": ("a target set on row t is filled at the first row >= t on which that "
                         "class actually printed (deferred_fill); the 5bps is charged at the "
                         "fill on the weight actually traded, so a shut market never absorbs an "
                         "order and a month-end Saturday cannot trade equity"),
           "drift_policy": ("the target weight is held and the book is rebalanced back to it; "
                            "the headline stats charge only the target changes, and the drift-"
                            "correction trade is measured (implied_daily_rebalance_turnover_per_"
                            "year) and charged in stats_charging_drift_rebalance. No upper-bound "
                            "claim is made for either variant: the sign of the difference is "
                            "measured, not asserted"),
           "tradable": False,
           "not_tradable_because": [
               "close-only panel: no intraday fill, no slippage and no market-impact model",
               "a flat 5bps per unit of weight changed stands in for real execution cost",
               "the risk-free carry uses an assumed rate with no financing source or haircut",
               "no borrow cost and no shorting constraints are modelled",
               "a print is treated as tradable at that close",
               "a close-only price series cannot distinguish a closed exchange from a missing "
               "print, so HOLD_THROUGH_ABSENCE is a stated assumption about the data"],
           "dominance_is_analytic": True,
           "non_reproducible": ("the published docs/class_risk_parity.json was produced from a "
                                "162-symbol EDGE_DATA cache that is not in this repository; this "
                                "tool's numbers are NOT a reproduction of that table"),
           "non_tradable_modes": dict(NON_TRADABLE),
           "eval_start": str(start.date()), "eval_bars": int(len(H)),
           "eval_start_sized": str(start_s.date()),
           "eval_warmup_days": VOL_LOOKBACK,
           "sleeve_first_obs": first_obs,
           "sleeve_first_obs_note": ("first row on which the class has a RETURN at all: a sleeve "
                                     "produces nothing until a weight could be decided for it at "
                                     "t-1, so an unlisted or unmodelled sleeve is never counted "
                                     "as an available cash sleeve"),
           "criterion": ("dominates = CAGR > hold AND max drawdown > hold, computed on the "
                         "analytic series; it is not a tradable-performance claim"),
           "books": {}}

    eq = H.fillna(0.0).mean(axis=1)      # same hold rule as the books
    b = perf_cal(eq)

    def book(name, wmat, R, open_mask=None):
        res = book_returns(wmat, R, open_mask=open_mask)
        st = perf_cal(res["net"])
        rep = cap_report(res["weights"])
        yrs = max(len(res["net"]) / periods_per_year(res["net"].index), 1e-9)
        dturn = drift_turnover(wmat, R)
        st_drift = perf_cal(res["gross"] - (res["turnover"] + dturn) * REBAL_COST)
        dom = (st["cagr_pct"] > (b["cagr_pct"] or 0) and st["max_dd_pct"] > (b["max_dd_pct"] or 0))
        out["books"][name] = {
            "stats": st,
            "stats_charging_drift_rebalance": st_drift,
            "dominates_equal_weight_hold": bool(dom),
            "dominance_is_analytic": True,
            "avg_weight": round(float(wmat.mean().mean()), 4),
            "max_effective_weight": rep["max_weight"],
            "rows_over_cap": rep["rows_over_cap"],
            "cap_respected": rep["feasible"],
            "min_classes_with_weight": rep["min_classes"],
            "cap_rows": rep["rows"],
            "avg_live_exposure": round(float(res["exposure"].mean()), 4),
            "turnover_per_year": round(float(res["turnover"].sum() / yrs), 3),
            "cost_paid_pct": round(100.0 * float(res["cost"].sum()), 4),
            "implied_daily_rebalance_turnover_per_year": round(float(dturn.sum() / yrs), 3),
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
    book("equal_weight_sized", pd.DataFrame(1.0 / len(S.columns), index=S.index, columns=S.columns), S, O_S)
    book("inverse_vol_hold", ih, H, O_H)
    book("inverse_vol_sized", isz, S, O_S)

    write_artifact(out, OUT, a.write, a.overwrite_published)
    return out


if __name__ == "__main__":
    main()
