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

It REFUSES to write a hub whose published cluster/t block disagrees with each
row's own embedded ledger. The 2026-12-08 DSR merge rewrote status/status_source
and dumped the whole hub, so upstream's pre-fix cluster block rode along: 32 rows
republished n_clusters=1 while their ledgers held up to 361 entry dates, 24 lost
their clustered t, every distinct_entry_dates was dropped and 36 rows republished
a t_iid below the 30-trade floor. None of those fields is part of this tool's
job, which is exactly why nothing caught it. The block is now re-minted from the
ledger with tools/cluster_mint.py before anything is written; `--remint-clusters`
repairs the hub in place (through tools/remint_hub_clusters.py, the only writer
allowed to publish the mint) instead of refusing.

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

import cluster_mint as CM  # noqa: E402
import dsr_mint  # noqa: E402
import pbo_dsr_policy as policy  # noqa: E402
import remint_hub_dsr as hubio  # noqa: E402
import hub_freshness as HF  # noqa: E402  (owns the hub's freshness stamp)

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
DSR = os.path.join(ROOT, "docs", "dsr_sensitivity.json")
PBO = os.path.join(ROOT, "docs", "pbo_cscv.json")
GATED = policy.GATED_STATUSES


def _withdrawn(r):
    """True for a row withdrawn from the forward set by its PIT re-run."""
    urs = r.get("universe_re_scope")
    return (isinstance(urs, dict)
            and str(urs.get("status") or "").upper() == "WITHDRAWN_FROM_FORWARD_SET")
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


# ---------------------------------------------------------------------------
# the cluster/t guard
# ---------------------------------------------------------------------------
#: Every evidence key tools/remint_hub_clusters.py owns and re-mints from the
#: row's own ledger. A row that publishes anything else here is publishing a
#: number its ledger does not support - and this tool dumps the whole hub, so it
#: would publish it again.
CLUSTER_KEYS = CM.PUBLISHED_KEYS


def cluster_drift(rows):
    """Rows whose published cluster/t block disagrees with their own ledger.

    The DSR rewrite only owns status and status_source, but it writes the WHOLE
    hub back. On b5591ac that carried upstream's pre-fix cluster block into the
    mirror: 32 rows republished ``n_clusters=1`` while their ledgers held up to
    361 entry dates, 24 lost their clustered ``t``, no row carried
    ``distinct_entry_dates`` and 36 republished a ``t_iid`` below the 30-trade
    floor. Nothing in the status rewrite needed those fields, so nothing checked
    them. This does: one mint per row from its own ``evidence.trades``.

    Returns ``[{"id", "reason", "delta": {field: [published, minted]}}]``; an
    empty list means every row reproduces from its own ledger.
    """
    drift = []
    for r in rows:
        ev = r.get("evidence") or {}
        trades = ev.get("trades") or []
        if not trades:
            continue
        rid = str(r.get("id"))
        try:
            minted = CM.cluster_t_block(trades, row_id=rid)
        except CM.ClusterInvariantError as exc:
            # The ledger itself names the field the cluster key missed.
            drift.append({"id": rid, "reason": str(exc), "delta": {}})
            continue
        if not minted:
            continue
        delta = {}
        for k in CLUSTER_KEYS:
            if k in minted:
                if ev.get(k) != minted[k]:
                    delta[k] = [ev.get(k), minted[k]]
            elif k in ev:
                delta[k] = [ev.get(k), None]
        if not delta:
            continue
        reason = None
        if (ev.get("n_clusters") in (0, 1)
                and (minted.get("distinct_entry_dates") or 0) > 1):
            reason = ("row %s: n_clusters=%s over %s distinct entry dates - the "
                      "cluster key missed the date stamp"
                      % (rid, ev.get("n_clusters"),
                         minted["distinct_entry_dates"]))
        drift.append({"id": rid, "reason": reason, "delta": delta})
    return drift


def remint_cluster_block(hub):
    """Repair the cluster/t block on every row from its own ledger, in memory.

    ``tools/remint_hub_clusters.py`` is the only writer allowed to publish the
    mint, so the repair calls it rather than restating its field list. Returns
    ``(changed_ids, violations)``; a non-empty violation list means the ledgers
    themselves are inconsistent and nothing may be written.
    """
    import remint_hub_clusters as remint
    records, violations = remint.audit(hub)
    if violations:
        return [], violations
    return remint.apply_hub(hub, records), violations


