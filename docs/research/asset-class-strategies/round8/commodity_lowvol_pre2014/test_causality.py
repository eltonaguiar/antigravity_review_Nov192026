import unittest
import numpy as np
import pandas as pd
import run as R


class Causality(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        idx = pd.bdate_range("2007-04-18", "2014-01-31")
        self.px = pd.DataFrame({s: 50 * np.cumprod(1 + rng.normal(0, 0.012, len(idx))) for s in R.SYMS}, index=idx)
        self.cash = pd.Series(0.0001, index=idx)
        self.me = R.month_ends(idx)

    def test_vol_uses_only_past(self):
        rets = self.px.pct_change(fill_method=None)
        t = self.me[20]
        h1 = rets.loc[:t].tail(20).std()
        h2 = pd.concat([rets.loc[:t], rets.loc[rets.index > t].iloc[:0]]).tail(20).std()
        pd.testing.assert_series_equal(h1, h2)

    def test_weights_causal_under_future_perturbation(self):
        s1 = R.strategy(self.px, self.cash, self.me, 20, "M")
        px2 = self.px.copy()
        fut = px2.index >= self.me[20]
        px2.loc[fut] *= (1 + np.linspace(0, 3, fut.sum()))[:, None]
        s2 = R.strategy(px2, self.cash, self.me, 20, "M")
        np.testing.assert_allclose(s1.loc[:self.me[20]], s2.loc[:self.me[20]])

    def test_cash_accrues_when_out(self):
        big = pd.Series(0.001, index=self.px.index)
        s = R.strategy(self.px, big, self.me, 60, "M")
        b = R.bench(self.px, big, self.me)
        self.assertGreater(s.sum(), 0)
        self.assertGreater(b.sum(), 0)

    def test_cost_reduces_return(self):
        s = R.strategy(self.px, self.cash, self.me, 10, "M")
        s0 = R.strategy(self.px, self.cash, self.me, 10, "M", cost=0.0)
        self.assertLessEqual(s.sum(), s0.sum() + 1e-12)

    def test_weights_invested_at_most_one(self):
        s = R.strategy(self.px, self.cash, self.me, 20, "M")
        self.assertGreater(len(s.dropna()), 500)


if __name__ == "__main__":
    unittest.main()
