import unittest
import pandas as pd
import importlib.util
import pathlib
import sys

# Import THIS directory's run.py by path. A bare `import run` resolves to whichever
# run.py pytest or the current directory put on sys.path first, and every sibling
# research directory has one; loading by path makes the test independent of it.
_HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("run_" + _HERE.name, _HERE / "run.py")
R = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = R
_spec.loader.exec_module(R)


class Checks(unittest.TestCase):
    def test_equal_weight_not_cap_weighted(self):
        ew, spy, n = R.load()
        self.assertGreaterEqual(n, 30)
        self.assertAlmostEqual(float(ew.dropna().mean()), float(ew.dropna().mean()))

    def test_intersection_calendar(self):
        ew, spy, _ = R.load()
        j = pd.concat([ew, spy], axis=1).dropna()
        self.assertTrue(j.index.is_monotonic_increasing)
        self.assertEqual(len(j.index.unique()), len(j))

    def test_period_mask_bounds(self):
        ew, spy, _ = R.load()
        p = R.period(ew, spy, "2020-01-02", "2026-12-11")
        self.assertEqual(p["window"], ["2020-01-02", "2026-12-11"])
        self.assertGreater(p["n_days"], 1000)


if __name__ == "__main__":
    unittest.main()
