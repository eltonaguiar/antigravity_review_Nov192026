#!/usr/bin/env python3
"""Derive each strategy's status from evidence, then show where the labels disagree.

The hub once labelled 74 rows CANDIDATE while the DSR table had no survivor at N>=296 and 110 of
158 strategies held fewer than 200 non-overlapping trades. A label that no rule produced is a
claim. This computes the label the rules produce and reports the disagreement matrix.
The promotion rung requires BOTH gates -- PBO<=0.05 (validated CSCV artifact) and DSR>=0.95
at N=110 and N=296 -- via tools/pbo_dsr_policy.py.

Two defects this file carried until 2026-12-08 (review cycle 70), both fixed here:

  * It read the CROSS-SECTIONAL table (docs/dsr_sensitivity.json:rows) for dsr_best and for the
    ELIMINATED branch while policy.evaluate_row judged the DECLARED gate basis (rows_row_basis,
    the row-variance table that mirrors the hub's own evidence.dsr). On the same 18 advertised
    rows that produced "1 survives, 17 demoted, 13 ELIMINATED (best DSR < 0.5)" beside a
    status_gate_report.json that passed all 18 -- two official artifacts contradicting each other
    about the same rows. One artifact, one basis: this module now calls policy.gate_rows(dsr_doc)
    and publishes the basis name it used (inputs.dsr_basis).
  * It granted PROVEN from the registry-wide summary.runnable count. On 2026-12-08 that was 8
    runnable forward tests, none of which named a hub strategy (strategy_id: null on every one),
    while the single surviving row (HERMES-N02) is not in the registry at all. A global count
    cannot prove a ROW, so PROVEN now needs a forward test linked to that row (or the row's own
    evidence.forward closed trades) and records the linkage per row.

    python tools/derive_status.py            # rebuild docs/status_derivation.json
    python tools/derive_status.py --check    # exit 1 if the committed artifact is stale
"""
from __future__ import annotations
import argparse, collections, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pbo_dsr_policy as policy  # noqa: E402

ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(DOCS, "status_derivation.json")

