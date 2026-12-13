import unittest, numpy as np, pandas as pd
import run

def synth(n=700, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2008-01-01", periods=n, freq="7D")  # Tuesdays if start is Tuesday
    idx = pd.DatetimeIndex([d + pd.Timedelta(days=(1 - d.weekday()) % 7) for d in idx])
    return pd.DataFrame({"spec": rng.normal(0, 1, n).cumsum() / 10, "comm": rng.normal(0, 1, n).cumsum() / 10}, index=idx)

class T(unittest.TestCase):
    def test_publication_lag_no_row_before_publication(self):
        df = synth(); self.assertTrue(all(d.weekday() == 1 for d in df.index))
        pos = pd.Series(np.arange(len(df), dtype=float), index=df.index)  # value = row number, unique tag
        days = pd.bdate_range(df.index[0], df.index[-1] + pd.Timedelta(days=14))
        daily = run.to_daily(pos, days)
        for d, v in daily.dropna().items():
            row = df.index[int(v)]
            self.assertGreaterEqual(d, row + pd.Timedelta(days=6), f"{d} used row {row} before Monday after Tuesday")
            self.assertGreater(d, row + pd.Timedelta(days=3))  # strictly after Friday publication
        # the Tuesday value is not visible on Tue..Sun after it, first visible Monday
        r0 = df.index[10]; v = pos.iloc[10]
        for k in range(0, 6):
            dd = r0 + pd.Timedelta(days=k)
            if dd in daily.index: self.assertNotEqual(daily[dd], v)
        self.assertEqual(daily[r0 + pd.Timedelta(days=6)], v)

    def test_weekly_features_causal(self):
        df = synth()
        for name in run.VARIANTS:
            full = run.weekly_positions(df, name)
            for cut in (400, 520, 650):
                part = run.weekly_positions(df.iloc[:cut], name)
                a = full.iloc[:cut]; 
                pd.testing.assert_series_equal(a, part, check_names=False)

    def test_daily_weights_causal_under_truncation(self):
        df = synth(); days = pd.bdate_range(df.index[0], df.index[-1])
        cut_day = days[2500]
        for name in ("contra_156", "trend_4", "comm_156", "combo_156"):
            full = run.to_daily(run.weekly_positions(df, name), days)
            tr = df[df.index + pd.Timedelta(days=run.PUB_LAG_DAYS) <= cut_day]  # only rows published by cut_day
            part = run.to_daily(run.weekly_positions(tr, name), days[:2501])
            pd.testing.assert_series_equal(full.iloc[:2501], part, check_names=False)

    def test_execution_next_bar(self):
        idx = pd.bdate_range("2020-01-01", periods=30)
        w = pd.DataFrame(0.0, index=idx, columns=["A"]); w.iloc[10, 0] = 1.0
        r = pd.DataFrame(0.0, index=idx, columns=["A"]); r.iloc[10, 0] = 0.5; r.iloc[11, 0] = 0.1
        _, net, _ = run.simulate(w, r, pd.Series(0.0, index=idx), 0.0)
        self.assertEqual(net.iloc[10], 0.0)           # weight set at t=10 does not earn r[10]
        self.assertAlmostEqual(net.iloc[11], 0.1)     # earns r[11]

if __name__ == "__main__": unittest.main()
