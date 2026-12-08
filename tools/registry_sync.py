#!/usr/bin/env python3
"""Compare the forward-registry mirror against the FTE source of record.

`docs/kyt_preregistrations.json` is a MIRROR. The source of record is the FTE
repo's `docs/strategy_hub/kyt_preregistrations.json`. Three defects made the old
check agree with itself instead of with the record:

1. It hashed raw bytes. A Windows checkout holds the file with CRLF while the
   blob in git (and the FTE copy published to GitHub) is LF, so the same
   registry produced two different sha256 values and the check could call an
   identical file "drifted" - or, worse, a recorded sha that both sides echoed
   was never re-read at all.
2. It read a hardcoded path to a local FTE clone. A stale checkout, or an
   unrelated lineage, silently becomes the thing the mirror is measured
   against, and CI (which has no such path) got `None` instead of a check.
3. Nothing failed. `registry_in_sync` was a field in an artifact, not a gate.

This module fixes the direction: it reads the source of record every run (the
published FTE file at a resolved commit, or an explicit path for offline use),
hashes line-ending-normalised content, reports the per-field drift by test id,
and pins the KYT-05/KYT-05R re-registration provenance so a mirror rebuilt from
a stale copy cannot quietly drop it.

    python tools/registry_sync.py --check      # exit 1 on drift or lost provenance
    python tools/registry_sync.py --sync       # rewrite the mirror from the source
    python tools/registry_sync.py --json PATH  # write the comparison evidence

`--sync` refuses a source that fails the KYT-05/KYT-05R re-registration invariants
even when the mirror already equals it: nothing to write is not the same as safe
to accept, and the repairer may not certify a record the gate would call broken.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MIRROR = os.path.join(ROOT, "docs", "kyt_preregistrations.json")

FTE_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
FTE_PATH = "docs/strategy_hub/kyt_preregistrations.json"
FTE_REF = "main"
FTE_RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"
FTE_COMMIT_API = "https://api.github.com/repos/{repo}/commits/{ref}"

#: The re-registration that replaced the void KYT-05. Named here so a sync that
#: loses either side's provenance fails instead of publishing a quieter retry.
REREG_ID = "KYT-05R"
VOID_ID = "KYT-05"

#: Phrases that place a retired filing OUTSIDE its family's multiple-comparison
#: denominator. The arithmetic in this module keeps it IN; a sentence that says
#: otherwise publishes two answers to the same question, and the reader believes
#: the prose. Matched on the retired entry and on the correction that superseded it.
DENOMINATOR_EXCLUSION = re.compile(
    r"not\s+counted|does\s+not\s+count|excluded\s+from\s+the\s+"
    r"(?:trial\s+|bonferroni\s+|multiple[- ]comparison\s+)?denominator"
    r"|not\s+a\s+separate\s+trial|not\s+in\s+the\s+denominator",
    re.IGNORECASE)


class SourceUnavailable(RuntimeError):
    """The source of record could not be read. Never treated as 'in sync'."""


# --------------------------------------------------------------------------
# content identity
# --------------------------------------------------------------------------
def normalize_bytes(raw):
    """Return the bytes with CRLF folded to LF.

    Identity of a registry is its content, not the checkout's line endings.
    The same file is LF in git (and on GitHub) and CRLF in a Windows worktree;
    hashing raw bytes made the two look like different registries, which is one
    way the old check could disagree with itself.
    """
    return raw.replace(b"\r\n", b"\n")


def content_sha(raw):
    return hashlib.sha256(normalize_bytes(raw)).hexdigest()


def raw_sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load_bytes(raw):
    return json.loads(raw.decode("utf-8-sig"))


# --------------------------------------------------------------------------
# the source of record
# --------------------------------------------------------------------------
def _http_get(url, timeout, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "hermes-registry-sync",
                                               **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        return fh.read()


def fetch_published(ref=FTE_REF, timeout=45):
    """Read the FTE registry as published, and the commit it came from.

    The content is fetched from raw.githubusercontent (no token needed, no
    repo-scoped credential in CI) and the commit id is looked up best-effort so
    the artifact can name exactly which FTE commit was compared.
    """
    # Resolve the commit FIRST, then read the file at that commit: fetching `main`
    # and looking the commit up afterwards can label bytes from a newer tree with
    # an older commit id. A rate-limited lookup degrades to reading the ref and
    # recording commit=None - the content sha is the gate, the commit is provenance.
    commit = None
    try:
        headers = {"Accept": "application/vnd.github+json"}
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if token:
            headers["Authorization"] = "Bearer " + token
        meta = json.loads(_http_get(FTE_COMMIT_API.format(repo=FTE_REPO, ref=ref),
                                    timeout, headers).decode("utf-8"))
        commit = meta.get("sha")
    except Exception:
        commit = None

    pinned = commit or ref
    url = FTE_RAW.format(repo=FTE_REPO, ref=pinned, path=FTE_PATH)
    try:
        raw = _http_get(url, timeout)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
        if commit:
            # The commit id may be newer than the CDN's copy of it; retry the ref
            # rather than fail a content check on a propagation lag.
            commit = None
            url = FTE_RAW.format(repo=FTE_REPO, ref=ref, path=FTE_PATH)
            try:
                raw = _http_get(url, timeout)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc2:
                raise SourceUnavailable("cannot read %s: %s" % (url, exc2))
        else:
            raise SourceUnavailable("cannot read %s: %s" % (url, exc))
    # `location` is the stable address of the record; `read_url` is the exact
    # commit-pinned URL these bytes came from (recorded as provenance).
    return {"bytes": raw, "kind": "github_raw",
            "location": FTE_RAW.format(repo=FTE_REPO, ref=ref, path=FTE_PATH),
            "read_url": url, "ref": ref, "commit": commit}


def read_source(path=None, ref=FTE_REF, timeout=45):
    """Return the source-of-record bytes.

    An explicit path (CLI or $FTE_REGISTRY) is an offline override and is
    labelled as such in the artifact - it is a local clone, not the record.
    """
    if path:
        if not os.path.exists(path):
            raise SourceUnavailable("FTE registry not found: %s" % path)
        raw = open(path, "rb").read()
        return {"bytes": raw, "kind": "local_file",
                "location": os.path.abspath(path), "read_url": os.path.abspath(path),
                "ref": None, "commit": None}
    return fetch_published(ref=ref, timeout=timeout)


# --------------------------------------------------------------------------
# drift
# --------------------------------------------------------------------------
def _clip(value, limit=320):
    """Keep an evidence value readable in JSON without dumping a whole ledger."""
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + "...[%d chars]" % len(value)
    if isinstance(value, (list, dict)):
        text = json.dumps(value, ensure_ascii=False)
        if len(text) > limit:
            return text[:limit] + "...[%d chars]" % len(text)
        return value
    return value


def string_fields(node, prefix=""):
    """Yield (path, text) for every string field, so a prose check names its location."""
    if isinstance(node, dict):
        for key, value in node.items():
            sub = "%s.%s" % (prefix, key) if prefix else str(key)
            for item in string_fields(value, sub):
                yield item
    elif isinstance(node, list):
        for i, value in enumerate(node):
            for item in string_fields(value, "%s[%d]" % (prefix, i)):
                yield item
    elif isinstance(node, str):
        yield prefix, node


def _diff_entry(path, mirror_value, fte_value, kind, test_id=None):
    return {"path": path, "test_id": test_id, "kind": kind,
            "mirror": _clip(mirror_value), "fte": _clip(fte_value)}


def _walk(mirror_value, fte_value, path, test_id, out):
    if type(mirror_value) is not type(fte_value):
        out.append(_diff_entry(path, mirror_value, fte_value, "type_changed", test_id))
        return
    if isinstance(mirror_value, dict):
        for key in sorted(set(mirror_value) | set(fte_value), key=str):
            sub = "%s.%s" % (path, key) if path else str(key)
            if key not in mirror_value:
                out.append(_diff_entry(sub, None, fte_value[key], "only_in_fte", test_id))
            elif key not in fte_value:
                out.append(_diff_entry(sub, mirror_value[key], None, "only_in_mirror", test_id))
            else:
                _walk(mirror_value[key], fte_value[key], sub, test_id, out)
    elif isinstance(mirror_value, list):
        if mirror_value != fte_value:
            out.append(_diff_entry(path, mirror_value, fte_value, "list_changed", test_id))
    elif mirror_value != fte_value:
        out.append(_diff_entry(path, mirror_value, fte_value, "value_changed", test_id))


def diff_registries(mirror_doc, fte_doc):
    """Field-level drift, addressed by test id rather than list index."""
    out = []
    for key in sorted(set(mirror_doc) | set(fte_doc), key=str):
        if key == "tests":
            continue
        if key not in mirror_doc:
            out.append(_diff_entry(key, None, fte_doc[key], "only_in_fte"))
        elif key not in fte_doc:
            out.append(_diff_entry(key, mirror_doc[key], None, "only_in_mirror"))
        else:
            _walk(mirror_doc[key], fte_doc[key], str(key), None, out)

    mirror_tests = mirror_doc.get("tests") or []
    fte_tests = fte_doc.get("tests") or []
    mirror_by_id = {t.get("id"): t for t in mirror_tests}
    fte_by_id = {t.get("id"): t for t in fte_tests}
    if len(mirror_by_id) != len(mirror_tests) or len(fte_by_id) != len(fte_tests):
        out.append(_diff_entry("tests", [t.get("id") for t in mirror_tests],
                               [t.get("id") for t in fte_tests], "duplicate_test_ids"))
    for tid in sorted(set(mirror_by_id) | set(fte_by_id), key=str):
        if tid not in mirror_by_id:
            out.append(_diff_entry("tests.%s" % tid, None, fte_by_id[tid], "only_in_fte", tid))
        elif tid not in fte_by_id:
            out.append(_diff_entry("tests.%s" % tid, mirror_by_id[tid], None, "only_in_mirror", tid))
        else:
            _walk(mirror_by_id[tid], fte_by_id[tid], "tests.%s" % tid, tid, out)
    if [t.get("id") for t in mirror_tests] != [t.get("id") for t in fte_tests]:
        out.append(_diff_entry("tests", [t.get("id") for t in mirror_tests],
                               [t.get("id") for t in fte_tests], "order_changed"))
    return out


# --------------------------------------------------------------------------
# provenance that must survive a sync
# --------------------------------------------------------------------------
def reregistration_invariants(doc):
    """Assert the KYT-05 / KYT-05R provenance is still honest after a copy.

    Two honest shapes exist and both are pinned here:

    legacy (2026-12-07)   KYT-05 is the void row: it keeps its
                          `measurement_void_reason` and its filed (bare) universe;
                          KYT-05R is a LIVE test that says what it is and spells the
                          universe `=X`, so the two universes differ.
    corrected (2026-12-08) KYT-05 is corrected IN PLACE: `universe` is the `=X`
                          spelling and `universe_correction` records from/to plus the
                          fields that did not change; KYT-05R is retired into
                          `superseded_entries` with its re-registration provenance
                          intact and is no longer a trial.

    A mirror rebuilt from a stale copy can drop the reason text and leave a silent
    retry, so the fields are pinned and the check is part of the gate, not a comment.
    """
    tests = {t.get("id"): t for t in doc.get("tests") or []}
    superseded = {t.get("id"): t for t in doc.get("superseded_entries") or []}
    failures = []
    rereg = tests.get(REREG_ID) or superseded.get(REREG_ID)
    void = tests.get(VOID_ID)
    if REREG_ID in tests and REREG_ID in superseded:
        failures.append("%s is both a live test and a superseded entry" % REREG_ID)
    if rereg is None:
        failures.append("%s is missing from both tests and superseded_entries" % REREG_ID)
    else:
        if rereg.get("re_registration_of") != VOID_ID:
            failures.append("%s.re_registration_of is %r, expected %r"
                            % (REREG_ID, rereg.get("re_registration_of"), VOID_ID))
        if rereg.get("counts_as_new_trial") is not True:
            failures.append("%s.counts_as_new_trial is %r, expected True"
                            % (REREG_ID, rereg.get("counts_as_new_trial")))
        reason = rereg.get("re_registration_reason")
        if not isinstance(reason, str) or not reason.strip():
            failures.append("%s.re_registration_reason is missing or empty" % REREG_ID)
        universe = rereg.get("universe") or []
        if not universe:
            failures.append("%s.universe is empty" % REREG_ID)
        else:
            bad = [u for u in universe if not str(u).endswith("=X")]
            if bad:
                failures.append("%s.universe has symbols that do not resolve on yfinance: %s"
                                % (REREG_ID, ", ".join(map(str, bad))))
    corrected = False
    if void is None:
        failures.append("%s is missing" % VOID_ID)
    else:
        void_reason = void.get("measurement_void_reason")
        uc = void.get("universe_correction") or {}
        if REREG_ID in tests:
            # Legacy shape: the void row stays void and the live copy carries the test.
            if not isinstance(void_reason, str) or not void_reason.strip():
                failures.append("%s.measurement_void_reason is missing or empty while %s is "
                                "still a live test (add an in-place universe_correction if the "
                                "ticker spelling was fixed instead)" % (VOID_ID, REREG_ID))
            if void.get("universe") == (rereg or {}).get("universe"):
                failures.append("%s and %s carry the same universe; the re-registration "
                                "is then a post-hoc rewrite of the filed test" % (VOID_ID, REREG_ID))
        else:
            # Corrected shape: provenance of the spelling fix lives on KYT-05 itself.
            if not isinstance(uc, dict) or not uc:
                failures.append("%s.measurement_void_reason is absent and "
                                "%s.universe_correction is missing: a corrected row must record "
                                "the spelling change (from/to, kind, unchanged fields)"
                                % (VOID_ID, VOID_ID))
            else:
                frm, to = uc.get("from"), uc.get("to")
                if not isinstance(frm, list) or not isinstance(to, list) or not to:
                    failures.append("%s.universe_correction.from/to must be non-empty lists" % VOID_ID)
                else:
                    if to != void.get("universe"):
                        failures.append("%s.universe_correction.to does not match "
                                        "%s.universe" % (VOID_ID, VOID_ID))
                    bad = [u for u in to if not str(u).endswith("=X")]
                    if bad:
                        failures.append("%s.universe_correction.to has symbols that do not "
                                        "resolve on yfinance: %s" % (VOID_ID, ", ".join(map(str, bad))))
                    if frm == to:
                        failures.append("%s.universe_correction.from equals .to: nothing was "
                                        "corrected" % VOID_ID)
                if not uc.get("kind"):
                    failures.append("%s.universe_correction.kind is missing" % VOID_ID)
                if not uc.get("unchanged"):
                    failures.append("%s.universe_correction.unchanged is empty: the correction "
                                    "must name what it did NOT change" % VOID_ID)
                if isinstance(void_reason, str) and void_reason.strip():
                    failures.append("%s still carries measurement_void_reason after an in-place "
                                    "correction" % VOID_ID)
                # The correction's own evidence cites the PRE-correction void note. Citing a
                # field the correction deleted leaves a dangling pointer, so the note is carried
                # as history and the citation must name (and quote) it. Dropping either side
                # makes the 404 claim unverifiable, which is exactly what this file is for.
                hist = void.get("measurement_void_reason_history")
                ev = str(uc.get("evidence") or "")
                if not isinstance(hist, dict) or not str(hist.get("text") or "").strip():
                    failures.append("%s.measurement_void_reason_history is missing or empty: the "
                                    "universe correction cites the pre-correction void note, so the "
                                    "note must be carried (as history) for the citation to resolve"
                                    % VOID_ID)
                else:
                    text = str(hist.get("text")).strip()
                    if "measurement_void_reason_history" not in ev:
                        failures.append("%s.universe_correction.evidence does not name "
                                        "measurement_void_reason_history; the pointer dangles"
                                        % VOID_ID)
                    if text[:60] not in ev:
                        failures.append("%s.universe_correction.evidence does not quote the "
                                        "retired void note, so a reader cannot verify it" % VOID_ID)
                corrected = True

    # A retired trial is still in its family's multiple-comparison denominator: retiring
    # KYT-05R took z_fade from 5 filed trials to 4, which moved the Bonferroni bar from 2.58 to
    # 2.50 for the tests that filed a 2.24 bar. A mirror rebuilt from a stale copy would drop
    # the declaration and quietly loosen the bar.
    mt = doc.get("multiple_testing") or {}
    retired = mt.get("retired_trials_counted")
    superseded_trials = [t for t in (doc.get("superseded_entries") or [])
                         if t.get("counts_as_new_trial") is True]
    if superseded_trials:
        if not isinstance(retired, dict) or not retired:
            failures.append("multiple_testing.retired_trials_counted is missing: %s left the tests "
                            "array but was filed as a trial, so its family's denominator must still "
                            "count it" % ", ".join(str(t.get("id")) for t in superseded_trials))
        else:
            active = collections.Counter(t.get("family") for t in (doc.get("tests") or []))
            superseded_ids = {t.get("id") for t in (doc.get("superseded_entries") or [])}
            for rid, fam in retired.items():
                if rid in {t.get("id") for t in (doc.get("tests") or [])}:
                    failures.append("%s is a live test and cannot also be a retired trial" % rid)
                    continue
                if rid not in superseded_ids:
                    failures.append("%s is declared a retired trial but appears in neither tests "
                                    "nor superseded_entries" % rid)
                want = active.get(fam, 0) + sum(1 for _r, f in retired.items() if f == fam)
                declared = (mt.get("family_trials") or {}).get(fam)
                if declared != want:
                    failures.append("multiple_testing.family_trials.%s is %r, expected %d "
                                    "(active %d + retired %d)"
                                    % (fam, declared, want, active.get(fam, 0), want - active.get(fam, 0)))

                # The arithmetic above is only half the claim. The registry also carries prose
                # about the retirement, and prose that says the filing left the denominator
                # contradicts the bar the runner actually uses. Pin the structured flag and scan
                # the sentences, naming the field that disagrees.
                entry = next((e for e in (doc.get("superseded_entries") or [])
                              if e.get("id") == rid), None)
                if entry is None:
                    continue
                if entry.get("counts_in_bonferroni_denominator") is not True:
                    failures.append("%s.counts_in_bonferroni_denominator is %r, expected True: "
                                    "multiple_testing keeps this filing in the %s denominator"
                                    % (rid, entry.get("counts_in_bonferroni_denominator"), fam))
                for path, text in string_fields(entry):
                    m = DENOMINATOR_EXCLUSION.search(text)
                    if m:
                        failures.append("%s.%s says %r while multiple_testing counts %s in the %s "
                                        "denominator: the prose and the bar disagree"
                                        % (rid, path, m.group(0), rid, fam))

        # A correction that superseded the retired filing carries the same kind of prose.
        # Its sentence is the one a reader meets first ("why was this filed twice?"), so it
        # cannot answer "it does not count" while the bar counts it.
        for path, text in string_fields((void or {}).get("universe_correction") or {}):
            m = DENOMINATOR_EXCLUSION.search(text)
            if m:
                failures.append("%s.universe_correction.%s says %r while multiple_testing "
                                "counts %s in the denominator: the prose and the bar disagree"
                                % (VOID_ID, path, m.group(0), ", ".join(sorted(retired or {}))))

    def _pick(t, keys):
        return {k: (t or {}).get(k) for k in keys}

    def _sha_text(value):
        return (hashlib.sha256(value.encode("utf-8")).hexdigest()
                if isinstance(value, str) and value else None)

    uc = (void or {}).get("universe_correction") or None
    return {
        "ok": not failures,
        "shape": ("corrected_in_place" if corrected else
                  ("legacy_void_plus_re_registration" if rereg is not None else "unknown")),
        "failures": failures,
        "pins": {
            REREG_ID: dict(_pick(rereg, ("re_registration_of", "counts_as_new_trial",
                                         "registered_at", "universe")),
                           location=("tests" if REREG_ID in tests else "superseded_entries"),
                           re_registration_reason=(rereg or {}).get("re_registration_reason"),
                           re_registration_reason_sha256=_sha_text(
                               (rereg or {}).get("re_registration_reason"))),
            VOID_ID: dict(_pick(void, ("registered_at", "universe", "measurement_void_reason")),
                          measurement_void_reason_sha256=_sha_text(
                              (void or {}).get("measurement_void_reason")),
                          measurement_void_reason_history=((void or {}).get("measurement_void_reason_history") or {})
                          .get("text"),
                          measurement_void_reason_history_sha256=_sha_text(
                              ((void or {}).get("measurement_void_reason_history") or {}).get("text")),
                          universe_correction=uc,
                          universe_correction_sha256=(
                              hashlib.sha256(json.dumps(uc, sort_keys=True, separators=(",", ":"))
                                             .encode("utf-8")).hexdigest() if uc else None)),
        },
        "multiple_testing": {
            "retired_trials_counted": (doc.get("multiple_testing") or {}).get("retired_trials_counted"),
            "family_trials": (doc.get("multiple_testing") or {}).get("family_trials"),
            "active_tests_per_family": dict(collections.Counter(
                t.get("family") for t in (doc.get("tests") or []))),
        },
    }


# --------------------------------------------------------------------------
# compare / sync
# --------------------------------------------------------------------------
def compare(mirror_path, source):
    """Measure the mirror against the source NOW. Nothing is cached."""
    mirror_raw = open(mirror_path, "rb").read()
    source_raw = source["bytes"]
    mirror_doc = load_bytes(mirror_raw)
    source_doc = load_bytes(source_raw)
    inside_repo = os.path.abspath(mirror_path).startswith(os.path.abspath(ROOT))
    return {
        "mirror": {
            "path": (os.path.relpath(mirror_path, ROOT).replace(os.sep, "/")
                     if inside_repo else mirror_path),
            # bytes/sha are platform-stable (line endings folded); the raw pair is
            # kept for the CRLF explanation in the sync artifact only.
            "bytes": len(normalize_bytes(mirror_raw)),
            "bytes_raw": len(mirror_raw),
            "sha256": content_sha(mirror_raw),
            "sha256_raw": raw_sha(mirror_raw),
            "tests": len(mirror_doc.get("tests") or []),
        },
        "source": {
            "kind": source["kind"],
            "location": source["location"],
            "read_url": source.get("read_url"),
            "ref": source.get("ref"),
            "commit": source.get("commit"),
            "bytes": len(normalize_bytes(source_raw)),
            "bytes_raw": len(source_raw),
            "sha256": content_sha(source_raw),
            "sha256_raw": raw_sha(source_raw),
            "tests": len(source_doc.get("tests") or []),
        },
        "in_sync": content_sha(mirror_raw) == content_sha(source_raw),
        "moved_fields": diff_registries(mirror_doc, source_doc),
        "invariants": reregistration_invariants(mirror_doc),
        "source_invariants": reregistration_invariants(source_doc),
    }


def sync_mirror(mirror_path, source):
    """Rewrite the mirror from the source, refusing to publish lost provenance."""
    source_doc = load_bytes(source["bytes"])
    inv = reregistration_invariants(source_doc)
    if not inv["ok"]:
        raise SourceUnavailable("refusing to sync: source of record fails the "
                                "re-registration invariants: %s" % "; ".join(inv["failures"]))
    payload = normalize_bytes(source["bytes"])
    with open(mirror_path, "wb") as fh:
        fh.write(payload)
    written = open(mirror_path, "rb").read()
    if raw_sha(written) != raw_sha(payload):
        raise SourceUnavailable("write verification failed for %s" % mirror_path)
    return {"bytes": len(written), "sha256": content_sha(written)}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _print_report(result, before=None):
    src = result["source"]
    print("source of record : %s (%s%s)"
          % (src["location"], src["kind"],
             ", commit %s" % src["commit"][:12] if src.get("commit") else ""))
    print("mirror           : %s" % result["mirror"]["path"])
    print("mirror sha256    : %s  (%d B, %d tests)"
          % (result["mirror"]["sha256"], result["mirror"]["bytes"], result["mirror"]["tests"]))
    print("source sha256    : %s  (%d B, %d tests)"
          % (src["sha256"], src["bytes"], src["tests"]))
    if result["mirror"]["sha256_raw"] != result["mirror"]["sha256"]:
        print("note             : mirror checkout is CRLF; sha256 is measured on LF-normalised "
              "content (raw %s)" % result["mirror"]["sha256_raw"][:12])
    if before is not None:
        print("before sync      : mirror %s (%d B) vs source %s (%d B)"
              % (before["mirror"]["sha256"], before["mirror"]["bytes"],
                 before["source"]["sha256"], before["source"]["bytes"]))
    moved = result["moved_fields"]
    print("moved fields     : %d" % len(moved))
    for d in moved:
        print("  %-46s %-14s mirror=%r fte=%r"
              % (d["path"], d["kind"], d["mirror"], d["fte"]))
    inv = result["invariants"]
    print("KYT provenance   : %s" % ("ok" if inv["ok"] else "; ".join(inv["failures"])))
    print("VERDICT          : %s" % ("IN SYNC" if result["in_sync"] else "DRIFT"))
    return result["in_sync"] and inv["ok"]


def _artifact(result, before, action):
    return {
        "schema": "registry-mirror-sync/v1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                                 .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "action": action,
        "source_of_record": {
            "repo": FTE_REPO, "path": FTE_PATH, "ref": result["source"].get("ref"),
            "commit": result["source"].get("commit"),
            "read_url": result["source"].get("read_url"),
            "kind": result["source"]["kind"],
            "location": result["source"]["location"],
            "sha256": result["source"]["sha256"], "bytes": result["source"]["bytes"],
        },
        "before": before,
        "after": {k: result[k] for k in ("mirror", "source", "in_sync")},
        # For a sync, the fields that HAD moved are the evidence; measuring again
        # after the rewrite would report zero and erase what was repaired.
        "moved_fields": (before["moved_fields"] if action == "sync" else result["moved_fields"]),
        "kyt_reregistration_invariants": result["invariants"],
        "line_endings": {
            "identity_is_content": True,
            "mirror_raw_sha256_differs_from_content": (
                result["mirror"]["sha256_raw"] != result["mirror"]["sha256"]),
            "note": "sha256 is measured on CRLF->LF normalised content; the raw hash of a "
                    "Windows checkout differs from the LF blob in git for the same registry",
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="exit 1 if the mirror differs from the source")
    g.add_argument("--sync", action="store_true", help="rewrite the mirror from the source of record")
    ap.add_argument("--registry", default=MIRROR, help="mirror path (default docs/kyt_preregistrations.json)")
    ap.add_argument("--fte-registry", default=os.environ.get("FTE_REGISTRY"),
                    help="offline override: a local FTE checkout's registry (labelled as such)")
    ap.add_argument("--fte-ref", default=os.environ.get("FTE_REF", FTE_REF),
                    help="FTE branch/tag/commit to read (default main)")
    ap.add_argument("--json", dest="json_out", help="write the comparison evidence here")
    ap.add_argument("--timeout", type=int, default=45)
    a = ap.parse_args(argv)

    try:
        source = read_source(a.fte_registry, ref=a.fte_ref, timeout=a.timeout)
    except SourceUnavailable as exc:
        print("ERROR: %s" % exc)
        print("VERDICT: SOURCE UNAVAILABLE - refusing to report sync state")
        return 2

    if a.sync:
        # Refuse a source that lost the re-registration provenance BEFORE deciding
        # whether there is anything to write. `sync_mirror` already refuses one,
        # but it is only reached when the mirror differs: a mirror that already
        # equals a broken source would otherwise be reported as "nothing to do"
        # and exit 0, i.e. accepted. Nothing to write is not the same as safe to
        # accept, and the repairer may not certify what the gate calls broken.
        try:
            source_doc = load_bytes(source["bytes"])
        except ValueError as exc:
            print("ERROR: refusing to sync: source of record is not valid JSON: %s" % exc)
            print("VERDICT: SOURCE REJECTED - refusing to accept a source that cannot be read")
            return 2
        src_inv = reregistration_invariants(source_doc)
        if not src_inv["ok"]:
            print("ERROR: refusing to sync: source of record fails the re-registration "
                  "invariants: %s" % "; ".join(src_inv["failures"]))
            print("VERDICT: SOURCE REJECTED - refusing to accept a source that lost its "
                  "KYT-05/KYT-05R provenance; the mirror was not written")
            return 2

    before = compare(a.registry, source)
    ok = _print_report(before)

    if a.sync:
        if before["in_sync"]:
            print("nothing to do: mirror already equals the source of record")
        else:
            try:
                written = sync_mirror(a.registry, source)
            except SourceUnavailable as exc:
                print("ERROR: %s" % exc)
                return 2
            print("synced           : wrote %d B, sha256 %s" % (written["bytes"], written["sha256"]))
        after = compare(a.registry, source)
        ok = _print_report(after, before=before)
        if a.json_out:
            with open(a.json_out, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(_artifact(after, before, "sync"), fh, indent=2, ensure_ascii=False)
                fh.write("\n")
        return 0 if after["in_sync"] else 1

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(_artifact(before, before, "check"), fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
