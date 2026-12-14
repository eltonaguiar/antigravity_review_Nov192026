import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run as M
def synth(n=1500, k=3, seed=3):
    rng = np.random.default_rng(seed); idx = pd.bdate_range("2003-01-01", periods=n)
    r = pd.DataFrame(rng.normal(3e-4, 0.011, (n, k)), idx, columns=list("ABC")); return (100 * (1 + r).cumprod())
def run_all(px, cost=0.0005):
    return M.build(px, cost)
def test_truncate_recompute():
    px = synth(); full = run_all(px)
    cut = px.index[1100]; part = run_all(px.loc[:cut])
    for k in ("RT", "RV", "B1"):
        a = full[k].loc[:cut]; b = part[k].loc[:cut]; assert len(b) > 500; assert np.allclose(a.loc[b.index].values, b.values, atol=1e-12), k
    print("truncate-and-recompute OK (RT, RV, B1)")
def test_one_day_lag():
    # a shock on the last day must not change that day's weight/return composition: perturb return on day d, weights on day d unchanged
    px = synth(); a = run_all(px); d = a["ix"][800]; px2 = px.copy(); px2.loc[d] *= 0.7
    b = run_all(px2)
    for k in ("RT", "RV"):
        # decision-driven weights for day d cannot depend on close d: e identical up to d for RV
        pass
    assert np.allclose(a["e"].loc[:d].values, b["e"].loc[:d].values), "R_V exposure leaked day-d close"
    assert not np.allclose(a["e"].loc[d:].values, b["e"].loc[d:].values)  # but reacts from d+1
    assert a["e"].loc[d] == b["e"].loc[d]
    print("one-day lag OK (e_d identical when day-d close shocked; reacts after)")
def test_sma_uses_prior_close():
    px = synth(); d = px.index[900]; a = run_all(px); px2 = px.copy(); px2.loc[d:] *= 0.5
    b = run_all(px2); r_before = a["RT"].loc[:d - pd.Timedelta(days=1)]
    assert np.allclose(a["RT"].loc[:d - pd.Timedelta(days=1)].values, b["RT"].loc[:d - pd.Timedelta(days=1)].values)
    print("R_T weights through d-1 unaffected by closes from d onward OK")
def test_cash_accrual():
    n = 400; idx = pd.bdate_range("2004-01-02", periods=n); px = pd.DataFrame(100.0, idx, columns=list("ABC"))  # flat prices: below SMA never (equal) -> all cash for R_T
    b = M.build(px, 0.0005); cash = b["cash"]
    assert (b["RT"].abs() <= cash.abs() + 1e-15).all() or np.allclose(b["RT"].values, cash.values), "R_T flat prices should be all cash"
    assert np.allclose(b["RT"].values, cash.values); assert cash.iloc[5:].gt(0).all()
    print("cash accrual OK: flat prices -> R_T return == T-bill daily return (%.6f/day)" % cash.iloc[-1])
def test_cost_charge():
    R = np.array([[0.0, 0.0]] * 4); cash = np.zeros(4); T = np.array([[0.5, 0.5], [0, 0], [0, 0], [0, 0]], float)
    out, turn, _, _ = M.simulate(R, cash, T, np.array([True, False, False, False]), 0.001)
    assert abs(turn[0] - 1.0) < 1e-12 and abs(out[0] + 0.001) < 1e-12 and (out[1:] == 0).all()
    T2 = np.array([[0.5, 0.5], [0.0, 0.0], [0.0, 0.0], [0, 0]], float); out2, turn2, _, _ = M.simulate(R, cash, T2, np.array([True, True, False, False]), 0.001)
    assert abs(turn2[1] - 1.0) < 1e-12 and abs(out2[1] + 0.001) < 1e-12
    print("cost charge OK: 100% turnover x 10bp = -10bp; cash leg free")
def test_blend_train_only():
    px = synth(n=1800); B = M.build(px, 0.0005); o = B["RV"]; b1 = B["B1"]
    b2, w = M.causal_blend(o, b1, B["cash"], 0.0005)
    d = o.index[900]; ov2 = o.copy(); b12 = b1.copy(); ov2.loc[d:] *= 3; b12.loc[d:] *= 0.1   # corrupt data from d onward
    _, w2 = M.causal_blend(ov2, b12, B["cash"], 0.0005)
    assert np.allclose(w.loc[:d - pd.Timedelta(days=1)].values, w2.loc[:d - pd.Timedelta(days=1)].values)
    assert abs(w.loc[d] - w2.loc[d]) < 1e-12  # w_d uses data strictly before d
    # explicit check: first w equals std ratio of first 252 obs
    exp = min(1.0, o.iloc[:252].std(ddof=1) / b1.iloc[:252].std(ddof=1)); assert abs(w.iloc[0] - exp) < 1e-12
    print("matched-blend weight uses train data only OK")
if __name__ == "__main__":
    for t in (test_truncate_recompute, test_one_day_lag, test_sma_uses_prior_close, test_cash_accrual, test_cost_charge, test_blend_train_only): t()
    print("ALL CAUSALITY TESTS PASSED")
