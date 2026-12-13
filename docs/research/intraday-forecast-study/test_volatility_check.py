import unittest

import numpy as np
import pandas as pd

import volatility_check


class VolatilityCheckTest(unittest.TestCase):
    def test_future_changes_do_not_change_current_features(self):
        times = pd.date_range("2026-12-01", periods=850, freq="5min", tz="UTC")
        n = np.arange(len(times))
        bars = pd.DataFrame({
            "open_time": times,
            "close": 100 * np.exp(0.0001 * n + 0.005 * np.sin(n / 5)),
        })
        decision = times[720]
        original, _ = volatility_check.make_dataset(bars.copy())
        changed = bars.copy()
        changed.loc[changed.open_time >= decision, "close"] *= 1.1
        modified, _ = volatility_check.make_dataset(changed)
        cols = ["current", "day", "previous_day"]
        np.testing.assert_allclose(original.loc[decision, cols],
                                   modified.loc[decision, cols])
        self.assertNotEqual(original.loc[decision, "target"],
                            modified.loc[decision, "target"])


if __name__ == "__main__":
    unittest.main()
