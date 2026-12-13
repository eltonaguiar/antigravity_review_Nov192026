import numpy as np, pandas as pd, run
rng = np.random.default_rng(1)
idx = pd.bdate_range("2005-01-03", periods=900)
p = pd.DataFrame(np.exp(np.cumsum(rng.normal(0, .006, (900, 10)), axis=0)), index=idx, columns=run.PAIRS)
def test_causal():
    cut = 600
    for k, L in [(k, L) for k in ("TSM", "XSM", "VT") for L in run.LBS]:
        full = run.positions(p, k, L).iloc[:cut]
        trunc = run.positions(p.iloc[:cut], k, L)
        pd.testing.assert_frame_equal(full, trunc)
def test_future_change_no_effect():
    q = p.copy(); q.iloc[601:] *= 1.5
    pd.testing.assert_frame_equal(run.positions(p, "VT", 63).iloc[:600], run.positions(q, "VT", 63).iloc[:600])
def test_next_bar_return():
    w = run.positions(p, "TSM", 21); g, _ = run.strat_returns(p, w, 0)
    t = 400; exp = (w.iloc[t] * p.pct_change().iloc[t + 1]).sum()
    assert abs(g.iloc[t] - exp) < 1e-12
