#!/usr/bin/env python3
"""Acceptance cases for tools/gate_pbo_dsr.py -- the PBO<=0.05 AND DSR>=0.95 gate.

Each case builds a throwaway repo slice and runs the real CLI, so the test
exercises the same code path CI does. A gate whose tests only prove it prints
"fail" is not tested; the pass path here uses a synthetic CSCV artifact with a
real rank distribution and a matching matrix hash.

    python tests/test_gate_pbo_dsr.py     # prints PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GATE = os.path.join(ROOT, "tools", "gate_pbo_dsr.py")

S1 = "S1"
S2 = "S2"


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


def pbo_artifact(d, s1_ranks, s2_ranks, pbo=None, split_override=None):
    """A structurally valid CSCV artifact; pbo is recomputed unless overridden."""
    mpath = os.path.join(d, "docs", "trial_return_matrix.csv")
    sha = matrix(mpath)
    n = len(s1_ranks)
    splits = []
    for i in range(n):
        ranks = {S1: s1_ranks[i], S2: s2_ranks[i]}
        if split_override:
            ranks = split_override(i, ranks)
        splits.append({"ranks_oos": ranks})
    selected = [S1] * n
    if pbo is None:
        pbo = sum(1 for r in s1_ranks if r < 0.5) / float(n)
    art = {
        "schema": "pbo-cscv/v1",
        "method": "CSCV (Bailey/Lopez de Prado), S=8 combinatorial splits",
        "generated_at": "2026-12-07T00:00:00Z",
        "threshold": 0.05,
        "n_splits": n,
        "config_ids": [S1, S2],
        "selected_by_split": selected,
        "pbo": pbo,
        "matrix": {"path": "docs/trial_return_matrix.csv", "sha256": sha,
                   "rows": 60, "cols": 2},
        "splits": splits,
    }
    return write(os.path.join(d, "docs", "pbo_cscv.json"), art)


def dsr_doc(s1=(0.99, 0.98), s2=(0.10, 0.05)):
    return {"rows": [
        {"strategy_id": S1, "dsr_at_each_N": {"110": s1[0], "296": s1[1]}},
        {"strategy_id": S2, "dsr_at_each_N": {"110": s2[0], "296": s2[1]}},
    ]}


def basis_doc(s1_row=(0.99, 0.98), s1_cross=(0.99, 0.98)):
    """A dsr doc that publishes BOTH tables and declares which one gates.

    docs/dsr_sensitivity.json carries a cross-sectional sensitivity table (`rows`) beside the
    row-variance table that mirrors the hub's evidence.dsr (`rows_row_basis`), and
    gate_basis.field names the one the promotion gate must read.
    """
    return {
        "gate_basis": {"construction": "row-variance", "field": "rows_row_basis",
                       "trial_counts": [110, 296]},
        "rows": [{"strategy_id": S1, "dsr_at_each_N": {"110": s1_cross[0], "296": s1_cross[1]}}],
        "rows_row_basis": [{"strategy_id": S1,
                            "dsr_at_each_N": {"110": s1_row[0], "296": s1_row[1]}}],
    }


def strategise(d, rows, hub_rows=None):
    write(os.path.join(d, "docs", "strategies.json"),
          {"protocol": "strategy-summary/v1", "rows": rows,
           "counts": {}})
    write(os.path.join(d, "docs", "strategies_hub.json"),
          {"protocol": "strategy-record/v1",
           "strategies": rows if hub_rows is None else hub_rows, "status_counts": {}})


def run(d, *extra):
    cmd = [sys.executable, GATE,
           "--strategies", os.path.join(d, "docs", "strategies.json"),
           "--hub", os.path.join(d, "docs", "strategies_hub.json"),
           "--dsr", os.path.join(d, "docs", "dsr_sensitivity.json"),
           "--pbo", os.path.join(d, "docs", "pbo_cscv.json"),
           "--report", os.path.join(d, "docs", "status_gate_report.json")] + list(extra)
    return subprocess.run(cmd, capture_output=True, text=True)


GOOD_S1 = [0.62, 0.71, 0.55, 0.83, 0.68, 0.74, 0.59, 0.90]
GOOD_S2 = [0.31, 0.44, 0.22, 0.39, 0.28, 0.35, 0.41, 0.25]


def case(name, body):
    with tempfile.TemporaryDirectory() as d:
        write(os.path.join(d, "docs", "dsr_sensitivity.json"), dsr_doc())
        return name, body(d)


def cases():
    out = []

    def no_claims(d):
        strategise(d, [{"id": S2, "status": "ELIMINATED"}])
        r = run(d)
        return r.returncode == 0 and json.load(open(os.path.join(d, "docs", "status_gate_report.json")))["result"] == "PASS"
    out.append(case("no claims -> PASS (exit 0)", no_claims))

    def candidate_without_pbo(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        r = run(d)
        return r.returncode == 1
    out.append(case("CANDIDATE + DSR pass but NO PBO artifact -> BLOCKED",
                    candidate_without_pbo))

    def candidate_with_both(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        r = run(d)
        rep = json.load(open(os.path.join(d, "docs", "status_gate_report.json")))
        return r.returncode == 0 and rep["result"] == "PASS" and rep["claims_checked"] == 1
    out.append(case("CANDIDATE + DSR pass + valid PBO pass -> PASS", candidate_with_both))

    def candidate_bad_row_pbo(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        # S1 ranks below the OOS median in 2 of 8 splits -> row PBO 0.25 > 0.05.
        pbo_artifact(d, [0.4, 0.3, 0.7, 0.8, 0.6, 0.55, 0.9, 0.75], GOOD_S2)
        r = run(d)
        return r.returncode == 1
    out.append(case("CANDIDATE + PBO row 0.25 > 0.05 -> BLOCKED", candidate_bad_row_pbo))

    def candidate_bad_dsr(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        write(os.path.join(d, "docs", "dsr_sensitivity.json"),
              dsr_doc(s1=(0.96, 0.94)))  # clears N=110, fails N=296
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        r = run(d)
        return r.returncode == 1
    out.append(case("CANDIDATE + DSR 0.94 at N=296 -> BLOCKED", candidate_bad_dsr))

    def degenerate_pbo(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        # The documented failure: a 0/1 verdict with no rank information.
        pbo_artifact(d, GOOD_S1, GOOD_S2, pbo=0.0,
                     split_override=lambda i, ranks: {S1: 1.0, S2: 0.0})
        r = run(d)
        rep = json.load(open(os.path.join(d, "docs", "status_gate_report.json")))
        return r.returncode == 1 and not rep["inputs"]["pbo"]["valid"]
    out.append(case("binary/degenerate PBO artifact -> failed validation", degenerate_pbo))

    def hash_mismatch(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        art_path = os.path.join(d, "docs", "pbo_cscv.json")
        art = json.load(open(art_path))
        art["matrix"]["sha256"] = "0" * 64
        write(art_path, art)
        r = run(d)
        return r.returncode == 1
    out.append(case("matrix hash mismatch -> failed validation", hash_mismatch))

    def claimed_only_in_hub(d):
        strategise(d, [{"id": S1, "status": "OBSERVE"}], hub_rows=[{"id": S1, "status": "PROVEN"}])
        r = run(d)
        rep = json.load(open(os.path.join(d, "docs", "status_gate_report.json")))
        return r.returncode == 1 and rep["violations"][0]["sources"] == ["strategies_hub.json"]
    out.append(case("claim in hub only is still caught", claimed_only_in_hub))

    def repair_demotes(d):
        strategise(d, [{"id": S1, "status": "CANDIDATE"}, {"id": S2, "status": "CANDIDATE"}])
        r = run(d, "--repair")
        strat = json.load(open(os.path.join(d, "docs", "strategies.json")))
        hub = json.load(open(os.path.join(d, "docs", "strategies_hub.json")))
        s1 = [x for x in strat["rows"] if x["id"] == S1][0]
        ok = (r.returncode == 0
              and s1["status"] == "OBSERVE"
              and s1["status_before_gate"] == "CANDIDATE"
              and s1["gate_policy"] == "pbo<=0.05 && dsr>=0.95"
              and strat["counts"].get("CANDIDATE", 0) == 0
              and hub["status_counts"].get("CANDIDATE", 0) == 0)
        rep = json.load(open(os.path.join(d, "docs", "status_gate_report.json")))
        return ok and rep["result"] == "PASS" and set(rep["repaired_ids"]) == {S1, S2}
    out.append(case("--repair demotes to OBSERVE and re-verifies PASS", repair_demotes))

    # --- basis selection: the gate must read the artifact's DECLARED gate table --------------
    # docs/dsr_sensitivity.json publishes two DSR bases (cross-sectional sensitivity, and the
    # row-variance table that mirrors the hub's evidence.dsr). Judging a hub row at a dispersion
    # the hub does not publish is how the review gate rejected 60 of 61 hub CANDIDATEs on
    # 2026-12-07, so the selection itself is pinned here.

    def declared_basis_is_used(d):
        write(os.path.join(d, "docs", "dsr_sensitivity.json"),
              basis_doc(s1_row=(0.99, 0.98), s1_cross=(0.10, 0.10)))
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        r = run(d)
        return r.returncode == 0
    out.append(case("gate reads gate_basis.field, not the cross-sectional table", declared_basis_is_used))

    def declared_basis_can_fail(d):
        write(os.path.join(d, "docs", "dsr_sensitivity.json"),
              basis_doc(s1_row=(0.99, 0.94), s1_cross=(0.99, 0.99)))
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        r = run(d)
        return r.returncode == 1
    out.append(case("a failing gate table is not rescued by a passing sensitivity table", declared_basis_can_fail))

    def declared_basis_missing_fails_closed(d):
        doc = basis_doc()
        doc.pop("rows_row_basis")          # declared, but absent
        write(os.path.join(d, "docs", "dsr_sensitivity.json"), doc)
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        r = run(d)
        return r.returncode == 1
    out.append(case("declared gate basis missing -> BLOCKED, no silent fallback",
                    declared_basis_missing_fails_closed))

    def legacy_doc_still_read(d):
        write(os.path.join(d, "docs", "dsr_sensitivity.json"),
              {"rows": [{"strategy_id": S1, "dsr_at_each_N": {"110": 0.99, "296": 0.98}}]})
        strategise(d, [{"id": S1, "status": "CANDIDATE"}])
        pbo_artifact(d, GOOD_S1, GOOD_S2)
        r = run(d)
        return r.returncode == 0
    out.append(case("a docs with no gate_basis declared still reads its rows[] (legacy)", legacy_doc_still_read))

    return out


if __name__ == "__main__":
    ok = True
    for name, passed in cases():
        print("%-58s %s" % (name, "PASS" if passed else "FAIL"))
        ok = ok and passed
    sys.exit(0 if ok else 1)
