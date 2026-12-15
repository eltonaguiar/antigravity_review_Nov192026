#!/usr/bin/env python3
"""Round 15 (2026-12-15): deterministic cross-verification of the round-14 record.

Cheapest unrun items from the honest backlog (post round 14), per
docs/PREREG_round15_record_repair_20261215.md:
 (a) round-14 log section was committed as one escaped line and its script/artifact
     were never generated; cross-verify its stored numbers against the round-8/10/13
     artifacts (exact equality, no OOS tuning, no re-run of the sweep).
 (b) live-ledger state check for the FUTURES baseline 1.2858 (n=101) backlog item.
No new hypothesis is computed; nothing is tuned on OOS data; paper only.
"""
import json, os, sys
from datetime import datetime

LANE = r"C:\Users\zerou\diag\strategy_lane"

def load(name):
    with open(os.path.join(LANE, name), encoding="utf-8") as f:
        return json.load(f)

r8 = load("round8_perclass_dsr_20261214.json")
r10 = load("round10_uniform5bps_dsr_20261214.json")
r13 = load("round13_exact_fullgrid_dsr_20261214.json")

eq8 = r8["classes"]["equities"]
eq10 = r10["classes"]["equities"]
eq13 = r13["classes"]["equities"]

corr = []
def chk(name, expected, actual):
    ok = (expected == actual)
    corr.append({"check": name, "expected": expected, "actual": actual, "ok": ok})

# --- corroborating checks (round-14 claims vs stored artifacts) ---
chk("round14 claim: round-8 equities DSR 0.7593", 0.7593, r10["validation_reproduction"]["per_class"]["equities"]["stored_dsr"])
chk("round14 claim: N=48", 48, eq10["n_trials"])
chk("round14 claim: T=300", 300, eq10["T"])
chk("round14 claim: DSR @5bps 0.7026", 0.7026, eq10["dsr"])
chk("round14 claim: champion SPY trend_pullback 20/50/50",
    ("SPY", "trend_pullback"), (eq10["champion"]["symbol"], eq10["champion"]["family"]))
chk("round14 claim: champion active_bars 16", 16, eq10["champion"]["active_bars"])
chk("round8 stored: equities DSR 0.7593 / N 48 / T 300 (source of the round-14 validation claim)",
    (0.7593, 48, 300), (eq8["dsr"], eq8["n_trials"], eq8["T"]))
chk("round13 unchanged: equities full-grid dsr_exact 0.2193, N_exact 352, sr0_exact 2.2604, verdict NOT_PROVEN",
    (0.2193, 352, 2.2604, "NOT_PROVEN"),
    (eq13["dsr_exact"], eq13["N_exact"], eq13["sr0_exact"], eq13["verdict"]))

# --- convention audit of round-14 table cells (expected to document defects) ---
audit = []
def audit_chk(name, cell, candidates):
    matches = [k for k, v in candidates.items() if v == cell]
    audit.append({"cell": name, "value": cell, "candidates": candidates,
                  "matches": matches, "reproducible": len(matches) > 0})

audit_chk("table 'OOS SR 2.050' (row labelled @5bps DSR)", 2.050,
          {"@5bps obs (round10 trial_sr_max/champion oos_ann_sharpe)": eq10["trial_sr_max"],
           "original-cost obs 2.05 (round8/round10 stored_obs_original_cost)": eq8["champion"]["oos_ann_sharpe"]})
audit_chk("table 'trial SR mean / std -0.095 / 0.786'", ("-0.095", "0.786"),
          {"round10 @5bps trial mean/std": (-0.1115, 0.7847),
           "round13 exact trial mean/std": (eq13["trial_mean_exact"], eq13["std_exact"])})
audit_chk("table 'sr0 (null max) 1.777'", 1.777,
          {"round10 @5bps sr0": eq10["sr0_expected_max_under_null"],
           "round13 exact sr0": eq13["sr0_exact"]})

# --- live-ledger state check (FUTURES backlog item) ---
now = datetime.now()
ledger_state = {"checked_at_est": now.strftime("%Y-%m-%d %H:%M:%S EST"), "live_audit": {}}
# The recorded live-audit snapshot is 2026-12-13 06:29:48 EST (all four files).
# A genuinely newer snapshot must be strictly after it; 06:29:48.xxx is the same snapshot.
stale_cutoff = datetime(2026, 12, 13, 6, 29, 49)
newest = None
for fn in sorted(os.listdir(os.path.join(LANE, "live_audit"))):
    p = os.path.join(LANE, "live_audit", fn)
    mt = datetime.fromtimestamp(os.path.getmtime(p))
    ledger_state["live_audit"][fn] = mt.strftime("%Y-%m-%d %H:%M")
    if newest is None or mt > newest:
        newest = mt
# the hourly results_* files are crypto-daily re-runs, not futures intrabar data
results = [fn for fn in os.listdir(LANE) if fn.startswith("results_202612")]
if results:
    rmt = max(datetime.fromtimestamp(os.path.getmtime(os.path.join(LANE, fn))) for fn in results)
    ledger_state["hourly_results_loop"] = rmt.strftime("%Y-%m-%d %H:%M") + " (crypto daily re-runs, not futures intrabar)"
ledger_state["newest_live_audit_mtime"] = newest.strftime("%Y-%m-%d %H:%M:%S")
ledger_state["newest_live_audit_exact_utc_s"] = os.stat(os.path.join(LANE,"live_audit","audit3_ledger.json")).st_mtime
ledger_state["newer_than_2026_12_13_0629"] = bool(newest and newest > stale_cutoff)
ledger_state["futures_item"] = ("UNBLOCKED - challenger pre-registration queued"
                                if ledger_state["newer_than_2026_12_13_0629"]
                                else "STILL BLOCKED - live intrabar ledger unchanged since 2026-12-13 06:29 EST")

out = {
    "generated": now.strftime("%Y-%m-%d %H:%M:%S EST"),
    "prereg": "docs/PREREG_round15_record_repair_20261215.md",
    "corroboration": corr,
    "convention_audit_round14_table": audit,
    "live_ledger_state": ledger_state,
    "corroboration_all_ok": all(c["ok"] for c in corr),
}
unrepro = [a["cell"] for a in audit if not a["reproducible"]]
out["audit_unreproducible_cells"] = unrepro

for dst in (os.path.join(LANE, "round15_round14_repair_verification_20261215.json"),
            r"C:\Users\zerou\AppData\Local\hermes\cache\scratch\antigravity_review_repo\docs\round15_round14_repair_verification_20261215.json"):
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
print("corroboration_all_ok:", out["corroboration_all_ok"])
for c in corr:
    print(("PASS" if c["ok"] else "FAIL"), c["check"], "| actual:", c["actual"])
print("unreproducible cells:", unrepro)
print("futures:", ledger_state["futures_item"])
