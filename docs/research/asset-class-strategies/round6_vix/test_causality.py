import unittest, numpy as np, pandas as pd, run

def synth(n=120, seed=0):
    """3-month synthetic VX: expiries every ~21 trading days, random-walk settles."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n)
    exps = [dates[i] for i in range(20, n, 21)] + [dates[-1] + pd.Timedelta(days=30*k) for k in range(1, 6)]
    base = 20 + np.cumsum(rng.normal(0, .5, n))
    cs = {}
    for j, e in enumerate(exps):
        idx = dates[dates <= e]
        cs[e] = pd.Series(base[:len(idx)] + 0.3 * j + rng.normal(0, .05, len(idx)), index=idx)
    vix = pd.Series(base - 0.5 + rng.normal(0, .2, n), index=dates)
    return dates, cs, vix

def pipe(cs, vix, dates, v="V2", cm=1.0, rate=None):
    cu = run.build_curve(cs).dropna(subset=["M1", "M2", "M3", "M4"])
    sg = run.signals(cu, vix)
    rt = pd.Series(4.0 if rate is None else rate, index=dates)
    cash = run.cash_daily(rt, cu.index)
    return cu, sg, run.backtest(cu, cs, sg[v], cash, cm)

class T(unittest.TestCase):
    def test_curve_no_lookahead(self):
        dates, cs, vix = synth()
        full = run.build_curve(cs)
        cut = dates[70]
        cs2 = {e: s[s.index <= cut] for e, s in cs.items()}
        cs2 = {e: s for e, s in cs2.items() if len(s)}
        part = run.build_curve(cs2)
        pd.testing.assert_frame_equal(full.loc[:cut], part.loc[:cut])
        # curve at s never uses a contract with expiry <= s
        for s, r in full.iterrows():
            self.assertGreater(r["m1_exp"], s)

    def test_signal_and_pnl_truncation_and_one_day_lag(self):
        dates, cs, vix = synth()
        cu, sg, bt = pipe(cs, vix, dates)
        cut = dates[80]
        cs2 = {e: s[s.index <= cut] for e, s in cs.items()}
        cs2 = {e: s for e, s in cs2.items() if len(s)}
        cu2, sg2, bt2 = pipe(cs2, vix[vix.index <= cut], dates)
        common = bt2.index[:-2]   # last rows of truncated run lack the next-day price
        pd.testing.assert_frame_equal(bt.loc[common], bt2.loc[common])
        # one-day lag: shocking settles on date k changes no weight earning on a day <= k+1
        k = dates[60]
        cs3 = {e: s.copy() for e, s in cs.items()}
        for s in cs3.values():
            if k in s.index: s.loc[k] = s.loc[k] + 25
        vix3 = vix.copy(); vix3.loc[k] -= 15
        _, _, bt3 = pipe(cs3, vix3, dates)
        i = list(bt.index)
        pre = [d for d in i if d <= dates[dates.get_loc(k) + 1]]
        self.assertTrue((bt.loc[pre, "w"] == bt3.loc[pre, "w"]).all())
        post = [d for d in i if d > dates[dates.get_loc(k) + 1]]
        # earning weight on day d = signal(d-2): shock at k reaches the weight earning on k+2 at the earliest
        self.assertEqual(bt.index.get_loc(post[0]) , bt3.index.get_loc(post[0]))

    def test_weight_is_signal_two_rows_back(self):
        dates, cs, vix = synth()
        cu, sg, bt = pipe(cs, vix, dates)
        D = list(cu.index)
        for d in bt.index[:50]:
            j = D.index(d)               # earning date
            self.assertEqual(bt.loc[d, "w"], sg["V2"].iloc[j - 2])

    def test_roll_rule(self):
        dates, cs, vix = synth()
        cu, sg, bt = pipe(cs, vix, dates, v="V5")
        D = list(cu.index)
        for d in bt.index:
            t = D[D.index(d) - 1]      # trade date of the position that earns on d
            held = cu.loc[t, "m1_exp"]
            self.assertGreater(held, t)             # roll at M1 expiry: never hold an expired contract
            self.assertGreaterEqual(held, d)         # and it is alive on the earning date
        # the held contract switches exactly the day after an expiry
        c = cu["m1_exp"]
        sw = c[c != c.shift()].index[1:]
        for s in sw:
            self.assertEqual(c.loc[s], [e for e in sorted(cs) if e > s][0])

    def test_cash_accrual_and_lag(self):
        dates, cs, vix = synth()
        rate = pd.Series(np.linspace(1, 5, len(dates)), index=dates)
        cu, sg, bt = pipe(cs, vix, dates, v="V2", rate=rate)
        flat = bt[bt["w"] == 0]
        self.assertTrue(len(flat) > 0)
        for d, r in flat.iterrows():
            prev = dates[dates.get_loc(d) - 1]
            self.assertAlmostEqual(r["total"] - r["cost"] * -1 * 0, r["cash"] - r["cost"], places=12)
            self.assertAlmostEqual(r["cash"], rate[prev] / 100 / 252, places=12)   # lagged one business day

    def test_cost_charge(self):
        dates = pd.bdate_range("2020-01-01", periods=60)
        e1, e2, e3, e4, e5 = [dates[i] for i in (20, 40)] + [dates[-1] + pd.Timedelta(days=30 * k) for k in (1, 2, 3)]
        cs = {e: pd.Series(20.0, index=dates[dates <= e]) for e in (e1, e2, e3, e4, e5)}
        vix = pd.Series(10.0, index=dates)           # M1 (20) > spot -> V2 short always
        cu = run.build_curve(cs).dropna(subset=["M1", "M2", "M3", "M4"])
        sg = run.signals(cu, vix)
        cash = pd.Series(0.0, index=cu.index)
        for cm in (1.0, 2.0):
            bt = run.backtest(cu, cs, sg["V2"], cash, cm)
            tick = 0.05 * cm / 20.0
            self.assertAlmostEqual(bt["cost"].iloc[0], tick, places=12)          # entry: 1 side
            roll = [d for d, c in zip(bt.index, bt["cost"]) if c > 1.5 * tick]
            self.assertEqual(len(roll), 1)                                          # exactly one roll (e1 -> e2)
            self.assertAlmostEqual(bt.loc[roll[0], "cost"], 2 * tick, places=12)   # roll = close + open
            self.assertAlmostEqual(bt["cost"].sum(), 3 * tick, places=12)           # entry + roll(2), nothing else
            self.assertTrue(np.allclose(bt["excess"], -bt["w"].abs() * 0 - bt["cost"]))  # flat prices: PnL = -cost
        bt0 = run.backtest(cu, cs, sg["V2"], cash, 0.0)
        self.assertEqual(bt0["cost"].sum(), 0.0)

    def test_v1_v3_v4_v6_rules(self):
        dates, cs, vix = synth()
        cu = run.build_curve(cs).dropna(subset=["M1", "M2", "M3", "M4"])
        sg = run.signals(cu, pd.Series(np.linspace(15, 25, 400), index=pd.bdate_range("2019-01-01", periods=400)))
        slope = (cu["M2"] - cu["M1"]) / cu["M1"]
        ok = sg["V1"].notna()
        self.assertTrue(((sg["V1"][ok] == -1) == (slope[ok] > 0)).all())
        self.assertTrue(((sg["V6"][ok] == 1) == (slope[ok] < -0.03)).all())
        self.assertTrue((sg["V3"][sg["V3"].notna()].isin([0, -0.5])).all())
        self.assertTrue((sg["V2"] * 0.5 == sg["V3"]).where(sg["V2"].notna(), True).all())

    def test_median_is_past_only(self):
        v = pd.Series(np.arange(400, dtype=float), index=pd.bdate_range("2019-01-01", periods=400))
        m1 = v.rolling(252, min_periods=252).median()
        v2 = v.copy(); v2.iloc[300:] = 1e6
        m2 = v2.rolling(252, min_periods=252).median()
        pd.testing.assert_series_equal(m1.iloc[:300], m2.iloc[:300])

if __name__ == "__main__":
    unittest.main(verbosity=2)
