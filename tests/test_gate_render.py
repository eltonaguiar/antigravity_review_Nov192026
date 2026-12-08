#!/usr/bin/env python3
"""Acceptance cases for tools/gate_render.py, run against fixture files.

Rule 4 (price identity) is judged against the fixture's OWN advertised rows and the
price-identity artifact beside the fixture -- never the repo's docs/ hub or artifact.
The cases pin the pass path (advertised row rated PASS -> exit 0) and every
fail-closed branch: UNEVALUABLE, PRICE_INCONSISTENT, unrated, and no artifact.
Rule 2 compares DECLARED timestamps on the artifacts, never mtimes (a CI checkout rewrites
both files, so an mtime rule fires on every run); a stale freeze must still block.
NOT_APPLICABLE is accepted only for a GATE row that declares no trades on BOTH sides.
Trial-count provenance publishes PRESENCE and RECONCILIATION separately: the absurd summary
(n_enumerated 1, trials_reported 999999) is present and must never read as reconciled, and the
reconciliation is the same committed-snapshot comparison check_T5 makes.
"""
from __future__ import annotations
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GATE = os.path.join(ROOT, "tools", "gate_render.py")

BASE_STATUS = {"generated_at": "2026-12-06T00:00:00Z", "summary": {"pass": 1, "fail": 0},
               "checks": [{"id": "T2", "priority": "P0", "state": "PASS", "evidence": "ok"}]}
THR = {"frozen_at": "2026-12-06T00:00:00Z", "dsr": {"threshold": 0.95}}
DSR = {"rows": [{"strategy_id": "S1", "dsr_at_each_N": {"296": 0.10}}]}


def write(d, **files):
    paths = {}
    for name, obj in files.items():
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
        paths[name] = p
    return paths


def run(paths, explicit_artifact=False):
    cmd = [sys.executable, GATE, "--status", paths["status.json"],
           "--thresholds", paths["thresholds.json"], "--strategies", paths["strategies.json"],
           "--dsr", paths["dsr.json"]]
    if explicit_artifact:
        cmd += ["--price-identity", paths["price_identity_gate.json"]]
    return subprocess.run(cmd, capture_output=True, text=True)


def case(status, strategies, price_identity=None, want_rc=0, want_text=(), explicit_artifact=False,
         thresholds=None, status_mutator=None):
    """Run one fixture; pass when the exit code matches and every want_text appears."""
    with tempfile.TemporaryDirectory() as d:
        files = {"status.json": status, "thresholds.json": thresholds or THR,
                 "strategies.json": strategies, "dsr.json": DSR}
        if price_identity is not None:
            files["price_identity_gate.json"] = price_identity
        paths = write(d, **files)
        if status_mutator is not None:
            status_mutator(paths)
        r = run(paths, explicit_artifact=explicit_artifact)
        text = r.stdout + r.stderr
        ok = r.returncode == want_rc and all(s in text for s in want_text)
        return ok, text


def stamp_with(paths_thr=None):
    """Return a mutator that stamps the fixture's status with the fixture thresholds' sha256."""
    import hashlib
    def mutate(paths):
        raw = open(paths["thresholds.json"], "rb").read()
        st = json.load(open(paths["status.json"], encoding="utf-8"))
        st["thresholds_sha256"] = hashlib.sha256(raw).hexdigest()
        st["thresholds_revision"] = "2026-12-06T12:00:00+00:00"
        json.dump(st, open(paths["status.json"], "w", encoding="utf-8"))
    return mutate


def rating(status, **extra):
    return {"rows": {"S1": dict({"status": status}, **extra)}}


