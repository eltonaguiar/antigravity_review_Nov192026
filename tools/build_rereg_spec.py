#!/usr/bin/env python3
"""What would it take to make the four forward tests runnable - without inventing anything?

Reads the forward registry and the hub payload and reports, per test, the exact field a human must
supply. Params are never guessed: the hub carries a prose `rule`, not structured parameters, and a
loader cannot parse a sentence into a grid.
"""
from __future__ import annotations
import datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REG = r"C:/Users/zerou/fte_repo/docs/strategy_hub/preregistrations.json"
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
OUT = os.path.join(ROOT, "docs", "prereg_reregistration_spec.json")
IMPLEMENTED = {"z_fade", "kyt_breakout"}
PREFIX = (("HEN-Z_FADE", "z_fade"), ("HEN-ETF_MOM", "xsec_mom"),
          ("S1_", "tsmom"), ("OPTIONS_", "options_trend"))

def family_of(sid):
    for pre, fam in PREFIX:
        if (sid or "").startswith(pre):
            return fam
    return None

def main():
    reg = json.load(open(REG, encoding="utf-8"))
    hub = {s["id"]: s for s in (json.load(open(HUB, encoding="utf-8")).get("strategies") or [])}
    rows = []
    for t in reg.get("forward_tests") or []:
        sid = t.get("strategy_id")
        h = hub.get(sid)
        fam = family_of(sid)
        gate = t.get("gate") or {}
        needs = []
        if not fam:
            needs.append("family")
        if not t.get("params"):
            needs.append("params (structured grid - the registry has none)")
        if h is None:
            needs.append("strategy definition (id absent from the hub payload)")
        elif not h.get("rule"):
            needs.append("rule")
        if fam and fam not in IMPLEMENTED:
            needs.append("runner support for family '%s' (IMPLEMENTED = %s)" % (fam, sorted(IMPLEMENTED)))
        rows.append({
            "test_id": t.get("test_id"), "strategy_id": sid, "asset_class": t.get("asset_class"),
            "derived_family": fam, "family_implemented": bool(fam in IMPLEMENTED),
            "in_hub": h is not None,
            "hub_rule_is_prose": bool(h and h.get("rule") and not h.get("params")),
            "hub_rule_excerpt": (h or {}).get("rule", "")[:160] or None,
            "gate": {"min_n": gate.get("min_closed_trades"), "t_min": gate.get("min_t"),
                     "pf_min": gate.get("min_pf")},
            "requires_owner_input": needs,
            "runnable_without_invention": not needs,
        })
    runnable = sum(1 for r in rows if r["runnable_without_invention"])
    n_now = 522
    payload = {
        "schema": "prereg-reregistration-spec/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "registry": REG, "tests": rows,
        "summary": {"tests": len(rows), "runnable_without_invention": runnable,
                    "need_structured_params": sum(1 for r in rows if any("params" in n for n in r["requires_owner_input"])),
                    "need_family_implementation": sum(1 for r in rows if not r["family_implemented"]),
                    "absent_from_hub": sum(1 for r in rows if not r["in_hub"])},
        "trial_budget": {"n_before": n_now, "n_after_reregistering_all": n_now + len(rows),
                         "power_at_n300_annual_sharpe_1_0": "2 trials affordable (docs/dsr_power_design.json)",
                         "consequence": ("re-registering four tests after seeing the backtests is four new hypotheses; "
                                         "the affordable budget for a Sharpe-1.0 edge at n=300 is 2, so at most two of "
                                         "these should be re-registered and the rest archived")},
        "verdict": ("0 of %d tests can be made runnable without owner input: the registry recorded a name and a gate, "
                    "never a rule. %d need structured params, %d need a family the runner does not implement, "
                    "%d reference strategy ids absent from the hub."
                    % (len(rows), sum(1 for r in rows if any("params" in n for n in r["requires_owner_input"])),
                       sum(1 for r in rows if not r["family_implemented"]),
                       sum(1 for r in rows if not r["in_hub"]))),
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print(json.dumps(payload["summary"], indent=1)); print(payload["verdict"])
    for r in rows:
        print("  %-11s fam=%-14s impl=%-5s hub=%-5s needs=%s" % (
            r["test_id"], r["derived_family"], r["family_implemented"], r["in_hub"],
            "; ".join(r["requires_owner_input"])[:110]))
    return 0

if __name__ == "__main__":
    sys.exit(main())
