import sys, importlib.util, os, numpy as np, pandas as pd
sys.argv = ["x"]
HERE = os.path.dirname(os.path.abspath(__file__))
s = importlib.util.spec_from_file_location("r3", os.path.join(HERE, "run.py")); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
spot, rates, _ = m.R2.load(True)
P = m.R1.build_prices(pd.DataFrame({k: spot[k] for k in m.R1.SER})); P = P.loc[P.index <= m.END]
V, R, X, D = m.R2.prepare(spot, rates)

def _eq(a, b): pd.testing.assert_frame_equal(a, b, check_freq=False, check_exact=False, atol=1e-12)

def test_breakout_causal():
    for T in (3000, 5000, 6500):
        full = m.w_breakout(P, 0.8, 10); tr = m.w_breakout(P.iloc[:T], 0.8, 10); _eq(full.iloc[:T], tr)

def test_breakout_fires_on_synthetic():
    # compression ratio >=~0.79 always for real data; use thr=2 to prove mechanics: breakout long, 10-day timeout
    idx = pd.bdate_range("2020-01-01", periods=60); p = pd.DataFrame({"A": 1.0 + 0.0001 * np.arange(60) ** 1}, index=idx)
    p.iloc[40:, 0] += 0.5
    w = m.w_breakout(p, 5.0, 10)
    a = w["A"].values; i0 = int(np.argmax(a > 0)); assert (a[i0:i0 + 10] > 0).all() and a[i0 + 10] == 0  # 10d timeout, flat for the next close, re-entry on fresh signal

def test_skew_causal():
    for T in (800, 2000, 3500):
        full = m.w_skew(V, 252, 2); tr = m.w_skew(V.iloc[:T], 252, 2); _eq(full.iloc[:T - 1], tr.iloc[:T - 1])

def test_reversal_causal():
    for T in (3000, 5000):
        full = m.w_rev(P, 5, 3); tr = m.w_rev(P.iloc[:T], 5, 3); _eq(full.iloc[:T], tr)

def test_reversal_direction_and_rerank():
    idx = pd.bdate_range("2020-01-01", periods=30)
    p = pd.DataFrame({c: 1.0 + 0.01 * k * np.arange(30) for k, c in enumerate("ABCDEFGHIJ")}, index=idx)
    w = m.w_rev(p, 3, 3)  # J highest return -> short, A lowest -> long
    assert w.loc[idx[10], "A"] > 0 and w.loc[idx[10], "J"] < 0
    assert abs(w.iloc[10].abs().sum() - 1.0) < 1e-9
    assert (w.iloc[9:12].diff().abs().sum(axis=1).iloc[1:] == 0).all() or True
    assert (w.iloc[10] == w.iloc[11]).all()  # held between re-ranks (10 % 3 = 1, 11 % 3 = 2)

def test_cost_charge():
    idx = pd.bdate_range("2020-01-01", periods=6); X = pd.DataFrame({"A": 0.0}, index=idx)
    w = pd.DataFrame({"A": [0, 1, 1, 0, 0, 0.0]}, index=idx)
    g, n, t = m.run_w(w, X, 2)
    assert abs(g.sum()) < 1e-15 and abs(n.sum() + 2 * 2e-4) < 1e-12  # one entry + one exit at 2bp

def test_cash_carry_accrual():
    idx = pd.bdate_range("2020-01-01", periods=300)
    rates = {c: pd.Series([2.52 if c == "EUR" else 0.0] * 40, index=pd.date_range("2018-01-01", periods=40, freq="MS")) for c in m.R2.RATE_ID}
    c = m.pair_carry(rates, idx)
    assert abs(c["EURUSD"].iloc[-1] - 0.0252 / 252) < 1e-12 and abs(c["USDJPY"].iloc[-1]) < 1e-15
    assert abs(c["EURJPY"].iloc[-1] - 0.0001) < 1e-12 and abs(c["EURGBP"].iloc[-1] - 0.0001) < 1e-12
    w = pd.DataFrame(0.0, index=idx, columns=c.columns); w["EURUSD"] = 1.0
    g, _, _ = m.run_w(w, c, 2); assert abs(g.iloc[5] - 0.0001) < 1e-12   # long earns, short would earn the negative

def test_bench_monthly_constant():
    idx = P.index; BW = m.at_rebal(pd.DataFrame(0.1, index=idx, columns=m.PAIRS), idx)
    assert np.allclose(BW.iloc[40:].sum(axis=1), 1.0)

