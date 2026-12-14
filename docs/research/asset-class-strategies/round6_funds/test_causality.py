import sys, os, unittest
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run as R

def panel(n=120, k=15, seed=3):
    rng = np.random.default_rng(seed); idx = pd.date_range("2000-01-31", periods=n, freq="ME")
    return pd.DataFrame(rng.normal(0.006, 0.04, (n, k)), index=idx, columns=[f"F{i}" for i in range(k)])

class T(unittest.TestCase):
    def test_rank_uses_only_past_and_skips_latest_month(self):
        Rm = panel()
        for kind in ("ret", "sharpe"):
            for Lb in (6, 12, 36):
                sc = R.scores(Rm, kind, Lb); m = 70
                R2 = Rm.copy(); R2.iloc[m:] = 9.0          # month m (the rebalance month) and all later months are changed
                self.assertTrue(np.allclose(R.scores(R2, kind, Lb).iloc[m].values, sc.iloc[m].values, equal_nan=True))   # latest month skipped
                R3 = Rm.copy(); R3.iloc[m - 1] += 0.5      # month m-1 IS used
                self.assertFalse(np.allclose(R.scores(R3, kind, Lb).iloc[m].values, sc.iloc[m].values))
                R4 = Rm.copy(); R4.iloc[m - Lb - 1] += 0.5   # month m-L-1 is outside the window
                self.assertTrue(np.allclose(R.scores(R4, kind, Lb).iloc[m].values, sc.iloc[m].values))
        sc = R.scores(Rm, "ret", 12); self.assertTrue(sc.iloc[:12].isna().all().all())   # needs a full window
    def test_truncate(self):
        Rm = panel(); full = R.scores(Rm, "sharpe", 12); part = R.scores(Rm.iloc[:80], "sharpe", 12)
        pd.testing.assert_frame_equal(full.iloc[:80], part)
    def test_next_month_return_and_top_quintile(self):
        Rm = panel(60, 15); sc = R.scores(Rm, "ret", 12); W, c = R.weights_from_scores(sc)
        row = W.iloc[30]; self.assertEqual(int((row > 0).sum()), 3); self.assertAlmostEqual(row.sum(), 1.0)  # ceil(15/5)=3 EW
        out, _ = R.sim(W, c, Rm, pd.Series(0.0, index=Rm.index), 0.0)
        self.assertAlmostEqual(out.iloc[31], float((W.iloc[30] * Rm.iloc[31]).sum()), places=12)          # weight at m earns r_{m+1}
        self.assertEqual(out.iloc[0], 0.0)
    def test_cash_accrual_when_too_few_funds(self):
        Rm = panel(60, 5); sc = R.scores(Rm, "ret", 12); W, c = R.weights_from_scores(sc)
        self.assertTrue((c.iloc[20:] == 1.0).all())   # < MIN_ELIG -> 100% cash
        cashr = pd.Series(0.003, index=Rm.index); out, tn = R.sim(W, c, Rm, cashr, 5e-4)
        self.assertAlmostEqual((1 + out.iloc[1:]).prod(), 1.003 ** 59, places=9); self.assertEqual(tn.sum(), 0.0)
    def test_cost_charge(self):
        Rm = panel(40, 15) * 0.0; sc = pd.DataFrame(np.tile(np.arange(15.0), (40, 1)), index=Rm.index, columns=Rm.columns); sc.iloc[:20] = np.nan
        W, c = R.weights_from_scores(sc); out, tn = R.sim(W, c, Rm, pd.Series(0.0, index=Rm.index), 5e-4)
        self.assertAlmostEqual(tn.sum(), 1.0, places=12); self.assertAlmostEqual(out.sum(), -5e-4, places=12)   # single entry, no later turnover (same top set)
    def test_rank_ic_perfect(self):
        Rm = panel(40, 15); sc = Rm.shift(-1).copy(); ic, sp = R.rank_ic(sc, Rm)
        self.assertTrue(np.allclose(ic.values, 1.0)); self.assertTrue((sp > 0).all())
if __name__ == "__main__": unittest.main(verbosity=2)
