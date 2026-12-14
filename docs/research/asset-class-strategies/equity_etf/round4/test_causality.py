import sys, os, unittest
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run as R4

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dec, cls.idx, _, _ = R4.load_all(); cls.cash = R4.L.cash_returns(cls.idx, 252)
    def test_decomposition_identity(self):
        for s in R4.ETFS:
            raw, _ = R4.load_raw(s); d = R4.decompose(raw).dropna()
            self.assertLess(np.abs((1 + d["on"]) * (1 + d["id"]) - (1 + d["cc"])).max(), 1e-12, s)
            self.assertGreater(len(d), 3000)
    def test_intraday_is_raw_close_over_open(self):
        raw, _ = R4.load_raw("SPY"); d = R4.decompose(raw)
        self.assertLess((d["id"] - (raw["close"] / raw["open"] - 1)).abs().max(), 1e-9)
    def test_feature_causality_decomposition(self):
        raw, _ = R4.load_raw("QQQ"); full = R4.decompose(raw)
        for cut in (500, 2000, 3500): pd.testing.assert_frame_equal(R4.decompose(raw.iloc[:cut]), full.iloc[:cut])
    def test_calendar_causality(self):
        idx = self.idx
        for cut in (800, 1500, 2600):
            sub = idx[:cut]; lastm = sub[-1].to_period("M"); ok = np.array([d.to_period("M") != lastm for d in sub])
            for name, f in (("tom", lambda i: R4.tom_hold(i, 2, 3)), ("tom4", lambda i: R4.tom_hold(i, 1, 4)), ("hall", lambda i: R4.hall_hold(i, [11, 12, 1, 2, 3, 4]))):
                np.testing.assert_array_equal(f(sub)[ok], f(idx)[:cut][ok], name)
    def test_ew_series_causal(self):
        Rr = pd.DataFrame({s: self.dec[s]["cc"] for s in R4.ETFS}); full = R4.ew_series(Rr, self.idx, 5e-4)
        sub = R4.ew_series(Rr.iloc[:1200], self.idx[:1200], 5e-4); np.testing.assert_allclose(sub.values[:1190], full.values[:1190], atol=1e-14)
    def test_cash_accrual_flat(self):
        ix = self.idx[:300]; risky = pd.Series(0.01, ix); c = self.cash.loc[ix]; s = R4.sim_hold(risky, np.zeros(300), c, 5e-4)
        np.testing.assert_allclose(s.values, c.values); self.assertGreater(c.sum(), 0)
        self.assertEqual(self.cash.iloc[0], 0.0)  # lagged: no rate known before the first obs
    def test_cash_is_lagged(self):
        dt = R4.L.load_dtb3(); d = self.idx[500]; prev = dt.reindex(dt.index.union(self.idx)).ffill().loc[self.idx[499]]
        self.assertAlmostEqual(self.cash.loc[d], prev / 100 / 252, 12)
    def test_cost_charge_switch(self):
        ix = self.idx[:10]; risky = pd.Series(0.0, ix); c0 = pd.Series(0.0, ix); h = np.array([0, 0, 1, 1, 1, 0, 0, 1, 0, 0.])
        s = R4.sim_hold(risky, h, c0, 1e-3); exp = -1e-3 * np.abs(np.diff(np.r_[0, h])); np.testing.assert_allclose(s.values, exp); self.assertAlmostEqual(-s.sum(), 1e-3 * 4)
    def test_cost_charge_leg_two_sides(self):
        ix = self.idx[:5]; leg = pd.Series(0.0, ix); s = R4.sim_leg(leg, pd.Series(0.0, ix), 5e-4, "overnight"); np.testing.assert_allclose(s.values, -1e-3)
    def test_tom_counts(self):
        h = R4.tom_hold(self.idx, 1, 3); m = pd.Series(h, self.idx).groupby(self.idx.to_period("M")).sum(); self.assertTrue((m.iloc[1:-1] >= 4).all() and (m.iloc[1:-1] <= 8).all())
        self.assertGreater(R4.tom_hold(self.idx, 1, 4).sum(), R4.tom_hold(self.idx, 1, 3).sum())
    def test_bonferroni(self): self.assertAlmostEqual(R4.ZPROG, 3.6934, 3)
if __name__ == "__main__": unittest.main(verbosity=2)

