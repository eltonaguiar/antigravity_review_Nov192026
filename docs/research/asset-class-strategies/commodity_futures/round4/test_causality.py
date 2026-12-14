import sys, os, unittest
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lowvol_lib as L, run as R

class T(unittest.TestCase):
    def test_neg_price_zeroed(self):
        raw = pd.DataFrame({"A": [10., 5., -3., 4., 6.]}, index=pd.date_range("2020-01-01", periods=5))
        px, nb = R.clean_prices(raw); r = px.pct_change()["A"]
        self.assertEqual(nb, 2); self.assertAlmostEqual(r.iloc[2], 0.0); self.assertAlmostEqual(r.iloc[3], 0.0); self.assertAlmostEqual(r.iloc[1], -0.5); self.assertAlmostEqual(r.iloc[4], 0.5)
    def test_feature_causal(self):
        px, _, _ = R.load(R.FUT, "_F", "close", True); px = px.iloc[:1500]; k = 1000
        for v in ("W10_monthly", "W60_quarterly"):
            a = R.weights(v, px).iloc[:k]; b = R.weights(v, px.iloc[:k]); pd.testing.assert_frame_equal(a, b)
    def test_cash_accrual(self):
        idx = pd.bdate_range("2020-01-01", periods=5); c = L.cash_returns(idx, 252); self.assertEqual(len(c), 5); self.assertTrue((c >= 0).all())
        R_ = pd.DataFrame({"A": [0.0] * 5}, index=idx); W = pd.DataFrame({"A": 0.0, "CASH": 1.0}, index=idx); s, _ = L.simulate(W, R_, pd.Series(0.0004, index=idx), np.zeros(5, bool), 5e-4)
        self.assertAlmostEqual(float((1 + s).prod()), 1.0004 ** 5, places=9)
    def test_cost_charge(self):
        idx = pd.bdate_range("2020-01-01", periods=6); R_ = pd.DataFrame({"A": [0.0] * 6}, index=idx); W = pd.DataFrame({"A": 1.0, "CASH": 0.0}, index=idx)
        fl = np.zeros(6, bool); fl[1] = True; s, t = L.simulate(W, R_, pd.Series(0.0, index=idx), fl, 5e-4)
        self.assertAlmostEqual(t.sum(), 1.0); self.assertAlmostEqual(s.sum(), -5e-4)
    def test_next_bar(self):
        idx = pd.bdate_range("2020-01-01", periods=6); R_ = pd.DataFrame({"A": [0.1] * 6}, index=idx); W = pd.DataFrame({"A": 1.0, "CASH": 0.0}, index=idx)
        fl = np.zeros(6, bool); fl[1] = True; s, _ = L.simulate(W, R_, pd.Series(0.0, index=idx), fl, 0.0)
        self.assertEqual(list(s.values[:3]), [0.0, 0.0, 0.0]); self.assertAlmostEqual(s.iloc[3], 0.1)
    def test_halves_disjoint(self):
        i = pd.bdate_range("2020-01-01", periods=101); S = pd.Series(np.random.default_rng(1).normal(0, .01, 101), i); h = R.half_stats(S, S * 0.5, S, None, [(i[0], i[-1])], 50)
        self.assertEqual(h["first_half"]["n"] + h["second_half"]["n"], 101); self.assertLess(h["first_half"]["dates"][1], h["second_half"]["dates"][0])
if __name__ == "__main__": unittest.main(verbosity=2)
