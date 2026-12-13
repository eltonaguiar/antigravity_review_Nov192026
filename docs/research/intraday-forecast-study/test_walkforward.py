import unittest

import numpy as np
import pandas as pd

import walkforward_horizons as wf


def synth(n=8000, seed=0):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))
    return pd.DataFrame({
        "open_time": pd.date_range("2026-01-01", periods=n, freq="5min", tz="UTC"),
        "close": close,
        "volume": rng.uniform(90, 110, n),
    })


class TestWalkforward(unittest.TestCase):
    def test_features_are_causal(self):
        df = synth()
        small = df.iloc[:4000].reset_index(drop=True)
        f_small = wf.build_features(small)
        f_big = wf.build_features(df).iloc[:4000].reset_index(drop=True)
        for col in wf.FEATURES:
            a = f_small[col].to_numpy(dtype=float)
            b = f_big[col].to_numpy(dtype=float)
            both_nan = np.isnan(a) & np.isnan(b)
            np.testing.assert_allclose(a[~both_nan], b[~both_nan], rtol=1e-9, atol=1e-12)

    def test_decisions_non_overlapping(self):
        df = synth()
        dec = wf.make_decisions(df, wf.build_features(df), 12)
        gaps = dec.decision.diff().dropna()
        self.assertTrue((gaps == wf.STEP * 12).all())

    def test_purge_embargo_gap(self):
        df = synth()
        horizon = 12
        dec = wf.make_decisions(df, wf.build_features(df), horizon)
        lo = len(dec) // 2
        te_start = dec.decision.iloc[lo]
        tr = dec.iloc[:lo][wf.train_mask(dec.iloc[:lo], te_start, horizon)]
        self.assertLessEqual(tr.target_time.max(), te_start - horizon * wf.STEP)
        # at least the purge+embargo rows were actually removed
        self.assertLess(len(tr), lo)


if __name__ == "__main__":
    unittest.main()
