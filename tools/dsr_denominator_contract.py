#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DSR denominator contract: the published per-row DSR and the gate's DSR must agree.

Why this exists
---------------
``docs/strategies_hub.json`` mints ``evidence.dsr`` at the board's own variant count
(``evidence.dsr_trials`` = 237 at the 2026-12-08 regen), while the promotion decision
of record (``docs/DSR_TRIAL_DENOMINATOR_DECISION.md``) binds **N=110 and N=296** and every
``status_source`` on a gated row quotes those two numbers. Nothing compared the two, so a
row could publish a passing DSR (>= 0.95 at the headline denominator) while its status was
decided by a gate value below the hurdle.

Measured 2026-12-08 on the published hub: 224 rows carry a DSR; survivors at DSR >= 0.95 are
**35 at N=110, 33 at N=237 (the published headline), 31 at N=296 (the binding gate)**. Two
rows - KYT-04 and HEN-TAC-CRY-VOLBRK (one strategy filed twice; 157 shared fills) - publish
0.9519 ("pass") beside status OBSERVE, because the gate read 0.9422 at N=296.

The contract enforced here
--------------------------
1. every published ``evidence.dsr`` reproduces from the row's own ledger at its published
   ``dsr_trials`` (the mint's own reproduction test);
2. DSR is monotone non-increasing in the trial denominator: dsr@110 >= dsr@237 >= dsr@296
   (more trials can only deflate);
3. a row carrying CANDIDATE / FORWARD / PROVEN must clear 0.95 at the BINDING gate
   denominator N=296 (the 110 leg is the same test with a smaller N and cannot fail alone);
4. a row whose headline DSR clears 0.95 while its N=296 gate value does not MUST carry an
   explicit ``evidence.dsr_gate`` block naming the gate value and the verdict - a passing
   headline may never be published without the number that decided the row's status.

Usage
-----
    python tools/dsr_denominator_contract.py --check          # gate: exit 1 on violation
    python tools/dsr_denominator_contract.py --apply          # stamp the disclosure rows
    python tools/dsr_denominator_contract.py --apply --check  # stamp, then verify

``--apply`` only ever ADDS the ``dsr_gate`` disclosure to rows in case 4; it never changes a
published DSR, a status, or any other field.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import dsr_mint  # noqa: E402
import remint_hub_dsr as R  # noqa: E402  (hub shape + atomic write helpers)

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
ARTIFACT = os.path.join(ROOT, "docs", "dsr_denominator_contract.json")

#: The gate's denominators, from docs/DSR_TRIAL_DENOMINATOR_DECISION.md / pbo_dsr_policy.
GATE_NS = (110, 296)
#: The binding denominator: the largest N the promotion gate evaluates at.
BINDING_N = 296
HURDLE = 0.95
LADDER = ("PROVEN", "FORWARD", "CANDIDATE")
TOL = 2e-4


def _sha(path):
    if not path or not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dsr_at(nets, n_trials):
    got = dsr_mint.deflated_sharpe(nets, n_trials)
    return None if not got else float(got["dsr"])


def evaluate(hub, hub_path=None):
    """Return (record, violations). Pure read: nothing is written here."""
    rows = hub.get("strategies") or []
    have = [r for r in rows if (r.get("evidence") or {}).get("dsr") is not None]
    counts = {}
    ids = {}
    for n in (110, 237, BINDING_N):
        ids[str(n)] = []
    mono_bad, repro_bad, ladder_bad, gate_block = [], [], [], []
    checked = 0
    for r in have:
        ev = r["evidence"]
        rid = r.get("id")
        nets = dsr_mint.nets_of(r)
        if not nets:
            continue
        trials = int(ev.get("dsr_trials") or 0)
        if not trials:
            continue
        d_trials = _dsr_at(nets, trials)
        d110 = _dsr_at(nets, 110)
        d296 = _dsr_at(nets, BINDING_N)
        checked += 1
        if d_trials is None or abs(float(ev["dsr"]) - d_trials) > TOL:
            repro_bad.append({"id": rid, "published": ev["dsr"], "recomputed": d_trials,
                              "n_trials": trials})
        if None not in (d110, d_trials, d296):
            if d110 + 1e-6 < d_trials or d_trials + 1e-6 < d296:
                mono_bad.append({"id": rid, "dsr_110": round(d110, 6),
                                 "dsr_trials": round(d_trials, 6),
                                 "dsr_296": round(d296, 6), "n_trials": trials})
            for n, v in (("110", d110), ("237", d_trials), (str(BINDING_N), d296)):
                if v is not None and v >= HURDLE:
                    ids[n].append(rid)
        if r.get("status") in LADDER:
            if d296 is None or d296 < HURDLE:
                ladder_bad.append({"id": rid, "status": r.get("status"),
                                   "dsr_296": None if d296 is None else round(d296, 6)})
        headline_passes = float(ev["dsr"]) >= HURDLE
        gate_fails = d296 is not None and d296 < HURDLE
        if headline_passes and gate_fails:
            disclosed = isinstance(ev.get("dsr_gate"), dict) and ev["dsr_gate"].get("n") == BINDING_N
            gate_block.append({"id": rid, "status": r.get("status"),
                               "published_dsr": float(ev["dsr"]),
                               "dsr_trials": trials,
                               "dsr_296": round(d296, 6),
                               "gate_passes": False,
                               "disclosed": bool(disclosed),
                               "note": (r.get("status_source") or "")[:160]})
    for n in ids:
        counts[n] = len(ids[n])
    violations = []
    if repro_bad:
        violations.append("%d published DSR(s) do not reproduce from their own ledger" % len(repro_bad))
    if mono_bad:
        violations.append("%d row(s) publish a DSR that is not monotone in the trial denominator" % len(mono_bad))
    if ladder_bad:
        violations.append("%d gated row(s) do not clear 0.95 at the binding N=%d" % (len(ladder_bad), BINDING_N))
    undisclosed = [g for g in gate_block if not g["disclosed"]]
    if undisclosed:
        violations.append("%d row(s) publish a passing headline DSR beside a failing N=%d gate value with no dsr_gate disclosure"
                          % (len(undisclosed), BINDING_N))
    record = {
        "schema": "dsr-denominator-contract/v1",
        "generated_at": _now(),
        "tool": "tools/dsr_denominator_contract.py",
        "hub": {
            "path": "docs/strategies_hub.json",
            "sha256": _sha(hub_path or HUB),
            "generated_at": hub.get("generated_at"),
            "rows": len(rows),
            "rows_with_dsr": len(have),
            "rows_evaluated": checked,
        },
        "denominators": {
            "published_headline": sorted({int((r.get('evidence') or {}).get('dsr_trials') or 0)
                                          for r in have}),
            "gate": list(GATE_NS),
            "binding": BINDING_N,
            "hurdle": HURDLE,
            "construction": "row-variance, V_row = 1/n, dsr-v2.0.0 (tools/dsr_mint.py)",
        },
        "survivor_counts": counts,
        "survivor_ids": ids,
        "reproduction": {"checked": checked, "failures": repro_bad},
        "monotonicity": {"checked": checked, "violations": mono_bad},
        "ladder": {"statuses": list(LADDER), "rows": sum(1 for r in have if r.get("status") in LADDER),
                   "violations": ladder_bad},
        "headline_pass_gate_fail": gate_block,
        "verdict": "PASS" if not violations else "FAIL",
        "violations": violations,
    }
    return record, violations, gate_block


def apply_disclosure(hub_path, gate_block):
    """Stamp evidence.dsr_gate on each row whose headline passes and whose N=296 gate fails."""
    hub = json.load(open(hub_path, encoding="utf-8"))
    by_id = {s.get("id"): s for s in hub.get("strategies") or []}
    changed = []
    for g in gate_block:
        row = by_id.get(g["id"])
        if not row:
            continue
        ev = row.setdefault("evidence", {})
        block = {
            "n": BINDING_N,
            "dsr": round(g["dsr_296"], 6),
            "passes": False,
            "hurdle": HURDLE,
            "note": ("Headline evidence.dsr (%s) is minted at the board's %s-variant denominator; "
                     "the promotion gate binds N=%d, where this row reads %s < %s. The status (%s) "
                     "is the gate's verdict, not the headline's."
                     % (g["published_dsr"], g["dsr_trials"], BINDING_N, round(g["dsr_296"], 6),
                        HURDLE, g["status"])),
        }
        if ev.get("dsr_gate") != block:
            ev["dsr_gate"] = block
            changed.append(g["id"])
    if not changed:
        return []
    indent, crlf, trailing = R._shape(hub_path)
    R._write_atomic(hub_path, R._dump_like(hub, indent, crlf, trailing))
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--apply", action="store_true",
                    help="stamp evidence.dsr_gate on headline-pass/gate-fail rows")
    ap.add_argument("--check", action="store_true",
                    help="verify the contract only; exit 1 on any violation")
    ap.add_argument("--artifact", default=ARTIFACT)
    args = ap.parse_args(argv)

    hub = json.load(open(args.hub, encoding="utf-8"))
    record, violations, gate_block = evaluate(hub, args.hub)
    changed = []
    if args.apply:
        changed = apply_disclosure(args.hub, gate_block)
        if changed:
            hub = json.load(open(args.hub, encoding="utf-8"))
            record, violations, gate_block = evaluate(hub, args.hub)
            record["applied"] = changed
    if not args.check:
        with open(args.artifact, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(record, fh, indent=2)
            fh.write("\n")
    print("dsr denominator contract: %s" % record["verdict"])
    sc = record["survivor_counts"]
    print("  rows with a DSR: %d | survivors at DSR >= %.2f: N=110 %d, N=237(headline) %d, N=%d %d"
          % (record["hub"]["rows_with_dsr"], HURDLE, sc["110"], sc.get("237", 0),
             BINDING_N, sc[str(BINDING_N)]))
    print("  reproduction failures: %d | monotonicity violations: %d | gated rows below N=%d: %d"
          % (len(record["reproduction"]["failures"]), len(record["monotonicity"]["violations"]),
             BINDING_N, len(record["ladder"]["violations"])))
    if record["headline_pass_gate_fail"]:
        for g in record["headline_pass_gate_fail"]:
            print("  headline pass / gate fail: %s status=%s headline=%.4f @N=%s gate=%.6f @N=%d disclosed=%s"
                  % (g["id"], g["status"], g["published_dsr"], g["dsr_trials"], g["dsr_296"],
                     BINDING_N, g["disclosed"]))
    if changed:
        print("  stamped evidence.dsr_gate on: %s" % ", ".join(changed))
    for v in violations:
        print("  VIOLATION: %s" % v)
    if args.check:
        return 1 if violations else 0
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main())
