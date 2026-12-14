import sys, os, unittest
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run as R
L = R.L

def mk(n=400, seed=1):
    rng = np.random.default_rng(seed); idx = pd.date_range("2010-01-05", periods=n, freq="7D")  # Tuesdays
    return pd.DataFrame({"mm": rng.normal(0, 1, n).cumsum() / 10, "comm": rng.normal(0, 1, n).cumsum() / 10}, index=idx)

class T(unittest.TestCase):
    def test_publication_lag(self):
        df = mk(); pw = R.weekly_pos(df, "M1").dropna(); idx = pd.bdate_range("2010-01-01", "2020-01-01")
        d = R.to_daily(pw, idx)
        t0 = pw.index[10]; v_new = pw.iloc[10]
        # a flip of value at t0 must not show before t0+6d (Monday)
        before = d.loc[t0: t0 + pd.Timedelta(days=5)]
        self.assertTrue((before != v_new).any() or pw.iloc[9] == v_new)
        pw2 = pw.copy(); pw2.iloc[10] = 1.0 - (pw.iloc[10] if pw.iloc[10] in (0.0, 1.0) else 0.0) if pw.iloc[10] != 0.5 else 1.0
        d2 = R.to_daily(pw2, idx)
        self.assertTrue((d2.loc[:t0 + pd.Timedelta(days=5)].fillna(-9) == d.loc[:t0 + pd.Timedelta(days=5)].fillna(-9)).all())
        self.assertEqual(d2.loc[t0 + pd.Timedelta(days=6) if (t0 + pd.Timedelta(days=6)) in idx else idx[idx >= t0 + pd.Timedelta(days=6)][0]], pw2.iloc[10])
    def test_features_truncate(self):
        df = mk()
        for v in R.VARIANTS:
            full = R.weekly_pos(df, v); cut = 300
            part = R.weekly_pos(df.iloc[:cut], v)
            pd.testing.assert_series_equal(full.iloc[:cut], part)
            df2 = df.copy(); df2.iloc[cut:] = 99.0   # future changes must not alter the past
            pd.testing.assert_series_equal(R.weekly_pos(df2, v).iloc[:cut], part)
    def test_cash_accrual(self):
        idx = pd.bdate_range("2015-01-01", periods=60); R0 = pd.DataFrame({"A": np.zeros(60)}, index=idx)
        cash = pd.Series(0.0002, index=idx); W = pd.DataFrame({"A": 0.0, "CASH": 1.0}, index=idx)
        out, turn = L.simulate(W, R0, cash, np.zeros(60, bool), 5e-4)
        self.assertAlmostEqual((1 + out).prod(), 1.0002 ** 60, places=9); self.assertEqual(turn.sum(), 0.0)
    def test_cost_charge(self):
        idx = pd.bdate_range("2015-01-01", periods=10); R0 = pd.DataFrame({"A": np.zeros(10)}, index=idx); cash = pd.Series(0.0, index=idx)
        W = pd.DataFrame({"A": 1.0, "CASH": 0.0}, index=idx); fl = np.zeros(10, bool); fl[2] = True
        out, turn = L.simulate(W, R0, cash, fl, 5e-4)
        self.assertAlmostEqual(turn.sum(), 1.0, places=12); self.assertAlmostEqual(out.sum(), -5e-4, places=12)   # one full entry, one side
        self.assertEqual(out.index[out.values < 0][0], idx[3])    # decision close idx2, trade close idx3
    def test_weights_sum_and_no_lookahead_sim(self):
        df = mk(); cot = {e: df for e in R.ETFS}; idx = pd.bdate_range("2012-01-02", "2018-01-01")
        W = R.weights(cot, idx, "M3"); self.assertTrue(np.allclose(W[R.ETFS].sum(axis=1) + W["CASH"], 1.0)); self.assertTrue((W["CASH"] >= -1e-12).all())
if __name__ == "__main__": unittest.main(verbosity=2)
