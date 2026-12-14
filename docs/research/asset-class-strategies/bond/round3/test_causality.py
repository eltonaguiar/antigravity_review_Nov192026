import sys, os, importlib.util
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
s = importlib.util.spec_from_file_location("r3", os.path.join(HERE, "run.py")); r3 = importlib.util.module_from_spec(s); s.loader.exec_module(r3)
px, _ = r3.load()

def test_zscore_causal():
    for W in (60, 126, 252):
        pd.testing.assert_series_equal(r3.zscore(px, W).iloc[:3000], r3.zscore(px.iloc[:3000], W))

def test_weights_causal():
    for k, f in r3.variants().items():
        pd.testing.assert_frame_equal(f(px).iloc[:3000], f(px.iloc[:3000]))

def test_weights_sum_and_signs():
    w = r3.weights(px, 126, "MR"); assert np.allclose(w.sum(axis=1), 1)
    z = r3.zscore(px, 126); m = z < -1; assert (w.loc[m, "TIP"] == 1).all()
    w2 = r3.weights(px, 126, "MOM"); assert (w2.loc[m, "IEF"] == 1).all()

def test_cash_accrual_and_cost():
    idx = pd.bdate_range("2020-01-01", periods=6); p = pd.DataFrame({"A": [100.0] * 6}, index=idx)
    w = pd.DataFrame(0.0, index=idx, columns=["A"]); cash = pd.Series(0.001, index=idx)
    net, gross, turn = r3.r2.pnl(p, w, 0.0003, cash)
    assert np.allclose(gross, 0.001) and turn.sum() == 0
    w.iloc[:] = 1.0
    net, gross, turn = r3.r2.pnl(p, w, 0.0003, cash)
    assert abs(turn.sum() - 1) < 1e-12 and abs((gross - net).sum() - 0.0003) < 1e-12
    assert abs(gross.iloc[2]) < 1e-12 and abs(gross.iloc[1] - 0.001) < 1e-12

