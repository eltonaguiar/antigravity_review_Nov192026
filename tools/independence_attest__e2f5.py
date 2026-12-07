#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Worker independence attestation for enhancement E2 (nonce e2f5).

An attestation fingerprints the EXACT BYTES of the files a reviewer read.  Two
"independent" reviews that consumed the same inputs then share an input_sha256
and are marked CORRELATED instead of being counted as corroboration.

    input_sha256 = sha256(b"".join(sorted(per_file_sha256_hex_digests)))

Sorting the per-file digests (rather than the paths) makes the aggregate
order-independent: the same set of file bytes gives the same digest however the
paths were listed.  The token is simply the first TOKEN_LEN hex chars, i.e. a
short human-readable prefix of input_sha256.

Public API:
    attest(paths)          -> {input_sha256, files:[{path,sha256,bytes}], token}
    compare(att_a, att_b)  -> INDEPENDENT | CORRELATED | OVERLAP
    corroboration_sentence(verdict) -> one-sentence citation ruling

CLI (writes an optional JSON report):
    python tools/independence_attest__e2f5.py \
        --left docs/cross_agent_findings.json \
        --right docs/side_sign_audit.json \
        --report docs/independence_attest__e2f5.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

NONCE = "e2f5"
TOKEN_LEN = 12
CHUNK_SIZE = 1 << 20

INDEPENDENT = "INDEPENDENT"
CORRELATED = "CORRELATED"
OVERLAP = "OVERLAP"
VERDICTS = (INDEPENDENT, CORRELATED, OVERLAP)


def _canonical(path):
    """Normalise to an absolute, comparison-safe path string."""
    return os.path.abspath(os.path.normpath(os.fspath(path)))


def _digest_file(path):
    """Return (sha256_hex, byte_count) for one file, read in chunks."""
    hasher = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:  # FileNotFoundError propagates
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
            size += len(chunk)
    return hasher.hexdigest(), size
def attest(paths):
    """Fingerprint the exact files in ``paths``.

    paths must be an iterable of file paths (a single string is rejected, to
    stop the classic bug of hashing one character/name at a time).  Duplicate
    paths are collapsed.  A missing file raises FileNotFoundError rather than
    producing a partial attestation.
    """
    if isinstance(paths, (str, bytes, os.PathLike)):
        raise TypeError("attest() expects an iterable of paths, not a single path")
    seen = set()
    files = []
    for raw in paths:
        path = _canonical(raw)
        if path in seen:
            continue
        seen.add(path)
        digest, size = _digest_file(path)
        files.append({"path": path, "sha256": digest, "bytes": size})
    files.sort(key=lambda row: row["path"])
    joined = b"".join(sorted(row["sha256"].encode("ascii") for row in files))
    input_sha256 = hashlib.sha256(joined).hexdigest()
    return {
        "input_sha256": input_sha256,
        "files": files,
        "token": input_sha256[:TOKEN_LEN],
    }


def compare(att_a, att_b):
    """Classify two attestations as INDEPENDENT, CORRELATED, or OVERLAP.

    Identical input_sha256 means byte-identical input sets even if the paths are
    spelled differently, so that is CORRELATED and takes precedence.  Otherwise
    any shared file path is an OVERLAP; with no shared path they are INDEPENDENT.
    """
    for att in (att_a, att_b):
        if not isinstance(att, dict) or "input_sha256" not in att or "files" not in att:
            raise ValueError("compare() needs attest() results with input_sha256 and files")
    if att_a["input_sha256"].lower() == att_b["input_sha256"].lower():
        return CORRELATED
    paths_a = {_canonical(row["path"]) for row in att_a["files"]}
    paths_b = {_canonical(row["path"]) for row in att_b["files"]}
    if paths_a & paths_b:
        return OVERLAP
    return INDEPENDENT


def corroboration_sentence(verdict):
    """Exactly one sentence ruling on whether the pair may be cited jointly."""
    if verdict == CORRELATED:
        return (
            "The two artifacts attest identical inputs (CORRELATED), so they may "
            "not be cited as corroborating evidence; they are one observation counted twice."
        )
    if verdict == OVERLAP:
        return (
            "The two artifacts share at least one input (OVERLAP), so they may not "
            "be cited as independent corroborating evidence."
        )
    if verdict == INDEPENDENT:
        return (
            "The two artifacts attest different inputs (INDEPENDENT), so on this "
            "file-attestation measure they may be cited as corroborating evidence."
        )
    raise ValueError("unknown verdict: %r (expected one of %r)" % (verdict, VERDICTS))


def build_report(left_paths, right_paths, left_name=None, right_name=None):
    """Attest two file sets and return a publishable comparison report."""
    att_a = attest(left_paths)
    att_b = attest(right_paths)
    verdict = compare(att_a, att_b)
    return {
        "schema": "independence-attest/v1",
        "nonce": NONCE,
        "method": (
            "input_sha256 = sha256 of the concatenated, lexicographically sorted "
            "per-file sha256 hex digests of the exact files read"
        ),
        "a": {"artifact": left_name, "attestation": att_a},
        "b": {"artifact": right_name, "attestation": att_b},
        "attestation_a": att_a,
        "attestation_b": att_b,
        "comparison": verdict,
        "citation_sentence": corroboration_sentence(verdict),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Attest two file sets and compare their independence."
    )
    parser.add_argument("--left", nargs="+", required=True, metavar="PATH",
                        help="files read by the first reviewer")
    parser.add_argument("--right", nargs="+", required=True, metavar="PATH",
                        help="files read by the second reviewer")
    parser.add_argument("--left-name", default=None, help="label for the first artifact")
    parser.add_argument("--right-name", default=None, help="label for the second artifact")
    parser.add_argument("--report", default=None, metavar="PATH",
                        help="write the full JSON report to this path")
    args = parser.parse_args(argv)
    try:
        report = build_report(args.left, args.right,
                              args.left_name, args.right_name)
    except FileNotFoundError as exc:
        print("missing input file: %s" % exc.filename, file=sys.stderr)
        return 2
    text = json.dumps(report, indent=2, sort_keys=False) + "\n"
    if args.report:
        with open(args.report, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print("wrote %s" % args.report)
    else:
        sys.stdout.write(text)
    print("comparison: %s" % report["comparison"])
    print("left  input_sha256: %s" % report["attestation_a"]["input_sha256"])
    print("right input_sha256: %s" % report["attestation_b"]["input_sha256"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
