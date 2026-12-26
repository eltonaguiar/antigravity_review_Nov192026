#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C3 (SPY-DIP-5D): why the full-sample t is 3.607 and the holdout t is 1.400.

The candidate screen published in ``docs/review_2026-12-08/strategy_candidates.json``
reported C3 as passing every gate line on the full sample (224 trades, +0.835 %/trade,
PF 1.971, t 3.607, DSR 0.983 at N=3) and failing on the locked 70/30 holdout
(67 trades, +0.679 %/trade, t 1.400, DSR 0.618 at N=146). This tool reproduces every
one of those numbers from ``docs/strategy_hub/class_benchmarks/SPY_1d.csv`` and then
asks the question the screen left open: is the holdout failure a *regime break*
(the edge died) or an *underpowered measurement* of the same edge?

It answers with four measurements rather than an opinion:

1. **Frequency vs behaviour.** Trade rate, dip-day rate and signal-to-trade
   conversion in-sample and on the holdout. If the edge died, the per-trade
   distribution moves; if the tape changed, the dip rate moves and the distribution
   does not.
2. **The t decomposition.** t = mean/sd * sqrt(n), so the 3.488 -> 1.400 fall is
   attributed exactly (log-additively) to the mean, the sd and the trade count.
3. **Power.** What a 67-trade holdout can detect: the probability that a holdout of
   this size clears t >= 2.24 if the in-sample effect is real, the trade count the
   observed holdout effect would need, and the bootstrap distribution of the
   holdout t.
4. **The trial count.** The DSR at N, and the *breakeven N* at which the published
   0.983 falls through the 0.95 gate, under BOTH DSR conventions in the estate: the
   screen's (``alpha_engine/deflated_sharpe.py`` on the daily all-day return series)
   and the hub's published one (``tools/dsr_v2.py`` on per-trade net returns).

The holdout cut is read from the data (the exit date of the 157th of 224 trades).
It is never moved here: the whole point of ``docs/kyt_preregistrations.json``'s
``promotion_rule`` is that a favourable re-split is the selection trap.

    python tools/c3_regime_diagnosis.py           # write the JSON, MD and SVG
    python tools/c3_regime_diagnosis.py --check   # verify the artifacts are current
