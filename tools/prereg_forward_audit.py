#!/usr/bin/env python3
"""Audit the pre-registered forward registry against the contract the runner enforces.

The question is not "does a forward page exist" but "can tools/hub_prereg_forward.py load
and measure these tests". That runner reads the `tests` key and requires, per row:
id, family, params, universe, forward_start, registered_at and gate.min_n / gate.t_min / gate.pf_min (legacy min_closed_trades/min_t/min_pf accepted); it refuses an unknown family and refuses a forward_start that precedes the
registration. This audit applies the same rules, plus two registry-level facts the runner
cannot check: the linked hub row must exist when a strategy_id is declared, and a row whose
recorded universe cannot resolve is reported as measurement-void rather than "waiting".

History: the 2026-12-04 registry replaced a live 7-test registry with 4 metadata-only rows,
which broke the runner outright ("no registered tests"). The rebuild is verified here, not
assumed: runnable counts only rows that satisfy every rule below.

    python tools/prereg_forward_audit.py [--registry PATH] [--out PATH]
"""
from __future__ import annotations
import argparse, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
#: The live registry the runner consumes. Read a mirror carried by THIS repo so the audit
#: does not depend on another clone's working tree (that checkout can sit on a branch that
#: predates the file); --registry still points at the fte source when you want to diff them.
REG = os.path.join(DOCS, "kyt_preregistrations.json")
REG_FTE = r"C:/Users/zerou/findtorontoevents_repo/docs/strategy_hub/kyt_preregistrations.json"
HUB = os.path.join(DOCS, "strategies_hub.json")
OUT = os.path.join(DOCS, "prereg_forward_audit.json")

#: Must match tools/hub_prereg_forward.py in the fte repo. An unknown family is refused
#: by the runner, so it cannot be counted runnable here.
IMPLEMENTED = {"z_fade", "kyt_breakout"}
#: Must match tools/hub_prereg_forward.py IMPLEMENTED_FILTERS.
IMPLEMENTED_FILTERS = {"vix_below"}
REQUIRED = ("id", "family", "params", "universe", "forward_start", "registered_at")
GATE_KEYS = ("min_n", "t_min", "pf_min")  # canonical; legacy min_closed_trades/min_t/min_pf accepted and mapped


def _sha(path):
    if not os.path.exists(path):
        return None
    import hashlib
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _day(x):
    try:
        return datetime.date.fromisoformat(str(x)[:10])
    except Exception:
        return None


