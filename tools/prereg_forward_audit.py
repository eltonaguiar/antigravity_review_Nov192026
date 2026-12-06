#!/usr/bin/env python3
"""Why have the pre-registered forward tests never closed a trade?

Checks each row of the forward registry against what a runner needs to execute it. The answer for
this registry is not "the scheduler is broken": the rows carry no family and no params, and two of
the four strategy_ids do not exist in the hub at all. A metadata-only registration cannot produce a
fill, and no adapter can reconstruct a rule that was never written down.
"""
from __future__ import annotations
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
REG = r"C:/Users/zerou/fte_repo/docs/strategy_hub/preregistrations.json"
HUB = os.path.join(DOCS, "strategies_hub.json")
OUT = os.path.join(DOCS, "prereg_forward_audit.json")
RUNNER = r"C:/Users/zerou/fte_repo/tools/hub_prereg_forward.py"
IMPLEMENTED = {"z_fade", "kyt_breakout"}
REQUIRED = ("family", "params", "universe", "forward_start", "gate", "registered_at")

FAMILY_PREFIX = (("HEN-Z_FADE", "z_fade"), ("HEN-ETF_MOM", "xsec_mom"),
                 ("KYT-", "kyt_breakout"), ("S1_", "tsmom"),
                 ("OPTIONS_", "options_trend"))

def guess_family(t):
    # strategy_id first: the test_id prefix (KYT-) names the REGISTRY, not the rule
    for src in (t.get("strategy_id") or "", t.get("test_id") or ""):
        for pre, fam in FAMILY_PREFIX:
            if src.startswith(pre):
                return fam, "prefix %s" % pre
    return None, "no prefix match"

def main():
    reg = json.load(open(REG, encoding="utf-8"))
    hub = json.load(open(HUB, encoding="utf-8"))
    hub_ids = {s.get("id") for s in (hub.get("strategies") or [])}
    rows, blocking = [], 0
    for t in reg.get("forward_tests") or []:
        missing = [k for k in REQUIRED if not t.get(k)]
        fam, why = guess_family(t)
        id_in_hub = t.get("strategy_id") in hub_ids
        runnable = (not missing) and fam in IMPLEMENTED and id_in_hub
        if not runnable:
            blocking += 1
        rows.append({"test_id": t.get("test_id"), "strategy_id": t.get("strategy_id"),
                     "asset_class": t.get("asset_class"), "forward_start": t.get("forward_start"),
                     "missing_required": missing,
                     "family_guess": fam, "family_basis": why,
                     "family_implemented": fam in IMPLEMENTED,
                     "strategy_id_in_hub": id_in_hub,
                     "runnable_as_registered": runnable})
    payload = {
        "schema": "prereg-forward-audit/v1",
        "registry": REG,
        "registry_registered_at": reg.get("registered_at"),
        "registry_registered_by": reg.get("registered_by"),
        "gate_version": reg.get("gate_version"),
        "rows": rows,
        "summary": {"tests": len(rows), "runnable": len(rows) - blocking, "blocked": blocking,
                    "rows_missing_family": sum(1 for r in rows if "family" in r["missing_required"]),
                    "rows_missing_params": sum(1 for r in rows if "params" in r["missing_required"]),
                    "rows_with_unknown_strategy_id": sum(1 for r in rows if not r["strategy_id_in_hub"])},
        "verdict": ("REGISTRY IS METADATA-ONLY: %d of %d rows lack the fields a runner needs, so the "
                    "forward track cannot close a trade and no adapter can reconstruct it. Re-register "
                    "with family and params - and count the re-registration as a new trial."
                    % (blocking, len(rows))),
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps(payload["summary"], indent=2))
    print(payload["verdict"])
    for r in rows:
        print("%-11s family=%-14s impl=%-5s in_hub=%-5s missing=%s"
              % (r["test_id"], r["family_guess"], r["family_implemented"],
                 r["strategy_id_in_hub"], ",".join(r["missing_required"]) or "-"))
    return 0

if __name__ == "__main__":
    sys.exit(main())
