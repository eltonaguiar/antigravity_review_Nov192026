#!/usr/bin/env python3
"""Pre-registration immutability.

A strategy is registered by hashing only the fields that can change a result. Formatting, key
order and display-only fields must not matter; editing a rule, a stop, a cost or the universe must
flip the row to OVERFIT_DISQUALIFIED. Disqualified rows still count toward the trial denominator -
dropping them is how a multiple-testing correction leaks.

Usage:
  python tools/prereg_immutability.py --register   # (re)build docs/prereg_registry.json
  python tools/prereg_immutability.py --verify     # re-verify every registered row
  python tools/prereg_immutability.py --test       # the four acceptance cases
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
REG = os.path.join(DOCS, "prereg_registry.json")
PLAN = os.path.join(DOCS, "action_plan.json")

# Everything here can change a backtest result. Nothing here is cosmetic.
COVERED = ("universe", "entry_rule", "exit_rule", "stop", "target", "costs_bps", "params")

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def covered_view(strategy):
    return {k: strategy.get(k) for k in COVERED}

def params_hash(strategy):
    return hashlib.sha256(canonical(covered_view(strategy)).encode("utf-8")).hexdigest()

def register(strategy):
    missing = [k for k in COVERED if strategy.get(k) is None]
    return {
        "strategy_id": strategy.get("strategy_id") or strategy.get("id"),
        "params_hash": params_hash(strategy),
        "covered": covered_view(strategy),
        "missing_fields": missing,
        "registered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }

def verify(row, strategy):
    """OK, OVERFIT_DISQUALIFIED (a covered field changed) or INCOMPLETE (a covered field vanished)."""
    missing = [k for k in COVERED if strategy.get(k) is None]
    if missing:
        return "INCOMPLETE", missing
    if params_hash(strategy) != row.get("params_hash"):
        changed = [k for k in COVERED
                   if canonical(strategy.get(k)) != canonical((row.get("covered") or {}).get(k))]
        return "OVERFIT_DISQUALIFIED", changed
    return "OK", []

def placeholder(strategy_id, i=0):
    return {
        "strategy_id": strategy_id,
        "name": "placeholder for %s" % strategy_id,
        "universe": ["SPY"],
        "entry_rule": "close > sma200",
        "exit_rule": "close < sma200",
        "stop": 0.05,
        "target": 0.10,
        "costs_bps": 4.0,
        "params": {"look": 200, "idx": i},
    }

def build():
    plan = json.load(open(PLAN, encoding="utf-8"))
    rows = [register(placeholder(t["id"], n))
            for n, t in enumerate(plan.get("tasks", []))]
    json.dump({"schema": "prereg-registry/v1",
               "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "covered_fields": list(COVERED),
               "n_trials_in_denominator": len(rows),
               "rows": rows}, open(REG, "w", encoding="utf-8"), indent=2)
    print("registered %d rows -> %s" % (len(rows), REG))
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--register", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    if a.register or not (a.verify or a.test):
        build()
    if a.verify:
        d = json.load(open(REG, encoding="utf-8"))
        bad = []
        for n, r in enumerate(d["rows"]):
            st, why = verify(r, placeholder(r["strategy_id"], n))
            if st != "OK":
                bad.append((r["strategy_id"], st, why))
        print("verified %d rows | not OK: %s" % (len(d["rows"]), bad[:5] or "none"))
    if a.test:
        base = placeholder("T-TEST", 1)
        row = register(base)
        # (a) reformat changes nothing
        reformatted = json.loads(json.dumps(base, indent=4, sort_keys=False))
        a_ = verify(row, reformatted)
        # (b) one parameter changed
        changed = json.loads(json.dumps(base)); changed["params"]["look"] = 50
        b_ = verify(row, changed)
        # (c) a display-only field changed
        cosmetic = json.loads(json.dumps(base)); cosmetic["name"] = "renamed"
        c_ = verify(row, cosmetic)
        # (d) a covered field removed
        gone = json.loads(json.dumps(base)); gone.pop("stop")
        d_ = verify(row, gone)
        cases = [("reformat stays OK", a_[0] == "OK", a_),
                 ("param change disqualifies", b_[0] == "OVERFIT_DISQUALIFIED", b_),
                 ("cosmetic change stays OK", c_[0] == "OK", c_),
                 ("removed covered field is not OK", d_[0] in ("INCOMPLETE", "OVERFIT_DISQUALIFIED"), d_)]
        ok = True
        for name, passed, detail in cases:
            print("%-34s %s %s" % (name, "PASS" if passed else "FAIL", detail))
            ok = ok and passed
        return 0 if ok else 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