def audit_row(t, hub_ids):
    """Return (runnable, reasons, detail) for one runner-schema row."""
    reasons = []
    missing = [k for k in REQUIRED if not t.get(k)]
    gate = dict(t.get("gate") or {})
    # Accept the legacy field names the registry was filed with, then check one dialect -
    # the same normalisation tools/hub_prereg_forward.py applies at load.
    if gate.get("min_n") is None:
        gate["min_n"] = gate.get("min_closed_trades")
    if gate.get("t_min") is None:
        gate["t_min"] = gate.get("min_t")
    if gate.get("pf_min") is None:
        gate["pf_min"] = gate.get("min_pf")
    missing_gate = [k for k in GATE_KEYS if gate.get(k) is None]
    if missing:
        reasons.append("missing " + ", ".join(missing))
    if missing_gate:
        reasons.append("gate missing " + ", ".join(missing_gate))
    fam = t.get("family")
    if fam and fam not in IMPLEMENTED:
        reasons.append("family %s is not implemented by the runner" % fam)
    st, rg = _day(t.get("forward_start")), _day(t.get("registered_at"))
    if st and rg and st < rg:
        reasons.append("forward_start %s precedes registration %s (post-hoc)" % (st, rg))
    sid = t.get("strategy_id")
    if sid and sid not in hub_ids:
        reasons.append("strategy_id %s absent from hub" % sid)
    if t.get("measurement_void_reason"):
        reasons.append("measurement void: " + t["measurement_void_reason"])
    # Entry filters: the runner refuses an unknown key or a filter on a family with no
    # filter path, so the audit must refuse the same two cases or the two disagree.
    ef = (t.get("params") or {}).get("entry_filter")
    if ef is not None:
        if not isinstance(ef, dict) or not ef:
            reasons.append("entry_filter is not a non-empty object")
        else:
            unknown = [k for k in ef if k not in IMPLEMENTED_FILTERS]
            if unknown:
                reasons.append("entry_filter keys %s are not implemented"
                               % ", ".join(sorted(map(str, unknown))))
            if fam and fam != "z_fade":
                reasons.append("entry_filter implemented for z_fade only (family %s)" % fam)
    return (not reasons), reasons, {"missing_required": missing,
                                    "missing_gate": missing_gate,
                                    "family_implemented": (fam in IMPLEMENTED) if fam else False,
                                    "strategy_id_in_hub": (sid in hub_ids) if sid else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=REG)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    reg = json.load(open(a.registry, encoding="utf-8"))
    hub = json.load(open(HUB, encoding="utf-8"))
    hub_ids = {s.get("id") for s in (hub.get("strategies") or [])}

    rows, blocked_rows, blocked = [], [], 0
    for t in reg.get("tests") or []:
        ok, reasons, detail = audit_row(t, hub_ids)
        rows.append(dict({"test_id": t.get("id"), "strategy_id": t.get("strategy_id"),
                          "family": t.get("family"), "asset_class": t.get("asset_class"),
                          "forward_start": t.get("forward_start"),
                          "runnable": ok, "blocked_reason": "; ".join(reasons) or None,
                          "source": t.get("source")}, **detail))
        if not ok:
            blocked += 1

    # v1 rows: preserved for the record, blocked by definition.
    for t in reg.get("superseded_metadata_only_v1") or []:
        blocked_rows.append({"test_id": t.get("test_id"), "strategy_id": t.get("strategy_id"),
                             "asset_class": t.get("asset_class"),
                             "forward_start": t.get("forward_start"),
                             "runnable": False,
                             "blocked_reason": t.get("blocked_reason") or "metadata-only (v1)"})

    runnable = len(rows) - blocked
    payload = {
        "schema": "prereg-forward-audit/v2",
        "registry": a.registry,
        "registry_sha256": _sha(a.registry),
        "registry_source_fte": REG_FTE,
        "registry_fte_sha256": _sha(REG_FTE),
        "registry_in_sync": (_sha(a.registry) == _sha(REG_FTE)) if os.path.exists(REG_FTE) else None,
        "registry_schema": reg.get("schema"),
        "registry_registered_at": reg.get("registered_at"),
        "registry_written_at": reg.get("v2_written_at") or reg.get("registered_at"),
        "registry_registered_by": reg.get("registered_by"),
        "gate_version": reg.get("gate_version"),
        "audited_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "runner_contract": {"registry_key": "tests", "required": list(REQUIRED),
                            "gate_keys": list(GATE_KEYS), "implemented_families": sorted(IMPLEMENTED)},
        "rows": rows,
        "superseded_metadata_only_v1": blocked_rows,
        "summary": {
            "tests": len(rows),
            "runnable": runnable,
            "blocked": blocked,
            "rows_missing_family": sum(1 for r in rows if "family" in r["missing_required"] or r["family"] is None),
            "rows_missing_params": sum(1 for r in rows if "params" in r["missing_required"]),
            "rows_with_unknown_strategy_id": sum(1 for r in rows if r["strategy_id_in_hub"] is False),
            "superseded_metadata_only": len(blocked_rows),
        },
        "verdict": _verdict(len(rows), runnable, blocked, len(blocked_rows)),
    }
    json.dump(payload, open(a.out, "w", encoding="utf-8", newline="\n"), indent=2)
    print(json.dumps(payload["summary"], indent=2))
    print(payload["verdict"])
    for r in rows:
        print("%-16s %-13s runnable=%-5s %s"
              % (r["test_id"], r["family"], r["runnable"], r["blocked_reason"] or ""))
    return 0


def _verdict(n, runnable, blocked, superseded):
    if n == 0:
        return ("REGISTRY EMPTY: no runner-schema tests. The forward track cannot close a trade; "
                "nothing here is a negative result, it is a missing registration.")
    if runnable == 0:
        return ("REGISTRY METADATA-ONLY: 0 of %d runner-schema rows are runnable, so the forward "
                "track cannot close a trade. Re-register with family and params - a re-registration "
                "is a new trial." % n)
    return ("REGISTRY RUNNABLE: %d of %d runner-schema tests satisfy the runner contract "
            "(family implemented, params + universe + gate recorded, window not post-hoc); "
            "%d blocked. %d v1 metadata-only rows are preserved for the record and are not "
            "counted as trials. Closing a trade is still a wait, not a result."
            % (runnable, n, blocked, superseded))


if __name__ == "__main__":
    sys.exit(main())
