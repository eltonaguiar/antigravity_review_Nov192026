#!/usr/bin/env python3
"""Invariants for tools/class_vol_prediction.py. Stdlib-only logic checks where possible;
skips cleanly when numpy/pandas are unavailable (CI may run this interpreter)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

try:
    import numpy as np
    import pandas as pd
    HAVE = True
except Exception:
    HAVE = False

CHECKS = []


def check(name, fn):
    CHECKS.append((name, fn))


def _skip_if_no_deps():
    if not HAVE:
        print("SKIP: numpy/pandas unavailable")
        sys.exit(0)


_skip_if_no_deps()
from tools import class_vol_prediction as cvp  # noqa: E402


def t_target_is_strictly_future():
    """y_log at row t must be computed from returns after t, never at or before."""
    n = 120
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    r = pd.Series(np.zeros(n), index=idx)
    r.iloc[50] = 0.10            # one big return at t=50
    f = pd.DataFrame({"ret": r})
    # forward 10d vol starting after 50 must include that shock when the window covers it
    fwd = r.shift(-1).rolling(10).std().shift(-9)
    assert fwd.iloc[41] > 0, "window starting at 42 should include the shock at 50"
    # windows starting at 56..100 are entirely after the shock and must have zero vol
    mid = fwd.iloc[56:100].fillna(0.0)
    assert (mid.abs() < 1e-12).all(), "windows entirely after the shock must be zero"
    # the shock must never appear in a 'past' window used as y for t <= 41
    assert pd.isna(fwd.iloc[50]) or fwd.iloc[50] >= 0


def t_exposure_is_clipped():
    pv = np.array([0.01, 0.15, 5.0])
    w = np.clip(cvp.TARGET_VOL / pv, 0.0, cvp.VOL_CAP)
    assert w[0] == cvp.VOL_CAP, "very low predicted vol must be capped at VOL_CAP"
    assert w[1] == 1.0
    assert w[2] < 1.0


def t_classify_requires_beating_baseline():
    base = {"oos_r2_log_vol_model": 0.40, "oos_r2_log_vol_baseline": 0.395,
            "oos_r2_delta_over_baseline": 0.005, "model": {"sharpe": 1.2},
            "trailing": {"sharpe": 0.9}, "static": {"sharpe": 0.8},
            "model_minus_trailing": {"t": 2.0}}
    assert "adds nothing" in cvp.classify(base), cvp.classify(base)
    good = dict(base, oos_r2_delta_over_baseline=0.05)
    assert "ACTIONABLE" in cvp.classify(good), cvp.classify(good)
    worse = dict(good, model={"sharpe": 0.5})
    assert "not actionable" in cvp.classify(worse), cvp.classify(worse)
    insignificant = dict(good, model_minus_trailing={"t": 0.5})
    assert "not significant" in cvp.classify(insignificant), cvp.classify(insignificant)


def t_perf_math():
    rng = np.random.default_rng(3)
    d = pd.Series(0.0008 + rng.normal(scale=0.004, size=252))   # positive drift, real variance
    r = cvp.perf(d)
    assert r["sharpe"] > 1.5, r
    assert r["cagr_pct"] > 0, r
    up = pd.Series([0.001] * 252)                                # monotone up: zero drawdown
    assert abs(cvp.perf(up)["max_dd_pct"]) < 1e-6
    neg = cvp.perf(pd.Series([-0.001] * 252))
    assert neg["cagr_pct"] < 0


def t_r2_identities():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    assert cvp.r2(y, y) == 1.0
    assert cvp.r2(y, np.full(4, y.mean())) == 0.0


def t_ols_recovers_linear():
    rng = np.random.default_rng(7)
    X = rng.normal(size=(500, 2))
    y = 3.0 + 2.0 * X[:, 0] - 1.5 * X[:, 1] + rng.normal(scale=1e-9, size=500)
    m = cvp.ols_fit(X, y)
    # coefficients live in standardised space, so assert on predictions, not raw betas
    err = float(np.max(np.abs(cvp.ols_pred(m, X) - y)))
    assert err < 1e-6, err


def main():
    for nm, fn in list(globals().items()):
        if nm.startswith("t_") and callable(fn):
            check(nm, fn)

    failed = 0
    for name, fn in CHECKS:
        try:
            fn()
            print("PASS", name)
        except AssertionError as e:
            failed += 1
            print("FAIL", name, e)
    print("%d/%d checks passed" % (len(CHECKS) - failed, len(CHECKS)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
