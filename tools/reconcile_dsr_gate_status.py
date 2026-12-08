#!/usr/bin/env python3
"""Re-derive gated hub statuses on the DSR basis the artifact declares.

The defect this closes (2026-12-08): the review hub's statuses were demoted by a
gate run that deflated every row against the cross-sectional dispersion
(SD_cs = 0.1651, the sensitivity surface).  The policy of record was later
changed to the row-variance basis (sr0 = bracket(N)/sqrt(n), dsr-v2.0.0), but
the demotions were never re-judged, so each row kept a status_source citing
numbers its own gate no longer computed: PC-09 still said "dsr_0.0942 below ...
at N=110" while the declared table reads 0.9884.  FTE advertised 21 CANDIDATE on
the same ledgers; the review advertised 0.  Neither page was internally
consistent.

This tool does exactly one thing: for each row whose status was demoted from a
gated label, re-run the SAME policy the CI gate runs (tools/pbo_dsr_policy.py)
on the SAME table the artifact declares, and either restore the label (and say
so) or keep it demoted with the declared-basis reason.  It also stamps the
dispersion (V_row, n) and the implementation version beside every DSR, so the
number is reproducible from the row.

    python tools/reconcile_dsr_gate_status.py --upstream-hub ../.../strategies_hub.json
    python tools/reconcile_dsr_gate_status.py --check

Without --upstream-hub it will not promote anything (a review board may not
invent a ladder status); it only verifies and repairs reasons.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import dsr_mint  # noqa: E402
import pbo_dsr_policy as policy  # noqa: E402
import remint_hub_dsr as hubio  # noqa: E402

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
DSR = os.path.join(ROOT, "docs", "dsr_sensitivity.json")
PBO = os.path.join(ROOT, "docs", "pbo_cscv.json")
GATED = policy.GATED_STATUSES
DSR_NUM_RE = re.compile(r"dsr[_ ]?([01]\.[0-9]{3,6})[_ ]?.*?N=(\d{2,6})")


def _load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _stamp(ev):
    """The disclosure every DSR needs beside it: V, n, and the implementation."""
    n = ev.get("dsr_n") or ev.get("n")
    v = ev.get("dsr_v")
    if v is None and n:
        v = 1.0 / int(n)
    return "V_row=1/n=%.8f, n=%s, %s" % (v or float("nan"), n or "?", ev.get("dsr_impl") or "?")


def _verdict(row, dsr_doc, pbo_art, pbo_errors):
    return policy.evaluate_row(row.get("id"), "CANDIDATE", dsr_doc, pbo_art, pbo_errors)


def _pass_text(row, v):
    ev = row.get("evidence") or {}
    at = v.get("dsr") or {}
    return ("pbo-dsr gate PASS at N=%s: dsr %s @110, %s @296 (%s); pbo_row %s <= %.2f; "
            "status restored after judging on the declared gate basis"
            % (list(policy.DSR_TRIAL_COUNTS), at.get("110"), at.get("296"),
               _stamp(ev), v.get("pbo_row"), policy.HURDLE_PBO))


def _fail_text(row, v):
    ev = row.get("evidence") or {}
    return ("pbo-dsr hard gate FAIL: %s (%s); pbo_row %s; judged on the declared gate basis"
            % ("; ".join(v.get("reasons") or []), _stamp(ev), v.get("pbo_row")))


def _reconcile_reasons(rows, dsr_doc):
    """Rewrite every status_source whose cited DSR disagrees with the gate table."""
    bad = []
    for r in rows:
        src = str(r.get("status_source") or "")
        if not src:
            continue
        at = policy.dsr_for_row(dsr_doc, r.get("id"))
        for m in DSR_NUM_RE.finditer(src):
            cited, n = float(m.group(1)), int(m.group(2))
            real = at.get(n)
            if real is None:
                continue
            if abs(cited - round(real, 6)) > 5e-4 and abs(cited - real) > 5e-4:
                bad.append((r.get("id"), cited, real, n))
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--dsr", default=DSR)
    ap.add_argument("--pbo", default=PBO)
    ap.add_argument("--upstream-hub", default=None,
                    help="the ladder's hub of record; only a row CANDIDATE there may be restored")
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    a = ap.parse_args()

    hub = _load(a.hub)
    rows = hub.get("strategies") or []
    dsr_doc = _load(a.dsr)
    pbo_root = os.path.dirname(os.path.dirname(os.path.abspath(a.pbo)))
    pbo_art, pbo_errors = policy.validate_pbo_artifact(a.pbo, repo_root=pbo_root)
    upstream = {}
    if a.upstream_hub:
        for r in (_load(a.upstream_hub).get("strategies") or []):
            upstream[str(r.get("id"))] = str(r.get("status") or "").upper()

    restored, demoted, kept = [], [], []
    for r in rows:
        rid = str(r.get("id"))
        prior = str(r.get("status_before_gate") or r.get("status_before_dsr") or "").upper()
        cur = str(r.get("status") or "").upper()
        if cur == "QUARANTINED":
            # Price identity withholds it; the DSR half is still worth stating,
            # and any reason that cites the old cross-sectional number is wrong.
            v = _verdict(r, dsr_doc, pbo_art, pbo_errors)
            ev = r.get("evidence") or {}
            if ev.get("dsr") is not None:
                r["dsr_gate"] = {"pass": v["pass"], "dsr": v["dsr"],
                                 "pbo_row": v["pbo_row"], "basis": "row-variance",
                                 "impl": ev.get("dsr_impl"),
                                 "note": "quarantined by price identity; the DSR half is reported, not gating"}
                if DSR_NUM_RE.search(str(r.get("status_source") or "")):
                    at = v.get("dsr") or {}
                    r["status_source"] = (
                        "gates PASS on the declared basis: dsr %s@N=110 / %s@N=296 (%s); "
                        "pbo_row %s <= %.2f; price identity withholds the label (QUARANTINED)"
                        % (at.get("110"), at.get("296"), _stamp(ev), v.get("pbo_row"),
                           policy.HURDLE_PBO))
            continue
        if not prior:
            continue
        v = _verdict(r, dsr_doc, pbo_art, pbo_errors)
        may_restore = (not upstream) or upstream.get(rid) == "CANDIDATE"
        if v["pass"] and may_restore:
            if cur != prior:
                restored.append(rid)
            r["status"] = prior
            r["status_source"] = _pass_text(r, v)
            r.pop("gate_demoted_at", None)
            r.pop("gate_reasons", None)
            r["dsr_gate"] = {"pass": True, "dsr": v["dsr"], "pbo_row": v["pbo_row"],
                             "basis": "row-variance",
                             "impl": (r.get("evidence") or {}).get("dsr_impl"),
                             "restored_from": "OBSERVE", "upstream_status": upstream.get(rid)}
        else:
            if cur in GATED:
                demoted.append(rid)
            r["status"] = policy.RESEARCH_ONLY_STATUS
            r["status_source"] = _fail_text(r, v)
            r["status_note"] = (
                "demoted from %s: CANDIDATE requires PBO <= %.2f and DSR >= %.2f at N=%s on the "
                "declared gate basis (%s). %s"
                % (prior, policy.HURDLE_PBO, policy.HURDLE_DSR,
                   list(policy.DSR_TRIAL_COUNTS), _stamp(r.get("evidence") or {}),
                   "upstream is %s" % upstream.get(rid) if upstream and upstream.get(rid) != "CANDIDATE"
                   else "the declared table does not clear both counts"))
            r["gate_reasons"] = v.get("reasons") or []
            r["dsr_gate"] = {"pass": False, "dsr": v["dsr"], "pbo_row": v["pbo_row"],
                             "basis": "row-variance",
                             "impl": (r.get("evidence") or {}).get("dsr_impl"),
                             "upstream_status": upstream.get(rid)}
            kept.append(rid)

    # Every gated row must pass the same policy the CI gate applies.
    gated_now = [r for r in rows if str(r.get("status") or "").upper() in GATED]
    bad_claims = [r.get("id") for r in gated_now
                  if not policy.evaluate_row(r.get("id"), "CANDIDATE", dsr_doc,
                                             pbo_art, pbo_errors)["pass"]]
    stale_reasons = _reconcile_reasons(rows, dsr_doc)
    missing_disclosure = [r.get("id") for r in rows
                          if (r.get("evidence") or {}).get("dsr") is not None
                          and ((r.get("evidence") or {}).get("dsr_impl") != dsr_mint.IMPL_VERSION
                               or (r.get("evidence") or {}).get("dsr_v") is None
                               or (r.get("evidence") or {}).get("dsr_n") is None)]

    counts = {}
    for r in rows:
        st = str(r.get("status") or "UNKNOWN").upper()
        counts[st] = counts.get(st, 0) + 1
    for field in ("status_counts", "counts"):
        if field in hub:
            hub[field] = counts

    print("reconcile_dsr_gate_status: restored=%d demoted=%d kept=%d gated_now=%d"
          % (len(restored), len(demoted), len(kept), len(gated_now)))
    print("  impl=%s pbo_valid=%s board_pbo=%s" %
          (dsr_mint.IMPL_VERSION, pbo_art is not None, pbo_art.get("_pbo") if pbo_art else None))
    if restored:
        print("  restored:", ", ".join(restored))
    if bad_claims:
        print("  BAD CLAIMS:", ", ".join(bad_claims))
    if stale_reasons:
        print("  STALE REASONS (cited DSR != declared table):", stale_reasons[:10])
    if missing_disclosure:
        print("  MISSING V/n/impl:", missing_disclosure[:10])

    failed = bool(bad_claims or stale_reasons or missing_disclosure)
    if not a.check and (restored or demoted or stale_reasons or counts != (hub.get("status_counts") or {})):
        indent, crlf, trailing = hubio._shape(a.hub)
        hubio._write_atomic(a.hub, hubio._dump_like(hub, indent, crlf, trailing))
        print("  wrote", a.hub)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
