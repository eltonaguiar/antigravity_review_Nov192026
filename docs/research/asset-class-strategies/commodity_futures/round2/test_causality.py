import numpy as np, pandas as pd, unittest
import run
r1 = run.r1

def make():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2015-01-01", periods=900)
    px = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, .01, (900, 6)), axis=0)), index=idx, columns=list("ABCDEF"))
    rates = pd.Series(np.where(np.arange(1200) % 17 == 0, np.nan, 2 + np.arange(1200) / 300.0),
                      index=pd.bdate_range("2014-06-02", periods=1200))
    return px, rates

class T(unittest.TestCase):
    def test_all_19_causal(self):
        px, rates = make()
        cash = run.cash_returns(px.index, rates); full = run.variants(px, r1.returns(px), cash)
        self.assertEqual(len(full), 19)
        for cut in (400, 517, 640, 777):
            p2 = px.iloc[:cut]; r2 = r1.returns(p2)
            c2 = run.cash_returns(p2.index, rates[rates.index <= p2.index[-1]])  # rates truncated too
            part = run.variants(p2, r2, c2)
            for k in full:
                np.testing.assert_allclose(full[k].iloc[:cut].fillna(0.0).values, part[k].fillna(0.0).values, atol=1e-12, err_msg=k)
            np.testing.assert_allclose(cash.iloc[:cut].values, c2.values, atol=1e-15)
    def test_cash_lag_and_ffill(self):
        idx = pd.bdate_range("2020-01-01", periods=6)
        rates = pd.Series([1.0, np.nan, 3.0, np.nan, np.nan, 6.0], index=idx)
        c = run.cash_returns(idx, rates.dropna()) * 252 * 100
        self.assertAlmostEqual(c.iloc[0], 0.0)      # no past data
        self.assertAlmostEqual(c.iloc[1], 1.0)      # day0 rate used on day1 (lag)
        self.assertAlmostEqual(c.iloc[2], 1.0)      # ffill, rate 3 not yet known
        self.assertAlmostEqual(c.iloc[3], 3.0)
        self.assertAlmostEqual(c.iloc[5], 3.0)      # 6.0 published day5, usable day6
    def test_cash_accrues_when_out(self):
        idx = pd.bdate_range("2020-01-01", periods=30)
        r = pd.DataFrame({"A": np.zeros(30)}, index=idx)
        w = pd.DataFrame({"A": np.zeros(30)}, index=idx)
        cash = pd.Series(0.0002, index=idx)
        g, n, t = run.simulate_c(w, r, 5e-4, cash)
        self.assertAlmostEqual(n.sum(), 0.0002 * 30)
        self.assertAlmostEqual(t.sum(), 0.0)
    def test_no_peek_in_sim(self):
        idx = pd.bdate_range("2020-01-01", periods=50)
        r = pd.DataFrame({"A": np.where(np.arange(50) % 2 == 0, .05, -.05)}, index=idx)
        w = (r > 0).astype(float)
        g, n, t = run.simulate_c(w, r, 0.0, pd.Series(0.0, index=idx))
        self.assertLess(g.iloc[1:].sum(), 0.0)
if __name__ == "__main__": unittest.main()