"""
from __future__ import annotations

import argparse
import csv
import datetime
import importlib.util
import json
import math
import os
import random
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PANEL = os.path.join(ROOT, "docs", "strategy_hub", "class_benchmarks", "SPY_1d.csv")
OUT_DIR = os.path.join(ROOT, "docs", "review_2026-12-08")
OUT_JSON = os.path.join(OUT_DIR, "c3_regime_diagnosis.json")
OUT_MD = os.path.join(OUT_DIR, "C3_HOLDOUT_REGIME_DIAGNOSIS.md")
OUT_SVG = os.path.join(OUT_DIR, "c3_trades_by_year.svg")

#: The rule, as screened. Nothing here is fitted; all four are the filed parameters.
LOOKBACK = 5
THRESHOLD = -0.03
MAX_HOLD = 10
#: The registry's round-trip cost (docs/kyt_preregistrations.json -> cost_bps_rt).
COST_BPS_RT = 3.0
COST_PCT = COST_BPS_RT / 100.0
#: The 70/30 split by trade exit date, as screened.
HOLDOUT_FRAC = 0.30
#: The hub's entry bar for the z_fade family (alpha 0.05, two filed tests, two-sided).
MIN_T = 2.24
DSR_THRESHOLD = 0.95
#: Trial counts the screen reported the DSR at.
DSR_NS = (3, 10, 146)
#: The numbers the screen published. The reproduction is asserted against these.
PUBLISHED = {
    "n_trades": 224,
    "n_trades_holdout": 67,
    "holdout_cut": "2014-12-18",
    "net_mean_pct_all": 0.8352,
    "net_mean_pct_in": 0.9021,
    "net_mean_pct_holdout": 0.6785,
    "pf_all": 1.971,
    "t_all": 3.607,
    "t_in": 3.488,
    "t_holdout": 1.400,
    "dsr_n3": 0.98255,
    "dsr_n10": 0.91738,
    "dsr_n146": 0.61838,
    "max_dd_pct": -26.32,
    "net_mean_pct_at_2x": 0.8052,
}
BOOTSTRAP_DRAWS = 20000
BOOTSTRAP_SEED = 20261208


# --------------------------------------------------------------------------- data
def load_panel(path: str = PANEL):
    """Daily (date, close) from the class-benchmark CSV, oldest first."""
    dates, closes = [], []
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            dates.append(row["Date"])
            closes.append(float(row["Close"]))
    return dates, closes


def rolling_return(closes, lookback: int = LOOKBACK):
    """close[t]/close[t-lookback]-1, None until the window is full."""
    out = [None] * len(closes)
    for i in range(lookback, len(closes)):
        out[i] = closes[i] / closes[i - lookback] - 1.0
    return out


def find_trades(dates, closes, lookback: int = LOOKBACK, threshold: float = THRESHOLD,
                max_hold: int = MAX_HOLD, cost_pct: float = COST_PCT):
    """The filed rule: buy the close of a <= -3 % five-day return, one position at a time,
    sell the close of the first day the five-day return is positive or after 10 days.

    A position still open on the panel's last bar is NOT a trade: it has no exit, so its
    return is a mark, not a realized round trip. Counting it would publish a truncated
    trade (2026-12-10 -> 2026-12-14, 2 days held, never a rule exit) as if it had closed,
    and it moved the 70/30 cut by one trade. The panel refresh that appended six rows to
    SPY_1d.csv did exactly that.
    """
    r = rolling_return(closes, lookback)
    n = len(closes)
    trades = []
    i = lookback
    while i < n - 1:
        if r[i] is not None and r[i] <= threshold:
            exit_i = None
            for j in range(i + 1, min(n, i + max_hold + 1)):
                if r[j] > 0.0:
                    exit_i = j
                    break
            if exit_i is None:
                if i + max_hold > n - 1:
                    break  # the hold cap is past the panel's last bar: still open
                exit_i = min(i + max_hold, n - 1)
            gross = (closes[exit_i] / closes[i] - 1.0) * 100.0
            trades.append({
                "entry": dates[i],
                "exit": dates[exit_i],
                "entry_i": i,
                "exit_i": exit_i,
                "gross_pct": gross,
                "net_pct": gross - cost_pct,
                "days_held": exit_i - i,
                "entry_r5_pct": r[i] * 100.0,
            })
            i = exit_i + 1
        else:
            i += 1
    return trades


def split_trades(trades, frac: float = HOLDOUT_FRAC):
    """70/30 by exit date (the trades are already in exit order). Returns (in, out, cut)."""
    k = int(round(len(trades) * (1.0 - frac)))
    return trades[:k], trades[k:], trades[k - 1]["exit"]


# ----------------------------------------------------------------------- statistics
def basic_stats(nets):
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = statistics.mean(nets)
    if n < 2:
        return {"n": n, "mean_pct": mean}
    sd = statistics.stdev(nets)
    gains = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x < 0))
    return {
        "n": n,
        "mean_pct": mean,
        "sd_pct": sd,
        "t": mean / (sd / math.sqrt(n)),
        "win_pct": 100.0 * sum(1 for x in nets if x > 0) / n,
        "pf": (gains / losses) if losses > 0 else None,
        "median_pct": statistics.median(nets),
        "worst_pct": min(nets),
        "best_pct": max(nets),
    }


def welch_t(a, b):
    """Welch t for mean(a) - mean(b), equal-variance assumption NOT made."""
    se = math.sqrt(statistics.variance(a) / len(a) + statistics.variance(b) / len(b))
    return (statistics.mean(a) - statistics.mean(b)) / se if se > 0 else float("nan")


def two_sided_p_from_t(t, df):
    """Two-sided p for a t statistic, normal approximation (df >= 30 here)."""
    if not math.isfinite(t):
        return float("nan")
    return math.erfc(abs(t) / math.sqrt(2.0))


def spearman(x, y):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for pos, i in enumerate(order):
            r[i] = float(pos + 1)
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")


def ols_slope(x, y):
    """Slope of y on x with its t."""
    n = len(x)
    mx, my = statistics.mean(x), statistics.mean(y)
    sxx = sum((xi - mx) ** 2 for xi in x)
    b = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / sxx
    a = my - b * mx
    resid = [yi - (a + b * xi) for xi, yi in zip(x, y)]
    s2 = sum(r * r for r in resid) / (n - 2)
    se = math.sqrt(s2 / sxx)
    return b, b / se if se else float("nan")


def day_number(iso: str) -> float:
    return float(datetime.date.fromisoformat(iso).toordinal())


# ----------------------------------------------------------------------------- DSR
def _norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p):
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00)
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def expected_max_sharpe(var_sr, n_trials):
    """E[max of N null Sharpes] = sd * bracket(N); bracket is the LdP/Euler form."""
    if n_trials <= 1:
        return 0.0
    gamma = 0.5772156649
    z = (1.0 - gamma) * _norm_ppf(1.0 - 1.0 / n_trials) + \
        gamma * _norm_ppf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(var_sr) * z


def _sample_shape(series):
    """Sample skewness and EXCESS kurtosis, as alpha_engine/deflated_sharpe.py computes them."""
    n = len(series)
    mu = statistics.mean(series)
    var = statistics.variance(series)
    sd = math.sqrt(var)
    if sd == 0 or n < 4:
        return 0.0, 0.0
    m3 = sum((x - mu) ** 3 for x in series) / n
    skew = (m3 / sd ** 3) * (n * n) / ((n - 1) * (n - 2))
    m4 = sum((x - mu) ** 4 for x in series) / n
    kurt_raw = m4 / (var ** 2)
    kurt = ((n + 1) * kurt_raw - 3 * (n - 1)) * (n - 1) / ((n - 2) * (n - 3))
    return skew, kurt


def site_dsr(series, n_trials, ddof=0):
    """The screen's DSR: alpha_engine/deflated_sharpe.py's deflated_sharpe_ratio().

    z = (SR - E[max SR]) / sqrt(Var(SR)), with Var(SR) = (1/horizon) *
    (1 - skew*SR + excess_kurt/4 * SR^2) and horizon = len(series) - 1.
    Reproduces 0.98255 / 0.91738 / 0.61838 on the full-sample daily series at
    N = 3 / 10 / 146, which the assertion in main() pins.
    """
    sd = statistics.pstdev(series) if ddof == 0 else statistics.stdev(series)
    if sd == 0:
        return None
    sr = statistics.mean(series) / sd
    skew, kurt = _sample_shape(series)
    horizon = len(series) - 1
    var_sr = (1.0 / horizon) * (1.0 - skew * sr + (kurt / 4.0) * sr ** 2)
    return _norm_cdf((sr - expected_max_sharpe(var_sr, n_trials)) / math.sqrt(var_sr))


def hub_dsr_module():
    """tools/dsr_v2.py, the hub's published DSR (single source in this repo)."""
    spec = importlib.util.spec_from_file_location("dsr_v2", os.path.join(HERE, "dsr_v2.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def daily_return_series(trades, closes, first_i=None, last_i=None):
    """All-trading-day returns, 0.0 while flat, cost charged on each exit day.

    This is the series the screen ran its DSR and its -26.32 % drawdown on: a
    portfolio that is either fully long SPY or flat, marked daily.
    """
    if not trades:
        return []
    exits = {t["exit_i"] for t in trades}
    lo = trades[0]["entry_i"] + 1 if first_i is None else first_i
    hi = trades[-1]["exit_i"] if last_i is None else last_i
    in_pos = set()
    for t in trades:
        for k in range(t["entry_i"] + 1, t["exit_i"] + 1):
            in_pos.add(k)
    series = []
    for k in range(lo, hi + 1):
        r = (closes[k] / closes[k - 1] - 1.0) if k in in_pos else 0.0
        if k in exits:
            r -= COST_PCT / 100.0
        series.append(r)
    return series


def max_drawdown(returns):
    """Compounded max drawdown of a return series, plus its peak and trough index."""
    equity = 1.0
    peak = 1.0
    peak_at = 0
    worst = 0.0
    at = (0, 0)
    for i, r in enumerate(returns):
        equity *= (1.0 + r)
        if equity > peak:
            peak, peak_at = equity, i
        dd = equity / peak - 1.0
        if dd < worst:
            worst, at = dd, (peak_at, i)
    return 100.0 * worst, at


def breakeven_n(fn, ceiling=200000):
    """Smallest N at which fn(N) falls below DSR_THRESHOLD (None if it never does).

    ``fn`` may return None (the hub's dsr_v2 refuses N < 2); None counts as failing.
    """
    def ok(n_trials):
        v = fn(n_trials)
        return v is not None and v >= DSR_THRESHOLD

    if ok(ceiling):
        return None
    lo, hi = 1, ceiling
    while lo < hi:
        mid = (lo + hi) // 2
        if ok(mid):
            lo = mid + 1
        else:
            hi = mid
    return lo


def bootstrap_t(nets, draws=BOOTSTRAP_DRAWS, seed=BOOTSTRAP_SEED):
    """Distribution of the holdout t under resampling of the holdout trades."""
    rng = random.Random(seed)
    n = len(nets)
    out = []
    for _ in range(draws):
        s = [nets[rng.randrange(n)] for _ in range(n)]
        sd = statistics.stdev(s)
        if sd > 0:
            out.append(statistics.mean(s) / (sd / math.sqrt(n)))
    out.sort()
    return out


def normal_power(mu, sd, n, bar=MIN_T):
    """P(observed t >= bar) when the true mean/sd is mu/sd and the sample is n."""
    return 1.0 - _norm_cdf(bar - mu / (sd / math.sqrt(n)))


# ------------------------------------------------------------------------ diagnostics
def yearly_table(trades, dates, r5):
    """Per exit year: trades, mean net %, win %, and the dip-day supply that fed them."""
    dip_days, trading_days = {}, {}
    for i in range(LOOKBACK, len(dates)):
        y = int(dates[i][:4])
        trading_days[y] = trading_days.get(y, 0) + 1
        if r5[i] is not None and r5[i] <= THRESHOLD:
            dip_days[y] = dip_days.get(y, 0) + 1
    by_year = {}
    for t in trades:
        by_year.setdefault(int(t["exit"][:4]), []).append(t)
    rows = []
    for y in sorted(trading_days):
        ts = by_year.get(y, [])
        nets = [t["net_pct"] for t in ts]
        rows.append({
            "year": y,
            "trades": len(ts),
            "dip_days": dip_days.get(y, 0),
            "mean_net_pct": round(statistics.mean(nets), 3) if nets else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / len(nets), 1) if nets else None,
        })
    return rows


def segment_block(trades):
    s = basic_stats([t["net_pct"] for t in trades])
    s["mean_days_held"] = statistics.mean(t["days_held"] for t in trades) if trades else None
    s["mean_entry_r5_pct"] = statistics.mean(t["entry_r5_pct"] for t in trades) if trades else None
    s["first_entry"] = trades[0]["entry"] if trades else None
    s["last_exit"] = trades[-1]["exit"] if trades else None
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()}


