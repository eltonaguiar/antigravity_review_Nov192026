#!/usr/bin/env python3
"""Mirror fte main's ledger deltas into the review hub of record.

The review site publishes two ledgers. The hub of record
(``docs/strategies_hub.json``), ``docs/all_trades.json`` and
``docs/trade_log.csv`` carry review-side transforms (declared-cost restatement,
price-identity quarantine, the review PBO/DSR demotion). ``docs/all_trades.csv``
is the flat upstream export. On 2026-12-07 the export had been refreshed from fte
main and carried 106,781 rows while the hub of record carried 106,779. A blind
re-mirror (replace the hub with upstream's) would have reverted every review
transform, so the two-row gap was left open until the quarantine travelled with
the data (card t_a31425ab, upstream commit 6c1ab587).

This tool closes the gap as a *merge*, not a copy:

* it reads a checkout of fte main (``docs/strategy_hub/`` artifacts) and diffs
  every embedded ledger row by ``(strategy_id, entry_ts, exit_ts)``;
* it refuses to run if any affected row has ledger rows that differ outside the
  measured delta, so review-side trade patches (declared-cost restatement,
  rebuilt fills) cannot be silently dropped;
* the new or advanced rows are restated onto the row's review-side basis
  (``max(declared, measured)``, exactly as tools/cost_basis_restatement.py
  defines it) before they are adopted;
* for each affected row it adopts upstream's ledger-derived blocks (trades,
  n/mean/t/pf/win-rate, headline, distinct counts, window, price coverage,
  holdout, falsifiers, freshness) and *preserves* the review-side blocks the
  upstream generator cannot produce: ``benchmark`` (the review vintage),
  ``evidence.price_reproduction`` (the review panel verdict), the DSR vintage,
  ``evidence.cost_basis``, the quarantine fields, the gate provenance and the
  trade-direction disclosure;
* it rewrites ``docs/all_trades.json`` and ``docs/trade_log.csv`` with the same
  delta (surgically - every other row is left byte-identical) and sets the hub's
  ``closed_trade_count`` to the sum of its embedded ``evidence.n``.

    python tools/mirror_upstream_ledger.py --upstream <fte checkout> \
        --upstream-commit <sha> --upstream-repo eltonaguiar/findtorontoevents_antigravity.ca
    python tools/mirror_upstream_ledger.py --check   # four-way agreement only

The tool is idempotent: a second run finds no delta and exits 0 without writing.
A report is written to docs/review_2026-12-07/ledger_mirror_106781.json.
"""
from __future__ import annotations

import argparse
import copy
import csv
import datetime
import hashlib
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
EXPORT = os.path.join(DOCS, "all_trades.json")
TRADELOG = os.path.join(DOCS, "trade_log.csv")
SUMMARY = os.path.join(DOCS, "strategies.json")
REPORT = os.path.join(DOCS, "review_2026-12-07", "ledger_mirror_106781.json")

if HERE not in sys.path:
    sys.path.insert(0, HERE)
import cost_basis_restatement as cbr  # noqa: E402  (format detection + atomic write)
import hub_freshness as HF  # noqa: E402  (timestamp ownership, see tools/hub_freshness.py)

#: Evidence sub-blocks produced by review-side paths with no committed tool.
#: They are carried through a mirror unchanged; the upstream generator cannot
#: reproduce them and importing upstream's would contradict the review verdict
#: (upstream's price_reproduction says "priced 407/407" on ET-05; the review's
#: panel says "no panel - gate not evaluable, not failed").
REVIEW_ONLY_EVIDENCE = (
    "price_reproduction",
    "dsr", "dsr_class", "dsr_sr0", "dsr_class_trials", "dsr_trials",
    "dsr_convention",
    "cost_basis",
)

#: Row blocks that follow the ledger. Adopted from upstream for an affected row.
TAKE_FROM_UPSTREAM = (
    "evidence", "oos", "oos_contradicts", "falsifier_state", "falsifier_reason",
    "last_marked_at", "stale_days",
)

