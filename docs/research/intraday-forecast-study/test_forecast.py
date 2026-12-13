import unittest

import numpy as np
import pandas as pd

import forecast


class ForecastTest(unittest.TestCase):
    def setUp(self):
        times = pd.date_range(forecast.START, forecast.END - forecast.STEP,
                              freq=forecast.STEP)
        i = np.arange(len(times))
        self.bars = pd.DataFrame({
            "open_time": times,
            "close": 100 + i * 0.001 + np.sin(i / 10),
            "volume": 10 + np.cos(i / 15),
        })

    def test_features_do_not_change_when_future_changes(self):
        changed = self.bars.copy()
        changed.loc[501:, "close"] *= 1.5
        changed.loc[501:, "volume"] *= 2
        before = forecast.dataset(self.bars, 36)
        after = forecast.dataset(changed, 36)
        np.testing.assert_allclose(before.loc[500, list(forecast.FEATURES)].astype(float),
                                   after.loc[500, list(forecast.FEATURES)].astype(float))
        self.assertNotEqual(before.loc[500, "target"], after.loc[500, "target"])

    def test_purge_and_nonoverlapping_test_labels(self):
        for horizon in forecast.HORIZONS:
            train, test = forecast.split_dataset(forecast.dataset(self.bars, horizon), horizon)
            self.assertLessEqual(train.target_time.max(), forecast.SPLIT)
            self.assertGreaterEqual(test.decision.min(), forecast.SPLIT)
            self.assertLessEqual(test.target_time.max(), forecast.END)
            self.assertTrue(((test.decision.iloc[1:].reset_index(drop=True) -
                              test.target_time.iloc[:-1].reset_index(drop=True))
                             >= pd.Timedelta(0)).all())


if __name__ == "__main__":
    unittest.main()