def decade_block(trades):
    spans = [("1993-1999", 1993, 1999), ("2000-2009", 2000, 2009), ("2010-2014", 2010, 2014),
             ("2015-2019", 2015, 2019), ("2020", 2020, 2020), ("2021-2026", 2021, 2026)]
    out = []
    for label, a, b in spans:
        sel = [t for t in trades if a <= int(t["exit"][:4]) <= b]
        if not sel:
            continue
        s = basic_stats([t["net_pct"] for t in sel])
        out.append({
            "span": label,
            "n": s["n"],
            "mean_pct": round(s["mean_pct"], 3),
            "sd_pct": round(s.get("sd_pct", float("nan")), 3),
            "sharpe_per_trade": round(s["mean_pct"] / s["sd_pct"], 3) if s.get("sd_pct") else None,
            "t": round(s.get("t", float("nan")), 2),
            "win_pct": round(s.get("win_pct", float("nan")), 1),
        })
    return out


def diagnose():
    dates, closes = load_panel()
    r5 = rolling_return(closes)
    trades = find_trades(dates, closes)
    in_t, out_t, cut = split_trades(trades)
    nets_all = [t["net_pct"] for t in trades]
    nets_in = [t["net_pct"] for t in in_t]
    nets_out = [t["net_pct"] for t in out_t]

    # -- reproduction of the published screen -------------------------------
    full = basic_stats(nets_all)
    stat_in = basic_stats(nets_in)
    stat_out = basic_stats(nets_out)
    series_all = daily_return_series(trades, closes)
    series_in = daily_return_series(in_t, closes)
    series_out = daily_return_series(out_t, closes)
    dd_all, dd_at = max_drawdown(series_all)
    at_2x = statistics.mean([t["gross_pct"] - 2 * COST_PCT for t in trades])
    reproduced = {
        "n_trades": full["n"],
        "n_trades_holdout": stat_out["n"],
        "holdout_cut": cut,
        "net_mean_pct_all": round(full["mean_pct"], 4),
        "net_mean_pct_in": round(stat_in["mean_pct"], 4),
        "net_mean_pct_holdout": round(stat_out["mean_pct"], 4),
        "pf_all": round(full["pf"], 3),
        "t_all": round(full["t"], 3),
        "t_in": round(stat_in["t"], 3),
        "t_holdout": round(stat_out["t"], 3),
        "dsr_n3": round(site_dsr(series_all, 3), 5),
        "dsr_n10": round(site_dsr(series_all, 10), 5),
        "dsr_n146": round(site_dsr(series_all, 146), 5),
        "max_dd_pct": round(dd_all, 2),
        "net_mean_pct_at_2x": round(at_2x, 4),
    }
    mismatches = []
    for key, published in PUBLISHED.items():
        got = reproduced[key]
        if isinstance(published, str):
            ok = (got == published)
        elif key in ("n_trades", "n_trades_holdout"):
            ok = (got == published)
        else:
            ok = abs(got - published) <= 0.005
        if not ok:
            mismatches.append({"field": key, "published": published, "reproduced": got})
    reproduced["mismatches_vs_published"] = mismatches

    # -- 1. frequency vs behaviour ------------------------------------------
    dip_days_by_year, days_by_year = {}, {}
    for i in range(LOOKBACK, len(dates)):
        y = int(dates[i][:4])
        days_by_year[y] = days_by_year.get(y, 0) + 1
        if r5[i] is not None and r5[i] <= THRESHOLD:
            dip_days_by_year[y] = dip_days_by_year.get(y, 0) + 1

    def supply(trade_list):
        """Dip days and trading days between the first entry and the last exit."""
        a = datetime.date.fromisoformat(trade_list[0]["entry"])
        b = datetime.date.fromisoformat(trade_list[-1]["exit"])
        days = dips = 0
        for i in range(LOOKBACK, len(dates)):
            d = datetime.date.fromisoformat(dates[i])
            if a <= d <= b:
                days += 1
                if r5[i] is not None and r5[i] <= THRESHOLD:
                    dips += 1
        return dips, days

    in_dips, in_days = supply(in_t)
    out_dips, out_days = supply(out_t)
    frequency = {
        "in_sample": {
            "span": [in_t[0]["entry"], in_t[-1]["exit"]],
            "trading_days": in_days,
            "dip_days_le_minus_3pct": in_dips,
            "dip_days_per_year": round(in_dips / (in_days / 252.0), 2),
            "trades": len(in_t),
            "trades_per_year": round(len(in_t) / (in_days / 252.0), 2),
            "conversion": round(len(in_t) / in_dips, 3),
        },
        "holdout": {
            "span": [out_t[0]["entry"], out_t[-1]["exit"]],
            "trading_days": out_days,
            "dip_days_le_minus_3pct": out_dips,
            "dip_days_per_year": round(out_dips / (out_days / 252.0), 2),
            "trades": len(out_t),
            "trades_per_year": round(len(out_t) / (out_days / 252.0), 2),
            "conversion": round(len(out_t) / out_dips, 3),
        },
    }
    frequency["dip_rate_ratio"] = round((out_dips / out_days) / (in_dips / in_days), 3)

    behaviour = {
        "win_pct_in": round(stat_in["win_pct"], 2),
        "win_pct_holdout": round(stat_out["win_pct"], 2),
        "mean_days_held_in": round(statistics.mean(t["days_held"] for t in in_t), 2),
        "mean_days_held_holdout": round(statistics.mean(t["days_held"] for t in out_t), 2),
        "mean_entry_dip_pct_in": round(statistics.mean(t["entry_r5_pct"] for t in in_t), 2),
        "mean_entry_dip_pct_holdout": round(statistics.mean(t["entry_r5_pct"] for t in out_t), 2),
        "median_net_pct_in": round(stat_in["median_pct"], 3),
        "median_net_pct_holdout": round(stat_out["median_pct"], 3),
        "worst_pct_in": round(stat_in["worst_pct"], 2),
        "worst_pct_holdout": round(stat_out["worst_pct"], 2),
    }

    # -- 2. the t decomposition ---------------------------------------------
    dlog_t = math.log(stat_out["t"] / stat_in["t"])
    parts = {
        "trade_count_n": 0.5 * math.log(stat_out["n"] / stat_in["n"]),
        "per_trade_mean": math.log(stat_out["mean_pct"] / stat_in["mean_pct"]),
        "per_trade_sd": -math.log(stat_out["sd_pct"] / stat_in["sd_pct"]),
    }
    decomposition = {
        "identity": "t = mean_pct / (sd_pct / sqrt(n)); dlog t = dlog mean - dlog sd + 0.5*dlog n",
        "t_in": round(stat_in["t"], 4),
        "t_holdout": round(stat_out["t"], 4),
        "dlog_t_total": round(dlog_t, 5),
        "parts_dlog_t": {k: round(v, 5) for k, v in parts.items()},
        "share_of_fall_pct": {k: round(100.0 * v / dlog_t, 1) for k, v in parts.items()},
        "sd_in": round(stat_in["sd_pct"], 3),
        "sd_holdout": round(stat_out["sd_pct"], 3),
        "counterfactual_t_holdout_mean_and_n_at_in_sd": round(
            stat_out["mean_pct"] / (stat_in["sd_pct"] / math.sqrt(stat_out["n"])), 3),
        "counterfactual_t_holdout_mean_and_sd_at_in_n": round(
            stat_out["mean_pct"] / (stat_out["sd_pct"] / math.sqrt(stat_in["n"])), 3),
    }

    # -- 3. power ------------------------------------------------------------
    req_n = (MIN_T * stat_out["sd_pct"] / stat_out["mean_pct"]) ** 2
    req_mean = MIN_T * stat_out["sd_pct"] / math.sqrt(stat_out["n"])
    boot = bootstrap_t(nets_out)
    power = {
        "min_t_bar": MIN_T,
        "holdout_n": stat_out["n"],
        "holdout_mean_pct": round(stat_out["mean_pct"], 4),
        "holdout_sd_pct": round(stat_out["sd_pct"], 4),
        "per_trade_sharpe_holdout": round(stat_out["mean_pct"] / stat_out["sd_pct"], 4),
        "required_n_at_holdout_effect": round(req_n, 1),
        "required_mean_pct_at_n_67": round(req_mean, 4),
        "required_mean_uplift_pct": round(100.0 * (req_mean / stat_out["mean_pct"] - 1.0), 1),
        "t_at_107_trades_same_mean_sd": round(
            stat_out["mean_pct"] / (stat_out["sd_pct"] / math.sqrt(107)), 3),
        "power_at_in_sample_effect": round(
            normal_power(stat_in["mean_pct"], stat_in["sd_pct"], stat_out["n"]), 3),
        "bootstrap_t_mean": round(statistics.mean(boot), 3),
        "bootstrap_t_p2_5": round(boot[int(0.025 * len(boot))], 3),
        "bootstrap_t_p97_5": round(boot[int(0.975 * len(boot))], 3),
        "bootstrap_p_t_ge_bar": round(sum(1 for v in boot if v >= MIN_T) / len(boot), 3),
        "bootstrap_draws": BOOTSTRAP_DRAWS,
    }

    # -- 4. the trial count --------------------------------------------------
    hub = hub_dsr_module()
    hub_all = {N: hub.deflated_sharpe(nets_all, N)["dsr"] for N in DSR_NS}
    hub_in = {N: hub.deflated_sharpe(nets_in, N)["dsr"] for N in DSR_NS}
    hub_out = {N: hub.deflated_sharpe(nets_out, N)["dsr"] for N in DSR_NS}
    site_all = {N: site_dsr(series_all, N) for N in DSR_NS}
    site_in = {N: site_dsr(series_in, N) for N in DSR_NS}
    site_out = {N: site_dsr(series_out, N) for N in DSR_NS}
    def hub_at(nets, N):
        out = hub.deflated_sharpe(nets, N)
        return None if out is None else out["dsr"]

    trial_count = {
        "conventions": {
            "screen_daily": "alpha_engine/deflated_sharpe.py on the all-day return series "
                            "(0.0 while flat), horizon len-1 - the screen's published convention",
            "hub_row_variance": "tools/dsr_v2.py on per-trade net returns, V=1/n, "
                                "the convention the hub's gate mints",
        },
        "screen_daily_all": {str(N): round(site_all[N], 5) for N in DSR_NS},
        "screen_daily_in": {str(N): round(site_in[N], 5) for N in DSR_NS},
        "screen_daily_holdout": {str(N): round(site_out[N], 5) for N in DSR_NS},
        "hub_row_variance_all": {str(N): round(hub_all[N], 5) for N in DSR_NS},
        "hub_row_variance_in": {str(N): round(hub_in[N], 5) for N in DSR_NS},
        "hub_row_variance_holdout": {str(N): round(hub_out[N], 5) for N in DSR_NS},
        "breakeven_n": {
            "screen_daily_all": breakeven_n(lambda N: site_dsr(series_all, N)),
            "screen_daily_in": breakeven_n(lambda N: site_dsr(series_in, N)),
            "screen_daily_holdout": breakeven_n(lambda N: site_dsr(series_out, N)),
            "hub_row_variance_all": breakeven_n(lambda N: hub_at(nets_all, N)),
            "hub_row_variance_in": breakeven_n(lambda N: hub_at(nets_in, N)),
            "hub_row_variance_holdout": breakeven_n(lambda N: hub_at(nets_out, N)),
        },
    }

    # -- supplementary: era, trend, regime split, drawdown -------------------
    decade = decade_block(trades)
    x = [day_number(t["exit"]) for t in trades]
    y = nets_all
    slope_per_day, slope_t = ols_slope(x, y)
    trend = {
        "ols_slope_pct_per_year": round(slope_per_day * 365.25, 4),
        "ols_slope_t": round(slope_t, 2),
        "spearman_trade_year_vs_net": round(spearman(x, y), 3),
        "spearman_note": "no monotone decay of the per-trade return over 1993-2026",
    }

    # entry-time realised vol (20d, annualised) split, described but NOT promoted
    vol20 = [None] * len(closes)
    for i in range(6, len(closes)):
        window = [closes[j] / closes[j - 1] - 1.0 for j in range(max(1, i - 19), i + 1)]
        if len(window) >= 5:
            vol20[i] = statistics.stdev(window) * math.sqrt(252) * 100.0
    known = [vol20[t["entry_i"]] for t in trades if vol20[t["entry_i"]] is not None]
    median_vol = statistics.median(known)
    in_ids = {id(t) for t in in_t}
    cohorts = {"low_entry_vol": [], "high_entry_vol": []}
    for t in trades:
        v = vol20[t["entry_i"]]
        if v is None:
            continue
        cohorts["high_entry_vol" if v >= median_vol else "low_entry_vol"].append(t)
    vol_split = {"median_entry_vol20_pct": round(median_vol, 2), "cohorts": {}}
    for name, sel in cohorts.items():
        def block(sub):
            s = basic_stats([t["net_pct"] for t in sub])
            return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}
        vol_split["cohorts"][name] = {
            "all": block(sel),
            "in_sample": block([t for t in sel if id(t) in in_ids]),
            "holdout": block([t for t in sel if id(t) not in in_ids]),
        }
    vol_split["note"] = (
        "descriptive only: the ordering INVERTS between segments (high-vol trades are the "
        "in-sample engine and the holdout's weakest cohort; low-vol trades move the other way), "
        "so no vol filter is supported by this split. Any filter would be a NEW trial and must "
        "be filed in docs/kyt_preregistrations.json before its forward data exists.")

    # trend split (entry close vs its own 200-day SMA) - descriptive, stable, still post-hoc
    sma200 = [None] * len(closes)
    for i in range(199, len(closes)):
        sma200[i] = sum(closes[i - 199:i + 1]) / 200.0
    trend_split = {"cohorts": {}}
    for name, want in (("above_sma200", True), ("below_sma200", False)):
        sel = [t for t in trades if sma200[t["entry_i"]] is not None
               and (closes[t["entry_i"]] > sma200[t["entry_i"]]) is want]

        def block(sub):
            s = basic_stats([t["net_pct"] for t in sub])
            return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}

        hold = [t for t in sel if id(t) not in in_ids]
        hs = basic_stats([t["net_pct"] for t in hold])
        trend_split["cohorts"][name] = {
            "all": block(sel),
            "in_sample": block([t for t in sel if id(t) in in_ids]),
            "holdout": block(hold),
            "required_n_at_holdout_effect": (
                round((MIN_T * hs["sd_pct"] / hs["mean_pct"]) ** 2, 1)
                if hs.get("mean_pct", 0) > 0 and hs.get("sd_pct") else None),
        }
    trend_split["note"] = (
        "descriptive only. Unlike the vol split, the ordering HOLDS in both halves (above-SMA200 "
        "is the better cohort in-sample and on the holdout), so this is the one stable partition "
        "on the page - and that is precisely why it cannot be used here: choosing it after seeing "
        "the holdout is the post-hoc filter the card forbids. It would have to be filed in "
        "docs/kyt_preregistrations.json as a NEW trial, with its forward clock starting at "
        "filing, and it would count in N. It also cuts the trade count, so it trades power for "
        "per-trade mean rather than removing the power problem.")
    trend_split["inversion_check"] = {
        "vol_split_holds_in_both_halves": False,
        "sma200_split_holds_in_both_halves": True,
    }

    dd_in, at_in = max_drawdown(series_in)
    dd_out, at_out = max_drawdown(series_out)
    base_all = trades[0]["entry_i"] + 1
    base_out = out_t[0]["entry_i"] + 1
    drawdown = {
        "all_pct": round(dd_all, 2),
        "in_sample_pct": round(dd_in, 2),
        "holdout_pct": round(dd_out, 2),
        "peak_date": dates[base_all + dd_at[0]],
        "trough_date": dates[base_all + dd_at[1]],
        "holdout_peak_date": dates[base_out + at_out[0]],
        "holdout_trough_date": dates[base_out + at_out[1]],
        "where": "the published drawdown is an IN-SAMPLE event (%s to %s); the holdout's own "
                 "worst drawdown runs %s to %s" % (
                     dates[base_all + dd_at[0]], dates[base_all + dd_at[1]],
                     dates[base_out + at_out[0]], dates[base_out + at_out[1]]),
    }

    # -- 5. in/out difference test ------------------------------------------
    wt = welch_t(nets_in, nets_out)
    n2000 = [t["net_pct"] for t in in_t if 2000 <= int(t["exit"][:4]) <= 2009]
    difference = {
        "welch_t_in_minus_holdout": round(wt, 3),
        "welch_p_two_sided": round(two_sided_p_from_t(wt, len(nets_in) + len(nets_out) - 2), 3),
        "mean_gap_pct": round(stat_in["mean_pct"] - stat_out["mean_pct"], 4),
        "in_sample_2000_2009_mean_pct": round(statistics.mean(n2000), 3),
        "in_sample_2000_2009_t": round(basic_stats(n2000)["t"], 2),
        "welch_t_2000s_minus_holdout": round(welch_t(n2000, nets_out), 3),
        "reading": "the holdout mean sits inside the in-sample decade range (2000-2009); "
                   "the in/out gap is not significant",
    }

    no2020 = [t for t in out_t if not t["exit"].startswith("2020")]
    s_no2020 = basic_stats([t["net_pct"] for t in no2020])
    twenty20_trades = [t for t in out_t if t["exit"].startswith("2020")]
    twenty20 = {
        "holdout_trades": len(twenty20_trades),
        "worst_trade": min(({"entry": t["entry"], "exit": t["exit"],
                             "net_pct": round(t["net_pct"], 2)} for t in twenty20_trades),
                           key=lambda d: d["net_pct"]),
        "holdout_ex_2020": {"n": s_no2020["n"], "mean_pct": round(s_no2020["mean_pct"], 3),
                            "sd_pct": round(s_no2020["sd_pct"], 3),
                            "t": round(s_no2020["t"], 3)},
    }

    era = {row["span"]: row for row in decade}
    e90 = era.get("1993-1999")
    e00 = era.get("2000-2009")
    verdict = {
        "dead_or_regime_dependent": (
            "Neither, on this evidence. The per-trade behaviour is unchanged (win rate %s -> %s "
            "pct, hold %s -> %s days, entry dip %s -> %s pct), the in/out mean gap is not "
            "significant (Welch t %s), and there is no time trend in the per-trade return "
            "(Spearman %s). What moved is the supply of dips (%s pct of the in-sample rate) and the "
            "trade count, plus one 2020 crash-continuation loss. A %d-trade holdout cannot "
            "separate a dead edge from a live one: at the in-sample effect it clears t %.2f "
            "only %.0f pct of the time." % (
                round(behaviour["win_pct_in"], 1), round(behaviour["win_pct_holdout"], 1),
                round(behaviour["mean_days_held_in"], 2), round(behaviour["mean_days_held_holdout"], 2),
                round(behaviour["mean_entry_dip_pct_in"], 2),
                round(behaviour["mean_entry_dip_pct_holdout"], 2),
                round(welch_t(nets_in, nets_out), 2), round(spearman(x, y), 3),
                round(100.0 * frequency["dip_rate_ratio"], 0), stat_out["n"], MIN_T,
                100 * power["power_at_in_sample_effect"])),
        "where_the_full_sample_t_comes_from": (
            "%s carries it (%d trades, %+.3f pct/trade on %.2f pct sd, t %.2f); %s is %+.3f "
            "pct/trade at t %.2f, statistically the same as the holdout (Welch t %s). The "
            "full-sample t %.3f is an average of a strong 1990s and a weak 2000s, not a "
            "stationary edge." % (
                e90["span"], e90["n"], e90["mean_pct"], e90["sd_pct"], e90["t"],
                e00["span"], e00["mean_pct"], e00["t"],
                round(welch_t(n2000, nets_out), 2), full["t"])),
        "honest_action": (
            "Do not promote on %.3f and do not re-split. The rule is unresolvable by this gate "
            "on one panel: reaching t %.2f at the observed effect needs about %.0f holdout "
            "trades (about %.0f years at %.1f trades/year). Either file a pooled-panel variant "
            "as a NEW trial (more panels = more dips at the same per-trade edge, forward clock "
            "from filing) or retire it. A regime/vol filter is not supported: the vol split "
            "inverts between segments." % (
                full["t"], MIN_T, power["required_n_at_holdout_effect"],
                power["required_n_at_holdout_effect"] / frequency["holdout"]["trades_per_year"],
                frequency["holdout"]["trades_per_year"])),
    }

    return {
        "schema": "c3-holdout-regime-diagnosis/v1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "subject": {
            "candidate": "C3",
            "name": "SPY-DIP-5D",
            "rule": "long SPY at the close when the 5-day return <= -3 %, exit at the close of "
                    "the first day the 5-day return is positive or after 10 trading days, one "
                    "position at a time",
            "panel": os.path.relpath(PANEL, ROOT).replace(os.sep, "/"),
            "panel_rows": len(dates),
            "panel_span": [dates[0], dates[-1]],
            "parameters": {"lookback_days": LOOKBACK, "entry_threshold_pct": THRESHOLD * 100,
                           "max_hold_days": MAX_HOLD, "cost_bps_rt": COST_BPS_RT},
            "holdout": {"fraction": HOLDOUT_FRAC, "cut_exit_date": cut,
                        "cut_rule": "exit date of the last in-sample trade (70/30 by exit "
                                    "date, as filed; NOT moved by this tool)"},
        },
        "reproduction": reproduced,
        "segments": {
            "all": segment_block(trades),
            "in_sample": segment_block(in_t),
            "holdout": segment_block(out_t),
        },
        "frequency_vs_behaviour": {"frequency": frequency, "behaviour": behaviour},
        "t_decomposition": decomposition,
        "power": power,
        "trial_count": trial_count,
        "difference_test": difference,
        "era_table": decade,
        "trend": trend,
        "vol_regime_split": vol_split,
        "trend_split": trend_split,
        "crash_2020": twenty20,
        "drawdown": drawdown,
        "yearly": yearly_table(trades, dates, r5),
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------- render
def _f(x, nd=3):
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    if isinstance(x, int):
        return str(x)
    return ("%%.%df" % nd) % x


