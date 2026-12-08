#!/usr/bin/env python3
"""The registry summary's results_sha256 must name bytes every clone can reproduce.

2026-12-08: docs/trial_registry_summary.json recorded f934f2c7... because
tools/build_trial_registry.py hashed the WORKING copy -- CRLF on a Windows host -- while the
committed blob is LF (7211dfdb...). Nothing compared the recorded digest to the committed bytes,
so the counts reconciled and the attribution field stayed wrong: a Linux checkout (CI) computed
the other digest for the same, unchanged snapshot. The builder now takes the digest from the git
blob, and check_T5 compares the recorded value to it.

These cases pin the fix: the committed summary matches the committed blob, a CRLF working copy
cannot move the digest, a one-byte mutation must, and the verifier fails closed once a mutated
snapshot is committed while the summary still cites the old bytes.
"""
from __future__ import annotations
import hashlib, importlib.util, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SNAP_REL = os.path.join("data", "edge_rounds", "results.jsonl")
SUMMARY = os.path.join(ROOT, "docs", "trial_registry_summary.json")


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(*args, cwd, check=False):
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, timeout=120)
    if check and r.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")[:300]))
    return r


def head_blob(repo, rel=SNAP_REL):
    r = git("cat-file", "blob", "HEAD:" + rel.replace(os.sep, "/"), cwd=repo)
    return r.stdout if r.returncode == 0 else None


def fixture(tmp):
    """A throwaway repo carrying the real attribute: -text, so the blob is the file's own bytes."""
    os.makedirs(os.path.join(tmp, "data", "edge_rounds"))
    with open(os.path.join(tmp, ".gitattributes"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("data/edge_rounds/results.jsonl -text\n")
    path = os.path.join(tmp, SNAP_REL)
    with open(path, "wb") as fh:
        fh.write(b'{"round_id":"r1","family":"f","trials_total":10}\n')
    git("init", "-q", cwd=tmp)
    git("add", "-A", cwd=tmp)
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "snapshot", cwd=tmp, check=True)
    return path


def main():
    cases = []
    builder = load("build_trial_registry", os.path.join("tools", "build_trial_registry.py"))
    tr = load("trial_registry_reconcile", os.path.join("tools", "trial_registry_reconcile.py"))

    # 1. The acceptance criterion: the committed summary names the committed blob.
    summary = json.load(open(SUMMARY, encoding="utf-8"))
    committed = head_blob(ROOT)
    recorded = (summary.get("inputs") or {}).get("results_sha256")
    if committed is None:
        cases.append(("git names the committed snapshot", False,
                      "git cat-file HEAD:%s failed" % SNAP_REL))
    else:
        got = hashlib.sha256(committed).hexdigest()
        cases.append(("summary digest equals sha256(committed blob)", recorded == got,
                      "summary=%s blob=%s" % (recorded, got)))
    digest_ok, digest_why = tr.digest_matches(summary, ROOT, os.path.join(ROOT, SNAP_REL))
    cases.append(("digest_matches verifies the committed summary", digest_ok, digest_why))

    with tempfile.TemporaryDirectory() as tmp:
        path = fixture(tmp)
        head = head_blob(tmp)
        digest, basis = builder.snapshot_sha256(path, tmp)
        cases.append(("builder takes the digest from the blob on a clean checkout",
                      digest == hashlib.sha256(head).hexdigest() and basis.startswith("git blob"),
                      "%s (%s)" % (digest[:16], basis)))
        # A Windows-style CRLF working copy must not move the digest ...
        with open(path, "wb") as fh:
            fh.write(head.replace(b"\n", b"\r\n"))
        crlf_digest, crlf_basis = builder.snapshot_sha256(path, tmp)
        cases.append(("a CRLF working copy cannot move the digest", crlf_digest == digest,
                      "%s (%s)" % (crlf_digest[:16], crlf_basis)))
        # ... and the builder leaves the file LF-normalised, so the commit matches the digest.
        cases.append(("the builder rewrites the working copy to LF",
                      open(path, "rb").read() == head, "bytes equal the blob"))
        # A one-byte mutation must change the digest and break the old attribution.
        mutated = bytearray(open(path, "rb").read())
        mutated[10] ^= 0x01
        with open(path, "wb") as fh:
            fh.write(bytes(mutated))
        mut_digest, mut_basis = builder.snapshot_sha256(path, tmp)
        cases.append(("a one-byte mutation changes the digest",
                      mut_digest != digest and mut_digest != hashlib.sha256(head).hexdigest(),
                      "%s (%s)" % (mut_digest[:16], mut_basis)))
        git("add", "-A", cwd=tmp)
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "mutate", cwd=tmp, check=True)
        committed_mut = head_blob(tmp)
        cases.append(("the mutation is committed", committed_mut is not None
                      and hashlib.sha256(committed_mut).hexdigest() == mut_digest,
                      "%s" % (mut_digest[:16],)))
        stale_ok, stale_why = tr.digest_matches({"inputs": {"results_sha256": digest}}, tmp, path)
        cases.append(("the verifier rejects a summary citing the pre-mutation blob",
                      not stale_ok, stale_why))
        fresh_ok, fresh_why = tr.digest_matches({"inputs": {"results_sha256": mut_digest}}, tmp, path)
        cases.append(("the verifier accepts a summary regenerated for the mutation",
                      fresh_ok, fresh_why))
        cases.append(("the verifier rejects a summary with no digest",
                      not tr.digest_matches({}, tmp, path)[0], "absent digest is not verified"))

    ok = True
    for name, passed, text in cases:
        print("%-62s %s" % (name, "PASS" if passed else "FAIL"))
        if not passed:
            print("    " + str(text).strip()[:400])
        ok = ok and bool(passed)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