#: Ledger-derived fields on the flat summary export (docs/strategies.json). The
#: summary is an export of the hub, so an affected row's ledger fields move with
#: it; its status/gate/quarantine provenance and the review benchmark vintage do
#: not.
TAKE_SUMMARY = (
    "n_closed_trades", "mean_net_pct_per_trade", "t", "t_source", "pf",
    "winrate_pct", "winrate_claim_pct", "ann_pct_per_year",
    "window", "window_ledger", "last_closed_trade", "staleness_days",
    "is_n", "is_mean_net_pct_per_trade", "oos_n", "oos_mean_net_pct_per_trade",
    "holdout_cutoff", "holdout_n_trades", "holdout_mean_net_pct_per_trade",
    "holdout_cluster_t", "holdout_pf", "holdout_verdict",
    "holdout_contradicts_insample", "oos_contradicts",
)

#: A status_note that quotes the deflated Sharpe quotes the review DSR vintage,
#: not the ledger, so it is preserved alongside the DSR block.
DSR_NOTE_MARKER = "deflated Sharpe"


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def finalise_stamps(hub, summary=None, now=None):
    """Set the two stamps this writer owns, in the only order that is coherent.

    ``generated_at`` is the mirror run (which ledger content this is);
    ``regenerated_at`` is the freshness field and must be monotonic - never
    behind ``generated_at`` and never behind a later benchmark rewrite. A mirror
    that adopts rows rewrites content, so leaving the freshness field untouched
    would reproduce the a84cb76 defect from the other direction.
    """
    hub["generated_at"] = utcnow() if now is None else str(now)
    HF.advance(hub, hub["generated_at"])
    if summary is not None:
        summary["generated_at"] = hub["generated_at"]
        summary["regenerated_at"] = hub["regenerated_at"]
    return hub["regenerated_at"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def trade_key(t):
    return (t.get("strategy_id"),
            str(t.get("entry_ts") or t.get("entry_date") or t.get("entry_utc") or "")[:10],
            str(t.get("exit_ts") or t.get("exit_date") or t.get("exit_utc") or "")[:10])


def log_key(t):
    return (t.get("row_id"), t.get("symbol"),
            str(t.get("entry_utc") or "")[:10], str(t.get("exit_utc") or "")[:10])


def pair_delta(up_records, rev_records, keyfn, same_fields, moved_index):
    """Pair added rows with dropped rows whose key differs only in ``moved_index``.

    An exit that advanced is one trade whose close moved, not a drop plus an add.
    ``same_fields`` are the key positions that must match for that pairing.
    Returns (added_keys, dropped_keys, pairs, up_index, rev_index).
    """
    uc = Counter(keyfn(t) for t in up_records)
    rc = Counter(keyfn(t) for t in rev_records)
    added_keys = list((uc - rc).elements())
    dropped_keys = list((rc - uc).elements())
    up_index, rev_index = {}, {}
    for t in up_records:
        up_index.setdefault(keyfn(t), []).append(t)
    for t in rev_records:
        rev_index.setdefault(keyfn(t), []).append(t)
    pairs, used = [], set()
    for ak in added_keys:
        for i, dk in enumerate(dropped_keys):
            if i in used:
                continue
            if dk[moved_index] == ak[moved_index]:
                continue
            if all(dk[j] == ak[j] for j in same_fields):
                used.add(i)
                pairs.append((dk, ak))
                break
    pair_from = {p[0] for p in pairs}
    pair_to = {p[1] for p in pairs}
    added_keys = [k for k in added_keys if k not in pair_to]
    dropped_keys = [k for k in dropped_keys if k not in pair_from]
    return added_keys, dropped_keys, pairs, up_index, rev_index


def merge_records(up_records, rev_records, keyfn, same_fields, moved_index):
    added, dropped, pairs, up_index, _ = pair_delta(
        up_records, rev_records, keyfn, same_fields, moved_index)
    replace = {dk: up_index[ak][0] for dk, ak in pairs}
    out = []
    for t in rev_records:
        k = keyfn(t)
        if k in replace:
            out.append(copy.deepcopy(replace[k]))
        elif k in set(dropped):
            continue
        else:
            out.append(t)
    for k in added:
        out.append(copy.deepcopy(up_index[k][0]))
    stats = {"added": len(added), "advanced": len(pairs), "dropped": len(dropped)}
    return out, stats


def merge_trades(up_trades, rev_trades):
    return merge_records(up_trades, rev_trades, trade_key, (0, 1), 2)


def restate_to_review_basis(t, applied_bps, basis_bps):
    """Apply the review's declared-cost restatement to a mirrored trade.

    Same rule as tools/cost_basis_restatement.py: basis = max(declared,
    measured), net = gross - basis/100. The affected rows are all emitted at
    their declared cost, so this rewrites nothing today - it is here so the
    mirror cannot import a trade on a weaker basis than the row publishes.
    """
    basis_out = (int(basis_bps) if float(basis_bps).is_integer()
                 else round(float(basis_bps), 2))
    if cbr._num(t.get("gross_pct")):
        net = round(float(t["gross_pct"]) - basis_bps / 100.0, 4)
    elif cbr._num(t.get("net_pct")):
        net = round(float(t["net_pct"]) + (applied_bps - basis_bps) / 100.0, 4)
    else:
        return t, False
    changed = cbr._num(t.get("net_pct")) is not None and abs(net - float(t["net_pct"])) > 1e-9
    if not changed and t.get("cost_bps_rt") == basis_out:
        # leave the record untouched so a mirror does not re-serialise a ledger
        # row it did not move
        return t, False
    w = dict(t)
    w["net_pct"] = net
    w["cost_bps_rt"] = basis_out
    return w, changed


def row_basis(row):
    """The review-side cost basis of a row, in bps (None when undeclared)."""
    ev = row.get("evidence") or {}
    cb = ev.get("cost_basis") if isinstance(ev.get("cost_basis"), dict) else {}
    if cb.get("basis_bps_rt") is not None:
        return float(cb["basis_bps_rt"])
    c = cbr.declared_of(row)
    return float(c) if c is not None else None


def measured_cost(trades):
    gross = [t for t in trades if cbr._num(t.get("gross_pct"))]
    if trades and len(gross) == len(trades):
        return round(sum(float(t["gross_pct"]) - float(t["net_pct"])
                         for t in trades) / len(trades) * 100.0, 4)
    return None


def load_upstream(path):
    h = json.load(open(os.path.join(path, "docs", "strategy_hub", "strategies_hub.json"), encoding="utf-8"))
    a = json.load(open(os.path.join(path, "docs", "strategy_hub", "all_trades.json"), encoding="utf-8"))
    with open(os.path.join(path, "docs", "strategy_hub", "trade_log.csv"), encoding="utf-8", newline="") as fh:
        tl = list(csv.DictReader(fh))
    return h, a, tl


def diff_payload(up_hub, rev_hub):
    """Every row-level ledger delta between the two hubs."""
    us = {s.get("id"): s for s in up_hub.get("strategies") or []}
    rs = {s.get("id"): s for s in rev_hub.get("strategies") or []}
    if set(us) != set(rs):
        raise SystemExit("mirror refused: strategy id sets differ (up-only %r, review-only %r)"
                         % (sorted(set(us) - set(rs))[:5], sorted(set(rs) - set(us))[:5]))
    deltas = {}
    for sid in sorted(rs):
        ut = list((us[sid].get("evidence") or {}).get("trades") or [])
        rt = list((rs[sid].get("evidence") or {}).get("trades") or [])
        uc = Counter(trade_key(t) for t in ut)
        rc = Counter(trade_key(t) for t in rt)
        if uc == rc:
            continue
        u_common = [t for t in ut if trade_key(t) in rc]
        r_common = [t for t in rt if trade_key(t) in uc]
        if Counter(json.dumps(t, sort_keys=True) for t in u_common) != \
                Counter(json.dumps(t, sort_keys=True) for t in r_common):
            raise SystemExit("mirror refused: %s carries ledger rows that differ outside the delta; "
                             "merge it by hand" % sid)
        deltas[sid] = {"up": ut, "rev": rt}
    return deltas


def four_way(hub, export, trade_log):
    problems = []
    total = sum(((s.get("evidence") or {}).get("n") or 0) for s in hub.get("strategies") or [])
    embedded = sum(len(((s.get("evidence") or {}).get("trades") or []))
                   for s in hub.get("strategies") or [])
    if embedded != total:
        problems.append("hub: sum evidence.n %d != embedded trades %d" % (total, embedded))
    if hub.get("closed_trade_count") != total:
        problems.append("hub: closed_trade_count %r != sum evidence.n %d"
                        % (hub.get("closed_trade_count"), total))
    if len(export) != total:
        problems.append("all_trades.json: %d rows != %d" % (len(export), total))
    if len(trade_log) != total:
        problems.append("trade_log.csv: %d rows != %d" % (len(trade_log), total))
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="Merge fte main's ledger deltas into the review hub of record.")
    ap.add_argument("--upstream", help="path to a checkout of the fte repo (docs/strategy_hub present)")
    ap.add_argument("--upstream-repo", default="eltonaguiar/findtorontoevents_antigravity.ca")
    ap.add_argument("--upstream-commit", default=None)
    ap.add_argument("--check", action="store_true", help="verify four-way agreement only; write nothing")
    ap.add_argument("--renders", action="store_true",
                    help="also refresh strategies.html from fte main's render, re-render every row "
                         "whose n lags this hub whole, regenerate drilldown_v4.html from this hub, "
                         "and re-apply this repo's quarantine/gate stamps "
                         "(requires --builder; REVIEW_HUB_BUILDER also accepted)")
    ap.add_argument("--builder", default=None,
                    help="path to the fte checkout's tools/strategy_hub.py used as the row/drilldown "
                         "formatter; required by --renders")
    ap.add_argument("--report", default=REPORT)
    a = ap.parse_args(argv)

    hub = json.load(open(HUB, encoding="utf-8"))
    export = json.load(open(EXPORT, encoding="utf-8"))
    summary = json.load(open(SUMMARY, encoding="utf-8"))
    with open(TRADELOG, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        log_fields = rd.fieldnames
        trade_log = list(rd)

    before = {
        "hub_closed_trade_count": hub.get("closed_trade_count"),
        "hub_sum_evidence_n": sum(((s.get("evidence") or {}).get("n") or 0)
                                  for s in hub.get("strategies") or []),
        "export_rows": len(export),
        "trade_log_rows": len(trade_log),
        "export_sha256": sha(EXPORT),
        "trade_log_sha256": sha(TRADELOG),
        "hub_sha256": sha(HUB),
    }

    if a.check:
        problems = four_way(hub, export, trade_log)
        for p in problems:
            print("FAIL", p)
        print("four-way: hub closed_trade_count=%r sum_evidence_n=%r export=%d trade_log=%d"
              % (before["hub_closed_trade_count"], before["hub_sum_evidence_n"],
                 before["export_rows"], before["trade_log_rows"]))
        return 1 if problems else 0

    if not a.upstream:
        raise SystemExit("--upstream <fte checkout> is required to mirror")
    up_hub, up_export, up_log = load_upstream(a.upstream)
    deltas = diff_payload(up_hub, hub)
    us = {s.get("id"): s for s in up_hub.get("strategies") or []}
    rs = {s.get("id"): s for s in hub.get("strategies") or []}
    up_sum = {r.get("id"): r for r in json.load(
        open(os.path.join(a.upstream, "docs", "strategy_hub", "strategies.json"),
             encoding="utf-8")).get("rows") or []}
    sum_rows = {r.get("id"): r for r in summary.get("rows") or []}

    if not deltas:
        problems = four_way(hub, export, trade_log)
        print("mirror: no ledger delta against %s; %s" %
              (a.upstream_commit or a.upstream, "four-way OK" if not problems else problems))
        return 1 if problems else 0

    report_rows = []
    for sid, d in deltas.items():
        urow, rrow = us[sid], rs[sid]
        merged, mstats = merge_trades(d["up"], d["rev"])
        basis = row_basis(rrow)
        measured = measured_cost(d["up"])
        if basis is None:
            traded_basis = measured
        elif measured is None:
            traded_basis = basis
        else:
            traded_basis = max(basis, measured)
        restated = 0
        if traded_basis is not None:
            fixed = []
            applied = measured if measured is not None else traded_basis
            for t in merged:
                w, ch = restate_to_review_basis(t, applied, traded_basis)
                restated += int(ch)
                fixed.append(w)
            merged = fixed

        rev_ev = copy.deepcopy(rrow.get("evidence") or {})
        new_ev = copy.deepcopy(urow.get("evidence") or {})
        new_ev["trades"] = merged
        for k in REVIEW_ONLY_EVIDENCE:
            if k in rev_ev:
                new_ev[k] = copy.deepcopy(rev_ev[k])
        for k, v in rev_ev.items():
            if k not in new_ev and k != "trades":
                new_ev[k] = copy.deepcopy(v)
        # A preserved no-panel price verdict must still describe the merged
        # ledger size: priced rows stay 0, everything else is unevaluable.
        pr = new_ev.get("price_reproduction")
        if isinstance(pr, dict) and pr.get("priced") == 0:
            pr["unevaluable"] = len(merged)
            pr["coverage"] = 0.0

        new_row = copy.deepcopy(rrow)
        for k in TAKE_FROM_UPSTREAM:
            if k == "evidence":
                new_row["evidence"] = new_ev
            elif k in urow:
                new_row[k] = copy.deepcopy(urow[k])
            else:
                new_row.pop(k, None)
        if DSR_NOTE_MARKER in str(rrow.get("status_note") or ""):
            new_row["status_note"] = rrow.get("status_note")
        elif "status_note" in urow:
            new_row["status_note"] = urow.get("status_note")

        chk = cbr._block(merged, traded_basis) if traded_basis is not None else None
        if chk:
            for field, val in (("n", chk["n"]), ("mean_net_pct", chk["mean_pct"])):
                pub = (new_row.get("evidence") or {}).get(field)
                if val is not None and pub is not None and abs(float(pub) - float(val)) > 0.02:
                    raise SystemExit("mirror refused: %s adopted %s=%r but the merged ledger gives %r"
                                     % (sid, field, pub, val))
        if int((new_row.get("evidence") or {}).get("n") or -1) != len(merged):
            raise SystemExit("mirror refused: %s n=%r but merged ledger has %d rows"
                             % (sid, (new_row.get("evidence") or {}).get("n"), len(merged)))
        rs[sid] = new_row
        # the flat summary export follows the ledger, not the status ladder
        srow, urow_s = sum_rows.get(sid), up_sum.get(sid)
        if srow is not None and urow_s is not None:
            for k in TAKE_SUMMARY:
                if k in urow_s:
                    srow[k] = copy.deepcopy(urow_s[k])
            if isinstance(srow.get("ann_pct_per_year"), (int, float)) and \
                    isinstance(srow.get("benchmark_ann_pct_per_year"), (int, float)):
                srow["excess_ann_pct_per_year"] = round(
                    srow["ann_pct_per_year"] - srow["benchmark_ann_pct_per_year"], 1)
            if srow.get("n_closed_trades") != len(merged):
                raise SystemExit("mirror refused: summary %s n=%r != merged ledger %d"
                                 % (sid, srow.get("n_closed_trades"), len(merged)))
        report_rows.append({
            "id": sid, "status": new_row.get("status"),
            "n_before": (rrow.get("evidence") or {}).get("n"),
            "n_after": (new_row.get("evidence") or {}).get("n"),
            "added": mstats["added"], "advanced": mstats["advanced"],
            "dropped": mstats["dropped"],
            "basis_bps_rt": traded_basis, "measured_bps_rt": measured,
            "trades_restated": restated,
            "preserved": ["benchmark", "evidence.price_reproduction", "evidence.dsr*",
                          "status/gate/quarantine/trade_direction"],
            "adopted_from_upstream": list(TAKE_FROM_UPSTREAM),
        })

    hub["strategies"] = [rs[s.get("id")] for s in hub.get("strategies") or []]
    total = sum(((s.get("evidence") or {}).get("n") or 0) for s in hub["strategies"])
    hub["closed_trade_count"] = total
    finalise_stamps(hub)
    hub["mirror"] = {
        "source_repo": a.upstream_repo,
        "source_commit": a.upstream_commit,
        "source_hub_generated_at": up_hub.get("generated_at"),
        "source_closed_trade_count": up_hub.get("closed_trade_count"),
        "mirrored_at": utcnow(),
        "method": ("surgical ledger-delta merge: review-side trade rows are kept; only rows that "
                   "changed upstream are adopted, on the row's review cost basis"),
        "transforms_reapplied": ["declared-cost restatement on adopted rows",
                                 "price-identity quarantine (status and fields carried on the review row)",
                                 "review PBO/DSR demotion (statuses carried on the review row)"],
        "not_taken_from_upstream": ["benchmark", "evidence.price_reproduction",
                                    "evidence.dsr*", "status/status_note(DSR)/gate provenance",
                                    "class_performance/recent_closed/timestamp_view aggregates"],
    }

    counts = Counter((s.get("status") or "").upper() for s in hub["strategies"])
    if dict(sorted(counts.items())) != dict(sorted((hub.get("status_counts") or {}).items())):
        raise SystemExit("mirror refused: status counts would move %r -> %r"
                         % (hub.get("status_counts"), dict(counts)))
    if total != int(up_hub.get("closed_trade_count") or -1):
        raise SystemExit("mirror refused: merged total %d != upstream closed_trade_count %r"
                         % (total, up_hub.get("closed_trade_count")))

    new_export, ex_stats = merge_records(up_export, export, trade_key, (0, 1), 2)
    new_log, lg_stats = merge_records(up_log, trade_log, log_key, (0, 1, 2), 3)
    if len(new_export) != total:
        raise SystemExit("mirror refused: export %d rows != hub total %d" % (len(new_export), total))
    if len(new_log) != total:
        raise SystemExit("mirror refused: trade_log %d rows != hub total %d" % (len(new_log), total))
    if len({t.get("trade_id") for t in new_log}) != len(new_log):
        raise SystemExit("mirror refused: trade_log trade_id collision after merge")

    summary["generated_at"] = hub["generated_at"]
    summary["regenerated_at"] = hub["regenerated_at"]
    summary["mirror"] = {
        "source_repo": a.upstream_repo,
        "source_commit": a.upstream_commit,
        "source_generated_at": up_hub.get("generated_at"),
        "mirrored_at": utcnow(),
        "note": ("ledger-derived fields of the rows whose ledger moved are taken from fte main; "
                 "status/gate/quarantine provenance and the review benchmark vintage are kept"),
    }
    sum_total = sum((r.get("n_closed_trades") or 0) for r in summary.get("rows") or [])
    if sum_total != total:
        raise SystemExit("mirror refused: summary claims %d closed trades != hub %d"
                         % (sum_total, total))

    kind, indent, trailing = cbr._format_of(HUB)
    cbr._write_atomic(HUB, cbr._serialise_like(hub, kind, indent, trailing))
    kind, indent, trailing = cbr._format_of(SUMMARY)
    cbr._write_atomic(SUMMARY, cbr._serialise_like(summary, kind, indent, trailing))
    kind, indent, trailing = cbr._format_of(EXPORT)
    cbr._write_atomic(EXPORT, cbr._serialise_like(new_export, kind, indent, trailing))
    with open(TRADELOG, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=log_fields)
        w.writeheader()
        w.writerows(new_log)

    renders = {"refreshed": False}
    if a.renders:
        import shutil
        import subprocess
        # The drilldown is NOT copied from upstream: it is a presentation-only
        # render of THIS hub's rows, and upstream's card can describe a status and
        # a ledger this hub replaced (BD-02 shipped BLOCKED_ON_DATA / side BOTH
        # over an ELIMINATED row with 105 trades). It is regenerated from the hub
        # below instead, and `render_review_rows.py --check-drilldown` gates it.
        builder = a.builder or os.environ.get("REVIEW_HUB_BUILDER")
        if not builder:
            raise SystemExit(
                "mirror refused: --renders needs --builder <path to fte "
                "tools/strategy_hub.py>. The copied page is upstream's render, so any "
                "row whose n lags this hub must be re-rendered whole, and the "
                "drilldown must be regenerated from this hub - both need the builder.")
        shutil.copy2(os.path.join(a.upstream, "docs", "strategy_hub", "strategies.html"),
                     os.path.join(DOCS, "strategies.html"))
        # The render is a pure function of the hub. The two stamps this repo owns
        # (review status demotions, price-identity quarantine) are re-applied by
        # its own tools, in that order, so the page cannot import upstream's
        # un-gated labels.
        # Review-only re-scope: the hub records EQ-05's withdrawn rule text and
        # its replacement, and the upstream render still carries the withdrawn
        # claim. Re-stamp it from the hub, in the visible cell and in the
        # search attribute (which is lower-cased).
        eq = next((r for r in hub["strategies"] if r.get("id") == "EQ-05"), None)
        if eq:
            stale = str((eq.get("re_scope") or {}).get("former_rule") or "")
            fresh = str(eq.get("rule") or "")
            if stale and fresh and "proxy: QQQ vs SPY" not in fresh:
                for f in ("strategies.html", "drilldown_v4.html"):
                    rp = os.path.join(DOCS, f)
                    body = open(rp, encoding="utf-8").read()
                    body = body.replace(stale.lower(), fresh.lower()).replace(stale, fresh)
                    open(rp, "w", encoding="utf-8", newline="\n").write(body)
        subprocess.run([sys.executable, "tools/render_status_gate.py", "--apply"],
                       cwd=ROOT, check=False)
        subprocess.run([sys.executable, "tools/reconcile_strategies_status.py"],
                       cwd=ROOT, check=False)
        # The copied row is upstream's render OF UPSTREAM'S LEDGER. Every row whose
        # n disagrees with this hub is re-rendered whole from the hub (the builder's
        # formatting, the hub's quarantine/benchmark vintage), and the drilldown is
        # regenerated from the same rows. Both refuse rather than ship a row that
        # describes another ledger.
        for cmd in (["tools/render_review_rows.py", "--builder", builder,
                     "--auto", "--apply"],
                    ["tools/render_review_rows.py", "--builder", builder,
                     "--drilldown", "--apply"]):
            rc = subprocess.run([sys.executable] + cmd, cwd=ROOT, check=False).returncode
            if rc:
                raise SystemExit("mirror refused: %s failed after copying the render"
                                 % " ".join(cmd))
        # The copied render carries upstream's t column, and upstream's t is not
        # this hub's t: this hub restates cost, quarantines rows and carries the
        # review DSR vintage. Re-mint the cluster/t fields from the hub of record
        # and re-render the page's t cells from them, or the mirror publishes a t
        # the ledger does not support (25 rows did on 2026-12-07).
        subprocess.run([sys.executable, "tools/remint_hub_clusters.py", "--apply"],
                       cwd=ROOT, check=False)
        for cmd in (["tools/render_status_gate.py", "--check"],
                    ["tools/reconcile_strategies_status.py", "--check"],
                    ["tools/render_review_rows.py", "--check-drilldown"],
                    ["tools/remint_hub_clusters.py", "--check"]):
            rc = subprocess.run([sys.executable] + cmd, cwd=ROOT, check=False).returncode
            if rc:
                raise SystemExit("mirror refused: %s failed after refreshing the renders" % " ".join(cmd))
        renders["refreshed"] = True

    # A ledger merge republishes net_pct, so every published deflated Sharpe is
    # a measurement of the ledger it just replaced. The repo's own mint is the
    # single implementation (tools/dsr_mint.py); run it before the hashes below
    # so the report describes the final hub.
    remint = {"ran": False}
    remint_tool = os.path.join(HERE, "remint_hub_dsr.py")
    if os.path.exists(remint_tool):
        import subprocess
        rc = subprocess.run([sys.executable, remint_tool], cwd=ROOT, check=False).returncode
        if rc:
            raise SystemExit("mirror refused: tools/remint_hub_dsr.py failed after the ledger merge")
        remint["ran"] = True
        remint["tool"] = "tools/remint_hub_dsr.py"
        remint["artifact"] = "docs/review_2026-12-07/dsr_remint.json"
        hub = json.load(open(HUB, encoding="utf-8"))

    after = {
        "hub_closed_trade_count": hub["closed_trade_count"],
        "hub_sum_evidence_n": total,
        "export_rows": len(new_export),
        "trade_log_rows": len(new_log),
        "export_sha256": sha(EXPORT),
        "trade_log_sha256": sha(TRADELOG),
        "hub_sha256": sha(HUB),
    }
    problems = four_way(hub, new_export, new_log)
    updir = os.path.join(a.upstream, "docs", "strategy_hub")
    report = {
        "schema": "ledger-mirror/1",
        "generated_utc": utcnow(),
        "upstream": {"repo": a.upstream_repo, "commit": a.upstream_commit,
                     "hub_generated_at": up_hub.get("generated_at"),
                     "all_trades_sha256": sha(os.path.join(updir, "all_trades.json")),
                     "trade_log_sha256": sha(os.path.join(updir, "trade_log.csv")),
                     "hub_sha256": sha(os.path.join(updir, "strategies_hub.json"))},
        "before": before, "after": after,
        "rows": report_rows,
        "export_delta": ex_stats, "trade_log_delta": lg_stats,
        "renders": renders, "dsr_remint": remint,
        "verification": {"four_way": problems or "exact agreement",
                         "status_counts": dict(sorted(counts.items()))},
        "not_mirrored": ["docs/all_trades.csv (already the 106,781 upstream export; it is the "
                         "recorded input sha of docs/pbo_permutation_null.json)",
                         "aggregate panels (class_performance, recent_closed, timestamp_view) are "
                         "review-side computations with no committed generator"],
    }
    os.makedirs(os.path.dirname(a.report), exist_ok=True)
    open(a.report, "w", encoding="utf-8", newline="\n").write(json.dumps(report, indent=1) + "\n")
    print("mirror: %d row(s) merged; %d closed trades (was %r)"
          % (len(deltas), total, before["hub_closed_trade_count"]))
    for r in report_rows:
        print("  %-7s n %s -> %s  added=%d advanced=%d dropped=%d restated=%d"
              % (r["id"], r["n_before"], r["n_after"], r["added"],
                 r["advanced"], r["dropped"], r["trades_restated"]))
    print("four-way:", problems or "exact agreement at %d" % total)
    print("report:", os.path.relpath(a.report, ROOT))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