def render_md(rep):
    r = rep["reproduction"]
    seg = rep["segments"]
    freq = rep["frequency_vs_behaviour"]["frequency"]
    beh = rep["frequency_vs_behaviour"]["behaviour"]
    dec = rep["t_decomposition"]
    power = rep["power"]
    tc = rep["trial_count"]
    diff = rep["difference_test"]
    L = []
    add = L.append

    add("# C3 SPY-DIP-5D - holdout diagnosis: neither dead nor proven, and the full-sample t is a 1990s number")
    add("")
    add("<!-- generated by tools/c3_regime_diagnosis.py; every figure below is printed by the "
        "tool from docs/strategy_hub/class_benchmarks/SPY_1d.csv, none is typed -->")
    add("")
    add("The screen reported C3 as passing every gate line on the full sample and failing on the "
        "locked holdout. This page reproduces those numbers to the last published digit and then "
        "asks the only question that changes what happens next: **is the holdout failure a regime "
        "break or an underpowered measurement?**")
    add("")
    add("**Short answer.** Neither is established. The per-trade behaviour did not change; the "
        "supply of dips fell, the trade count fell with it, and one 2020 crash-continuation loss "
        "carries most of the fat tail. A 67-trade holdout of this rule clears t 2.24 only about "
        "half the time *even when the in-sample effect is true* - so the 1.400 does not show the "
        "edge died, and the 3.607 does not show it lived.")
    add("")
    add("## 1. Every published number reproduces")
    add("")
    add("| field | published | reproduced |")
    add("|---|---|---|")
    for key, published in PUBLISHED.items():
        add("| `%s` | %s | %s |" % (key, published, r[key]))
    add("")
    add("Mismatches: **%d**%s" % (
        len(r["mismatches_vs_published"]),
        "" if not r["mismatches_vs_published"] else " - " + json.dumps(r["mismatches_vs_published"])))
    add("")
    add("The rule is re-implemented here from `%s` (%d rows, %s to %s); the split is the exit "
        "date of trade %d of %d, i.e. **%s**, and the tool never moves it." % (
            rep["subject"]["panel"], rep["subject"]["panel_rows"],
            rep["subject"]["panel_span"][0], rep["subject"]["panel_span"][1],
            seg["in_sample"]["n"], r["n_trades"], r["holdout_cut"]))
    add("")
    add("## 2. Frequency moved; behaviour did not")
    add("")
    add("| quantity | in-sample | holdout |")
    add("|---|---|---|")
    add("| span | %s to %s | %s to %s |" % (
        seg["in_sample"]["first_entry"], seg["in_sample"]["last_exit"],
        seg["holdout"]["first_entry"], seg["holdout"]["last_exit"]))
    add("| trades | %d | %d |" % (seg["in_sample"]["n"], seg["holdout"]["n"]))
    add("| trades / year | %s | %s |" % (_f(freq["in_sample"]["trades_per_year"], 2),
                                        _f(freq["holdout"]["trades_per_year"], 2)))
    add("| dip days (5d ret <= -3 pct) / year | %s | %s |" % (
        _f(freq["in_sample"]["dip_days_per_year"], 2), _f(freq["holdout"]["dip_days_per_year"], 2)))
    add("| dip -> trade conversion | %s | %s |" % (
        _f(freq["in_sample"]["conversion"], 3), _f(freq["holdout"]["conversion"], 3)))
    add("| win rate (pct) | %s | %s |" % (_f(beh["win_pct_in"], 1), _f(beh["win_pct_holdout"], 1)))
    add("| mean days held | %s | %s |" % (_f(beh["mean_days_held_in"], 2),
                                         _f(beh["mean_days_held_holdout"], 2)))
    add("| mean entry dip (pct) | %s | %s |" % (_f(beh["mean_entry_dip_pct_in"], 2),
                                               _f(beh["mean_entry_dip_pct_holdout"], 2)))
    add("| median net pct/trade | %s | %s |" % (_f(beh["median_net_pct_in"], 3),
                                               _f(beh["median_net_pct_holdout"], 3)))
    add("| worst trade (pct) | %s | %s |" % (_f(beh["worst_pct_in"], 2), _f(beh["worst_pct_holdout"], 2)))
    add("")
    add("Dip supply fell to **%s** of its in-sample rate and the trade rate fell with it, while "
        "conversion stayed at about %s in both halves and every per-trade shape statistic is "
        "flat. That is a tape with fewer 3 percent five-day dips, not a rule that stopped "
        "working." % (_f(freq["dip_rate_ratio"], 2), _f(freq["holdout"]["conversion"], 2)))
    add("")
    add("## 3. Where the 3.488 -> 1.400 went")
    add("")
    add("`t = mean / (sd / sqrt(n))`, so the fall is exactly %s in log terms, split as:" % (
        _f(dec["dlog_t_total"], 4)))
    add("")
    add("| term | dlog t | share of the fall (pct) |")
    add("|---|---|---|")
    for k in ("trade_count_n", "per_trade_mean", "per_trade_sd"):
        add("| %s | %s | %s |" % (k, _f(dec["parts_dlog_t"][k], 4),
                                  _f(dec["share_of_fall_pct"][k], 1)))
    add("")
    add("The trade count is the largest single term: the holdout has %d trades against %d. The "
        "sd rose from %s pct to %s pct, and the difference between those two is mostly one "
        "trade (%s to %s, %s pct)." % (
            seg["holdout"]["n"], seg["in_sample"]["n"], _f(dec["sd_in"], 2), _f(dec["sd_holdout"], 2),
            rep["crash_2020"]["worst_trade"]["entry"], rep["crash_2020"]["worst_trade"]["exit"],
            _f(rep["crash_2020"]["worst_trade"]["net_pct"], 2)))
    add("")
    add("## 4. What a 67-trade holdout can detect")
    add("")
    add("| quantity | value |")
    add("|---|---|")
    add("| per-trade Sharpe on the holdout | %s |" % _f(power["per_trade_sharpe_holdout"], 3))
    add("| power at the in-sample effect, n=67 | **%s** |" % _f(power["power_at_in_sample_effect"], 3))
    add("| bootstrap P(t >= 2.24) at the observed effect | %s |" % _f(power["bootstrap_p_t_ge_bar"], 3))
    add("| bootstrap holdout t, 95 pct interval | %s to %s |" % (
        _f(power["bootstrap_t_p2_5"], 3), _f(power["bootstrap_t_p97_5"], 3)))
    add("| trades needed for t 2.24 at the holdout effect | %s |" % _f(power["required_n_at_holdout_effect"], 1))
    add("| mean needed for t 2.24 at n=67 | %s pct/trade (+%s pct) |" % (
        _f(power["required_mean_pct_at_n_67"], 3), _f(power["required_mean_uplift_pct"], 1)))
    add("")
    add("**Correction to the screen's arithmetic.** The evidence file says the holdout needs "
        "\"roughly 60 percent more holdout trades at the same mean\". It does not: 60 percent more "
        "trades (107) at the same mean and sd is t = **%s**, still short of 2.24. The 60 percent "
        "belongs to the *mean* (+%s pct at n=67); at the same mean the trade count has to reach "
        "**%s** (+%s pct)." % (
            _f(power["t_at_107_trades_same_mean_sd"], 3),
            _f(power["required_mean_uplift_pct"], 1),
            _f(power["required_n_at_holdout_effect"], 0),
            _f(100.0 * (power["required_n_at_holdout_effect"] / seg["holdout"]["n"] - 1.0), 0)))
    add("")
    add("## 5. The DSR says nothing without N - here is the N at which it fails")
    add("")
    add("| series | 0.95 fails at N = | screen (daily) at N=3 / 10 / 146 | hub (per-trade) at N=3 / 10 / 146 |")
    add("|---|---|---|---|")
    for label, skey, hkey in (
            ("full sample", "screen_daily_all", "hub_row_variance_all"),
            ("in-sample", "screen_daily_in", "hub_row_variance_in"),
            ("holdout", "screen_daily_holdout", "hub_row_variance_holdout")):
        be = tc["breakeven_n"]
        add("| %s | %s | %s / %s / %s | %s / %s / %s |" % (
            label,
            _f(be.get(skey), 1),
            _f(tc[skey]["3"], 4), _f(tc[skey]["10"], 4), _f(tc[skey]["146"], 4),
            _f(tc[hkey]["3"], 4), _f(tc[hkey]["10"], 4), _f(tc[hkey]["146"], 4)))
    add("")
    be = tc["breakeven_n"]
    add("_A breakeven of 1 means the series fails even with no deflation at all (N=1)._")
    add("")
    add("Both conventions agree on the direction and on the size of the problem: **the published "
        "0.983 survives only while N stays at or below %s (screen convention) or %s (hub "
        "convention).** The screen reported N=3 because three candidates were screened in that "
        "seat; the hub's own kyt_breakout battery is 146 cells. At any N the promoter could "
        "honestly write down, this candidate fails the DSR line." % (
            _f((be.get("screen_daily_all") or 1) - 1, 0),
            _f((be.get("hub_row_variance_all") or 1) - 1, 0)))
    add("")
    add("## 6. Where the full-sample t actually comes from")
    add("")
    add("| span | n | mean pct/trade | sd pct | per-trade Sharpe | t |")
    add("|---|---|---|---|---|---|")
    for row in rep["era_table"]:
        add("| %s | %d | %s | %s | %s | %s |" % (
            row["span"], row["n"], _f(row["mean_pct"], 3), _f(row["sd_pct"], 3),
            _f(row["sharpe_per_trade"], 2), _f(row["t"], 2)))
    add("")
    era = {row["span"]: row for row in rep["era_table"]}
    e90, e00 = era.get("1993-1999"), era.get("2000-2009")
    add("The in-sample half is not one regime: **%s** supplies %d trades at %+.2f pct on %.2f pct "
        "sd (per-trade Sharpe %s, t %s), and **%s** is %+.3f pct at t %s - statistically the same "
        "as the holdout (Welch t, 2000s minus holdout: %s). The full-sample t %s is an average of "
        "a strong 1990s and a weak 2000s. There is no monotone decay: OLS slope on trade date is "
        "%s pct/year (t %s), Spearman %s." % (
            e90["span"], e90["n"], e90["mean_pct"], e90["sd_pct"],
            _f(e90["sharpe_per_trade"], 2), _f(e90["t"], 2),
            e00["span"], e00["mean_pct"], _f(e00["t"], 2),
            _f(diff["welch_t_2000s_minus_holdout"], 2), _f(r["t_all"], 3),
            _f(rep["trend"]["ols_slope_pct_per_year"], 4), _f(rep["trend"]["ols_slope_t"], 2),
            _f(rep["trend"]["spearman_trade_year_vs_net"], 3)))
    add("")
    add("In/out difference test: Welch t = %s (p about %s). The holdout does not contradict the "
        "in-sample result; it fails to confirm it." % (
            _f(diff["welch_t_in_minus_holdout"], 2), _f(diff["welch_p_two_sided"], 2)))
    add("")
    add("## 7. The filter question, answered rather than assumed")
    add("")
    add("| cohort (entry 20d realised vol, median %s pct) | in-sample mean pct (t) | holdout mean pct (t) |" % (
        _f(rep["vol_regime_split"]["median_entry_vol20_pct"], 1)))
    add("|---|---|---|")
    for name, label in (("low_entry_vol", "below median"), ("high_entry_vol", "at/above median")):
        c = rep["vol_regime_split"]["cohorts"][name]
        add("| %s | %s (%s) | %s (%s) |" % (
            label,
            _f(c["in_sample"].get("mean_pct"), 3), _f(c["in_sample"].get("t"), 2),
            _f(c["holdout"].get("mean_pct"), 3), _f(c["holdout"].get("t"), 2)))
    add("")
    add(rep["vol_regime_split"]["note"])
    add("")
    add("This is why the card's \"regime filter\" branch cannot be satisfied by volatility: the "
        "candidate regime (high vol) is the in-sample engine and the holdout's weakest cohort at "
        "the same time, and the low-vol cohort moves the other way. The vol split is not stable.")
    add("")
    add("### The one split that is stable - and still not usable")
    add("")
    add("| cohort (entry close vs its 200-day SMA) | in-sample mean pct (t) | holdout mean pct (t) | holdout n | holdout t needed n |")
    add("|---|---|---|---|---|")
    for name, label in (("above_sma200", "above SMA200"), ("below_sma200", "below SMA200")):
        c = rep["trend_split"]["cohorts"][name]
        add("| %s | %s (%s) | %s (%s) | %s | %s |" % (
            label,
            _f(c["in_sample"].get("mean_pct"), 3), _f(c["in_sample"].get("t"), 2),
            _f(c["holdout"].get("mean_pct"), 3), _f(c["holdout"].get("t"), 2),
            _f(c["holdout"].get("n"), 0), _f(c.get("required_n_at_holdout_effect"), 0)))
    add("")
    add(rep["trend_split"]["note"])
    add("")
    add("## 8. Risk")
    add("")
    add("The published %s pct max drawdown is an in-sample event (%s to %s). The holdout's own "
        "worst drawdown is %s pct, running %s to %s. The rule's risk problem is not the crash it "
        "catches - it is that the crash trade can stay open into a continuation." % (
            _f(rep["drawdown"]["all_pct"], 2), rep["drawdown"]["peak_date"],
            rep["drawdown"]["trough_date"], _f(rep["drawdown"]["holdout_pct"], 2),
            rep["drawdown"]["holdout_peak_date"], rep["drawdown"]["holdout_trough_date"]))
    add("")
    add("## 9. What this changes")
    add("")
    add("1. **Do not promote on the full-sample 3.607** and do not move the cut. Both are "
        "re-confirmed: the holdout t is %s against a bar of 2.24." % _f(r["t_holdout"], 3))
    add("2. **The holdout verdict is not evidence of death.** At the in-sample effect this "
        "design clears the bar %s pct of the time; at the observed effect, %s pct. Failing it "
        "is the expected outcome of a real edge about half the time." % (
            _f(100 * power["power_at_in_sample_effect"], 0),
            _f(100 * power["bootstrap_p_t_ge_bar"], 0)))
    add("3. **The rule is unresolvable by this gate on one panel.** t 2.24 at the observed "
        "effect needs about %s holdout trades, i.e. about %s years at %s trades/year. Two honest "
        "exits: file a pooled-panel variant (same rule, several equity indices/ETFs) as a NEW "
        "trial with its own forward clock, or retire the rule. Widening the panel buys trades at "
        "the same per-trade edge; it is not a filter and it must be counted in N." % (
            _f(power["required_n_at_holdout_effect"], 0),
            _f(power["required_n_at_holdout_effect"] / freq["holdout"]["trades_per_year"], 0),
            _f(freq["holdout"]["trades_per_year"], 1)))
    add("4. **The screen's DSR citation needs N attached** (section 5): 0.983 fails at N = %s "
        "under the screen's own convention and N = %s under the hub's, i.e. it survives only at "
        "N <= %s and N <= %s." % (
            _f(tc["breakeven_n"].get("screen_daily_all"), 0),
            _f(tc["breakeven_n"].get("hub_row_variance_all"), 0),
            _f((tc["breakeven_n"].get("screen_daily_all") or 1) - 1, 0),
            _f((tc["breakeven_n"].get("hub_row_variance_all") or 1) - 1, 0)))
    add("")
    add("## 10. Year by year")
    add("")
    add("![trades and mean net return by exit year](c3_trades_by_year.svg)")
    add("")
    add("| year | trades | dip days | mean net pct | win pct |")
    add("|---|---|---|---|---|")
    for row in rep["yearly"]:
        add("| %d | %d | %d | %s | %s |" % (
            row["year"], row["trades"], row["dip_days"],
            _f(row["mean_net_pct"], 2), _f(row["win_pct"], 0)))
    add("")
    add("_Reproduce: `python tools/c3_regime_diagnosis.py` (writes the JSON, this page and the "
        "chart). Verify: `python tests/test_c3_regime_diagnosis.py`._")
    add("")
    return "\n".join(L)


