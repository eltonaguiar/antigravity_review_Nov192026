"""Statistics the external review asked for: deflated Sharpe, block bootstrap, honest p.

Three fixes over the simpler tests used earlier:

1. **Deflated Sharpe Ratio (DSR)** — Bailey & Lopez de Prado. It discounts a Sharpe
   for the number of trials, the variance of the trial Sharpes, and the skew and
   kurtosis of the returns. A rule passes when DSR > 0.95.
2. **Block bootstrap** — trades and daily returns cluster in time, so an IID
   bootstrap overstates confidence. This resamples blocks of a fixed length.
3. **Honest p-value** — p = (1 + #(null >= observed)) / (B + 1), so 300 books can
   never produce p = 0.0.

Usage from code:

    from stats_gate import dsr, block_bootstrap_ci, empirical_p

Nothing here fetches data or decides a strategy.
"""
from __future__ import annotations

import math

import numpy as np

EULER = 0.5772156649015329


def _norm_ppf(p: float) -> float:
    """Inverse normal CDF (Acklam's rational approximation, |err| < 1.2e-9)."""
    p = min(max(p, 1e-12), 1 - 1e-12)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
               ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > 1 - 0.02425:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
                ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / \
           (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def _norm_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def dsr(returns: np.ndarray, trial_sharpes: list[float] | None = None,
        n_trials: int | None = None) -> dict:
    """Deflated Sharpe Ratio of one return series.

    returns        per-period returns of the candidate rule
    trial_sharpes  per-period Sharpes of every trial in the family (optional)
    n_trials       number of trials when the trial Sharpes are not available
    """
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    T = len(r)
    if T < 30 or r.std(ddof=1) == 0:
        return {"dsr": None, "sr": None, "T": T, "why": "too few observations"}
    sr = float(r.mean() / r.std(ddof=1))
    skew = float(((r - r.mean()) ** 3).mean() / r.std(ddof=1) ** 3)
    kurt = float(((r - r.mean()) ** 4).mean() / r.std(ddof=1) ** 4)

    trials = trial_sharpes if trial_sharpes else []
    n = n_trials or max(len(trials), 1)
    var_sr = float(np.var(trials, ddof=1)) if len(trials) > 1 else (sr ** 2) / max(n, 1)
    if var_sr <= 0:
        var_sr = (sr ** 2) / max(n, 1)
    sr0 = math.sqrt(var_sr) * ((1 - EULER) * _norm_ppf(1 - 1.0 / n)
                               + EULER * _norm_ppf(1 - 1.0 / (n * math.e)))
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4.0 * sr ** 2))
    z = (sr - sr0) * math.sqrt(T - 1) / denom
    return {"dsr": round(_norm_cdf(z), 4), "sr": round(sr, 4), "sr0": round(sr0, 4),
            "T": T, "skew": round(skew, 3), "kurt": round(kurt, 3), "n_trials": n,
            "passes_dsr": bool(_norm_cdf(z) > 0.95)}


def block_bootstrap_ci(x: np.ndarray, stat, block: int = 20, draws: int = 2000,
                       seed: int = 13, ci: float = 0.05) -> dict:
    """Percentile CI of `stat` under a moving-block bootstrap."""
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    n = len(a)
    if n < block * 2:
        return {"lo": None, "hi": None, "draws": 0, "why": "series shorter than two blocks"}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(draws):
        starts = rng.integers(0, n - block, size=int(np.ceil(n / block)))
        idx = np.concatenate([np.arange(s, s + block) for s in starts])[:n]
        v = stat(a[idx])
        if v is not None and np.isfinite(v):
            vals.append(float(v))
    if not vals:
        return {"lo": None, "hi": None, "draws": 0}
    arr = np.array(vals)
    return {"lo": round(float(np.percentile(arr, ci * 100)), 4),
            "hi": round(float(np.percentile(arr, (1 - ci) * 100)), 4),
            "p50": round(float(np.percentile(arr, 50)), 4), "draws": len(vals)}


def empirical_p(null_values, observed: float) -> float:
    """p = (1 + #(null >= observed)) / (B + 1). Never zero."""
    a = np.asarray(list(null_values), dtype=float)
    if a.size == 0 or observed is None:
        return 1.0
    return float((1 + int((a >= observed).sum())) / (a.size + 1))


def series_quality(prices, max_identical: float = 0.02) -> dict:
    """Feed hygiene: a series whose closes repeat is not a market series.

    The external review asked for a hard reject above 2% identical closes. The
    SHIB file that produced a false lead was at 68%, and Binance SHIBUSDT is at
    1.3%, so 2% separates them.
    """
    import numpy as np
    import pandas as pd  # noqa: F401  (kept local so this module stays importable)
    a = np.asarray(prices, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 30:
        return {"identical_share": None, "ok": False, "why": "series too short"}
    share = float((np.diff(a) == 0).mean())
    return {"identical_share": round(share, 4), "threshold": max_identical,
            "ok": bool(share <= max_identical),
            "why": "" if share <= max_identical else "too many identical closes"}


def sharpe(x: np.ndarray) -> float | None:
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 3 or a.std(ddof=1) == 0:
        return None
    return float(a.mean() / a.std(ddof=1))
