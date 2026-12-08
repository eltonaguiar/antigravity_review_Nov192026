#!/usr/bin/env python3
"""Invariants for the two DSR bases published in docs/dsr_sensitivity.json.

The promotion gate (tools/pbo_dsr_policy.py) reads the basis the artifact declares in
`gate_basis.field`. That only works if the two tables stay internally consistent, so this
test pins the arithmetic and the declaration rather than any particular DSR value:

  * gate_basis.field exists, is a list, and is NOT the sensitivity table
  * every gate row's sr0 equals bracket(N)/sqrt(n) (the hub's own convention)
  * every gate row's DSR is in [0,1], and non-increasing in N
  * the gate's required trial counts are present in the row tables
  * the survivor counts equal what the row tables imply (no separately-asserted count)

    python tests/test_dsr_basis.py     # exit 1 on any failed check
"""
from __future__ import annotations

import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "dsr_sensitivity.json")
GATE_COUNTS = (110, 296)          # tools/pbo_dsr_policy.DSR_TRIAL_COUNTS
G = 0.5772156649


def _phinv(p):
    a = [-39.69683028665376, 220.9460984245205, -275.9285104469687,
         138.3577518672690, -30.66479806614716, 2.506628277459239]
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866,
         66.80131188771972, -13.28068155288572]
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838,
         -2.549732539343734, 4.374664141464968, 2.938163982698783]
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996,
         3.754408661907416]
    plow = 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5]) / \
               ((((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
    if p > 1.0 - plow:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5]) / \
                ((((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r + a[1])*r + a[2])*r + a[3])*r + a[4])*r + a[5]) * q / \
           (((((b[0]*r + b[1])*r + b[2])*r + b[3])*r + b[4])*r + 1.0)


def bracket(n):
    return (1.0 - G) * _phinv(1.0 - 1.0 / n) + G * _phinv(1.0 - 1.0 / (n * math.e))


def main():
    doc = json.load(open(DOC, encoding="utf-8"))
    fails = []
    ran = []

    def check(name, ok, detail=""):
        ran.append(name)
        print("%-62s %s%s" % (name, "PASS" if ok else "FAIL", ("  " + detail) if (detail and not ok) else ""))
        if not ok:
            fails.append(name)

    decl = doc.get("gate_basis") or {}
    field = decl.get("field")
    check("gate_basis declares a field", isinstance(field, str) and bool(field), repr(field))
    check("declared field is not the sensitivity table", field != "rows", repr(field))
    rows = doc.get(field) if field else None
    check("declared table exists and is a non-empty list", isinstance(rows, list) and bool(rows))
    rows = rows or []
    check("declared construction is in the disclosure vocabulary",
          decl.get("construction") in ("row-variance", "cross-sectional",
                                       "cross-sectional-denom1", "bracket-over-sqrt-n"),
          repr(decl.get("construction")))
    check("declared trial counts are the gate's", tuple(decl.get("trial_counts") or ()) == GATE_COUNTS,
          repr(decl.get("trial_counts")))

    bad_sr0 = []
    bad_range = []
    non_monotone = []
    for r in rows:
        n = r.get("n")
        table = r.get("dsr_at_each_N") or {}
        sr0 = r.get("sr0_at_each_N") or {}
        for N_s, value in sr0.items():
            N = int(N_s)
            want = bracket(N) * math.sqrt(1.0 / n)
            if abs(float(value) - want) > 1e-9:
                bad_sr0.append((r.get("strategy_id"), N_s, value, want))
        vals = [(int(k), v) for k, v in table.items()]
        if any(not (0.0 <= float(v) <= 1.0) for _, v in vals):
            bad_range.append(r.get("strategy_id"))
        vals.sort()
        if any(vals[i][1] + 1e-12 < vals[i + 1][1] for i in range(len(vals) - 1)):
            non_monotone.append(r.get("strategy_id"))
        if any(k not in table for k in map(str, GATE_COUNTS)):
            bad_range.append(r.get("strategy_id"))

    check("every gate row's sr0 = bracket(N)/sqrt(n)", not bad_sr0, str(bad_sr0[:2]))
    check("every gate DSR is a probability and covers the gate counts", not bad_range,
          str(bad_range[:3]))
    check("every gate row's DSR is non-increasing in N", not non_monotone, str(non_monotone[:3]))

    # counts must be arithmetic on the rows, not separately asserted
    surv = doc.get("survivors_row_basis") or {}
    implied = {str(N): sum(1 for r in rows
                           if float((r.get("dsr_at_each_N") or {}).get(str(N), 0.0)) >= 0.95)
               for N in sorted({int(k) for r in rows for k in (r.get("dsr_at_each_N") or {})})}
    check("survivors_row_basis equals what the rows imply",
          all(int(surv.get(k, -1)) == v for k, v in implied.items()), str((surv, implied)))

    # the sensitivity table keeps its own published meaning and its own disclosure
    check("survivor_count_basis is present (cross-sectional disclosure)",
          isinstance(doc.get("survivor_count_basis"), dict))
    check("rows[] still carries dsr_at_each_N", all("dsr_at_each_N" in r for r in (doc.get("rows") or [])))

    print()
    print("%d checks, %d failed" % (len(ran), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