def render_svg(rep):
    yearly = rep["yearly"]
    cut_year = int(rep["subject"]["holdout"]["cut_exit_date"][:4])
    years = [r["year"] for r in yearly]
    y0, y1 = years[0], years[-1]
    W, H = 980, 420
    ml, mr, mt, mb = 56, 20, 34, 52
    pw, ph = W - ml - mr, H - mt - mb
    max_trades = max(r["trades"] for r in yearly) or 1
    means = [r["mean_net_pct"] for r in yearly if r["mean_net_pct"] is not None]
    lo_m = min(-2.0, math.floor(min(means)))
    hi_m = max(4.0, math.ceil(max(means)))

    def x(year):
        return ml + (year - y0) / max(1, (y1 - y0)) * pw

    def y_trade(v):
        return mt + ph - (v / max_trades) * ph * 0.94

    def y_mean(v):
        return mt + ph - (v - lo_m) / (hi_m - lo_m) * ph * 0.55 - ph * 0.12

    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
             'font-family="Helvetica,Arial,sans-serif" font-size="11">' % (W, H, W, H),
             '<rect width="100%" height="100%" fill="#ffffff"/>',
             '<text x="%d" y="18" font-size="13" font-weight="bold">C3 SPY-DIP-5D: trades per '
             'year (bars) and mean net pct per trade (red line), by exit year</text>' % ml,
             '<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="#f3f0ff"/>' % (
                 x(cut_year + 1), mt, x(y1) - x(cut_year + 1), ph),
             '<text x="%.1f" y="%d" fill="#6b5bd2">holdout (exit after %s)</text>' % (
                 x(cut_year + 1) + 4, mt + 12, rep["subject"]["holdout"]["cut_exit_date"]),
             '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#999" stroke-width="1"/>' % (
                 x(cut_year + 0.5), mt, x(cut_year + 0.5), mt + ph),
             '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#ccc" stroke-dasharray="3 3"/>'
             % (ml, y_mean(0), W - mr, y_mean(0)),
             '<text x="%d" y="%.1f" fill="#999" text-anchor="end">0</text>' % (ml - 4, y_mean(0) + 4)]
    bw = max(2.0, pw / max(1, (y1 - y0 + 1)) * 0.62)
    for r in yearly:
        cx = x(r["year"])
        top = y_trade(r["trades"])
        fill = "#7b68ee" if r["year"] > cut_year else "#3b3b6d"
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" opacity="0.85">'
                     '<title>%d: %d trades, %s dip days</title></rect>'
                     % (cx - bw / 2, top, bw, mt + ph - top, fill, r["year"], r["trades"],
                        r["dip_days"]))
    pts = []
    for r in yearly:
        if r["mean_net_pct"] is None:
            continue
        pts.append((x(r["year"]), y_mean(r["mean_net_pct"]), r))
    path = " ".join("%s%.1f,%.1f" % ("M" if i == 0 else "L", px, py)
                    for i, (px, py, _) in enumerate(pts))
    parts.append('<path d="%s" fill="none" stroke="#d64545" stroke-width="1.8"/>' % path)
    for px, py, r in pts:
        parts.append('<circle cx="%.1f" cy="%.1f" r="2.6" fill="#d64545">'
                     '<title>%d: mean %s pct/trade on %d trades</title></circle>'
                     % (px, py, r["year"], _f(r["mean_net_pct"], 2), r["trades"]))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333"/>' % (ml, mt + ph, W - mr, mt + ph))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333"/>' % (ml, mt, ml, mt + ph))
    step = max(1, max_trades // 5)
    for t in range(0, max_trades + 1, step):
        parts.append('<text x="%d" y="%.1f" text-anchor="end" fill="#555">%d</text>' % (
            ml - 6, y_trade(t) + 4, t))
    for tick in range(y0, y1 + 1, 4):
        parts.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#555">%d</text>' % (
            x(tick), H - 30, tick))
    parts.append('<text x="%d" y="%d" fill="#d64545" text-anchor="end">red line: mean net pct '
                 'per trade (0 %s, %s pct pct-axis)</text>' % (
                     W - mr, H - 8, _f(lo_m, 0), _f(hi_m, 0)))
    parts.append('</svg>')
    return "\n".join(parts)


