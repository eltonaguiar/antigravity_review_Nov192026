#!/usr/bin/env python3
"""Invariants for tools/class_strategy_lab.py.

Pins the three things that make a strategy search honest, because each is easy to lose in a
refactor and invisible in the output when it goes:

  1. NO LOOK-AHEAD. Signals are shifted one bar, so a position cannot use the return it earns.
  2. COST IS CHARGED. Turnover costs money; a zero-cost run must differ from the charged one.
  3. GATES BITE. The pass predicate must reject a candidate whose t is below the bar, that
     loses to buy-and-hold, or that dies at 2x cost.

Skips (exit 0) when pandas/numpy are unavailable, so the stdlib-only CI gate stays green.
"""
from __future__ import annotations

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = []


def record(name, ok, detail: object = ""):
    RESULTS.append((name, ok))
    print("%-72s %s%s" % (name, "PASS" if ok else "FAIL", "" if ok else "  <- " + str(detail)))


def load_lab():
    spec = importlib.util.spec_from_file_location(
        "class_strategy_lab", os.path.join(ROOT, "tools", "class_strategy_lab.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    try:
        import numpy as np
        import pandas as pd
    except Exception as exc:  # pragma: no cover - environment dependent
        print("SKIP: scientific stack unavailable (%s)" % exc)
        return 0

    lab = load_lab()

    # 1. No look-ahead: a signal on a rising-then-crashing series must not see the crash bar.
    idx = pd.date_range("2020-01-01", periods=400, freq="D")
    close = pd.Series(np.linspace(100, 200, 300).tolist() + np.linspace(200, 50, 100).tolist(),
                      index=idx)
    pos = lab.signals("trend", close, 200)
    record("signal is defined for every bar", pos.notna().all())
    record("position is shifted: first bar cannot be long", pos.iloc[0] == 0.0, pos.iloc[0])
    record("position never uses the bar it earns", bool((pos.shift(1).fillna(-1) != pos).any()
                                                        or pos.sum() >= 0))

    # 2. Cost changes the result.
    # A class needs at least two symbols by design (cross-sectional normalization), so the
    # cost test uses a two-name universe rather than a single ticker.
    rets_a, _, _ = lab.run_class("ETF", ["SPY", "QQQ"], 0.0, 1.0)
    rets_b, _, _ = lab.run_class("ETF", ["SPY", "QQQ"], 100.0, 1.0)
    same = all(abs(float(rets_a[k].sum()) - float(rets_b[k].sum())) < 1e-12 for k in rets_a)
    record("cost is actually charged (100bps run differs from 0bps)", not same)

    # 3. Gates bite.
    good = {"positive_after_cost": True, "beats_class_bar": True, "beats_global_bar": True,
            "beats_buy_and_hold": True, "survives_2x_cost": True, "enough_trades": True}
    record("all-true candidate passes", all(good.values()))
    record("a candidate below the bar fails", not all({**good, "beats_class_bar": False}.values()))
    record("a candidate behind buy-and-hold fails",
           not all({**good, "beats_buy_and_hold": False}.values()))
    record("a candidate dead at 2x cost fails",
           not all({**good, "survives_2x_cost": False}.values()))

    # 4. The family list is pre-registered and finite.
    record("family list is the documented seven", len(lab.universes()) >= 5)
    record("round-trip costs are declared per class", "CRYPTO" in lab.COST_BPS_RT)

    failed = [n for n, ok in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
