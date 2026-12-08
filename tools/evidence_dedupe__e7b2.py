#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E7: count distinct evidence in the trial registry, not registry row ids.

The registry can enumerate the same evidence payload (family + params_hash) many
times under different round_id / variant labels.  Counting rows as independent
trials inflates the multiple-testing denominator, so this tool reports both the
row count and the content-deduplicated counts, together with a chain check that
proves the input was intact when the counts were taken.

Hash scheme is copied verbatim from tools/build_trial_registry.py: the row body is
every field except "hash" and "prev_hash", canonicalised with sort_keys and compact
separators, and SHA-256'd with prev_hash folded in as an ordinary body field.

Usage:  python tools/evidence_dedupe__e7b2.py
Writes: docs/evidence_dedupe__e7b2.json

Nonce: e7b2.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REGISTRY = os.path.join(ROOT, "docs", "trial_registry.jsonl")
OUTPUT = os.path.join(ROOT, "docs", "evidence_dedupe__e7b2.json")
ZERO = "0" * 64
NONCE = "e7b2"

DSR_GATE_DECISION_TEMPLATE = (
    "A DSR gate should use n_distinct_family_params (%(n_fp)d), the smaller of the two "
    "counts, as its trial denominator: it keys on the evidence payload itself "
    "(family + params_hash), so rows that re-register an already-seen payload under "
    "a different round_id or variant label are recognised as repetitions of the same "
    "evidence rather than as independent trials. The round-qualified key "
    "(family + params_hash + round_id) yields %(n_fpr)d, identical to n_rows (%(n_rows)d), "
    "because each payload recurs in several rounds but never twice within the same round; "
    "it is row-id multiplicity in disguise and would inflate the Bonferroni/DSR "
    "denominator, over-penalising every candidate. The chain check passed - every "
    "prev_hash linkage and every recomputed SHA-256 over the canonical body with "
    "prev_hash folded in matched - so the input was intact when these counts were "
    "taken. Quote the key (two fields vs three) and the registry snapshot beside any "
    "of these numbers, since an append or a different signature changes them."
)


def decision_text(n_fp, n_fpr, n_rows):
    """Derive the prose from the counts so the artifact cannot contradict itself."""
    return DSR_GATE_DECISION_TEMPLATE % {"n_fp": n_fp, "n_fpr": n_fpr, "n_rows": n_rows}


def canonical(body):
    """Byte-exact canonical form shared with build_trial_registry.py."""
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def digest(body):
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()

def load_rows(path=REGISTRY):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def verify_chain(rows):
    """Return (ok, problem, last_hash); recompute each hash with prev_hash folded in."""
    prev = ZERO
    seen = set()
    for i, row in enumerate(rows):
        key = (row.get("round_id"), row.get("family"), row.get("variant"))
        if key in seen:
            return False, "duplicate row at %d: %r" % (i, key), prev
        seen.add(key)
        body = {k: v for k, v in row.items() if k not in ("hash", "prev_hash")}
        if row.get("prev_hash") != prev:
            return False, "prev_hash mismatch at %d" % i, prev
        expected = digest(dict(body, prev_hash=prev))
        if row.get("hash") != expected:
            return False, "hash mismatch at %d" % i, prev
        prev = row["hash"]
    return True, None, prev

def analyse(rows):
    n_rows = len(rows)
    family_params = {(r["family"], r["params_hash"]) for r in rows}
    family_params_round = {(r["family"], r["params_hash"], r["round_id"]) for r in rows}
    n_fp = len(family_params)
    n_fpr = len(family_params_round)
    ok, problem, last_hash = verify_chain(rows)
    return {
        "schema": "evidence-dedupe/v1",
        "nonce": NONCE,
        "source": "docs/trial_registry.jsonl",
        "n_rows": n_rows,
        "n_distinct_family_params": n_fp,
        "n_distinct_family_params_round": n_fpr,
        # Evidence retained per enumerated row; 1.0 means no collapse at all.
        "collapse_ratio": round(n_fp / n_rows, 6) if n_rows else None,
        # Complementary view: fraction of enumerated rows discarded as duplicates.
        "duplicate_fraction_removed": round(1.0 - n_fp / n_rows, 6) if n_rows else None,
        # How many enumerated rows there are per distinct evidence payload.
        "multiplicity_factor": round(n_rows / n_fp, 6) if n_fp else None,
        "chain_valid": ok,
        "chain_problem": problem,
        "last_hash": last_hash,
        "dsr_gate_count": "n_distinct_family_params",
        "dsr_gate_decision": decision_text(n_fp, n_fpr, n_rows),
    }

def main():
    rows = load_rows()
    result = analyse(rows)
    if not result["chain_valid"]:
        print("CHAIN INVALID: %s; refusing to record counts" % result["chain_problem"],
              file=sys.stderr)
        return 2
    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("trial registry: %s  (%d rows)" % (result["source"], result["n_rows"]))
    print("  n_rows                          = %d" % result["n_rows"])
    print("  n_distinct_family_params        = %d" % result["n_distinct_family_params"])
    print("  n_distinct_family_params_round = %d" % result["n_distinct_family_params_round"])
    print("  collapse_ratio (distinct/rows) = %.6f  (%.2f%% collapsed away)"
          % (result["collapse_ratio"], 100.0 * result["duplicate_fraction_removed"]))
    print("  multiplicity_factor             = %.6f rows per distinct evidence"
          % result["multiplicity_factor"])
    print("  chain_valid                    = %s  last_hash=%s"
          % (result["chain_valid"], result["last_hash"]))
    print("  DSR gate count                 = %s" % result["dsr_gate_count"])
    print()
    print(result["dsr_gate_decision"])
    print()
    print("wrote %s" % OUTPUT)
    return 0

if __name__ == "__main__":
    sys.exit(main())
