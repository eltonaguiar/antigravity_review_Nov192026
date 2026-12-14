import unittest, numpy as np, pandas as pd
import run as RUN

def synth(n=700, k=4, seed=1):
    rng = np.random.default_rng(seed); idx = pd.bdate_range("2010-01-01", periods=n)
    return pd.DataFrame(100 * np.cumprod(1 + rng.normal(3e-4, 0.01, (n, k)), axis=0), idx, columns=list("ABCD"))

class T(unittest.TestCase):
    def setUp(self): RUN.WARM = 300; self.px = synth(); self.cut = 560
    def _cmp(self, wt, rule):
        full = RUN.build(self.px, wt, rule); trunc = RUN.build(self.px.iloc[: self.cut], wt, rule)
        for key in ("ov", "b1"):
            a = full[key].loc[trunc[key].index]; b = trunc[key]
            # last row of truncated can differ only by the terminal-row flag; all earlier rows must match exactly
            np.testing.assert_allclose(a.values[:-1], b.values[:-1], atol=1e-12)
    def test_causal_all_four(self):
        for wt in ("EW", "IV"):
            for r in ("T", "V"): self._cmp(wt, r)
    def test_sma_uses_past_only(self):
        px = self.px; s1 = px.rolling(210).mean(); px2 = px.copy(); px2.iloc[400:] *= 3
        pd.testing.assert_frame_equal(s1.iloc[:400], px2.rolling(210).mean().iloc[:400])
    def test_vol_exposure_lag(self):
        # changing the last day's return must not change earlier overlay returns
        px = self.px.copy(); a = RUN.build(px, "EW", "V")["ov"]; px.iloc[-1] *= 1.5; b = RUN.build(px, "EW", "V")["ov"]
        np.testing.assert_allclose(a.values[:-1], b.values[:-1], atol=1e-12)
    def test_cash_accrual(self):
        n = 50; R = np.zeros((n, 2)); cash = np.full(n, 0.0002); T = np.zeros((n, 2)); fl = np.zeros(n, bool)
        net, g, t, h, _ = RUN.sim(R, cash, T, fl, 0.0005); np.testing.assert_allclose(net, 0.0002); self.assertEqual(t.sum(), 0)
    def test_cost_charge(self):
        n = 5; R = np.zeros((n, 2)); cash = np.zeros(n); T = np.tile([0.5, 0.5], (n, 1)); fl = np.array([1, 0, 0, 0, 0], bool)
        net, g, t, h, _ = RUN.sim(R, cash, T, fl, 0.0005)
        self.assertAlmostEqual(net[0], -0.0005); self.assertAlmostEqual(t[0], 1.0); self.assertEqual(net[1:].sum(), 0)  # cost only on risky turnover; earn from t+1
    def test_cash_switch_no_cost(self):
        R = np.zeros((3, 1)); T = np.array([[1.0], [0.0], [0.0]]); fl = np.array([1, 1, 0], bool)
        net, g, t, h, _ = RUN.sim(R, np.zeros(3), T, fl, 0.001); self.assertAlmostEqual(net[1], -0.001)  # selling 1.0 costs, buying cash free
    def test_b2_weight_train_only(self):
        px = synth(900); RUN.WARM = 300; d = RUN.build(px, "EW", "T"); n = len(d["ov"]); a, b = RUN.fold_bounds(n)[2]
        _, _, _, info = RUN.oos_b2(d); d2 = {k: v.copy() for k, v in d.items()}
        for k in ("ov", "b1"): d2[k].iloc[a - RUN.EMB:] *= 0.0 + np.random.default_rng(3).uniform(0.5, 1.5, len(d2[k]) - (a - RUN.EMB))
        _, _, _, info2 = RUN.oos_b2(d2); self.assertAlmostEqual(info[2]["w"], info2[2]["w"], places=12); self.assertNotAlmostEqual(info[3]["w"], info2[3]["w"])
    def test_b2_blend(self):
        b1 = pd.Series([0.01, -0.01]); c = pd.Series([0.0001, 0.0001]); np.testing.assert_allclose(RUN.b2_series(b1, c, 0.5).values, [0.00505, -0.00495])

if __name__ == "__main__": unittest.main(verbosity=2)
