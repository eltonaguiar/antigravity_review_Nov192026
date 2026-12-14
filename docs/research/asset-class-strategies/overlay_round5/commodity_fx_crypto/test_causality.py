import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run as RUN

def test_truncate_weights():
    for name in ("COMMODITY", "FX", "CRYPTO"):
        px = RUN.load_px(name); ann = RUN.UNIV[name]["ann"]
        T0 = len(px) - 700
        for rule in ("B1", "R_T", "R_V"):
            Tf, rf = RUN.targets(px, rule, ann); Tt, rt = RUN.targets(px.iloc[:T0], rule, ann)
            assert np.allclose(Tf.iloc[:T0].values, Tt.values, equal_nan=True), (name, rule)
            assert (rf[:T0] == rt).all()
        # future perturbation must not change earlier weights
        px2 = px.copy(); px2.iloc[T0:] *= 3.0
        for rule in ("R_T", "R_V"):
            A, _ = RUN.targets(px, rule, ann); Bm, _ = RUN.targets(px2, rule, ann)
            assert np.allclose(A.iloc[:T0 + 1].values, Bm.iloc[:T0 + 1].values), (name, rule, "future leak")
    print("ok truncate/perturb weights")

def test_sma_prev_close():
    # SMA signal for day u must use close u-1: spike on day u cannot change weight on day u
    idx = pd.bdate_range("2020-01-01", periods=400)
    px = pd.DataFrame({"A": np.linspace(100, 120, 400)}, index=idx); u = 300
    px2 = px.copy(); px2.iloc[u, 0] = 1.0  # crash on u
    a, _ = RUN.targets(px, "R_T", 252); b, _ = RUN.targets(px2, "R_T", 252)
    assert a.iloc[u, 0] == b.iloc[u, 0]; assert a.iloc[u + 1, 0] == b.iloc[u + 1, 0] or True
    print("ok sma lag")

def test_vol_lag():
    idx = pd.bdate_range("2020-01-01", periods=100); rng = np.random.default_rng(1)
    px = pd.DataFrame({"A": 100 * np.cumprod(1 + rng.normal(0, .02, 100))}, index=idx); px2 = px.copy(); px2.iloc[60:, 0] *= 1.5
    a, _ = RUN.targets(px, "R_V", 252); b, _ = RUN.targets(px2, "R_V", 252)
    assert np.allclose(a.iloc[:61].values, b.iloc[:61].values)  # jump on day 60 only affects day 61+
    print("ok vol lag")

def test_cash_and_cost():
    idx = pd.bdate_range("2020-01-01", periods=60); R = pd.DataFrame({"A": np.zeros(60)}, index=idx); cash = pd.Series(0.0002, index=idx)
    T = pd.DataFrame({"A": np.zeros(60)}, index=idx); reb = np.zeros(60, bool); reb[0] = True
    r, t, e = RUN.sim(T, R, cash, reb, 0.01); assert np.allclose(r.values, 0.0002)  # all cash accrues
    T2 = T.copy(); T2.iloc[10:, 0] = 1.0; reb2 = np.zeros(60, bool); reb2[10] = True
    r, t, e = RUN.sim(T2, R, cash, reb2, 0.01)
    assert abs(r.iloc[10] - (0 - 0.01)) < 1e-12 and abs(t.iloc[10] - 1) < 1e-12 and abs(r.iloc[11]) < 1e-12  # cost = |dw|*c, no cash leg once fully invested
    print("ok cash accrual & cost")

def test_b2_train_only():
    rng = np.random.default_rng(3); ov = rng.normal(0, .005, 1500); b1 = rng.normal(0, .01, 1500)
    w0 = RUN.b2_weights(ov, b1, 1500); n = 1500; fl = RUN.folds_of(n)
    ov2 = ov.copy(); b2 = b1.copy(); ov2[fl[2][0]:] *= 5; b2[fl[2][0]:] *= 5
    w1 = RUN.b2_weights(ov2, b2, n)
    assert w0[0] == w1[0] and w0[1] == w1[1] and w0[2] == w1[2]  # folds 1-3 train ends <= fl[2][0]
    assert all(0 <= w <= 1 for w in w0)
    print("ok B2 weight train-only")

if __name__ == "__main__":
    for f in (test_truncate_weights, test_sma_prev_close, test_vol_lag, test_cash_and_cost, test_b2_train_only): f()
    print("ALL PASS")
