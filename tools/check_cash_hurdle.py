#!/usr/bin/env python
"""Guard the cash-hurdle comparison: one source, one denominator, one sign convention.

Checks
  1. docs/data/cash_hurdle.json is the single source and is well-formed.
  2. The derived artifact's hurdle copy agrees with it (a second, divergent rate fails).
  3. The gap re-derives from the artifact's legs on the CORRECTED denominator
     (11 legs / 9 instruments, USD-basket row excluded) - not the 12-row view.
  4. The template carries no hard-coded hurdle or gap; it loads the module and mounts
     the comparison.

Exit 0 = pass; exit 1 = at least one FAIL, printed with the offending value.
Read-only: opens files for reading, never writes.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "docs", "data", "cash_hurdle.json")
ARTIFACT = os.path.join(ROOT, "docs", "data", "live_picks_effective.json")
TEMPLATE = os.path.join(ROOT, "docs", "live_picks_tracker.html")
MODULE = os.path.join(ROOT, "docs", "js", "cash_hurdle.js")

FAILS = []
PASSES = []


def check(cond, label, detail=""):
    if cond:
        PASSES.append(label)
    else:
        FAILS.append("%s%s" % (label, (": " + detail) if detail else ""))
    return cond


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main():
    cfg = load(CONFIG)
    art = load(ARTIFACT)

    # 1. single source is well formed
    pct = cfg.get("pct")
    check(isinstance(pct, (int, float)) and 0 < pct < 25,
          "config.pct is a plausible numeric rate", repr(pct))
    for field in ("instrument", "as_of", "source", "sign_convention"):
        check(bool(cfg.get(field)), "config.%s present" % field, repr(cfg.get(field)))
    check("BEHIND" in str(cfg.get("sign_convention", "")).upper(),
          "config states the behind/ahead sign convention", str(cfg.get("sign_convention")))

    # 2. artifact copy agrees (v1 scalar or v2 object)
    art_pct = art.get("cash_hurdle_pct")
    if art_pct is None and isinstance(art.get("cash_hurdle"), dict):
        art_pct = art["cash_hurdle"].get("pct")
    check(art_pct is not None and abs(art_pct - pct) < 1e-9,
          "artifact hurdle equals the single source", "config=%r artifact=%r" % (pct, art_pct))

    # 3. recompute on the corrected denominator
    positions = art.get("positions") or []
    # v2 positions use entry_px; v1 used entry. A rebuilt artifact must not read as 0 legs.
    def entry_of(p):
        value = p.get("entry_px")
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else p.get("entry")

    legs = [p for p in positions if isinstance(entry_of(p), (int, float)) and entry_of(p) is not None]
    n_legs = len(legs)
    n_inst = len({p.get("symbol") for p in legs})
    mean = sum(float(p["pnl_pct"]) for p in legs) / n_legs if n_legs else None
    excess = round(mean - pct, 3) if mean is not None else None

    corrected = art.get("book") or art.get("corrected") or {}
    check(n_legs == 11, "corrected denominator is 11 legs", "got %d" % n_legs)
    check(n_inst == 9, "corrected denominator is 9 instruments", "got %d" % n_inst)
    check(corrected.get("n_legs") in (None, n_legs),
          "artifact leg count matches its own rows", "%r vs %d" % (corrected.get("n_legs"), n_legs))
    if corrected.get("mean_pnl_pct") is not None:
        check(abs(corrected["mean_pnl_pct"] - mean) <= 0.001,
              "artifact mean matches the recomputed leg mean",
              "%r vs %.3f" % (corrected.get("mean_pnl_pct"), mean))
    if corrected.get("excess_vs_cash_pp") is not None:
        check(abs(corrected["excess_vs_cash_pp"] - excess) <= 0.001,
              "artifact gap matches mean - hurdle",
              "%r vs %.3f" % (corrected.get("excess_vs_cash_pp"), excess))
    check(excess is not None and excess < 0,
          "sign convention: gap is negative => book is behind cash", "%r" % excess)

    # 4. the template may not carry a second copy of the rate or the gap
    with open(TEMPLATE, encoding="utf-8") as fh:
        tpl = fh.read()
    pct_literals = {("%.3f" % pct), ("%.2f" % pct), str(pct)}
    found = sorted({lit for lit in pct_literals if lit in tpl})
    check(not found, "template does not hard-code the hurdle rate", "found %s" % found)
    gap_literals = {("%.2f" % abs(excess)), ("%.3f" % abs(excess))} if excess is not None else set()
    found_gap = sorted({lit for lit in gap_literals if re.search(r"(?<![\d.])" + re.escape(lit) + r"(?![\d])", tpl)})
    check(not found_gap, "template does not hard-code the gap", "found %s" % found_gap)
    check('src="js/cash_hurdle.js"' in tpl, "template loads the comparison module")
    check('id="ch-hurdle"' in tpl, "template mounts the comparison container")
    check("CashHurdle.mount" in tpl, "template calls the comparison")
    with open(MODULE, encoding="utf-8") as fh:
        mod = fh.read()
    check("CONFIG_URL" in mod and "cash_hurdle.json" in mod,
          "module reads the hurdle from the single source")

    for line in PASSES:
        print("PASS %s" % line)
    for line in FAILS:
        print("FAIL %s" % line)
    print("\n%d passed, %d failed" % (len(PASSES), len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
