#!/usr/bin/env python3
"""Hard CI gate: PBO <= 0.05 AND DSR >= 0.95 before any CANDIDATE status.

Run in CI (.github/workflows/gates.yml) and by hand after any hub refresh:

    python tools/gate_pbo_dsr.py                 # verify, write report, exit 1 on claims
    python tools/gate_pbo_dsr.py --repair        # demote every violating claim, then verify
    python tools/gate_pbo_dsr.py --report out.json --allow-fail

Exit codes: 0 = no unsupported claim (clean), 1 = BLOCKED (a row claims
CANDIDATE/FORWARD/PROVEN without both gates), 2 = cannot evaluate (inputs
missing). A 2 is never a pass: an unreadable input is a failed gate.

The policy lives in tools/pbo_dsr_policy.py and is frozen in
docs/gate_thresholds.json. 1 - DSR is never accepted as PBO
(docs/DSR_PBO_CONTRACT.md).

--repair is the only writer: it demotes a violating row to OBSERVE ("watched
only; no promotable evidence exists") and records why, so the provenance of the
demotion is auditable instead of being a silent edit. It owns ``gate_applied_at``
(the gate's own record) and advances ``regenerated_at`` (the hub's freshness
field, see tools/hub_freshness.py); it writes in the JSON shape already on disk
so a repair is not a whole-file reformat.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import pbo_dsr_policy as policy  # noqa: E402
import hub_freshness as HF  # noqa: E402  (timestamp ownership, see tools/hub_freshness.py)

REPORT_SCHEMA = "pbo-dsr-gate-report/v1"


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def load_rows(path, key):
    doc = policy.load_json(path)
    rows = doc.get(key) or []
    if not isinstance(rows, list):
        raise ValueError("%s: %r is not a list" % (path, key))
    return doc, rows


def claims_of(rows):
    return [r for r in rows if str(r.get("status") or "").upper() in policy.GATED_STATUSES]


def evaluate_sources(sources, dsr_doc, pbo_art, pbo_errors):
    """Verdict per (source, row). The same id is judged once but repaired everywhere."""
    verdicts = []
    for src in sources:
        for row in claims_of(src["rows"]):
            v = policy.evaluate_row(row.get("id"), row.get("status"), dsr_doc,
                                    pbo_art, pbo_errors)
            v["source"] = src["path_name"]
            v["row"] = row
            verdicts.append(v)
    return verdicts


def update_counts(doc, key):
    rows = doc.get(key) or []
    counts = {}
    for r in rows:
        st = str(r.get("status") or "UNKNOWN").upper()
        counts[st] = counts.get(st, 0) + 1
    for field in ("status_counts", "counts"):
        if field in doc:
            doc[field] = counts
    return counts


def repair(sources, verdicts, stamp):
    """Demote every failing claim in every source. Returns ids touched."""
    bad_ids = {str(v["id"]) for v in verdicts if v["gated"] and not v["pass"]}
    touched = []
    for src in sources:
        changed = 0
        for row in src["rows"]:
            rid = str(row.get("id"))
            if rid not in bad_ids:
                continue
            if str(row.get("status") or "").upper() not in policy.GATED_STATUSES:
                continue
            why = next((v["reasons"] for v in verdicts
                        if str(v["id"]) == rid and v["gated"] and not v["pass"]), [])
            row["status_before_gate"] = row.get("status")
            row["status"] = policy.RESEARCH_ONLY_STATUS
            row["status_source"] = "pbo-dsr hard gate: " + "; ".join(why)
            row["status_note"] = (
                "demoted from %s: CANDIDATE requires PBO <= %.2f and DSR >= %.2f at N=%s; "
                "neither a DSR-only pass nor an unavailable PBO can buy the label "
                "(docs/DSR_PBO_CONTRACT.md)"
                % (row["status_before_gate"], policy.HURDLE_PBO, policy.HURDLE_DSR,
                   list(policy.DSR_TRIAL_COUNTS)))
            row["gate_demoted_at"] = stamp
            row["gate_policy"] = "pbo<=0.05 && dsr>=0.95"
            row["gate_reasons"] = why
            changed += 1
            if rid not in touched:
                touched.append(rid)
        if changed:
            src["doc"]["gate_applied_at"] = stamp
            src["doc"]["gate_policy"] = "pbo<=0.05 && dsr>=0.95"
            update_counts(src["doc"], src["key"])
            # A demotion rewrites row status: it is a content change, so the
            # freshness field must move with it. gate_applied_at records THIS
            # gate; regenerated_at is the field a freshness consumer reads.
            HF.advance(src["doc"], stamp)
            HF.write_like(src["path"], src["doc"])
            print("repair: %d row(s) demoted to %s in %s"
                  % (changed, policy.RESEARCH_ONLY_STATUS, src["path_name"]))
    return touched


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategies", default=os.path.join(ROOT, "docs", "strategies.json"))
    ap.add_argument("--hub", default=os.path.join(ROOT, "docs", "strategies_hub.json"))
    ap.add_argument("--dsr", default=os.path.join(ROOT, "docs", "dsr_sensitivity.json"))
    ap.add_argument("--pbo", default=os.path.join(ROOT, "docs", "pbo_cscv.json"))
    ap.add_argument("--report", default=os.path.join(ROOT, "docs", "status_gate_report.json"))
    ap.add_argument("--repair", action="store_true",
                    help="demote every violating claim to %s, then re-verify"
                         % policy.RESEARCH_ONLY_STATUS)
    ap.add_argument("--allow-fail", action="store_true", help="report but exit 0 (dry runs)")
    args = ap.parse_args(argv)

    missing = [p for p in (args.strategies, args.hub, args.dsr) if not os.path.exists(p)]
    if missing:
        print("BLOCKED (cannot evaluate): missing %s" % ", ".join(missing))
        return 2

    try:
        strat_doc, strat_rows = load_rows(args.strategies, "rows")
        hub_doc, hub_rows = load_rows(args.hub, "strategies")
        dsr_doc = policy.load_json(args.dsr)
    except (ValueError, OSError) as exc:
        print("BLOCKED (cannot evaluate): %s" % exc)
        return 2

    # The matrix path inside the artifact is repo-relative. Anchor it on the tree
    # the artifact itself lives in (docs/pbo_cscv.json -> repo root), not on this
    # tool's checkout, so a copied tree validates against its own matrix.
    pbo_root = os.path.dirname(os.path.dirname(os.path.abspath(args.pbo)))
    pbo_art, pbo_errors = policy.validate_pbo_artifact(args.pbo, repo_root=pbo_root)
    sources = [
        {"path": args.strategies, "path_name": os.path.basename(args.strategies),
         "key": "rows", "doc": strat_doc, "rows": strat_rows},
        {"path": args.hub, "path_name": os.path.basename(args.hub),
         "key": "strategies", "doc": hub_doc, "rows": hub_rows},
    ]

    stamp = utcnow()
    verdicts = evaluate_sources(sources, dsr_doc, pbo_art, pbo_errors)
    touched = repair(sources, verdicts, stamp) if args.repair else []
    if args.repair:
        # Re-read from disk: the repair must be judged by the same code path a
        # later CI run will use, not by the in-memory intent of the writer.
        strat_doc, strat_rows = load_rows(args.strategies, "rows")
        hub_doc, hub_rows = load_rows(args.hub, "strategies")
        sources = [
            {"path": args.strategies, "path_name": os.path.basename(args.strategies),
             "key": "rows", "doc": strat_doc, "rows": strat_rows},
            {"path": args.hub, "path_name": os.path.basename(args.hub),
             "key": "strategies", "doc": hub_doc, "rows": hub_rows},
        ]
        verdicts = evaluate_sources(sources, dsr_doc, pbo_art, pbo_errors)

    # One id can appear in both artifacts. Judge it once, but record every source
    # that advertised it -- a claim repaired in one file and left in the other is
    # still an advertised claim.
    merged = {}
    for v in verdicts:
        rid = str(v["id"])
        m = merged.setdefault(rid, {"id": rid, "status": v["status"], "sources": [],
                                    "reasons": [], "dsr": v["dsr"],
                                    "pbo_row": v["pbo_row"], "pbo_board": v["pbo_board"],
                                    "pass": True})
        if v["source"] not in m["sources"]:
            m["sources"].append(v["source"])
        for r in v["reasons"]:
            if r not in m["reasons"]:
                m["reasons"].append(r)
        m["pass"] = m["pass"] and v["pass"]

    failing = [m for m in merged.values() if not m["pass"]]
    passing = [m for m in merged.values() if m["pass"]]

    report = {
        "schema": REPORT_SCHEMA,
        "generated_at": stamp,
        "policy": policy.policy_document(),
        "inputs": {
            "strategies": {"path": os.path.basename(args.strategies),
                           "sha256": policy.sha256_file(args.strategies),
                           "rows": len(strat_rows)},
            "hub": {"path": os.path.basename(args.hub),
                    "sha256": policy.sha256_file(args.hub),
                    "rows": len(hub_rows)},
            "dsr": {"path": os.path.basename(args.dsr),
                    "sha256": policy.sha256_file(args.dsr)},
            "pbo": {"path": os.path.basename(args.pbo),
                    "present": os.path.exists(args.pbo),
                    "valid": pbo_art is not None,
                    "errors": pbo_errors,
                    "pbo": (pbo_art["_pbo"] if pbo_art else None)},
        },
        "claims_checked": len(merged),
        "claims_passing": len(passing),
        "violations": failing,
        "repaired_ids": touched,
        "result": "BLOCKED" if failing else "PASS",
        "note": ("PBO<=0.05 AND DSR>=0.95 are both required. An unavailable PBO is a failed "
                 "gate, not a waived one. 1-DSR is never read as PBO."),
    }
    with open(args.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print("gate_pbo_dsr: %s - claims=%d passing=%d violations=%d pbo_valid=%s"
          % (report["result"], report["claims_checked"], report["claims_passing"],
             len(failing), pbo_art is not None))
    if pbo_errors:
        for e in pbo_errors:
            print("  pbo: %s" % e)
    for v in failing[:40]:
        print("  GATE_FAIL %s (%s) status=%s dsr=%s pbo_row=%s: %s"
              % (v["id"], ",".join(v["sources"]), v["status"], v["dsr"], v["pbo_row"],
                 "; ".join(v["reasons"])[:200]))
    print("gate_pbo_dsr: report written to %s" % args.report)
    if failing:
        return 0 if args.allow_fail else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
