import unittest, numpy as np, pandas as pd
import run as R

C, _ = R.load_close()
F, SP, PP, _ = R.load_raw()
DF, FE = R.build_features(C, F, SP, PP)
RF = R.cash_series(C.index)

def feats_at(T):
    """recompute everything using only information available at the close of row T (00:00 UTC of T+1)."""
    c = C.loc[:T]; cut = int((pd.Timestamp(T) + pd.Timedelta(days=1)).timestamp() * 1000)
    f, sp, pp, _ = R.load_raw(cutoff_ms=cut)
    return c, R.build_features(c, f, sp, pp)

class Causal(unittest.TestCase):
    def test_features_and_weights(self):
        for T in ["2022-03-13", "2023-07-09", "2024-11-17", "2025-05-04"]:
            c, (df, fe) = feats_at(T)
            n = len(c)
            for nm in fe:
                a = fe[nm].iloc[:n]; b = FE[nm].loc[:T]
                pd.testing.assert_frame_equal(a, b, check_freq=False)
            pd.testing.assert_frame_equal(df, DF.loc[:T], check_freq=False)
            for sign in (1, -1):
                Va = R.variants_r304(c, fe, sign); Vb = R.variants_r304(C, FE, sign)
                for k in Va: pd.testing.assert_frame_equal(Va[k], Vb[k].loc[:T], check_freq=False)
            Va = R.variants_r305(c); Vb = R.variants_r305(C)
            for k in Va: pd.testing.assert_frame_equal(Va[k], Vb[k].loc[:T], check_freq=False)
            Va = R.variants_r306(c, df); Vb = R.variants_r306(C, DF)
            for k in Va: pd.testing.assert_frame_equal(Va[k], Vb[k].loc[:T], check_freq=False)

    def test_no_imputation_before_listing(self):
        self.assertTrue(DF["SOL"].loc[:"2020-09-12"].isna().all())
        self.assertTrue(FE["fund14d"]["SOL"].loc[:"2020-09-24"].isna().all())

    def test_cash_lag(self):
        r = pd.read_csv(R.FRED); r["observation_date"] = pd.to_datetime(r["observation_date"])
        d = pd.Timestamp("2024-03-12"); prev = r[r.observation_date < d].iloc[-1]
        v = float(prev["DTB3"]) / 100 / 252
        self.assertAlmostEqual(RF.loc[d], v, places=12)

class Engine(unittest.TestCase):
    def setUp(self):
        idx = pd.date_range("2024-01-01", periods=10)
        self.c = pd.DataFrame(100.0, index=idx, columns=["A", "B"])   # flat prices
        self.rf = pd.Series(0.001, index=idx)
    def nanw(self): return R.nan_frame(self.c)
    def test_cash_accrual(self):
        W = self.nanw()
        net, gross, turn = R.sim(self.c, W, self.rf, 20)
        np.testing.assert_allclose(net.values, 0.001); self.assertEqual(turn.sum(), 0)
    def test_cost_charge_entry_and_hold(self):
        W = self.nanw(); W.iloc[0] = [0.5, 0.5]
        net, gross, turn = R.sim(self.c, W, self.rf, 20)
        self.assertAlmostEqual(turn.iloc[0], 1.0); self.assertAlmostEqual(net.iloc[0], 0.0 - 1.0 * 20 / 1e4, places=12)  # all invested, flat prices
        np.testing.assert_allclose(net.iloc[1:].values, 0.0, atol=1e-15)  # fully invested, flat prices, no trades -> zero, no cost
    def test_partial_invest_cash_remainder(self):
        W = self.nanw(); W.iloc[0] = [0.5, 0.0]
        net, gross, _ = R.sim(self.c, W, self.rf, 20)
        self.assertAlmostEqual(gross.iloc[0], 0.5 * 0.001, places=12)
        self.assertAlmostEqual(net.iloc[0], 0.0005 - 0.5 * 20 / 1e4, places=12)
    def test_rotation_cost(self):
        W = self.nanw(); W.iloc[0] = [1.0, 0.0]; W.iloc[3] = [0.0, 1.0]
        _, _, turn = R.sim(self.c, W, self.rf, 20)
        self.assertAlmostEqual(turn.iloc[3], 2.0)
    def test_next_bar_return(self):
        c = self.c.copy(); c.iloc[1:, 0] = 110.0   # jump between row0 and row1
        W = self.nanw(); W.iloc[0] = [1.0, 0.0]
        _, gross, _ = R.sim(c, W, pd.Series(0.0, index=c.index), 0)
        self.assertAlmostEqual(gross.iloc[0], 0.10); self.assertAlmostEqual(gross.iloc[1], 0.0)
    def test_sunday_rebalance_picks_lowest(self):
        idx = pd.date_range("2024-01-01", periods=14)  # 2024-01-07 is Sunday
        c = pd.DataFrame(1.0, index=idx, columns=["A", "B", "C"]); sc = pd.DataFrame([[3.0, 1.0, 2.0]] * 14, index=idx, columns=c.columns)
        W = R.pick(c, sc, 2); row = W.loc["2024-01-07"].values
        np.testing.assert_allclose(row, [0, 0.5, 0.5]); self.assertTrue(W.loc["2024-01-08"].isna().all())

if __name__ == "__main__": unittest.main(verbosity=2)