def ci_timestamp_case():
    """Rule 2 must judge the COMMITTED status, not the working copy CI rewrote at step 1.

    verify_action_plan.py rewrites docs/action_status.json before the gate runs, so a rule that
    reads the working copy's timestamp can never hold in CI. The gate has to resolve the declared
    timestamp from the committed blob (HEAD) and say so.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import gate_render
    path = os.path.join(ROOT, "docs", "action_status.json")
    ts, src = gate_render.status_as_published(path, json.load(open(path, encoding="utf-8")))
    if ts is None:
        return False, "no declared timestamp for the status"
    if not src.startswith("HEAD:"):
        return False, ("read the status timestamp from %s; a working-copy/mtime rule cannot hold in CI" % src)
    return True, "status timestamp read from %s" % src


def crlf_case():
    """The thresholds identity must be line-ending independent.

    A Windows checkout rewrites the thresholds to CRLF while the committed blob (and the CI
    checkout) are LF. Hashing raw working bytes produced a stamp of 2db0f98 here and 38387eb4 on
    the runner for the same file, so a correct status failed the gate on CI. Both sides now hash
    the LF-normalised bytes.
    """
    import hashlib
    with tempfile.TemporaryDirectory() as d:
        thr_bytes = b'{\r\n "frozen_at": "2026-12-06T00:00:00Z",\r\n "dsr": {"threshold": 0.95}\r\n}\r\n'
        open(os.path.join(d, "thresholds.json"), "wb").write(thr_bytes)
        status = json.loads(json.dumps(BASE_STATUS))
        status["thresholds_sha256"] = hashlib.sha256(thr_bytes.replace(b"\r\n", b"\n")).hexdigest()
        status["thresholds_revision"] = "2026-12-06T00:00:00+00:00"
        files = {"status.json": status, "strategies.json": {"rows": [{"id": "S1", "status": "ELIMINATED"}]},
                 "dsr.json": DSR}
        paths = write(d, **files)
        paths["thresholds.json"] = os.path.join(d, "thresholds.json")
        r = run(paths)
        text = r.stdout + r.stderr
        return r.returncode == 0 and "thresholds: sha256" in text, text


def trial_count_case(registry, snapshot_totals, want_present, want_reconciled):
    """condition_breakdown must publish presence and reconciliation as separate answers.

    ``snapshot_totals`` is written to a committed-shape results.jsonl (one row per total), so the
    comparison is reproducible from files alone. The defect this pins: a presence test was
    published as ``trial_count_reconciled``, so ``n_enumerated: 1, trials_reported: 999999``
    read as reconciled while nothing reconciled.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import gate_render
    with tempfile.TemporaryDirectory() as d:
        snap = os.path.join(d, "results.jsonl")
        with open(snap, "w", encoding="utf-8") as fh:
            for i, trials in enumerate(snapshot_totals):
                fh.write(json.dumps({"round_id": "r%d" % i, "family": "fam",
                                     "trials_total": trials}) + "\n")
        rows = gate_render.condition_breakdown(
            {"rows": [{"id": "S1", "status": "CANDIDATE"}]},
            DSR, registry, snapshot_path=snap)
    if not rows:
        return False, "condition_breakdown returned no rows for a CANDIDATE row"
    got_present = {r["trial_count_present"] for r in rows}
    got_reconciled = {r["trial_count_reconciled"] for r in rows}
    ok = got_present == {want_present} and got_reconciled == {want_reconciled}
    return ok, "rows=%s" % json.dumps(rows, default=str)


def committed_reconcile_case():
    """The committed summary must reconcile against the committed snapshot, as check_T5 requires."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import trial_registry_reconcile as tr
    summary = json.load(open(os.path.join(ROOT, "docs", "trial_registry_summary.json"),
                             encoding="utf-8"))
    ok, why, _sums = tr.reconcile(summary, os.path.join(ROOT, tr.SNAPSHOT_REL))
    return ok, why


def committed_digest_case():
    """The recorded digest must name the committed blob, not this host's line endings."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import trial_registry_reconcile as tr
    summary = json.load(open(os.path.join(ROOT, "docs", "trial_registry_summary.json"),
                             encoding="utf-8"))
    return tr.digest_matches(summary, ROOT, os.path.join(ROOT, tr.SNAPSHOT_REL))