def _print_cluster_refusal(drift):
    n = len(drift)
    print("REFUSING TO WRITE: %d row(s) publish a cluster/t block that disagrees "
          "with their own ledger" % n)
    for d in drift[:10]:
        if d.get("reason"):
            print("  ", d["reason"])
        if d["delta"]:
            print("   %s: %s" % (d["id"], ", ".join(
                "%s %r -> %r" % (k, v[0], v[1]) for k, v in d["delta"].items())))
    if n > 10:
        print("  ... and %d more" % (n - 10))
    print("  the DSR rewrite dumps the whole hub, so a stale block would ride "
          "along. Run tools/remint_hub_clusters.py --apply (or this tool with "
          "--remint-clusters) and re-run.")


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--dsr", default=DSR)
    ap.add_argument("--pbo", default=PBO)
    ap.add_argument("--upstream-hub", default=None,
                    help="the ladder's hub of record; only a row CANDIDATE there may be restored")
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    ap.add_argument("--remint-clusters", action="store_true",
                    help="re-mint each row's cluster/t block (and its holdout "
                         "sub-ledger) from its own ledger before writing - "
                         "tools/remint_hub_clusters.py --apply does the same; "
                         "without this the tool REFUSES a stale block")
    a = ap.parse_args(argv)

    hub = _load(a.hub)
    rows = hub.get("strategies") or []

    # The cluster/t block is not this tool's to rewrite, but the whole hub is this
    # tool's to dump: verify it reproduces from each row's own ledger first.
    reminted, with_ledger = [], sum(
        1 for r in rows if ((r.get("evidence") or {}).get("trades") or []))
    if a.remint_clusters:
        reminted, violations = remint_cluster_block(hub)
        if violations:
            print("REFUSING TO WRITE: %d row ledger(s) violate the cluster "
                  "invariant" % len(violations))
            for v in violations[:10]:
                print("  ", v)
            return 1
        if reminted:
            print("re-minted the cluster/t block from the ledger on %d row(s): %s%s"
                  % (len(reminted), ", ".join(reminted[:10]),
                     " ..." if len(reminted) > 10 else ""))
    drift = cluster_drift(rows)
    if drift:
        _print_cluster_refusal(drift)
        return 1
    print("cluster block: %d row(s) with a ledger reproduce from their own ledger"
          % with_ledger)

    dsr_doc = _load(a.dsr)
    pbo_root = os.path.dirname(os.path.dirname(os.path.abspath(a.pbo)))
    pbo_art, pbo_errors = policy.validate_pbo_artifact(a.pbo, repo_root=pbo_root)
    upstream = {}
    if a.upstream_hub:
        for r in (_load(a.upstream_hub).get("strategies") or []):
            upstream[str(r.get("id"))] = str(r.get("status") or "").upper()

    restored, demoted, kept, withdrawn_blocked = [], [], [], []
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
        if _withdrawn(r):
            # Withdrawn from the forward set (its point-in-time universe re-run
            # failed): a passing PBO/DSR gate on the backtest ledger does NOT make
            # it a forward candidate. Never restore a gated label here; hand the
            # row to reconcile_withdrawn_status so hub, export and renders carry
            # the same canonical withdrawal text. A withdrawn row that FAILS the
            # gate falls through to the normal demotion path so its stale reason
            # text is repaired like any other row.
            v = _verdict(r, dsr_doc, pbo_art, pbo_errors)
            if v["pass"]:
                if cur in GATED:
                    withdrawn_blocked.append(rid)
                    import reconcile_withdrawn_status as RWS
                    RWS.apply_row(r)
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

    print("reconcile_dsr_gate_status: restored=%d demoted=%d kept=%d gated_now=%d withdrawn_blocked=%d"
          % (len(restored), len(demoted), len(kept), len(gated_now), len(withdrawn_blocked)))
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
    if withdrawn_blocked:
        print("  WITHDRAWN ROWS LABELLED GATED:", ", ".join(withdrawn_blocked))

    failed = bool(bad_claims or stale_reasons or missing_disclosure or withdrawn_blocked)
    if not a.check and (restored or demoted or withdrawn_blocked or stale_reasons or reminted
                        or counts != (hub.get("status_counts") or {})):
        # Restored/demoted statuses change the artifact, so the freshness field
        # has to advance with the write or the hub is newer than its only date.
        HF.advance(hub)
        indent, crlf, trailing = hubio._shape(a.hub)
        hubio._write_atomic(a.hub, hubio._dump_like(hub, indent, crlf, trailing))
        print("  wrote", a.hub)
        # Post-write, from disk: the file that shipped must still reproduce every
        # row's own cluster/t block. The guard above ran on the in-memory hub and
        # this tool only rewrites status fields, so a failure here is a writer bug.
        drift2 = cluster_drift(_load(a.hub).get("strategies") or [])
        if drift2:
            print("post-write cluster drift on %d row(s): %s"
                  % (len(drift2), ", ".join(d["id"] for d in drift2[:10])))
            return 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
