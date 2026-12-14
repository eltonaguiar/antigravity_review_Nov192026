import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd, run as R
px, _, _ = R.run.load(True); px = px.ffill(limit=5); P = px[R.EQ]
cut = P.index[P.index.get_loc(pd.Timestamp("2018-06-27"))]
def test_weights_causal():
    Sf = R.sleeves(P); Pt = P.loc[:cut]; St = R.sleeves(Pt)
    for v in R.VARIANTS:
        a = R.weights(v, P, Sf).loc[:cut].values; b = R.weights(v, Pt, St).values
        assert np.allclose(a, b, atol=1e-12), (v, "look-ahead")
def test_sim_prefix_stable():
    rf = R.load_rf(P.index); fl = R.week_flags(P.index)
    W = R.weights("REV_f10", P, R.sleeves(P)); full, _ = R.simulate(W, P, rf, fl, 5e-4)
    Pt = P.loc[:cut]; Wt = R.weights("REV_f10", Pt, R.sleeves(Pt)); pre, _ = R.simulate(Wt, Pt, rf.loc[:cut], R.week_flags(Pt.index), 5e-4)
    assert np.allclose(full.loc[:pre.index[-2]].values, pre.iloc[:-1].values)
def test_one_bar_lag():
    rf = R.load_rf(P.index); fl = R.week_flags(P.index); W = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    i = np.where(fl)[0][300]; W.iloc[i, 0] = 1.0; only = np.zeros(len(P), bool); only[i] = True
    r, _ = R.simulate(W, P, rf * 0, only, 0); ret = P.iloc[:, 0].pct_change()
    assert r.loc[P.index[i + 1]] == 0 and abs(r.loc[P.index[i + 2]] - ret.iloc[i + 2]) < 1e-12
def test_vol_scale_uses_past_only():
    S = R.sleeves(P); i = P.index.get_loc(cut); P2 = P.copy(); P2.iloc[i + 1:] *= 3  # perturb the future
    a = R.weights("VMOM_15", P, S).loc[:cut].values; b = R.weights("VMOM_15", P2, R.sleeves(P2)).loc[:cut].values
    assert np.allclose(a, b, atol=1e-12)
if __name__ == "__main__":
    for f in (test_weights_causal, test_sim_prefix_stable, test_one_bar_lag, test_vol_scale_uses_past_only): f(); print("PASS", f.__name__)

