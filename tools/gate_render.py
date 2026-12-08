#!/usr/bin/env python3
"""Render-time gate: fail closed, not just in CI.

A required check can be bypassed by an admin merge, so the same rule is enforced when a page is
built. Exit codes: 0 = clean, 1 = blocked, 2 = cannot evaluate (missing/unreadable inputs).

Rules:
  1. any P0 check in docs/action_status.json that is FAIL blocks the build; so does PENDING,
     which is a bounded wait rather than a pass (docs/adr/0001-zero-closed-forward-trades.md)
  2. thresholds must exist and carry a DECLARED revision at least as new as the status they
     judge. The comparison uses the artifacts' own timestamp fields on the COMMITTED files,
     never mtimes: verify_action_plan.py rewrites docs/action_status.json on every CI run, so
     its mtime is build time and an mtime rule can never hold in CI (it fired on every run).
  3. a strategy row advertised as CANDIDATE/FORWARD/PROVEN must pass BOTH promotion gates --
     DSR >= 0.95 at the published trial counts AND PBO <= 0.05 from a validated CSCV artifact
     (tools/pbo_dsr_policy.py); otherwise the page is advertising something the audit rejects
  4. an advertised row (CANDIDATE/FORWARD/PROVEN/GATE) must also pass PRICE IDENTITY
     (price_identity_gate.json read from beside the --strategies input): a t-stat or DSR computed on
     a series whose prices do not reproduce its own recorded returns measures the bug, not the market.
     UNEVALUABLE blocks too -- no panel is not a pass, and neither is an advertised row the artifact
     does not rate. The rows judged are the ones THIS run advertises; a run pointed at fixtures must
     never be judged against the repo's hub or the repo's artifact.
     NOT_APPLICABLE is accepted only for a row that DECLARES it makes no return claim (a GATE row
     with no closed trades whose artifact records the design-gate basis it read). Any row that
     claims trades must still be rated PASS; there is no other way through rule 4.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pbo_dsr_policy as policy  # noqa: E402
import trial_registry_reconcile as trial_counts  # noqa: E402

ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
#: Committed rounds snapshot the trial-count reconciliation is judged against (check_T5's
#: input). Read from the checkout so the display path stays reproducible in CI.
TRIAL_SNAPSHOT = os.path.join(ROOT, trial_counts.SNAPSHOT_REL)

def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()

def sha256_lf(path):
    """Content hash independent of line endings.

    The thresholds identity must mean the same thing on a CRLF checkout as on the LF blob CI
    hashes; hashing raw bytes made the stamp machine-dependent and failed the gate on the runner.
    """
    return hashlib.sha256(open(path, "rb").read().replace(b"\r\n", b"\n")).hexdigest()

def _ts(value):
    """Parse a declared ISO timestamp; None when absent or unparsable."""
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None

def thresholds_revision(thr):
    """Latest declared revision of the threshold file.

    gate_thresholds.json carries a prospective freeze (frozen_at) plus later policy blocks
    (thresholds_updated_at). The file's revision is the newer of the two.
    """
    vals = [t for t in (_ts(thr.get("thresholds_updated_at")), _ts(thr.get("frozen_at"))) if t]
    return max(vals) if vals else None

def status_doc_as_published(path, status):
    """The status document as COMMITTED, and where it came from.

    Same rule as status_as_published: read the committed blob, because CI rewrites the
    working copy at step 1. Returns (doc, source).
    """
    try:
        rel = os.path.relpath(os.path.abspath(path), ROOT).replace(os.sep, "/")
    except ValueError:
        rel = None
    if rel and not rel.startswith("../") and rel != "..":
        try:
            import subprocess
            r = subprocess.run(["git", "-C", ROOT, "show", "HEAD:" + rel],
                               capture_output=True, text=True, timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                doc = json.loads(r.stdout)
                if isinstance(doc, dict):
                    return doc, "HEAD:" + rel
        except Exception:
            pass
    return (status if isinstance(status, dict) else {}), "working copy"

def status_as_published(path, status):
    """Declared timestamp of the status as COMMITTED, and where it came from.

    verify_action_plan.py rewrites the working copy of docs/action_status.json at the start of
    the CI job, so its mtime and its generated_at are build time. Comparing those against the
    committed thresholds fails on every run for a reason that says nothing about the board
    (t_dee8e919). Read the committed blob instead; fall back to the working copy only when the
    file is outside the repo (a fixture) or git is unavailable, and say which was used.
    """
    try:
        rel = os.path.relpath(os.path.abspath(path), ROOT).replace(os.sep, "/")
    except ValueError:
        rel = None
    if rel and not rel.startswith("../") and rel != "..":
        try:
            import subprocess
            r = subprocess.run(["git", "-C", ROOT, "show", "HEAD:" + rel],
                               capture_output=True, text=True, timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                ts = _ts((json.loads(r.stdout) or {}).get("generated_at"))
                if ts is not None:
                    return ts, "HEAD:" + rel
        except Exception:
            pass
    return _ts(status.get("generated_at")), "working copy"

def design_gate_exempt(row, rating):
    """True only when a GATE row declares, on both sides, that it makes no return claim.

    The artifact must have recorded the design-gate basis it read from the hub (data_kind
    CONTROL, required_n 0, "gate, not a signal"), AND this run's strategy row must claim no
    closed trades. A row that claims trades can never use this path.
    """
    if str(row.get("status", "")).upper() != "GATE":
        return False
    if "design gate" not in str(rating.get("basis") or "").lower():
        return False
    claimed = [row.get(k) for k in ("n_closed_trades", "is_n", "oos_n", "holdout_n_trades")]
    return all(v in (None, 0) for v in claimed) and not row.get("last_closed_trade")

def blocking_tasks(status):
    """P0 checks that block the build: FAIL, and PENDING (a wait is not a pass).

    PENDING is the T1 state for "fresh registry, runnable tests, an open position, and no
    closed trade yet" (docs/adr/0001-zero-closed-forward-trades.md). Dropping it here would
    take T1 out of `blocking` and let the stamp read CLEAN, which is exactly the exemption
    the ADR rejects.
    """
    return [c for c in status.get("checks", [])
            if str(c.get("priority", "")).upper() == "P0"
            and str(c.get("state", "")).upper() in ("FAIL", "PENDING")]

def survivors(dsr, min_n=296):
    """Strategies that clear DSR at one of the published trial counts, on the gate basis."""
    out = set()
    rows, _basis = policy.gate_rows(dsr)
    for r in rows:
        table = r.get("dsr_at_each_N") or {}
        for N, v in table.items():
            if int(N) >= min_n and v is not None and v >= 0.95:
                out.add(r.get("strategy_id"))
    return out

def trial_count_conditions(registry, snapshot_path=None):
    """The registry-wide trial-count conditions, computed once and copied onto every row.

    Two different questions, published as two fields so a reader can tell them apart:
    ``trial_count_present`` says the summary DECLARES both counts; ``trial_count_reconciled``
    says those declared counts equal the committed rounds snapshot. The reconciliation is the
    same comparison ``check_T5()`` makes (tools/trial_registry_reconcile.py), so the display
    path and the CI gate cannot drift. Presence is not reconciliation: a summary of
    ``n_enumerated: 1, trials_reported: 999999`` is present and unreconciled.
    """
    registry = registry or {}
    reconciled, basis, _sums = trial_counts.reconcile(registry, snapshot_path or TRIAL_SNAPSHOT)
    return {"trial_count_present": trial_counts.present(registry),
            "trial_count_reconciled": reconciled,
            "trial_count_basis": basis}


def condition_breakdown(strategies, dsr, registry, pbo_art=None, pbo_errors=None,
                        snapshot_path=None, trial_conditions=None):
    """Expose the conditions separately, so a failure names WHICH one failed.

    The review that prompted this: a page claimed a row was a "non-DSR survivor at N>=296" while the
    gate refused it, because eligibility (DSR), trial-count provenance (is N reconciled?), PBO and
    rendering were fused into one verdict. They are different checks and a reader must see which one
    failed. PBO is not 1-DSR: it comes from a CSCV artifact or it is unanswered, and unanswered is
    failed (docs/DSR_PBO_CONTRACT.md).

    Trial-count provenance is a REAL comparison against the committed snapshot, never a presence
    test: ``trial_count_present`` reports that both counts are declared, and
    ``trial_count_reconciled`` reports that they equal the snapshot sums. The absurd registry
    (``n_enumerated: 1, trials_reported: 999999``) is present and NOT reconciled.
    """
    trials = trial_conditions or trial_count_conditions(registry, snapshot_path)
    out = []
    for r in (strategies or {}).get("rows", []):
        label = str(r.get("status", "")).upper()
        if label not in policy.GATED_STATUSES:
            continue
        rid = r.get("id")
        dsr_vals = policy.dsr_for_row(dsr, rid)
        dsr_ok = all(v is not None and v >= policy.HURDLE_DSR for v in dsr_vals.values())
        pbo_row, _src = policy.pbo_for_row(pbo_art, rid)
        pbo_ok = (pbo_row is not None and pbo_row <= policy.HURDLE_PBO
                  and pbo_art is not None and pbo_art["_pbo"] <= policy.HURDLE_PBO)
        verdict = policy.evaluate_row(rid, label, dsr, pbo_art, pbo_errors)
        out.append({"id": rid,
                    "dsr_eligible": dsr_ok,
                    "pbo_eligible": pbo_ok,
                    **trials,
                    "advertised": True,
                    "gate_pass": verdict["pass"],
                    "gate_reasons": verdict["reasons"]})
    return out


def advertised(rows):
    keep = {"CANDIDATE", "PROVEN", "FORWARD"}
    return [r.get("id") for r in rows if str(r.get("status", "")).upper() in keep]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", default=os.path.join(DOCS, "action_status.json"))
    ap.add_argument("--thresholds", default=os.path.join(DOCS, "gate_thresholds.json"))
    ap.add_argument("--strategies", default=os.path.join(DOCS, "strategies.json"))
    ap.add_argument("--dsr", default=os.path.join(DOCS, "dsr_sensitivity.json"))
    ap.add_argument("--pbo", default=os.path.join(DOCS, "pbo_cscv.json"))
    ap.add_argument("--price-identity", default=None,
                    help="price-identity artifact; default: price_identity_gate.json beside --strategies")
    ap.add_argument("--stamp", action="store_true")
    ap.add_argument("--allow-fail", action="store_true", help="report but exit 0 (dry runs only)")
    a = ap.parse_args()

    for p in (a.status, a.thresholds):
        if not os.path.exists(p):
            print("BLOCKED: missing %s" % p)
            return 2
    status, thr = load(a.status), load(a.thresholds)
    reasons = []

    blocked = blocking_tasks(status)
    for c in blocked:
        reasons.append("P0 %s is %s: %s" % (c.get("id"), str(c.get("state", "")).upper(),
                                             str(c.get("evidence"))[:120]))

    # Rule 2: declared revisions, not mtimes. A checkout rewrites mtimes; CI rewrites the
    # status itself, so mtimes cannot express "the thresholds are current for this board".
    th_rev = thresholds_revision(thr)
    th_sha = sha256_lf(a.thresholds) if os.path.exists(a.thresholds) else None
    st_doc, st_src = status_doc_as_published(a.status, status)
    st_sha = st_doc.get("thresholds_sha256")
    st_asof = _ts(st_doc.get("generated_at"))
    # Like-for-like first: the status stamps the sha256 + revision of the thresholds it was
    # judged against. Comparing those to the CURRENT thresholds answers "are these thresholds
    # current for this board?" without ever comparing build time to policy time — the wall-clock
    # form fired on every run because generated_at advances with every regeneration.
    if th_sha and st_sha:
        print("thresholds: sha256 %s… revision %s; status judged against sha256 %s… revision %s (%s)"
              % (th_sha[:12], th_rev.isoformat() if th_rev else "?", st_sha[:12],
                 st_doc.get("thresholds_revision") or "?", st_src))
        if st_sha != th_sha:
            reasons.append("status was generated against thresholds sha256 %s… (revision %s); the board "
                           "now declares %s… (revision %s) — regenerate docs/action_status.json"
                           % (st_sha[:12], st_doc.get("thresholds_revision") or "?",
                              th_sha[:12], th_rev.isoformat() if th_rev else "?"))
    elif th_rev is None or st_asof is None:
        reasons.append("thresholds or status carry no declared revision: currentness cannot be established")
    else:
        print("thresholds: revised %s; status as published %s (%s, legacy: no thresholds stamp)"
              % (th_rev.isoformat(), st_asof.isoformat(), st_src))
        if th_rev < st_asof:
            reasons.append("status predates the thresholds stamp and carries no thresholds sha256 "
                           "(thresholds %s, status %s) — regenerate docs/action_status.json"
                           % (th_rev.isoformat(), st_asof.isoformat()))

    breakdown = []
    trial_conditions = None
    if os.path.exists(a.strategies) and os.path.exists(a.dsr):
        dsr_doc = load(a.dsr)
        rows_all = (load(a.strategies) or {}).get("rows") or []
        reg = load(os.path.join(DOCS, "trial_registry_summary.json")) if os.path.exists(os.path.join(DOCS, "trial_registry_summary.json")) else {}
        pbo_root = os.path.dirname(os.path.dirname(os.path.abspath(a.pbo)))
        pbo_art, pbo_errors = policy.validate_pbo_artifact(a.pbo, repo_root=pbo_root)
        # One reconciliation for the whole registry, shared by the blocker reason and the stamp.
        trial_conditions = trial_count_conditions(reg)
        breakdown = condition_breakdown({"rows": rows_all}, dsr_doc, reg, pbo_art, pbo_errors,
                                        trial_conditions=trial_conditions)
        for b in breakdown:
            if not b["dsr_eligible"]:
                reasons.append("%s: advertised but fails DSR eligibility at N=%s"
                               % (b["id"], list(policy.DSR_TRIAL_COUNTS)))
            elif not b["pbo_eligible"]:
                reasons.append("%s: advertised but fails the PBO<=%.2f gate (%s)"
                               % (b["id"], policy.HURDLE_PBO,
                                  "no valid CSCV artifact" if pbo_art is None
                                  else "row PBO or board PBO above hurdle"))
            elif not b["trial_count_reconciled"]:
                reasons.append("%s: DSR+PBO eligible but the trial count does not reconcile with the "
                               "committed snapshot (%s)" % (b["id"], b["trial_count_basis"]))

    # rule 4: price identity. Fail closed -- a missing artifact is a blocker, and so are UNEVALUABLE
    # and unrated. The advertised set is THIS run's --strategies rows (not docs/strategies_hub.json)
    # and the artifact defaults to that input's sibling (not docs/), so a fixture run is judged only
    # by its own fixtures. Reading the repo hub here is what made a clean fixture report four repo
    # GATE rows as BLOCKED (tests/test_gate_render.py).
    ADVERTISED = ("CANDIDATE", "FORWARD", "PROVEN", "GATE")
    price_identity = []
    if not os.path.exists(a.strategies):
        reasons.append("strategies input missing: %s (no advertised row set to price-check)" % a.strategies)
    else:
        adv = []
        for r in (load(a.strategies) or {}).get("rows") or []:
            st = str(r.get("status", "")).upper()
            if st in ADVERTISED:
                adv.append((r.get("id"), st, r))
        if not adv:
            print("price identity: no advertised row in %s -- rule 4 not applicable"
                  % os.path.basename(a.strategies))
        else:
            pid_path = a.price_identity or os.path.join(
                os.path.dirname(os.path.abspath(a.strategies)), "price_identity_gate.json")
            pid = load(pid_path) if os.path.exists(pid_path) else None
            if pid is None:
                reasons.append("price identity artifact missing: %s (no panel is not a pass)" % pid_path)
            else:
                pid_rows = pid.get("rows") or {}
                print("price identity: judged %d advertised row(s) against %s"
                      % (len(adv), os.path.basename(pid_path)))
                for rid, adv_status, row in adv:
                    st_map = pid_rows.get(rid) or {}
                    st = st_map.get("status")
                    if st == "PASS":
                        price_identity.append({"id": rid, "status": adv_status, "rating": st,
                                               "verdict": "pass"})
                        continue
                    if st == "NOT_APPLICABLE":
                        if design_gate_exempt(row, st_map):
                            print("price identity: %s (%s) is a declared design gate with no trades -- "
                                  "not applicable, and not counted as a pass" % (rid, adv_status))
                            price_identity.append({"id": rid, "status": adv_status, "rating": st,
                                                   "verdict": "not_applicable_design_gate",
                                                   "basis": st_map.get("basis")})
                            continue
                        reasons.append("%s (%s): advertised but price identity is NOT_APPLICABLE and it "
                                       "is not a declared design gate -- excluded, not passed"
                                       % (rid, adv_status))
                        price_identity.append({"id": rid, "status": adv_status, "rating": st,
                                               "verdict": "blocked_not_declared_design_gate"})
                        continue
                    if st == "PRICE_INCONSISTENT":
                        reasons.append("%s (%s): advertised but PRICE_INCONSISTENT -- only %s%% of its "
                                       "trades reproduce from their own prices"
                                       % (rid, adv_status, st_map.get("share_pct")))
                    elif st is None:
                        reasons.append("%s (%s): advertised but %s carries no rating for it -- "
                                       "UNEVALUABLE, excluded, not passed"
                                       % (rid, adv_status, os.path.basename(pid_path)))
                        price_identity.append({"id": rid, "status": adv_status, "rating": None,
                                               "verdict": "blocked_unrated"})
                    else:
                        reasons.append("%s (%s): advertised but price identity is %s -- excluded, not passed"
                                       % (rid, adv_status, st))
                        price_identity.append({"id": rid, "status": adv_status, "rating": st,
                                               "verdict": "blocked"})

    if "pbo_art" not in dir():
        pbo_art = None
    stamp = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "status": "BLOCKED" if reasons else "CLEAN",
        "summary": status.get("summary"),
        "blocking": [c.get("id") for c in blocked],
        "conditions": {"dsr_eligible": sum(1 for b in breakdown if b["dsr_eligible"]),
                       "pbo_eligible": sum(1 for b in breakdown if b["pbo_eligible"]),
                       "pbo_artifact_valid": (pbo_art is not None) if breakdown else None,
                       "trial_count_present": (trial_conditions or {}).get("trial_count_present"),
                       "trial_count_reconciled": (trial_conditions or {}).get("trial_count_reconciled"),
                       "trial_count_basis": (trial_conditions or {}).get("trial_count_basis"),
                       "advertised_rows": len(breakdown)},
        "policy": policy.policy_document(),
        "reasons": reasons,
        "thresholds_sha256": sha256(a.thresholds),
        "status_sha256": sha256(a.status),
        "price_identity": price_identity,
        "thresholds_frozen_at": thr.get("frozen_at"),
        "thresholds_updated_at": thr.get("thresholds_updated_at"),
        "thresholds_revision": th_rev.isoformat() if th_rev else None,
        "status_as_published_at": st_asof.isoformat() if st_asof else None,
        "status_timestamp_source": st_src,
    }
    if a.stamp:
        out = os.path.join(DOCS, "gate_stamp.json")
        json.dump(stamp, open(out, "w", encoding="utf-8"), indent=2)
        print("wrote", out)

    if reasons:
        print("BLOCKED (%d reasons)" % len(reasons))
        for r in reasons:
            print("  -", r)
        return 0 if a.allow_fail else 1
    print("CLEAN: no P0 failures, thresholds current, no CANDIDATE/FORWARD/PROVEN row "
          "without BOTH a DSR>=%.2f and a PBO<=%.2f pass" % (policy.HURDLE_DSR, policy.HURDLE_PBO))
    return 0

if __name__ == "__main__":
    sys.exit(main())