def cases():
    clean = {"rows": [{"id": "S1", "status": "ELIMINATED"}]}
    advertised = {"rows": [{"id": "S1", "status": "GATE"}]}
    bad = json.loads(json.dumps(BASE_STATUS))
    bad["checks"].append({"id": "T1", "priority": "P0", "state": "FAIL", "evidence": "registry empty"})
    # ADR 0001: PENDING is a bounded wait, not a pass. A stamp that treats it as non-blocking
    # would drop T1 out of `blocking` and let the board read CLEAN while nothing has closed.
    waiting = json.loads(json.dumps(BASE_STATUS))
    waiting["checks"].append({"id": "T1", "priority": "P0", "state": "PENDING",
                              "evidence": "PENDING fresh=True closed_tests=0 closes_required=1 "
                                          "opened_at=2026-12-04 deadline_days=45 days_elapsed=4"})
    lying = {"rows": [{"id": "S9", "status": "CANDIDATE"}]}
    # PC-03 is rated UNEVALUABLE by the repo's docs/price_identity_gate.json. A fixture that
    # advertises it and rates it PASS must come back CLEAN, which is only possible if the
    # fixture artifact is what got read.
    repo_row = {"rows": [{"id": "PC-03", "status": "GATE"}]}
    repo_row_pass = {"rows": {"PC-03": {"status": "PASS"}}}
    return [
        # no advertised row: rule 4 must stay out of the way; a clean fixture is CLEAN
        ("clean status exits 0", case(BASE_STATUS, clean)),
        # advertised row rated PASS by the fixture artifact (sibling default path)
        ("advertised row rated PASS exits 0",
         case(BASE_STATUS, advertised, rating("PASS"), 0, ("judged 1 advertised row",))),
        # the fixture's rating wins over the repo artifact's rating for the same row id
        ("fixture rating overrides repo rating for PC-03",
         case(BASE_STATUS, repo_row, repo_row_pass, 0)),
        ("P0 FAIL exits 1", case(bad, clean, None, 1)),
        # a PENDING P0 still blocks, and the reason names the state rather than saying FAIL
        ("P0 PENDING still blocks exits 1", case(waiting, clean, None, 1, ("T1 is PENDING",))),
        # rule 3 still blocks an unsupported CANDIDATE
        ("unsupported CANDIDATE exits 1", case(BASE_STATUS, lying, None, 1)),
        # fail closed: UNEVALUABLE is not a pass
        ("advertised row UNEVALUABLE exits 1",
         case(BASE_STATUS, advertised, rating("UNEVALUABLE"), 1, ("S1 (GATE)", "UNEVALUABLE"))),
        ("advertised row PRICE_INCONSISTENT exits 1",
         case(BASE_STATUS, advertised, rating("PRICE_INCONSISTENT", share_pct=12.5), 1,
              ("S1 (GATE)", "PRICE_INCONSISTENT"), explicit_artifact=True)),
        # fail closed: an artifact that does not cover the advertised row is not a pass
        ("advertised row unrated exits 1",
         case(BASE_STATUS, advertised, {"rows": {}}, 1, ("no rating",))),
        # fail closed: no artifact beside the fixture -- and it must NOT fall back to the repo's
        ("advertised row with no artifact exits 1",
         case(BASE_STATUS, repo_row, None, 1, ("artifact missing",))),
        # rule 2: declared revisions, not mtimes. A freeze that predates the status it judges blocks.
        ("legacy status without a stamp, thresholds frozen before it, exits 1",
         case(BASE_STATUS, clean, None, 1, ("predates the thresholds stamp",),
              thresholds={"frozen_at": "2026-12-05T00:00:00Z", "dsr": {"threshold": 0.95}})),
        # rule 2, like-for-like: a status generated AFTER the thresholds revision but stamped with
        # their sha256 is current, and that is the case that fired on every CI run before the stamp.
        ("stamped status matching the current thresholds exits 0",
         case(dict(BASE_STATUS, generated_at="2026-12-07T00:00:00Z"), clean, None, 0,
              ("thresholds: sha256",),
              thresholds={"frozen_at": "2026-12-06T00:00:00Z",
                          "thresholds_updated_at": "2026-12-06T12:00:00Z",
                          "dsr": {"threshold": 0.95}},
              status_mutator=stamp_with())),
        # ... and a status stamped with a DIFFERENT thresholds revision is stale, whatever its clock says
        ("stamped status with a different thresholds sha exits 1",
         case(dict(BASE_STATUS, generated_at="2026-12-07T00:00:00Z",
                   thresholds_sha256="0" * 64, thresholds_revision="2026-12-06T12:00:00Z"), clean, None, 1,
              ("regenerate docs/action_status.json",),
              thresholds={"frozen_at": "2026-12-06T00:00:00Z",
                          "thresholds_updated_at": "2026-12-06T12:00:00Z",
                          "dsr": {"threshold": 0.95}})),
        # rule 2: a threshold file revised after the status passes (equal timestamps pass too)
        ("thresholds revised after the status exits 0",
         case(BASE_STATUS, clean, None, 0, (),
              thresholds={"frozen_at": "2026-12-05T00:00:00Z",
                          "thresholds_updated_at": "2026-12-07T00:00:00Z",
                          "dsr": {"threshold": 0.95}})),
        # rule 4: a declared design gate (no trades by design) is NOT_APPLICABLE, not a blocker --
        # but the artifact must record the basis and the row must still claim no closed trades.
        ("declared design gate rated NOT_APPLICABLE exits 0",
         case(BASE_STATUS, {"rows": [{"id": "S1", "status": "GATE", "n_closed_trades": 0}]},
              {"rows": {"S1": {"status": "NOT_APPLICABLE", "n_trades": 0,
                               "basis": "design gate: data_kind CONTROL, required_n 0"}}},
              0, ("declared design gate",))),
        # a bare NOT_APPLICABLE with no recorded basis is not an exemption
        ("NOT_APPLICABLE without a recorded basis exits 1",
         case(BASE_STATUS, {"rows": [{"id": "S1", "status": "GATE", "n_closed_trades": 0}]},
              {"rows": {"S1": {"status": "NOT_APPLICABLE", "n_trades": 0}}},
              1, ("not a declared design gate",))),
        # ... and neither is a row that claims closed trades
        ("NOT_APPLICABLE with claimed trades exits 1",
         case(BASE_STATUS, {"rows": [{"id": "S1", "status": "GATE", "n_closed_trades": 12}]},
              {"rows": {"S1": {"status": "NOT_APPLICABLE", "n_trades": 0,
                               "basis": "design gate: data_kind CONTROL, required_n 0"}}},
              1, ("not a declared design gate",))),
        # the exemption is GATE-only: a CANDIDATE cannot borrow it
        ("CANDIDATE rated NOT_APPLICABLE exits 1",
         case(BASE_STATUS, {"rows": [{"id": "S1", "status": "CANDIDATE", "n_closed_trades": 0}]},
              {"rows": {"S1": {"status": "NOT_APPLICABLE", "n_trades": 0,
                               "basis": "design gate: data_kind CONTROL, required_n 0"}}},
              1, ("not a declared design gate",))),
        # rule 2 in the real CI order: the status is rebuilt in place before the gate reads it
        ("rule 2 reads the committed status, not the CI-rebuilt copy", ci_timestamp_case()),
        # the thresholds identity is line-ending independent (CRLF checkout vs LF blob/CI)
        ("thresholds identity ignores CRLF in the working copy", crlf_case()),
        # trial-count provenance: PRESENCE and RECONCILIATION are different answers. The absurd
        # registry declares both counts and reconciles nothing -- it must not read as reconciled.
        ("absurd registry (1 enumerated / 999999 reported) is present but NOT reconciled",
         trial_count_case({"n_enumerated": 1, "trials_reported": 999999}, [10], True, False)),
        ("registry matching the committed snapshot is reconciled",
         trial_count_case({"n_enumerated": 3, "trials_reported": 30, "family_rounds": 3},
                          [10, 10, 10], True, True)),
        # matching trials alone is not a reconciliation: the pair count is the other half
        ("matching trials alone are NOT a reconciliation (family_rounds wrong)",
         trial_count_case({"n_enumerated": 3, "trials_reported": 30},
                          [10, 10, 10], True, False)),
        ("absent counts are neither present nor reconciled",
         trial_count_case({"n_enumerated": 0, "trials_reported": 0}, [0], False, False)),
        # the real thing holds on the committed tree, so the gate cannot start blocking on it
        ("committed registry reconciles against the committed snapshot",
         committed_reconcile_case()),
        # the counts reconciling is not the digest reconciling: it must name the committed blob
        ("committed registry's results_sha256 names the committed blob",
         committed_digest_case()),
    ]


if __name__ == "__main__":
    ok = True
    for name, (passed, text) in cases():
        print("%-48s %s" % (name, "PASS" if passed else "FAIL"))
        if not passed:
            for line in text.strip().splitlines()[-12:]:
                print("    " + line)
        ok = ok and passed
    sys.exit(0 if ok else 1)
