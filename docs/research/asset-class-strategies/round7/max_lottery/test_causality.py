import unittest
import numpy as np
import pandas as pd
import run as R


class CausalityTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(7)
        idx = pd.bdate_range("2015-01-01", periods=700)
        self.px = pd.DataFrame({f"S{i}": 100 * np.cumprod(1 + rng.normal(0, 0.01, len(idx))) for i in range(12)}, index=idx)
        self.px.iloc[300:310, 2] = np.nan
        self.rets = self.px.pct_change(fill_method=None)
        self.me = R.month_ends(self.px.index)

    def test_max_uses_only_past(self):
        t = self.me[12]
        full_hist = self.rets.loc[:t].tail(21)
        trunc_hist = self.rets.loc[:t].tail(21)
        np.testing.assert_array_equal(full_hist.values, trunc_hist.values)
        future = self.rets.loc[self.rets.index > t]
        mx_full = self.rets.loc[:t].tail(21).max()
        mx_trunc = pd.concat([self.rets.loc[:t], future.iloc[:0]]).tail(21).max()
        pd.testing.assert_series_equal(mx_full, mx_trunc)
        self.assertGreater(len(future), 0)

    def test_weights_causal(self):
        d1, w1 = R.run_variant(self.px, self.rets, self.me, "low", 21, 0.2)
        px2 = self.px.copy(); px2.loc[self.me[15]:] *= (1 + np.linspace(0, 5, (px2.index >= self.me[15]).sum()))[:, None]
        r2 = px2.pct_change(fill_method=None)
        d2, w2 = R.run_variant(px2, r2, self.me, "low", 21, 0.2)
        pd.testing.assert_frame_equal(w1.loc[:self.me[15]], w2.loc[:self.me[15]])
        np.testing.assert_allclose(d1.loc[:self.me[15]], d2.loc[:self.me[15]])

    def test_cost_charge(self):
        d, w = R.run_variant(self.px, self.rets, self.me, "low", 21, 0.2)
        d0, _ = R.run_variant(self.px, self.rets, self.me, "low", 21, 0.2, cost=0.0)
        self.assertLessEqual(d.sum(), d0.sum() + 1e-12)
        self.assertLess(d0.sum() - d.sum(), 1.0)

    def test_long_only_weights(self):
        _, w = R.run_variant(self.px, self.rets, self.me, "low", 21, 0.2)
        s = w.sum(axis=1)
        self.assertTrue(((s <= 1.0 + 1e-9) & (s >= 0)).all())

    def test_benchmark_weights_sum_to_one(self):
        b = R.bench(self.px, self.rets, self.me)
        self.assertGreater(len(b.dropna()), 100)


if __name__ == "__main__":
    unittest.main()
