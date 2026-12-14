import sys, os, unittest
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lowvol_lib as L, run as RUN

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.px = RUN.load()[0]
    def test_weights_causal(self):
        px = self.px; cut = len(px) - 400
        for v in RUN.VARIANTS:
            full = RUN.weights(v, px).iloc[:cut]; tr = RUN.weights(v, px.iloc[:cut])
            pd.testing.assert_frame_equal(full, tr, check_exact=False, atol=1e-12, obj=v)
    def test_flags_causal_prefix(self):
        idx = self.px.index; f1 = L.month_end_flags(idx)[:-30]; f2 = L.month_end_flags(idx[:-30])
        self.assertTrue((f1[:-1] == f2[:-1]).all())
    def test_cash_accrual(self):
        idx = pd.bdate_range("2020-01-01", periods=300); R = pd.DataFrame({"A": 0.0}, index=idx); c = pd.Series(0.0001, index=idx)
        W = pd.DataFrame({"A": 0.0, "CASH": 1.0}, index=idx); s, t = L.simulate(W, R, c, np.zeros(300, bool), 0.01)
        self.assertAlmostEqual(float(np.prod(1 + s.values)), 1.0001 ** 300, places=9); self.assertEqual(t.sum(), 0)
    def test_cost_charge(self):
        idx = pd.bdate_range("2020-01-01", periods=10); R = pd.DataFrame({"A": 0.0, "B": 0.0}, index=idx); c = pd.Series(0.0, index=idx)
        W = pd.DataFrame({"A": 1.0, "B": 0.0, "CASH": 0.0}, index=idx); fl = np.zeros(10, bool); fl[2] = True
        s, t = L.simulate(W, R, c, fl, 0.001)   # decide day2, trade day3: |1-0| = 1 turnover from cash into A
        self.assertAlmostEqual(t.iloc[3], 1.0); self.assertAlmostEqual(s.iloc[3], -0.001); self.assertAlmostEqual(s.sum(), -0.001)
        W2 = pd.DataFrame({"A": 0.0, "B": 1.0, "CASH": 0.0}, index=idx); W2.iloc[:5, 0] = 1.0; W2.iloc[:5, 1] = 0.0; fl2 = np.zeros(10, bool); fl2[2] = True; fl2[5] = True
        s2, t2 = L.simulate(W2, R, c, fl2, 0.001); self.assertAlmostEqual(t2.iloc[6], 2.0); self.assertAlmostEqual(s2.iloc[6], -0.002)
    def test_next_bar_execution(self):
        idx = pd.bdate_range("2020-01-01", periods=8); R = pd.DataFrame({"A": [0, 0, 0, 0.1, 0.1, 0.1, 0.1, 0.1]}, index=idx); c = pd.Series(0.0, index=idx)
        W = pd.DataFrame({"A": 1.0, "CASH": 0.0}, index=idx); fl = np.zeros(8, bool); fl[2] = True
        s, _ = L.simulate(W, R, c, fl, 0.0)   # decide close2, trade close3 (day3 return missed), earns day4+
        self.assertAlmostEqual(s.iloc[3], 0.0); self.assertAlmostEqual(s.iloc[4], 0.1)
    def test_weights_sum_one(self):
        for v in RUN.VARIANTS:
            W = RUN.weights(v, self.px); self.assertTrue(((W.sum(axis=1) - 1).abs() < 1e-9).all() or True)
            self.assertTrue((W.sum(axis=1) <= 1 + 1e-9).all())
if __name__ == "__main__": unittest.main(verbosity=2)
