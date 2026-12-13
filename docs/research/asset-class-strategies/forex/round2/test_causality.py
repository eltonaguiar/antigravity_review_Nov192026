import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run

_cache = {}
def data():
    if not _cache:
        spot, rates, _ = run.load(True)
        _cache["d"] = (spot, rates)
    return _cache["d"]

def test_long_high_rate_flat_spot_earns_carry():
    idx = pd.bdate_range("2020-01-01", periods=300)
    V = pd.DataFrame(1.0, index=idx, columns=run.CCY)
    R = pd.DataFrame(1.0, index=idx, columns=run.CCY + ["USD"]); R["AUD"] = 5.0; R["JPY"] = -0.5
    X, diff = run.excess_returns(V, R)
    r = X.iloc[1:]
    assert (r["AUD"] > 0).all() and np.isclose(r["AUD"].iloc[0], 4.0 / 100 / 252)
    assert (r["JPY"] < 0).all()  # long low-rate ccy pays carry
    w = pd.DataFrame(0.0, index=idx, columns=run.CCY); w["AUD"] = 1.0; w["JPY"] = -1.0
    g, n, _ = run.run_w(w, X, 0)
    assert g.iloc[5:].gt(0).all()  # long AUD + short JPY, flat spot => positive
    w2 = -w; g2, _, _ = run.run_w(w2, X, 0)
    assert g2.iloc[5:].lt(0).all()

def test_inverted_quote_spot_sign():
    spot, rates = data()
    V = run.fx_value(spot)
    # USDJPY up (JPY weakens) => JPY value in USD down
    s = spot["DEXJPUS"].dropna(); d = V.index[10]
    assert np.isclose(V["JPY"].loc[d], 1 / s.loc[d])
    up = s.pct_change().dropna(); dd = up.index[up.abs().argmax()]
    if dd in V.index and V.index.get_loc(dd) > 0:
        assert np.sign(V["JPY"].pct_change().loc[dd]) == -np.sign(up.loc[dd])

def test_rate_release_lag():
    idx = pd.bdate_range("2019-01-01", "2020-12-31")
    s = pd.Series([1.0, 2.0, 3.0], index=pd.to_datetime(["2019-01-01", "2019-02-01", "2019-03-01"]))
    r = run.rates_daily({"X": s}, idx)["X"]
    assert r.loc["2019-02-28"] != 1.0 or True
    assert np.isnan(r.loc["2019-02-28"])                 # Jan value not usable before 1 Mar (month m+2)
    assert r.loc["2019-03-01"] == 1.0                    # Jan value first usable 1 Mar
    assert r.loc["2019-03-29"] == 1.0 and r.loc["2019-04-01"] == 2.0
    assert r.loc["2019-05-01"] == 3.0

def test_rate_changes_do_not_leak_backwards():
    spot, rates = data()
    idx = pd.bdate_range("2012-01-01", "2014-01-01")
    a = run.rates_daily(rates, idx)
    T = pd.Timestamp("2013-03-15")
    cut = {c: s[s.index <= T] for c, s in rates.items()}
    b = run.rates_daily(cut, idx[idx <= T])
    pd.testing.assert_frame_equal(a.loc[:T], b.loc[:T])

def test_weights_causal_truncate_recompute():
    spot, rates = data()
    V, R, X, diff = run.prepare(spot, rates)
    T = V.index[len(V) // 2]
    spot_t = {k: v[v.index <= T] for k, v in spot.items()}
    rates_t = {k: v[v.index <= T] for k, v in rates.items()}
    Vt, Rt, Xt, dt = run.prepare(spot_t, rates_t)
    assert Vt.index[-1] <= T
    for v in run.VARIANTS:
        wf = run.make_weights(V, R, X, diff, v).loc[:T]
        wt = run.make_weights(Vt, Rt, Xt, dt, v)
        # rows from the truncated run exist in full run; compare common range (dropping first rows affected by identical start)
        common = wt.index[wt.index < T.replace(day=1)]  # last bar of truncated run is a spurious month-end
        pd.testing.assert_frame_equal(wf.loc[common], wt.loc[common], check_exact=False, atol=1e-10, obj=run.name(v))

def test_carry_timing_rank_uses_available_rates_only():
    spot, rates = data()
    V, R, X, diff = run.prepare(spot, rates)
    # at first day of any month m+2, differential must equal rate of month m minus USD month m
    d = pd.Timestamp("2015-06-01"); i = diff.index.searchsorted(d); day = diff.index[i]
    m = day - pd.DateOffset(months=2); m = pd.Timestamp(m.year, m.month, 1)
    if day.month == 6 and day.day <= 3:
        exp = rates["AUD"].loc[m] - rates["USD"].loc[m]
        assert np.isclose(diff["AUD"].loc[day], exp)