def load(name):
    p = os.path.join(DOCS, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None

def forward_links(fwd_progress):
    """Forward tests keyed by the hub row they NAME.

    A test that names no strategy_id cannot support any row's PROVEN claim: the registry
    proves a rule family is running, not that this row has forward evidence.
    """
    by_row = {}
    for t in ((fwd_progress or {}).get("tests") or []):
        sid = t.get("strategy_id")
        if not sid:
            continue
        rec = by_row.setdefault(str(sid), {"tests": [], "n_closed": 0, "verdicts": []})
        rec["tests"].append(t.get("id"))
        rec["n_closed"] = max(rec["n_closed"], int(((t.get("progress") or {}).get("n")) or 0))
        if t.get("verdict"):
            rec["verdicts"].append(str(t.get("verdict")))
    return by_row

def build():
    # The comparison column is the hub's own status, not the export's: the hub is the
    # ledger of record (tools/reconcile_strategies_status.py moves the export toward
    # it), and it is the only artifact that carries INSUFFICIENT_EVIDENCE. Reading the
    # export here is how this page advertised "74" while the hub held 18.
    strat = (load("strategies_hub.json") or {}).get("strategies") or []
    dsr_doc = load("dsr_sensitivity.json") or {}
    # The SAME table the promotion gate reads. gate_rows() fails closed on an ambiguous
    # artifact rather than silently falling back to the other table.
    dsr, dsr_basis = policy.gate_rows(dsr_doc)
    nov = (load("nonoverlap.json") or {}).get("rows") or []
    uni = load("universe_reconciliation.json") or {}

    dsr_by = {r["strategy_id"]: r for r in dsr}
    nov_by = {r["strategy_id"]: r for r in nov}
    flagged = collections.Counter(t["strategy_id"] for t in (uni.get("flagged_trades") or []))
    n_by = collections.Counter(t["strategy_id"] for t in (uni.get("flagged_trades") or []))

    fwd = load("prereg_forward_audit.json") or {}
    forward_runnable = (fwd.get("summary") or {}).get("runnable", 0)
    fwd_by_row = forward_links(load("forward_progress.json"))

    pbo_path = os.path.join(DOCS, "pbo_cscv.json")
    pbo_art, pbo_errors = policy.validate_pbo_artifact(
        pbo_path, repo_root=os.path.dirname(DOCS))

    rows, matrix = [], collections.Counter()
    for r in strat:
        sid = r["id"]
        d = dsr_by.get(sid) or {}
        table = d.get("dsr_at_each_N") or {}
        vals = [v for v in table.values() if v is not None]
        n_over = (nov_by.get(sid) or {}).get("n_nonoverlap")
        n_tot = (nov_by.get(sid) or {}).get("n_total") or 0
        flagged_n = flagged.get(sid, 0)
        surv_pct = 100.0 * flagged_n / n_tot if n_tot else None

        # Hard promotion gate: PBO<=0.05 AND DSR>=0.95 (tools/pbo_dsr_policy.py).
        # A DSR of 0.75 at some N is not a promotion criterion -- that reading is
        # how 74 rows were labelled CANDIDATE with zero survivors. PBO is not
        # 1-DSR; without a retained CSCV matrix the gate is unanswered, and an
        # unanswered gate is a failed gate (docs/DSR_PBO_CONTRACT.md).
        # The whole document, not a {"rows": ...} wrapper: the wrapper drops gate_basis and the
        # policy would silently fall back to the cross-sectional table.
        gate = policy.evaluate_row(sid, "CANDIDATE", dsr_doc, pbo_art, pbo_errors)
        gate_pass = bool(gate["pass"])
        floor_ok = (n_over or 0) >= 200
        gate_ok = gate_pass and floor_ok

        # Forward evidence for THIS row: a registry test that names it, else the row's own
        # evidence.forward block. The registry-wide runnable count is published separately and
        # is never a promotion argument.
        link = fwd_by_row.get(sid) or {}
        ev_fwd_n = int((((r.get("evidence") or {}).get("forward") or {}).get("n")) or 0)
        fwd_closed = max(int(link.get("n_closed") or 0), ev_fwd_n)

        if not vals:
            label, why = (("BLOCKED_ON_DATA" if n_tot == 0 else "ACCUMULATING"),
                          ("no price-backed trades" if n_tot == 0 else "fewer than 30 dated trades"))
        elif gate_ok and fwd_closed > 0:
            label, why = "PROVEN", (
                "PBO<=0.05 and DSR>=0.95 at N=%s with >=200 non-overlapping trades and forward "
                "evidence naming this row (%s, %d closed forward trades)"
                % (list(policy.DSR_TRIAL_COUNTS),
                   ", ".join(link.get("tests") or []) or "evidence.forward", fwd_closed))
        elif gate_ok:
            label, why = "CANDIDATE", (
                "PBO<=0.05 and DSR>=0.95 at N=%s with >=200 non-overlapping trades"
                % (list(policy.DSR_TRIAL_COUNTS),))
        elif gate_pass and not floor_ok:
            # A thin sample is not a refuted edge: eliminating on it would claim the opposite
            # of what was measured.
            label, why = "ACCUMULATING", (
                "promotion gate passed at N=%s; sample floor not met (%s non-overlapping trades < 200)"
                % (list(policy.DSR_TRIAL_COUNTS),
                   "no" if n_over is None else n_over))
        elif max(vals) < 0.5:
            label, why = "ELIMINATED", "best DSR %.3f < 0.50 on the %s basis" % (max(vals), dsr_basis)
        else:
            label, why = "ACCUMULATING", "fails promotion gate (%s)" % (
                "; ".join(gate["reasons"])[:160] or "sample floor")

        cur = str(r.get("status") or "UNKNOWN").upper()
        matrix[(cur, label)] += 1
        rows.append({"id": sid, "label_current": cur, "label_derived": label, "reason": why,
                     "dsr_basis": dsr_basis,
                     "dsr_best": round(max(vals), 3) if vals else None,
                     "dsr_at_n110": (table.get("110") if table.get("110") is None
                                     else round(table["110"], 4)),
                     "dsr_at_n296": (table.get("296") if table.get("296") is None
                                     else round(table["296"], 4)),
                     "pbo_row": gate.get("pbo_row"),
                     "promotion_gate_pass": gate_pass,
                     "sample_floor_ok": floor_ok,
                     "n_nonoverlap": n_over, "survivorship_pct": round(surv_pct, 2) if surv_pct is not None else None,
                     "forward_linked": bool(link),
                     "forward_tests": list(link.get("tests") or []),
                     "forward_n_closed": fwd_closed})

    live = {"CANDIDATE", "PROVEN", "FORWARD"}
    advertised = [r for r in rows if r["label_current"] in live]
    surviving = [r for r in advertised if r["label_derived"] in live]
    payload = {
        "schema": "status-derivation/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rules": {"promotion": "PBO<=0.05 from a validated CSCV artifact AND DSR>=0.95 at N=110 and N=296 (tools/pbo_dsr_policy.py); PBO unavailable means no promotion",
                  "PROVEN": "promotion gate passed AND n_nonoverlap>=200 AND forward evidence that names this row (a registry test with strategy_id == id, or evidence.forward) with closed trades",
                  "CANDIDATE": "promotion gate passed AND n_nonoverlap>=200",
                  "ELIMINATED": "best DSR < 0.5 on the gate basis docs/dsr_sensitivity.json declares",
                  "BLOCKED_ON_DATA": "no price-backed trades",
                  "ACCUMULATING": "everything else; a sample below the 200-trade floor is ACCUMULATING, never ELIMINATED"},
        "inputs": {"strategies": len(strat), "dsr_rows": len(dsr), "dsr_basis": dsr_basis,
                   "current_status_source": "docs/strategies_hub.json",
                   "nonoverlap_rows": len(nov),
                   "forward_runnable": forward_runnable,
                   "forward_tests_naming_a_row": sum(1 for t in ((load("forward_progress.json") or {}).get("tests") or [])
                                                     if t.get("strategy_id"))},
        "rows": rows,
        "disagreements": [{"current": k[0], "derived": k[1], "count": v}
                          for k, v in sorted(matrix.items(), key=lambda kv: -kv[1])],
        "summary": {"advertised_live": len(advertised), "surviving_derivation": len(surviving),
                    "pbo_available": pbo_art is not None,
                    "pbo_errors": pbo_errors,
                    "promotion_gate": policy.policy_document(),
                    "surviving_ids": [r["id"] for r in surviving],
                    "demoted": len(advertised) - len(surviving),
                    "forward_proven_rows": [r["id"] for r in rows if r["label_derived"] == "PROVEN"],
                    "gate_pass_but_below_sample_floor": [r["id"] for r in advertised
                                                         if r["promotion_gate_pass"] and not r["sample_floor_ok"]]},
    }
    return payload

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="do not write; exit 1 if the committed artifact disagrees with the current inputs")
    a = ap.parse_args(argv)
    payload = build()
    if a.check:
        if not os.path.exists(OUT):
            print("status derivation: MISSING %s" % OUT)
            return 1
        old = json.load(open(OUT, encoding="utf-8"))
        old_by = {r["id"]: r for r in (old.get("rows") or [])}
        diffs = []
        for r in payload["rows"]:
            o = old_by.get(r["id"]) or {}
            if o.get("label_derived") != r["label_derived"] or o.get("label_current") != r["label_current"]:
                diffs.append((r["id"], o.get("label_current"), r.get("label_current"),
                              o.get("label_derived"), r.get("label_derived")))
        old_basis = ((old.get("inputs") or {}).get("dsr_basis") or "")
        basis_ok = str((old.get("inputs") or {}).get("dsr_basis") or "") == payload["inputs"]["dsr_basis"]
        print("status derivation: %d row(s) drifted; basis recorded=%r current=%r"
              % (len(diffs), old_basis, payload["inputs"]["dsr_basis"]))
        for d in diffs[:20]:
            print("  DRIFT %-24s current %s->%s derived %s->%s" % d)
        return 0 if (not diffs and basis_ok) else 1
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=1)
    print("advertised live: %d | survive derivation: %d | DSR basis: %s"
          % (payload["summary"]["advertised_live"], payload["summary"]["surviving_derivation"],
             payload["inputs"]["dsr_basis"]))
    for k, v in sorted(collections.Counter((r["label_current"], r["label_derived"])
                                           for r in payload["rows"]).items(), key=lambda kv: -kv[1])[:8]:
        print("  %-16s -> %-16s %3d" % (k[0], k[1], v))
    return 0

if __name__ == "__main__":
    sys.exit(main())
