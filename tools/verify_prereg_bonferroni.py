#!/usr/bin/env python3
"""Recompute the 5-survivor pre-registration's multiplicity claims from the hub ledger.

docs/strategy_hub/prereg_forward_5survivors.json states, per candidate, the in-sample
Bonferroni t, the published hub t, the out-of-sample split t, and registry-level survivor
counts. Those are measurements, so this tool re-derives them from
docs/strategies_hub.json evidence.trades instead of trusting the file:

  * lead = greedy non-overlapping subset, sorted by (entry, exit), keep a trade only when
    entry_ts >= the previous kept exit_ts (date keys resolved across _ts/_date/_utc)
  * in-sample t = one-sample t on the lead set's net_pct      <- the Bonferroni statistic
  * split       = chronological 70/30, cut = floor(0.7*n); t on each half
  * family      = distinct net-return series (identical list) with n_nonoverlap >= 50
  * survivors_in_sample = family members with full-sample t >= 3.69
  * survivors_on_the_same_numeric_bar_out_of_sample = those with split t >= 3.69

Exit 0 only when every declared number reproduces within TOL *and* every clears /
does-not-clear flag agrees *and* no candidate is labelled an out-of-sample Bonferroni
survivor while its holdout t is below the bar. --self-test doctors a copy (relabels a
candidate as OOS-Bonferroni) and proves the check fails, so the gate cannot pass a file
that repeats the defect it exists to catch.

Usage:
  python tools/verify_prereg_bonferroni.py
  python tools/verify_prereg_bonferroni.py --self-test
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PREREG = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward_5survivors.json")
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
TOL = 0.02          # t statistics are published to 2dp
MEAN_TOL = 0.002    # means are published to 3dp
MIN_NONOVERLAP = 50
OOS_SPLIT = 0.7


def _day(trade, base):
    for key in (base + "_ts", base + "_date", base + "_utc"):
        if trade.get(key):
            return str(trade[key])[:10]
    return None


def _tstat(xs):
    n = len(xs)
    if n < 2:
        return None, None, None
    mean = sum(xs) / n
    sd = statistics.stdev(xs)
    t = mean / (sd / math.sqrt(n)) if sd else None
    return mean, sd, t


def series_of(row):
    """Lead (non-overlapping) net returns for one hub row, or None if too few dated trades."""
    trades = (row.get("evidence") or {}).get("trades") or []
    dated = [x for x in trades
             if isinstance(x.get("net_pct"), (int, float)) and _day(x, "entry") and _day(x, "exit")]
    if len(dated) < 3:
        return None
    dated.sort(key=lambda x: (_day(x, "entry"), _day(x, "exit")))
    lead, last_exit = [], None
    for x in dated:
        if last_exit is None or _day(x, "entry") >= last_exit:
            lead.append(x)
            last_exit = _day(x, "exit")
    nets = [x["net_pct"] for x in lead]
    mean, sd, t = _tstat(nets)
    cut = int(len(nets) * OOS_SPLIT)
    in_mean, _, in_t = _tstat(nets[:cut])
    oos_mean, _, oos_t = _tstat(nets[cut:])
    return {
        "n": len(nets), "mean": mean, "sd": sd, "t": t,
        "in_n": cut, "in_mean": in_mean, "in_t": in_t,
        "oos_n": len(nets) - cut, "oos_mean": oos_mean, "oos_t": oos_t,
        "expected_oos_t": (mean / (sd / math.sqrt(len(nets) - cut))
                           if sd and len(nets) - cut > 1 else None),
    }


def family(hub):
    """Distinct evidence series, keyed by the net-return list, plus the n>=50 eligible subset."""
    distinct = {}
    for row in hub.get("strategies") or []:
        s = series_of(row)
        if s is None:
            continue
        trades = (row.get("evidence") or {}).get("trades") or []
        nets = [t.get("net_pct") for t in trades if isinstance(t.get("net_pct"), (int, float))]
        key = hashlib.sha256(json.dumps([round(x, 6) for x in nets]).encode()).hexdigest()
        distinct.setdefault(key, (row.get("id"), s))
    rows = [dict(id=sid, **s) for sid, s in distinct.values()]
    eligible = [r for r in rows if r["n"] >= MIN_NONOVERLAP and r["t"] is not None]
    return rows, eligible


def _close(a, b, tol):
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= tol


def verify(prereg, hub):
    """Return (problems, report). problems empty == every claim reproduces."""
    problems = []
    distinct, eligible = family(hub)
    threshold = ((prereg.get("multiple_testing") or {}).get("threshold") or {}).get("t_threshold")
    if threshold is None:
        problems.append("multiple_testing.threshold.t_threshold missing")
        threshold = 3.69

    in_surv = sorted([r for r in eligible if r["t"] >= threshold], key=lambda r: -r["t"])
    oos_surv = [r for r in in_surv if r["oos_t"] is not None and r["oos_t"] >= threshold]
    byid = {r["id"]: r for r in distinct}

    mt = prereg.get("multiple_testing") or {}
    declared_in = (mt.get("survivors_in_sample") or {})
    declared_oos = (mt.get("survivors_on_the_same_numeric_bar_out_of_sample") or {})
    if declared_in.get("count") != len(in_surv):
        problems.append("survivors_in_sample.count declared %r, recomputed %d"
                        % (declared_in.get("count"), len(in_surv)))
    declared_ids = [r.get("id") for r in (declared_in.get("rows") or [])]
    if set(declared_ids) != set(r["id"] for r in in_surv):
        problems.append("survivors_in_sample.rows id set differs: declared %s, recomputed %s"
                        % (sorted(declared_ids), sorted(r["id"] for r in in_surv)))
    for row in (declared_in.get("rows") or []):
        live = byid.get(row.get("id"))
        if not live:
            problems.append("survivors_in_sample.rows names %r, absent from the hub" % row.get("id"))
            continue
        if not _close(row.get("t_in_sample"), live["t"], TOL):
            problems.append("%s survivor row t_in_sample %r != recomputed %.3f"
                            % (row["id"], row.get("t_in_sample"), live["t"]))
        if not _close(row.get("oos_t"), live["oos_t"], TOL):
            problems.append("%s survivor row oos_t %r != recomputed %r"
                            % (row["id"], row.get("oos_t"), live["oos_t"]))
        if bool(row.get("clears_same_bar_oos")) != bool(live["oos_t"] is not None
                                                       and live["oos_t"] >= threshold):
            problems.append("%s survivor row clears_same_bar_oos flag is wrong" % row["id"])
    if declared_oos.get("count") != len(oos_surv):
        problems.append("survivors_on_the_same_numeric_bar_out_of_sample.count declared %r, recomputed %d"
                        % (declared_oos.get("count"), len(oos_surv)))

    summary = prereg.get("survivors") or {}
    if summary.get("in_sample_bonferroni_survivors") != len(in_surv):
        problems.append("survivors.in_sample_bonferroni_survivors declared %r, recomputed %d"
                        % (summary.get("in_sample_bonferroni_survivors"), len(in_surv)))
    if summary.get("of_those_clearing_the_same_bar_oos") != len(oos_surv):
        problems.append("survivors.of_those_clearing_the_same_bar_oos declared %r, recomputed %d"
                        % (summary.get("of_those_clearing_the_same_bar_oos"), len(oos_surv)))
    filed = (mt.get("filed_here") or {})
    if filed.get("count") is not None and filed.get("count") != len(prereg.get("candidates") or []):
        problems.append("multiple_testing.filed_here.count %r != %d candidates"
                        % (filed.get("count"), len(prereg.get("candidates") or [])))

    cands = prereg.get("candidates") or []
    for c in cands:
        cid = c.get("id")
        live = byid.get(cid)
        sel = (c.get("selection_statistics") or {})
        if not sel:
            problems.append("%s has no selection_statistics block" % cid)
            continue
        if live is None:
            problems.append("%s has no recomputable ledger in the hub" % cid)
            continue
        ins = sel.get("bonferroni_in_sample") or {}
        oos = sel.get("oos_split") or {}
        if ins.get("n") != live["n"]:
            problems.append("%s bonferroni_in_sample.n %r != recomputed %d" % (cid, ins.get("n"), live["n"]))
        if not _close(ins.get("t"), live["t"], TOL):
            problems.append("%s bonferroni_in_sample.t %r != recomputed %.3f" % (cid, ins.get("t"), live["t"]))
        if bool(ins.get("clears")) != bool(live["t"] >= threshold):
            problems.append("%s bonferroni_in_sample.clears flag is wrong" % cid)
        if oos.get("n") != live["oos_n"]:
            problems.append("%s oos_split.n %r != recomputed %d" % (cid, oos.get("n"), live["oos_n"]))
        if not _close(oos.get("t"), live["oos_t"], TOL):
            problems.append("%s oos_split.t %r != recomputed %.3f" % (cid, oos.get("t"), live["oos_t"]))
        if not _close(oos.get("mean_net_pct"), live["oos_mean"], MEAN_TOL):
            problems.append("%s oos_split.mean_net_pct %r != recomputed %.3f"
                            % (cid, oos.get("mean_net_pct"), live["oos_mean"]))
        if not _close(oos.get("expected_t_for_this_n_at_the_full_sample_effect"),
                      live["expected_oos_t"], TOL):
            problems.append("%s oos_split.expected_t %r != recomputed %r"
                            % (cid, oos.get("expected_t_for_this_n_at_the_full_sample_effect"),
                               None if live["expected_oos_t"] is None else round(live["expected_oos_t"], 3)))
        if bool(oos.get("clears_same_numeric_bar")) != bool(live["oos_t"] >= threshold):
            problems.append("%s oos_split.clears_same_numeric_bar flag is wrong" % cid)
        # The defect this tool exists to catch: a candidate called an OOS Bonferroni survivor
        # while its holdout t is below the bar.
        label = str(sel.get("survivor_label") or "").upper()
        claims_oos_survivor = ("OOS-BONFERRONI" in label and "NOT AN OOS-BONFERRONI" not in label)
        if claims_oos_survivor and live["oos_t"] < threshold:
            problems.append("%s is labelled %r but its OOS t %.2f is below %.2f"
                            % (cid, label, live["oos_t"], threshold))
        # A filed candidate must at least be an in-sample survivor and pass the split gate.
        if live["t"] < threshold:
            problems.append("%s is filed as a survivor but its in-sample t %.3f < %.2f"
                            % (cid, live["t"], threshold))
        if not (live["oos_t"] >= 2 and live["oos_mean"] > 0):
            problems.append("%s does not pass the oos split gate (t>=2, mean>0): t=%.3f mean=%.3f"
                            % (cid, live["oos_t"], live["oos_mean"]))

    report = {
        "schema": "prereg-bonferroni-check/v1",
        "hub_rows": len(hub.get("strategies") or []),
        "distinct_series": len(distinct),
        "family_n_nonoverlap_ge_%d" % MIN_NONOVERLAP: len(eligible),
        "threshold": threshold,
        "survivors_in_sample_recomputed": len(in_surv),
        "survivors_oos_same_bar_recomputed": len(oos_surv),
        "candidates_checked": len(cands),
        "problems": problems,
    }
    return problems, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prereg", default=PREREG)
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    prereg = json.load(open(a.prereg, encoding="utf-8"))
    hub = json.load(open(a.hub, encoding="utf-8"))
    problems, report = verify(prereg, hub)

    for key in ("distinct_series", "threshold", "survivors_in_sample_recomputed",
                "survivors_oos_same_bar_recomputed", "candidates_checked"):
        print("%-36s %s" % (key, report[key]))
    if problems:
        print("PREREG BONFERRONI: FAIL (%d problem(s))" % len(problems))
        for p in problems:
            print("  - " + p)
    else:
        print("PREREG BONFERRONI: PASS - every declared t, count and clears-flag reproduces")

    if not a.self_test:
        return 0 if not problems else 2
    if problems:
        print("self-test not attempted: the tracked file does not reproduce, fix it first")
        return 2

    # Doctor a copy so the OOS-Bonferroni relabel must be caught.
    doctored = json.loads(json.dumps(prereg))
    target = doctored["candidates"][0]
    target["selection_statistics"]["survivor_label"] = "OOS-BONFERRONI"
    target["selection_statistics"]["oos_split"]["t"] = 3.99
    target["selection_statistics"]["oos_split"]["clears_same_numeric_bar"] = True
    bad_problems, _ = verify(doctored, hub)
    caught = [p for p in bad_problems if "OOS t" in p or "oos_split.t" in p
              or "clears_same_numeric_bar" in p]
    ok = len(caught) >= 3
    print("self-test: doctor one candidate (relabel OOS-Bonferroni, bump its oos t) -> "
          "%s" % ("FAILS as required" if ok else "NOT CAUGHT - gate is broken"))
    for p in bad_problems:
        print("  - " + p)
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
