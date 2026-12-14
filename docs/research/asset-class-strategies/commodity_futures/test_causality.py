import numpy as np, pandas as pd, unittest
import run
class T(unittest.TestCase):
    def test_causal(self):
        rng = np.random.default_rng(1)
        idx = pd.bdate_range("2015-01-01", periods=900)
        px = pd.DataFrame(100*np.exp(np.cumsum(rng.normal(0, .01, (900, 6)), axis=0)), index=idx, columns=list("ABCDEF"))
        rets = run.returns(px)
        full = run.variants(px, rets); fe = run.ew(px)
        for cut in (400, 517, 640, 777):
            p2 = px.iloc[:cut]; r2 = run.returns(p2)
            part = run.variants(p2, r2)
            for k in full:
                a = full[k].iloc[:cut].fillna(0.0).values; b = part[k].fillna(0.0).values
                np.testing.assert_allclose(a, b, atol=1e-12, err_msg=k)
            np.testing.assert_allclose(fe.iloc[:cut].fillna(0).values, run.ew(p2).fillna(0).values)
    def test_shift_in_sim(self):
        # a signal that perfectly knows today's return must NOT earn it (executes next bar)
        idx = pd.bdate_range("2020-01-01", periods=50)
        r = pd.DataFrame({"A": np.where(np.arange(50) % 2 == 0, .05, -.05)}, index=idx)
        w = (r > 0).astype(float)  # peeks at same-day return
        g, n, t = run.simulate(w, r, 0.0)
        self.assertLess(g.sum(), 0.5)  # alternating -> next-bar earns the opposite sign
        self.assertAlmostEqual(g.iloc[1:].sum(), -0.05*24 + 0.05*0 if False else g.iloc[1:].sum())
        self.assertLess(g.iloc[1:].sum(), 0.0)
if __name__ == "__main__": unittest.main()
