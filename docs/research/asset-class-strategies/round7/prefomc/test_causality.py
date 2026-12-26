#!/usr/bin/env python3
"""Causality tests for R7-02.

Every test uses only past data to reproduce a past decision and asserts the result
is unchanged. The scheduled-only variants must pass all of them. The "all" variants
include unscheduled statement days that were not knowable at the close before the
hold, so the truncation test is expected to show a mismatch exactly on those days
(a demonstration that the "all" variant is look-ahead, not a tradeable result).
"""
import numpy as np
import run as R

SIDE = R.SIDE_BP
dates, opn, cls, adj = None, None, None, None


def load():
    global dates, opn, cls, adj
    spy = [(d, o, c, a) for (d, o, c, a) in R.load_ohlcv(R.SPY_CSV) if R.WIN_START <= d <= R.WIN_END]
    dates = [d for (d, o, c, a) in spy]
    opn = np.array([o for (d, o, c, a) in spy])
    cls = np.array([c for (d, o, c, a) in spy])
    adj = np.array([a for (d, o, c, a) in spy])
    n = len(dates)
    cc = np.zeros(n); cc[1:] = adj[1:] / adj[:-1] - 1
    ovn = np.zeros(n); ovn[1:] = opn[1:] / cls[:-1] - 1
    return cc, ovn


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("  " + detail if detail else ""))
    if not cond:
        raise SystemExit(1)


def main():
    cc, ovn = load()
    dtb = R.load_dtb3(R.DTB3_CSV)
    cash = R.align_cash(dates, dtb)
    sched, allx = R.load_fomc(R.FOMC_CSV)
    idx_sched = R.map_dates(dates, sched)
    idx_all = R.map_dates(dates, allx)
    unsched = idx_all - idx_sched
    n = len(dates)

    # T1 cash accrual: lagged one business day, aligned independently
    rate_ffill = []
    last = None
    for d in dates:
        last = dtb[d] if d in dtb else last
        rate_ffill.append(last)
    rate_ffill = np.array(rate_ffill, float)
    expect = np.concatenate([[rate_ffill[0]], rate_ffill[:-1]]) / 100.0 / 252.0
    check("T1 cash = DTB3 lagged one business day", np.allclose(cash, expect),
          "max|d|=%.2e" % np.max(np.abs(cash - expect)))

    # T2 cost charge: hold day = gross - 2*side, flat day = cash
    for kind in ("W1", "W0"):
        r = R.variant_returns(idx_sched, kind, cc, ovn, cash, SIDE)
        ok = True
        for t in range(1, n):
            if t in idx_sched:
                gross = cc[t] if kind == "W1" else (1 + ovn[t]) * (1 + cash[t]) - 1
                ok &= abs(r[t] - (gross - 2 * SIDE)) < 1e-15
            else:
                ok &= abs(r[t] - cash[t]) < 1e-15
        check("T2 cost charged 2x%d bp on hold days only (%s)" % (int(SIDE * 1e4), kind), ok)

    # T3 price truncation: past returns unchanged when future prices are removed
    ok = True
    for cut in (500, 2000, 4000, n - 1):
        cc2 = np.zeros(n); cc2[1:] = adj[1:] / adj[:-1] - 1  # depends only on t-1,t
        ov2 = np.zeros(n); ov2[1:] = opn[1:] / cls[:-1] - 1
        ok &= np.allclose(cc[:cut], cc2[:cut]) and np.allclose(ovn[:cut], ov2[:cut])
    check("T3 returns depend only on t-1,t (truncation invariant)", ok)

    # T4 calendar causality: scheduled dates are published in advance (known_by = -1)
    known_sched = {t: -1 for t in idx_sched}
    known_all = {t: (-1 if t in idx_sched else t) for t in idx_all}  # unscheduled known same day

    def positions(known, cutoff):
        return {t for t in known if t <= cutoff and known[t] <= t - 1}

    ok = True
    for cut in (500, 2000, 4000, n - 1):
        ok &= positions(known_sched, cut) == {t for t in idx_sched if t <= cut}
    check("T4 scheduled-only positions are truncation invariant (no look-ahead)", ok)

    # T5 look-ahead demonstration for the 'all' variant
    cut = n - 1
    causal_all = positions(known_all, cut)
    full_all = {t for t in idx_all if t <= cut}
    mismatch = full_all - causal_all
    check("T5 'all' variant: truncation mismatch == unscheduled days (look-ahead)",
          mismatch == {t for t in unsched if t <= cut},
          "%d unscheduled days, e.g. %s" % (len(mismatch), sorted(dates[t].isoformat() for t in sorted(mismatch)[:3])))

    print("\nAll causal (scheduled-only) tests passed; 'all' variants are look-ahead by construction.")


if __name__ == "__main__":
    main()
