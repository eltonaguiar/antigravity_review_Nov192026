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
                                       [--fte-registry PATH] [--fte-ref REF]
                                       [--require-sync]

`registry_in_sync` is MEASURED, not inherited: the mirror is re-read and the
source of record is re-read on every run (tools/registry_sync.py, line endings
normalised), and `--require-sync` makes a drift a non-zero exit so CI can gate
on it. A sha that both sides echo can only ever agree with itself.
"""
from __future__ import annotations
import argparse, datetime, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import registry_sync  # noqa: E402  (the source-of-record reader, same directory)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
#: The live registry the runner consumes. Read a mirror carried by THIS repo so the audit
#: does not depend on another clone's working tree. The mirror is a COPY: the source of
#: record is the FTE repo, read fresh each run by tools/registry_sync.py.
REG = os.path.join(DOCS, "kyt_preregistrations.json")
HUB = os.path.join(DOCS, "strategies_hub.json")
OUT = os.path.join(DOCS, "prereg_forward_audit.json")

#: Must match tools/hub_prereg_forward.py in the fte repo. An unknown family is refused
#: by the runner, so it cannot be counted runnable here.
IMPLEMENTED = {"z_fade", "kyt_breakout"}
#: Must match tools/hub_prereg_forward.py IMPLEMENTED_FILTERS.
IMPLEMENTED_FILTERS = {"vix_below"}
REQUIRED = ("id", "family", "params", "universe", "forward_start", "registered_at")
GATE_KEYS = ("min_n", "t_min", "pf_min")  # canonical; legacy min_closed_trades/min_t/min_pf accepted and mapped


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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=REG)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--fte-registry", default=os.environ.get("FTE_REGISTRY"),
                    help="offline override: read this FTE registry copy instead of the "
                         "published source of record (labelled local_file in the artifact)")
    ap.add_argument("--fte-ref", default=os.environ.get("FTE_REF", registry_sync.FTE_REF),
                    help="FTE branch/tag/commit to read (default main)")
    ap.add_argument("--require-sync", action="store_true",
                    help="exit non-zero when the mirror differs from the source of record "
                         "or the KYT-05R provenance is missing (CI gate)")
    a = ap.parse_args(argv)

    reg_bytes = open(a.registry, "rb").read()
    reg = registry_sync.load_bytes(reg_bytes)
    hub = json.load(open(HUB, encoding="utf-8"))
    hub_ids = {s.get("id") for s in (hub.get("strategies") or [])}

    # Read the source of record NOW. This is the direction that was inverted: the
    # mirror is measured against FTE, never the other way round, and never against
    # a sha recorded in an earlier artifact.
    source, source_error = None, None
    try:
        source = registry_sync.read_source(a.fte_registry, ref=a.fte_ref)
    except registry_sync.SourceUnavailable as exc:
        source_error = str(exc)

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

    # Superseded registrations: kept visible, never counted as trials. A duplicate filed to
    # work around a defect in another row must not inflate the trial denominator once the
    # defect is fixed, and deleting it from the record is not an option either.
    superseded = []
    for t in reg.get("superseded_entries") or []:
        superseded.append({"test_id": t.get("id"), "strategy_id": t.get("strategy_id"),
                           "family": t.get("family"), "asset_class": t.get("asset_class"),
                           "forward_start": t.get("forward_start"),
                           "runnable": False,
                           "superseded_utc": t.get("superseded_utc"),
                           "superseded_reason": t.get("superseded_reason")
                           or "superseded by a correction to another registration"})

    # v1 rows: preserved for the record, blocked by definition.
    for t in reg.get("superseded_metadata_only_v1") or []:
        blocked_rows.append({"test_id": t.get("test_id"), "strategy_id": t.get("strategy_id"),
                             "asset_class": t.get("asset_class"),
                             "forward_start": t.get("forward_start"),
                             "runnable": False,
                             "blocked_reason": t.get("blocked_reason") or "metadata-only (v1)"})

    runnable = len(rows) - blocked
    if source is not None:
        source_doc = registry_sync.load_bytes(source["bytes"])
        fte_sha = registry_sync.content_sha(source["bytes"])
        moved_fields = registry_sync.diff_registries(reg, source_doc)
        source_invariants = registry_sync.reregistration_invariants(source_doc)
    else:
        fte_sha, moved_fields, source_invariants = None, [], None
    invariants = registry_sync.reregistration_invariants(reg)
    mirror_sha = registry_sync.content_sha(reg_bytes)

    payload = {
        "schema": "prereg-forward-audit/v2",
        "registry": os.path.relpath(a.registry, ROOT).replace(os.sep, "/")
                    if os.path.abspath(a.registry).startswith(os.path.abspath(ROOT)) else a.registry,
        "registry_sha256": mirror_sha,
        "registry_bytes": len(registry_sync.normalize_bytes(reg_bytes)),
        "registry_source_fte": (source["location"] if source else
                               (a.fte_registry or registry_sync.FTE_RAW.format(
                                   repo=registry_sync.FTE_REPO, ref=a.fte_ref,
                                   path=registry_sync.FTE_PATH))),
        "registry_fte_kind": (source["kind"] if source else None),
        "registry_fte_commit": (source.get("commit") if source else None),
        "registry_fte_read_url": (source.get("read_url") if source else None),
        "registry_fte_ref": (source.get("ref") if source else a.fte_ref),
        "registry_fte_sha256": fte_sha,
        "registry_fte_bytes": (len(registry_sync.normalize_bytes(source["bytes"]))
                               if source else None),
        "registry_in_sync": (mirror_sha == fte_sha) if source is not None else None,
        "registry_source_error": source_error,
        "registry_moved_fields": moved_fields,
        "registry_source_invariants_ok": (source_invariants["ok"] if source_invariants else None),
        "kyt_reregistration_invariants": invariants,
        "registry_schema": reg.get("schema"),
        "registry_registered_at": reg.get("registered_at"),
        "registry_written_at": reg.get("v2_written_at") or reg.get("registered_at"),
        "registry_registered_by": reg.get("registered_by"),
        "gate_version": reg.get("gate_version"),
        "audited_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "runner_contract": {"registry_key": "tests", "required": list(REQUIRED),
                            "gate_keys": list(GATE_KEYS), "implemented_families": sorted(IMPLEMENTED)},
        "rows": rows,
        "superseded_entries": superseded,
        "superseded_metadata_only_v1": blocked_rows,
        "summary": {
            "tests": len(rows),
            "runnable": runnable,
            "blocked": blocked,
            "rows_missing_family": sum(1 for r in rows if "family" in r["missing_required"] or r["family"] is None),
            "rows_missing_params": sum(1 for r in rows if "params" in r["missing_required"]),
            "rows_with_unknown_strategy_id": sum(1 for r in rows if r["strategy_id_in_hub"] is False),
            "superseded_metadata_only": len(blocked_rows),
            "superseded_entries": len(superseded),
        },
        "verdict": _verdict(len(rows), runnable, blocked, len(blocked_rows)),
    }
    json.dump(payload, open(a.out, "w", encoding="utf-8", newline="\n"),
              indent=2, ensure_ascii=False)
    if not source:
        print("registry sync    : UNVERIFIED - %s" % source_error)
    else:
        print("registry sync    : %s  mirror %s (%d B) vs %s %s (%d B)%s"
              % ("IN SYNC" if payload["registry_in_sync"] else "DRIFT",
                 mirror_sha[:12], payload["registry_bytes"],
                 payload["registry_fte_kind"], (fte_sha or "")[:12],
                 payload["registry_fte_bytes"] or 0,
                 " @ %s" % (payload["registry_fte_commit"] or "")[:12]
                 if payload.get("registry_fte_commit") else ""))
        for d in moved_fields:
            print("  moved: %-44s mirror=%r fte=%r" % (d["path"], d["mirror"], d["fte"]))
    print("KYT provenance   : %s"
          % ("ok" if invariants["ok"] else "; ".join(invariants["failures"])))
    print(json.dumps(payload["summary"], indent=2))
    print(payload["verdict"])
    for r in rows:
        print("%-16s %-13s runnable=%-5s %s"
              % (r["test_id"], r["family"], r["runnable"], r["blocked_reason"] or ""))
    for r in superseded:
        print("%-16s %-13s SUPERSEDED  %s"
              % (r["test_id"], r["family"], (r["superseded_reason"] or "")[:90]))

    if a.require_sync:
        if not source:
            print("FAIL: the source of record could not be read - refusing to certify sync")
            return 2
        if not payload["registry_in_sync"]:
            print("FAIL: the mirror differs from the source of record; run "
                  "tools/registry_sync.py --sync")
            return 1
        if not invariants["ok"]:
            print("FAIL: KYT-05R provenance lost: %s" % "; ".join(invariants["failures"]))
            return 1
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
