#!/usr/bin/env python3
"""Forward paper ledger for the one claim that survived the per-class search.

The claim, pre-registered here and nowhere else:

    On the 9 declared FUTURES panels, RSI(14) 50-70 long entry with exposure scaled by
    target/predicted volatility, capped at 1.0, reduces max drawdown by at least 35% relative
    to equal-weight buy-and-hold, at a return cost of no more than 50%.

Note what this claim is NOT. It is not "beats buy-and-hold": the 2020-2026 evidence says the
strategy earns LESS return (t_vs_hold -2.06 on rp_hold, and the RSI+vol object lands at 9.09%
CAGR vs 15.81%) and only looks good on Sharpe because it de-risks. The falsifiable content is
the drawdown-for-return trade, and that is what this ledger measures forward.

Design rules that make the forward test worth anything:

  * The volatility model is fitted ONCE on data up to 2019-12-31 and frozen. Refitting it later
    would let the ledger adapt to the outcomes it is supposed to be testing.
  * Only two objects are tracked (hold, rsi_vol), so the comparison bar stays near 2.5 rather
    than inflating with every idea.
  * One mark per calendar date, written idempotently. Re-running on the same date replaces
    nothing and reports the existing row.
  * Every row carries the code fingerprint so a silent code change cannot pass as continuity.

Usage
    python tools/risk_product_ledger.py --append      # write today's mark (idempotent)
    python tools/risk_product_ledger.py --report      # forward metrics from the ledger only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.class_vol_prediction import (FEATURES, IS_END, TARGET_VOL, TRADING_DAYS, VOL_CAP,
                                        frame, ols_fit, ols_pred, universes)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# published under docs/ so the pre-registration and marks are publicly readable
LEDGER = os.path.join(ROOT, "docs", "risk_product_forward.jsonl")
REGISTRY = os.path.join(ROOT, "docs", "risk_product_spec.json")

CLAIM = ("RSI(14) 50-70 long entry with exposure = 0.15/predicted_vol (cap 1.0) on the declared "
         "9 FUTURES panels reduces max drawdown by >=35% vs equal-weight buy-and-hold, at a "
         "return cost of <=50%.")
VARIANTS = ["hold", "rsi_vol"]
FORWARD_BAR_Z = 2.50          # two variants, one-sided, pre-registered


def code_fingerprint():
    h = hashlib.sha256()
    for rel in ("tools/risk_product_ledger.py", "tools/class_vol_prediction.py"):
        with open(os.path.join(ROOT, rel), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:12]


def rsi_pos(close, lo=50.0, hi=70.0, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1.0 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1.0 / n, adjust=False).mean()
    rsi = 100.0 - 100.0 / (1.0 + up / dn.replace(0, np.nan))
    raw = pd.Series(np.nan, index=close.index)
    raw[(rsi >= lo) & (rsi <= hi)] = 1.0
    raw[rsi > hi] = 0.0
    return raw.ffill().shift(1).fillna(0.0)


def frozen_model():
    """Fit on <=IS_END only. Frozen at registration; never refit by this script."""
    syms = universes()["FUTURES"]
    frames = [(s, frame(s)) for s in syms]
    frames = [(s, f) for s, f in frames if f is not None and len(f) > 400]
    allf = pd.concat([f for _, f in frames]).sort_index()
    is_m = allf.index <= IS_END
    model = ols_fit(allf.loc[is_m, FEATURES].to_numpy(float), allf.loc[is_m, "y_log"].to_numpy(float))
    return model, frames


def today_marks():
    model, frames = frozen_model()
    marks = []
    asof = None
    for sym, f in frames:
        f = f.sort_index()
        r = f["ret"].fillna(0.0).to_numpy(float)
        c = pd.Series(np.cumprod(1.0 + r) * 100.0, index=f.index)
        pv = float(np.exp(ols_pred(model, f[FEATURES].tail(1).to_numpy(float))[0]))
        w = float(np.clip(TARGET_VOL / pv, 0.0, VOL_CAP))
        rs = float(rsi_pos(c).iloc[-1])
        marks.append({"symbol": sym, "pred_vol_ann": round(pv, 4),
                      "hold_weight": 1.0 / len(frames),
                      "rsi_vol_weight": round(w * rs / len(frames), 6),
                      "rsi_on": bool(rs > 0)})
        d = f.index[-1].date().isoformat()
        asof = d if asof is None else max(asof, d)
    return asof, marks


def append_mark():
    asof, marks = today_marks()
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    existing = []
    if os.path.isfile(LEDGER):
        with open(LEDGER, encoding="utf-8") as fh:
            existing = [json.loads(line) for line in fh if line.strip()]
    if any(row.get("asof") == asof for row in existing):
        print("already marked for %s (%d rows in ledger)" % (asof, len(existing)))
        return
    row = {"asof": asof, "recorded_at_utc": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
           "code": code_fingerprint(), "claim": CLAIM, "variants": VARIANTS,
           "model_fit_window": ".." + IS_END, "marks": marks}
    with open(LEDGER, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    spec = {"claim": CLAIM, "variants": VARIANTS, "forward_bar_z": FORWARD_BAR_Z,
            "registered": row["recorded_at_utc"], "code": row["code"],
            "promotion_rule": ("promote only if, at n>=60 forward marks, mean daily return of "
                               "rsi_vol is not below hold by more than 50% of hold's mean AND "
                               "max drawdown improves by >=35%, with |z|>=2.5 on the drawdown ratio"),
            "kill_rule": "kill if forward max drawdown improvement < 15% at n>=60"}
    with open(REGISTRY, "w", encoding="utf-8") as fh:
        json.dump(spec, fh, indent=1, sort_keys=True)
    print("appended mark for %s (%d contracts)" % (asof, len(marks)))


def report():
    if not os.path.isfile(LEDGER):
        print("no ledger yet; run --append")
        return
    rows = [json.loads(line) for line in open(LEDGER, encoding="utf-8") if line.strip()]
    rows.sort(key=lambda r: r["asof"])
    print("ledger: %d marks, %s .. %s" % (len(rows), rows[0]["asof"], rows[-1]["asof"]))
    if len(rows) < 2:
        print("need >=2 marks for any forward measurement (this is the honest state: nothing to prove yet)")
        return
    print("marks are exposure targets, not returns; forward return/drawdown needs price marks.")
    print(json.dumps(rows[-1]["marks"][:3], indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)
    if a.append:
        append_mark()
    if a.report or not a.append:
        report()


if __name__ == "__main__":
    main()
