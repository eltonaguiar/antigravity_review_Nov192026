import unittest
import numpy as np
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


class Causality(unittest.TestCase):
    def setUp(self):
        self.px, self.cash = R.load()
        self.sig = R.signals(self.px)

    def test_signal_uses_only_past(self):
        for k, s in self.sig.items():
            trunc = self.px.iloc[:1200]
            s2 = R.signals(trunc)[k]
            pd.testing.assert_series_equal(s.iloc[:1200], s2, check_names=False)

    def test_position_lagged(self):
        s = R.simulate(self.px, self.cash, self.sig["V1_trend"])
        pos = self.sig["V1_trend"].astype(float).shift(1).fillna(0.0)
        ret = self.px.pct_change().fillna(0.0)
        turn = pos.diff().abs().fillna(pos.abs())
        expect = pos * ret + (1 - pos) * self.cash - turn * R.COST
        pd.testing.assert_series_equal(s, expect)

    def test_cash_accrues_when_out(self):
        s = R.simulate(self.px, self.cash, self.sig["V2_trend_vp40"])
        pos = self.sig["V2_trend_vp40"].astype(float).shift(1).fillna(0.0)
        out = pos == 0
        self.assertGreater(self.cash[out].sum(), 0)

    def test_cost_reduces_return(self):
        s = R.simulate(self.px, self.cash, self.sig["V3_trend_vp60"])
        s0 = R.simulate(self.px, self.cash, self.sig["V3_trend_vp60"], cost=0.0)
        self.assertLessEqual(s.sum(), s0.sum() + 1e-12)

    def test_benchmark_entry_cost(self):
        b = R.bench(self.px, self.cash)
        r = self.px.pct_change().fillna(0.0)
        self.assertAlmostEqual(float((b - r).iloc[0]), -R.COST, places=12)


if __name__ == "__main__":
    unittest.main()
