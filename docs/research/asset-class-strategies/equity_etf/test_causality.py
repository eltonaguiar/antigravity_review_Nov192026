import numpy as np, pandas as pd, run
px, _, _ = run.load(True); px = px.ffill(limit=5)
cols = run.ETF; cut = px.index[px.index.get_loc(pd.Timestamp("2018-06-29"))]
def test_all_variants_causal():
    for cs in (run.ETF, run.EQ):
        for vn in run.VARIANTS:
            full = run.target_weights(vn, px, cs); tr = run.target_weights(vn, px.loc[:cut], cs)
            a = full.loc[:cut].values; b = tr.values
            assert np.allclose(a, b, atol=1e-12), (vn, "look-ahead")
def test_sim_prefix_stable():
    w = run.target_weights("TREND_MA200_SHY", px, cols); full, _ = run.simulate(w, px, cols, 5e-4)
    pre, _ = run.simulate(run.target_weights("TREND_MA200_SHY", px.loc[:cut], cols), px.loc[:cut], cols, 5e-4)
    assert np.allclose(full.loc[:pre.index[-2]].values, pre.iloc[:-1].values)
def test_one_bar_lag():
    # a signal turning on at month-end close i must not earn the return of day i or i+1
    p = px.loc[:, cols].copy(); w = pd.DataFrame(0.0, index=px.index, columns=cols + [run.FALL]); i = np.where(run.rebal_flags(px.index))[0][100]
    w.iloc[i, 0] = 1.0; r, _ = run.simulate(w, px, cols, 0)
    ret = px[cols[0]].pct_change()
    assert r.loc[px.index[i + 1]] == 0 and abs(r.loc[px.index[i + 2]] - ret.iloc[i + 2]) < 1e-12
if __name__ == "__main__":
    for f in (test_all_variants_causal, test_sim_prefix_stable, test_one_bar_lag): f(); print("PASS", f.__name__)
