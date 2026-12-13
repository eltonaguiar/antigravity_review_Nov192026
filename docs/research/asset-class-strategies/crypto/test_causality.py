import numpy as np, pandas as pd, run
c, _ = run.load(True)
def test_causal():
    full = run.variants(c)
    for cut in (900, 1500, 2100):
        part = run.variants(c.iloc[:cut])
        for k in full:
            a = full[k].iloc[:cut].fillna(0).values; b = part[k].fillna(0).values
            assert np.allclose(a, b), (k, cut)
def test_next_bar():
    # perturbing the final-day price must not change earlier net returns
    c2 = c.copy(); c2.iloc[-1] *= 3
    w = run.w_trend(c, 100); w2 = run.w_trend(c2, 100)
    a = run.port_returns(c, w, 20)[0].iloc[:-2]; b = run.port_returns(c2, w2, 20)[0].iloc[:-2]
    assert np.allclose(a, b)
if __name__ == "__main__": test_causal(); test_next_bar(); print("ok")
