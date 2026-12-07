#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acceptance tests for tools/independence_attest__e2f5.py (E2).

Covers all three comparison verdicts (INDEPENDENT, CORRELATED, OVERLAP) and
the missing-file error, plus attestation shape and order independence.

Run:  python tests/test_independence_attest__e2f5.py
Prints one PASS/FAIL line per case and exits 1 if any case fails.
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")

sys.path.insert(0, TOOLS)
from independence_attest__e2f5 import (  # noqa: E402
    attest, compare, corroboration_sentence, build_report,
    INDEPENDENT, CORRELATED, OVERLAP, TOKEN_LEN,
)

RESULTS = []


def record(name, passed):
    RESULTS.append((name, passed))
    print("%-64s %s" % (name, "PASS" if passed else "FAIL"))


def make_file(folder, name, payload):
    path = os.path.join(folder, name)
    with open(path, "wb") as handle:
        handle.write(payload)
    return path


def expected_input_hash(hex_digests):
    joined = b"".join(sorted(h.encode("ascii") for h in hex_digests))
    return hashlib.sha256(joined).hexdigest()


def case_independent():
    with tempfile.TemporaryDirectory() as folder:
        fa = make_file(folder, "review_a.bin", b"review A payload")
        fb = make_file(folder, "review_b.bin", b"review B payload")
        aa, ab = attest([fa]), attest([fb])
        ha = hashlib.sha256(b"review A payload").hexdigest()
        hb = hashlib.sha256(b"review B payload").hexdigest()
        record("distinct files: shape keys exact",
               set(aa) == {"input_sha256", "files", "token"})
        record("distinct files: per-file sha256/bytes correct",
               aa["files"] == [{"path": os.path.abspath(fa),
                                "sha256": ha, "bytes": len(b"review A payload")}])
        record("distinct files: input_sha256 = sha256(sorted per-file hashes)",
               aa["input_sha256"] == expected_input_hash([ha])
               and ab["input_sha256"] == expected_input_hash([hb])
               and aa["input_sha256"] != ab["input_sha256"])
        record("distinct files: token is a short prefix of input_sha256",
               aa["token"] == aa["input_sha256"][:TOKEN_LEN]
               and len(aa["token"]) == TOKEN_LEN)
        record("distinct files: compare -> INDEPENDENT (both orders)",
               compare(aa, ab) == INDEPENDENT
               and compare(ab, aa) == INDEPENDENT)


def case_correlated():
    with tempfile.TemporaryDirectory() as folder:
        fa = make_file(folder, "copy_a.bin", b"the same exact bytes")
        fb = make_file(folder, "copy_b.bin", b"the same exact bytes")
        aa, ab = attest([fa]), attest([fb])
        record("same bytes, different paths: identical input_sha256",
               aa["input_sha256"] == ab["input_sha256"])
        record("same bytes, different paths: compare -> CORRELATED",
               compare(aa, ab) == CORRELATED
               and compare(ab, aa) == CORRELATED)
        record("same path attested twice: CORRELATED",
               compare(aa, attest([fa])) == CORRELATED)
        record("duplicate paths collapse in files list",
               attest([fa, fa, os.path.abspath(fa)])["files"] == aa["files"])
        record("path order does not change input_sha256",
               attest([fa, fb]) == attest([fb, fa]))


def case_overlap():
    with tempfile.TemporaryDirectory() as folder:
        shared = make_file(folder, "shared.bin", b"shared input")
        only_a = make_file(folder, "only_a.bin", b"only A")
        only_b = make_file(folder, "only_b.bin", b"only B")
        aa = attest([shared, only_a])
        ab = attest([shared, only_b])
        record("partial file-set sharing: OVERLAP (both orders)",
               compare(aa, ab) == OVERLAP
               and compare(ab, aa) == OVERLAP)
        record("OVERLAP has different input_sha256 but one shared path",
               aa["input_sha256"] != ab["input_sha256"]
               and {r["path"] for r in aa["files"]}
               & {r["path"] for r in ab["files"]}
               == {os.path.abspath(shared)})
        record("subset is OVERLAP, not CORRELATED",
               compare(aa, attest([shared])) == OVERLAP)


def case_missing_file():
    with tempfile.TemporaryDirectory() as folder:
        good = make_file(folder, "good.bin", b"present")
        missing = os.path.join(folder, "absent.bin")
        raised = False
        filename = None
        try:
            attest([good, missing])
        except FileNotFoundError as exc:
            raised, filename = True, exc.filename
        record("missing file: FileNotFoundError raised", raised)
        record("missing file: error names the absent path",
               filename == os.path.abspath(missing))
        raised_alone = False
        try:
            attest([missing])
        except FileNotFoundError:
            raised_alone = True
        record("missing file alone: no partial attestation", raised_alone)


def case_sentences_and_report():
    for verdict in (INDEPENDENT, CORRELATED, OVERLAP):
        sentence = corroboration_sentence(verdict)
        record("%s: single-sentence ruling" % verdict,
               sentence.endswith(".") and sentence.count(".") == 1
               and ("may be cited" in sentence or "may not be cited" in sentence))
    bad = False
    try:
        compare({"input_sha256": "x"}, {"input_sha256": "x", "files": []})
    except ValueError:
        bad = True
    record("malformed attestation rejected by compare", bad)
    with tempfile.TemporaryDirectory() as folder:
        fa = make_file(folder, "ra.bin", b"A")
        fb = make_file(folder, "rb.bin", b"B")
        report = build_report([fa], [fb], "A", "B")
        record("build_report carries both attestations and the comparison",
               report["attestation_a"] == attest([fa])
               and report["attestation_b"] == attest([fb])
               and report["comparison"] == INDEPENDENT
               and report["citation_sentence"] == corroboration_sentence(INDEPENDENT))


def main():
    case_independent()
    case_correlated()
    case_overlap()
    case_missing_file()
    case_sentences_and_report()
    failed = [name for name, ok in RESULTS if not ok]
    print()
    print("TOTAL %d  PASS %d  FAIL %d"
          % (len(RESULTS), len(RESULTS) - len(failed), len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