# ------------------------------------------------------------------------------ main
def write_artifacts(rep):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, indent=1, sort_keys=False)
        fh.write("\n")
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_md(rep))
    with open(OUT_SVG, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_svg(rep))
    return [OUT_JSON, OUT_MD, OUT_SVG]


def main(argv=None):
    ap = argparse.ArgumentParser(description="C3 SPY-DIP-5D holdout/regime diagnosis")
    ap.add_argument("--check", action="store_true",
                    help="recompute and diff against the committed artifacts; nonzero on drift")
    args = ap.parse_args(argv)
    rep = diagnose()
    bad = rep["reproduction"]["mismatches_vs_published"]
    if bad:
        print("REPRODUCTION FAILED against the published screen:")
        for row in bad:
            print("  %s: published %s, got %s" % (row["field"], row["published"], row["reproduced"]))
        return 2
    if args.check:
        stale = []
        # the JSON carries a generation stamp; it is the one field that must not
        # make an otherwise identical artifact look stale
        if not os.path.exists(OUT_JSON):
            stale.append(os.path.relpath(OUT_JSON, ROOT))
        else:
            with open(OUT_JSON, encoding="utf-8") as fh:
                on_disk = json.load(fh)
            fresh = json.loads(json.dumps(rep))
            on_disk.pop("generated_utc", None)
            fresh.pop("generated_utc", None)
            if on_disk != fresh:
                stale.append(os.path.relpath(OUT_JSON, ROOT))
        for path, text in ((OUT_MD, render_md(rep)),
                           (OUT_SVG, render_svg(rep))):
            # compare on LF: a Windows checkout with core.autocrlf rewrites these on
            # checkout, and a line-ending difference is not a stale artifact
            on_disk = (open(path, encoding="utf-8").read().replace("\r\n", "\n")
                       if os.path.exists(path) else None)
            if on_disk != text:
                stale.append(os.path.relpath(path, ROOT))
        if stale:
            print("STALE artifacts (re-run without --check): %s" % ", ".join(stale))
            return 1
        print("artifacts current; every published figure reproduces")
        return 0
    written = write_artifacts(rep)
    print("wrote %s" % ", ".join(os.path.relpath(pth, ROOT) for pth in written))
    pw = rep["power"]
    print("holdout t %.3f vs bar %.2f | power at in-sample effect %.3f | required n %.0f | "
          "breakeven DSR N %s (screen) / %s (hub)" % (
              rep["reproduction"]["t_holdout"], MIN_T, pw["power_at_in_sample_effect"],
              pw["required_n_at_holdout_effect"],
              rep["trial_count"]["breakeven_n"].get("screen_daily_all"),
              rep["trial_count"]["breakeven_n"].get("hub_row_variance_all")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
