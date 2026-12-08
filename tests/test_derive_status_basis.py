#!/usr/bin/env python3
"""Acceptance cases for tools/derive_status.py -- label derivation must use the GATE's basis.

The published artifact had drifted from the gate that shares its policy: docs/status_derivation.json
reported "1 survives, 17 demoted, 13 ELIMINATED (best DSR < 0.5)" for the same 18 rows that
docs/status_gate_report.json passed 18/18, because derive_status read the cross-sectional
sensitivity table while tools/pbo_dsr_policy.py judges the table docs/dsr_sensitivity.json
DECLARES (rows_row_basis). It also granted PROVEN from the registry-wide runnable count, which
named no hub row at all.

Each case builds a throwaway repo slice with a copy of the real tools and runs the real CLI, so the
test exercises the code path CI does. Set DERIVE_STATUS_SRC to run the same cases against another
copy of the tool (the pre-fix version is `git show <sha>:tools/derive_status.py`) -- that is how the
both-ways proof is reproduced.

    python tests/test_derive_status_basis.py     # exit 1 on any failed case
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.environ.get("DERIVE_STATUS_SRC") or os.path.join(ROOT, "tools", "derive_status.py")
POLICY = os.path.join(ROOT, "tools", "pbo_dsr_policy.py")

S1 = "S1"


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
    return path


def matrix(path, rows=60, cols=2):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [",".join(["r%d" % r] + ["%.6f" % (0.001 * ((r * (c + 3)) % 7)) for c in range(cols)])
             for r in range(rows)]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def pbo_artifact(d, s1_ranks, s2_ranks):
    mpath = os.path.join(d, "docs", "trial_return_matrix.csv")
    sha = matrix(mpath)
    n = len(s1_ranks)
    splits = [{"ranks_oos": {"S1": s1_ranks[i], "S2": s2_ranks[i]}} for i in range(n)]
    art = {"schema": "pbo-cscv/v1",
           "method": "CSCV (Bailey/Lopez de Prado), S=8 combinatorial splits",
           "generated_at": "2026-12-08T00:00:00Z", "threshold": 0.05, "n_splits": n,
           "config_ids": ["S1", "S2"], "selected_by_split": ["S1"] * n,
           "pbo": sum(1 for r in s1_ranks if r < 0.5) / float(n),
           "matrix": {"path": "docs/trial_return_matrix.csv", "sha256": sha, "rows": 60, "cols": 2},
           "splits": splits}
    return write(os.path.join(d, "docs", "pbo_cscv.json"), art)


GOOD_S1 = [0.62, 0.71, 0.55, 0.83, 0.68, 0.74, 0.59, 0.90]
GOOD_S2 = [0.31, 0.44, 0.22, 0.39, 0.28, 0.35, 0.41, 0.25]


def slice_repo(d, *, row_dsr, cross_dsr=(0.01, 0.00), n_over=250, n_total=300,
               status="CANDIDATE", fwd_tests=None, runnable=8):
    """A temp tree: the real tools plus the fixtures derive_status reads."""
    os.makedirs(os.path.join(d, "tools"), exist_ok=True)
    shutil.copy(SRC, os.path.join(d, "tools", "derive_status.py"))
    shutil.copy(POLICY, os.path.join(d, "tools", "pbo_dsr_policy.py"))
    write(os.path.join(d, "docs", "dsr_sensitivity.json"), {
        "gate_basis": {"construction": "row-variance", "field": "rows_row_basis",
                       "trial_counts": [110, 296]},
        "rows": [{"strategy_id": S1, "dsr_at_each_N": {"46": max(cross_dsr),
                                                       "110": cross_dsr[0], "296": cross_dsr[1]}}],
        "rows_row_basis": [{"strategy_id": S1,
                            "dsr_at_each_N": {"46": max(row_dsr), "110": row_dsr[0],
                                              "296": row_dsr[1]}}],
    })
    write(os.path.join(d, "docs", "strategies.json"), {"rows": [{"id": S1, "status": status}]})
    write(os.path.join(d, "docs", "nonoverlap.json"),
          {"rows": [{"strategy_id": S1, "n_nonoverlap": n_over, "n_total": n_total}]})
    write(os.path.join(d, "docs", "universe_reconciliation.json"), {"flagged_trades": []})
    write(os.path.join(d, "docs", "prereg_forward_audit.json"),
          {"summary": {"tests": runnable, "runnable": runnable, "blocked": 0}, "rows": []})
    write(os.path.join(d, "docs", "forward_progress.json"),
          {"tests": fwd_tests if fwd_tests is not None else
           [{"id": "T%d" % i, "strategy_id": None, "progress": {"n": 0}} for i in range(runnable)]})
    pbo_artifact(d, GOOD_S1, GOOD_S2)
    return d


def run(d, *args):
    return subprocess.run([sys.executable, os.path.join(d, "tools", "derive_status.py")] + list(args),
                          capture_output=True, text=True)


def artifact(d):
    return json.load(open(os.path.join(d, "docs", "status_derivation.json"), encoding="utf-8"))


def row(d):
    return artifact(d)["rows"][0]


def cases():
    out = []

    def basis_decides(d):
        """Gate basis passes (0.99/0.98) while the sensitivity table says 0.01/0.00."""
        slice_repo(d, row_dsr=(0.99, 0.98), cross_dsr=(0.01, 0.00))
        r = run(d)
        a = artifact(d)
        ok = (r.returncode == 0 and row(d)["label_derived"] == "CANDIDATE"
              and row(d)["dsr_best"] >= 0.95
              and str(a["inputs"].get("dsr_basis", "")).startswith("rows_row_basis"))
        return ok, "derived=%s dsr_best=%s basis=%r" % (
            row(d)["label_derived"], row(d)["dsr_best"], a["inputs"].get("dsr_basis"))
    out.append(("gate-basis DSR decides the label (not rows[])", basis_decides))

    def thin_sample(d):
        """A gate-passing row below the 200-trade floor is ACCUMULATING, never ELIMINATED."""
        slice_repo(d, row_dsr=(0.99, 0.98), n_over=50)
        r = run(d)
        ok = (r.returncode == 0 and row(d)["label_derived"] == "ACCUMULATING"
              and "sample floor" in row(d)["reason"])
        return ok, "derived=%s reason=%r" % (row(d)["label_derived"], row(d)["reason"][:70])
    out.append(("thin sample is ACCUMULATING, not ELIMINATED", thin_sample))

    def proven_needs_row_link(d):
        """8 runnable registry tests that name no row cannot make a row PROVEN."""
        slice_repo(d, row_dsr=(0.99, 0.98), runnable=8)
        run(d)
        ok = row(d)["label_derived"] == "CANDIDATE" and row(d)["forward_n_closed"] == 0
        return ok, "derived=%s forward_n_closed=%s" % (row(d)["label_derived"],
                                                       row(d)["forward_n_closed"])
    out.append(("PROVEN is refused when no forward test names the row", proven_needs_row_link))

    def proven_with_link(d):
        """A registry test that names the row AND has closed trades does make it PROVEN."""
        slice_repo(d, row_dsr=(0.99, 0.98), runnable=1,
                   fwd_tests=[{"id": "T-ROW", "strategy_id": S1, "progress": {"n": 5}}])
        run(d)
        ok = row(d)["label_derived"] == "PROVEN" and row(d)["forward_linked"] is True
        return ok, "derived=%s linked=%s" % (row(d)["label_derived"], row(d)["forward_linked"])
    out.append(("PROVEN is granted when a forward test names the row", proven_with_link))

    def summary_arithmetic(d):
        """advertised / surviving / demoted must be arithmetic on the rows."""
        slice_repo(d, row_dsr=(0.99, 0.98))
        run(d)
        a = artifact(d)
        s = a["summary"]
        adv = sum(1 for r in a["rows"] if r["label_current"] in {"CANDIDATE", "PROVEN", "FORWARD"})
        surv = sum(1 for r in a["rows"] if r["label_current"] in {"CANDIDATE", "PROVEN", "FORWARD"}
                   and r["label_derived"] in {"CANDIDATE", "PROVEN", "FORWARD"})
        ok = (s["advertised_live"] == adv and s["surviving_derivation"] == surv
              and s["demoted"] == adv - surv)
        return ok, "summary=%r rows adv=%d surv=%d" % (
            {k: s[k] for k in ("advertised_live", "surviving_derivation", "demoted")}, adv, surv)
    out.append(("summary counts are arithmetic on the rows", summary_arithmetic))

    def check_mode(d):
        """--check passes on a fresh artifact and fails once a label is tampered with."""
        slice_repo(d, row_dsr=(0.99, 0.98))
        run(d)
        fresh = run(d, "--check")
        p = os.path.join(d, "docs", "status_derivation.json")
        a = json.load(open(p, encoding="utf-8"))
        a["rows"][0]["label_derived"] = "ELIMINATED"
        json.dump(a, open(p, "w", encoding="utf-8"), indent=1)
        stale = run(d, "--check")
        ok = fresh.returncode == 0 and stale.returncode == 1
        return ok, "fresh rc=%d stale rc=%d" % (fresh.returncode, stale.returncode)
    out.append(("--check passes fresh and fails a stale artifact", check_mode))

    return out


def main():
    fails = 0
    for name, fn in cases():
        with tempfile.TemporaryDirectory() as d:
            try:
                ok, detail = fn(d)
            except Exception as exc:            # a crash is a failed case, never a skip
                ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        print("%-58s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
        fails += 0 if ok else 1
    print("\n%d cases, %d failed" % (len(cases()), fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
