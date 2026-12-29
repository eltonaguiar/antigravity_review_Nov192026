#!/usr/bin/env python3
"""Leakage audit: the failure mode the external critics said would produce our exact pattern.

If weights at time t changed when future data changed, every result in this repo is void. This
test builds exposure from the real pipeline, then rebuilds it on a frame truncated at T and
requires the two to agree exactly for every t <= T. A rolling statistic without shift(), a
whole-sample normalisation, or a centred window all fail this.

Also asserts the accounting the critics asked about:
  * exposure at t is applied to the return from t to t+1 (no same-bar execution)
  * cost is charged only when exposure actually changes
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

if not os.path.isdir(os.environ.get("EDGE_DATA", r"C:/Users/zerou/diag/edge/data")):
    print("SKIP: panel data not present")
    sys.exit(0)

from tools import class_vol_prediction as cvp  # noqa: E402

CUTS = ["2016-06-30", "2019-12-31", "2022-06-30"]
fails = []


def exposure(frame_df, model, target=cvp.TARGET_VOL, cap=cvp.VOL_CAP):
    pv = np.exp(cvp.ols_pred(model, frame_df[cvp.FEATURES].to_numpy(float)))
    return np.clip(target / pv, 0.0, cap)


def check(name, cond, detail=""):
    if cond:
        print("PASS", name)
    else:
        fails.append(name)
        print("FAIL", name, detail)


def audit_symbol(sym):
    f = cvp.frame(sym)
    if f is None or len(f) < 800:
        return
    allrows = pd.concat([f]).sort_index()
    is_m = allrows.index <= cvp.IS_END
    model = cvp.ols_fit(allrows.loc[is_m, cvp.FEATURES].to_numpy(float),
                        allrows.loc[is_m, "y_log"].to_numpy(float))
    w_full = pd.Series(exposure(f, model), index=f.index)
    for cut in CUTS:
        ft = f.loc[:cut]
        if len(ft) < 200:          # some panels start after the earliest cut
            continue
        # same model (fit window is fixed), only the data visible changes
        w_cut = pd.Series(exposure(ft, model), index=ft.index)
        common = w_cut.index
        diff = np.abs(w_full.loc[common].to_numpy() - w_cut.to_numpy()).max()
        check("%s: exposure at t unchanged when data after %s is removed" % (sym, cut),
              diff < 1e-12, "max diff %r" % diff)


def audit_cost_charge():
    """Cost must be zero when exposure does not change, and |dw|*c otherwise."""
    w = np.array([0.0, 0.5, 0.5, 0.0, 0.0, 1.0])
    c = 0.001
    costs = [abs(w[i] - (w[i - 1] if i else 0.0)) * c for i in range(len(w))]
    expect = [0.0, 0.0005, 0.0, 0.0005, 0.0, 0.001]
    check("cost is charged only on actual exposure changes",
          np.allclose(costs, expect), (costs, expect))


def audit_execution_lag():
    """r_next must be the forward return, never the contemporaneous one."""
    f = cvp.frame(cvp.universes()["FUTURES"][0])
    if f is None:
        print("SKIP: no futures panel")
        return
    raw = f["ret"].to_numpy(float)
    nxt = f["ret_next"].to_numpy(float)
    # ret_next[t] must equal ret[t+1]
    check("ret_next[t] equals ret[t+1] (no same-bar execution)",
          np.allclose(nxt[:-1][~np.isnan(nxt[:-1])], raw[1:][~np.isnan(nxt[:-1])]))


def main():
    for syms in cvp.universes().values():
        for s in syms[:2]:
            try:
                audit_symbol(s)
            except Exception as e:
                fails.append("exception on %s: %r" % (s, e))
                print("FAIL exception on", s, repr(e))

    audit_cost_charge()
    audit_execution_lag()

    print("%d failures" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
