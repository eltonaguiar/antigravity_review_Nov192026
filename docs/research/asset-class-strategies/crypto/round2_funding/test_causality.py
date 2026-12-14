import numpy as np, pandas as pd
import run

def mk(n=400, seed=1):
    rng = np.random.default_rng(seed); ix = pd.date_range("2021-01-01", periods=n, freq="8h")
    return pd.DataFrame(rng.normal(0.0001, 0.0002, (n, 3)), index=ix, columns=["A", "B", "C"])

def test_funding_sign_short_perp_earns_positive():
    ix = pd.date_range("2022-01-01", periods=4, freq="8h"); F = pd.DataFrame({"A": [0.001] * 4}, index=ix)
    B = pd.DataFrame({"A": [0.0] * 4}, index=ix); W = pd.DataFrame({"A": [1.0] * 4}, index=ix)
    n, g, t = run.carry(W, F, B, cost=0.0)
    assert np.allclose(g, 0.001)
    n2, g2, _ = run.carry(W, -F, B, cost=0.0); assert np.allclose(g2, -0.001)  # negative funding costs the short

def test_basis_sign_spot_minus_perp():
    ix = pd.date_range("2022-01-01", periods=2, freq="8h")
    sr = pd.Series([0.02, 0.0], index=ix); pr = pd.Series([0.03, 0.0], index=ix)
    assert np.isclose((sr - pr).iloc[0], -0.01)  # perp rallied more than spot -> short perp loses relative

def test_flat_funding_equal_returns_gives_exactly_minus_cost_on_turnover():
    ix = pd.date_range("2022-01-01", periods=6, freq="8h"); Z = pd.DataFrame({"A": [0.0] * 6}, index=ix)
    W = pd.DataFrame({"A": [0, 0.5, 0.5, 1.0, 0, 0]}, index=ix, dtype=float)
    n, g, t = run.carry(W, Z, Z, cost=0.0020)
    assert np.allclose(g, 0)
    assert np.allclose(n.values, -0.0020 * np.array([0, 0.5, 0, 0.5, 1.0, 0]))

def test_funding_bin_alignment():
    H = run.H8; t0 = 10 * H
    s = run.funding_to_bins(np.array([t0 + 5, t0 + H + 3]), np.array([0.1, 0.2]))  # jitter ms after boundary
    assert s.loc[t0 - H] == 0.1 and s.loc[t0] == 0.2

def test_signals_causal_truncation():
    F = mk(); k = 300
    for fn in (lambda x: run.w_thr(x, 0.0), run.w_top3, lambda x: run.trail_ann(x)):
        a = fn(F).iloc[:k]; b = fn(F.iloc[:k])
        pd.testing.assert_frame_equal(a, b)

def test_signal_excludes_own_bar_funding():
    F = mk(); F2 = F.copy(); F2.iloc[250] *= 100
    pd.testing.assert_frame_equal(run.w_thr(F, 0.0).iloc[:251], run.w_thr(F2, 0.0).iloc[:251])
    pd.testing.assert_frame_equal(run.w_top3(F).iloc[:251], run.w_top3(F2).iloc[:251])
