#!/usr/bin/env python3
"""One owner per hub timestamp, and identity instead of a clock.

The review hub of record (``docs/strategies_hub.json``) is written by several
tools. On 2026-12-08 the class-benchmark rewrite (commit a84cb76) replaced every
row's ``benchmark`` block, added ``class_benchmarks`` and recomputed every
verdict while the only top-level stamp, ``generated_at``, stayed at
2026-12-08T00:26:58Z. The file's content was newer than the date it advertised.
The compensating stamp that commit added - ``"regenerated_at":
"2026-12-08T06:53:11+00:00"`` - was real, but it lived inside
``benchmark_provenance`` where no consumer reads it, so anything sorting or
filtering on ``generated_at`` still saw a pre-benchmark hub.

That is an ordering bug between two writers, not a lost field:

  * ``tools/mirror_upstream_ledger.py`` owns ``generated_at``. It advances only
    when the mirror adopts an upstream ledger delta; with no delta the mirror is
    idempotent and exits without writing, so this stamp is NOT a heartbeat. It
    answers "which ledger content is this", not "when was the file rewritten".
  * ``tools/regen_class_benchmarks.py`` rewrites the benchmark half of the file
    and stamped only the nested provenance clock, so the top-level date did not
    move while the content did.
  * ``tools/gate_pbo_dsr.py --repair`` rewrites row statuses and ``gate_applied_at``
    and, before this module, stamped nothing that a freshness consumer reads.

Field ownership (do not infer it):

  ==============================  ===========================================
  field                           writer / meaning
  ==============================  ===========================================
  ``generated_at``                ``tools/mirror_upstream_ledger.py`` - ledger
                                  mirror run that last adopted upstream rows
  ``regenerated_at``              ``hub_freshness.advance()`` - every
                                  content-mutating rewrite; monotonic
                                  ``max(generated_at, previous, now)``; THE
                                  freshness field consumers should read
  ``gate_applied_at``             ``tools/gate_pbo_dsr.py --repair`` - set only
                                  when a CANDIDATE claim was demoted
  ``gate_rerun_at``               no in-repo producer; stamped by hand when the
                                  gate was re-run (commit 9da87c5). Provenance
                                  only - do not read it as freshness
  ``benchmark_provenance``        ``tools/regen_class_benchmarks.py`` - the
  ``.regenerated_at``             class-benchmark recompute; must be <= the
                                  top-level ``regenerated_at``
  ==============================  ===========================================

Identity, not time. ``benchmark_provenance.generator_commit`` +
``generator_blob_sha1`` + ``map_sha256`` + the per-panel sha256 name the exact
generator and input bytes behind the benchmark blocks. Two hubs are the same
vintage when those match; comparing ``generated_at`` across two repositories
compares two clocks maintained by two different writers. The input hashes are
over LF-normalised bytes so a Windows checkout (CRLF, autocrlf) and a Linux CI
checkout (LF) agree - the first cut hashed CRLF working-tree bytes, so its
"exact bytes" identity was reproducible on exactly one operating system.

Run ``tools/check_hub_freshness.py`` to enforce all of this in CI.
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import json
import os

UTC = datetime.timezone.utc
STAMP_FIELDS = ("generated_at", "regenerated_at", "gate_applied_at", "gate_rerun_at")
IDENTITY_FIELDS = ("generator", "generator_path", "generator_blob_sha1",
                   "generator_commit", "map", "map_sha256")


def parse_ts(value):
    """Aware UTC datetime or None. Accepts 'Z', offsets, and date-only stamps."""
    if value is None or value == "":
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        try:
            dt = datetime.datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt):
    return dt.astimezone(UTC).isoformat(timespec="seconds")


def utcnow():
    return datetime.datetime.now(UTC)


def order_stamps(doc):
    """Keep the stamp block at the head of the document, beside ``generated_at``.

    The hub is 40 MB and is read by range requests: the served copy is probed
    with ``Range: bytes=0-262143`` and a human reads the first screen. A
    freshness field appended after 40 MB of rows is carried but not readable -
    the same defect one layer down. ``generated_at`` sits at the top, so
    ``regenerated_at`` (and the gate stamps, when present) belong next to it.
    Relative order of every other key is preserved; JSON key order carries no
    meaning, and ``content_digest`` sorts keys, so this is not a content change.
    """
    keys = list(doc)
    if "generated_at" not in doc:
        return doc
    stamps = [k for k in STAMP_FIELDS if k in doc]
    anchor = keys.index("generated_at")
    if keys[anchor:anchor + len(stamps)] == stamps:
        return doc
    others = [k for k in stamps if k != "generated_at"]
    ordered_keys = []
    for key in keys:
        if key in stamps and key != "generated_at":
            continue
        ordered_keys.append(key)
        if key == "generated_at":
            ordered_keys.extend(others)
    ordered = {key: doc[key] for key in ordered_keys}
    doc.clear()
    doc.update(ordered)
    return doc


def advance(doc, now=None):
    """Stamp ``regenerated_at = max(generated_at, previous, now)`` and return it.

    Monotonic by construction: a rewrite whose clock sits behind an existing
    stamp keeps the newer value instead of publishing a regression, and the
    result can never be older than ``generated_at``. The stamp lands beside
    ``generated_at`` (see ``order_stamps``) so range readers can see it.
    """
    moment = parse_ts(now) if now is not None else utcnow()
    if moment is None:
        raise ValueError("advance(): unparsable now=%r" % (now,))
    floor = [moment]
    for key in ("generated_at", "regenerated_at"):
        parsed = parse_ts(doc.get(key))
        if parsed is not None:
            floor.append(parsed)
    doc["regenerated_at"] = iso(max(floor))
    order_stamps(doc)
    return doc["regenerated_at"]


def freshness(doc):
    """The stamp a consumer should read for 'how new is this artifact'.

    ``generated_at`` is the ledger-mirror run and does not move when another
    writer rewrites the file; ``regenerated_at`` does. Fall back to
    ``generated_at`` only for a document written before the field existed.
    """
    return doc.get("regenerated_at") or doc.get("generated_at")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file_lf(path):
    """sha256 of a text file's bytes with CRLF folded to LF.

    Git stores LF; a Windows checkout materialises CRLF. Hashing the raw file
    would make an identity field that only reproduces on one platform.
    """
    with open(path, "rb") as fh:
        return sha256_bytes(fh.read().replace(b"\r\n", b"\n"))


def content_digest(doc):
    """Digest of the hub's content with every clock excluded.

    Used to prove the inverse of the defect: if this digest differs between two
    revisions, ``regenerated_at`` must have advanced. ``mirror.mirrored_at`` and
    ``benchmark_provenance.regenerated_at`` are clocks too, so they are excluded
    - otherwise a pure re-stamp would look like a content change.
    """
    h = hashlib.sha256()
    for key in sorted(doc):
        if key in STAMP_FIELDS:
            continue
        value = doc[key]
        if key == "mirror" and isinstance(value, dict):
            value = {k: v for k, v in value.items() if k != "mirrored_at"}
        elif key == "benchmark_provenance" and isinstance(value, dict):
            value = {k: v for k, v in value.items() if k != "regenerated_at"}
        h.update(key.encode("utf-8"))
        h.update(b"\0")
        h.update(json.dumps(value, sort_keys=True, ensure_ascii=True,
                            separators=(",", ":")).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def freshness_errors(doc):
    """Invariants that must hold on any published hub. Empty list == fresh."""
    errors = []
    generated = parse_ts(doc.get("generated_at"))
    regenerated = parse_ts(doc.get("regenerated_at"))
    if doc.get("regenerated_at") in (None, ""):
        errors.append("regenerated_at is missing: a rewritten hub with no freshness field "
                      "cannot be told apart from a stale one")
    elif regenerated is None:
        errors.append("regenerated_at=%r is not an ISO-8601 stamp" % (doc.get("regenerated_at"),))
    if generated is None:
        errors.append("generated_at=%r is not an ISO-8601 stamp" % (doc.get("generated_at"),))
    if generated is not None and regenerated is not None and regenerated < generated:
        errors.append("regenerated_at %s is older than generated_at %s"
                      % (iso(regenerated), iso(generated)))
    provenance = doc.get("benchmark_provenance")
    if doc.get("class_benchmarks") is not None and not provenance:
        errors.append("class_benchmarks is present but benchmark_provenance is missing: "
                      "the class verdicts have no identity")
    if isinstance(provenance, dict):
        nested = parse_ts(provenance.get("regenerated_at"))
        if provenance.get("regenerated_at") not in (None, "") and nested is None:
            errors.append("benchmark_provenance.regenerated_at=%r is not an ISO-8601 stamp"
                          % (provenance.get("regenerated_at"),))
        if nested is not None and regenerated is not None and nested > regenerated:
            errors.append("benchmark_provenance.regenerated_at %s is newer than the top-level "
                          "regenerated_at %s: the benchmark rewrite did not advance the hub"
                          % (iso(nested), iso(regenerated)))
        for field in ("generator_commit", "generator_blob_sha1", "map_sha256"):
            if not provenance.get(field):
                errors.append("benchmark_provenance.%s is missing" % field)
    return errors


def advance_errors(before, after):
    """Fail when content changed but the freshness field did not advance."""
    if content_digest(before) == content_digest(after):
        return []
    old = parse_ts(before.get("regenerated_at")) or parse_ts(before.get("generated_at"))
    new = parse_ts(after.get("regenerated_at"))
    if new is None:
        return ["content changed but the revision carries no regenerated_at"]
    if old is not None and new <= old:
        return ["content changed but regenerated_at did not advance (%s -> %s)"
                % (iso(old), iso(new))]
    return []


def identity(doc):
    """The hub's identity (what produced it), never a wall-clock stamp."""
    provenance = doc.get("benchmark_provenance") or {}
    out = {field: provenance.get(field) for field in IDENTITY_FIELDS}
    out["panels"] = dict(provenance.get("panels") or {})
    out["class_benchmarks"] = sorted((doc.get("class_benchmarks") or {}).keys())
    return out


def identity_key(doc, length=16):
    raw = json.dumps(identity(doc), sort_keys=True, ensure_ascii=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:length]


def identity_errors(doc, expected):
    """Compare the hub's provenance to an expected identity (pins or a sha)."""
    if not expected:
        return []
    got = identity(doc)
    errors = []
    for field in ("generator_commit", "generator_blob_sha1", "map_sha256"):
        want = expected.get(field)
        if want and got.get(field) != want:
            errors.append("benchmark_provenance.%s is %r, expected %r"
                          % (field, got.get(field), want))
    for name, want in sorted((expected.get("panels") or {}).items()):
        have = (got.get("panels") or {}).get(name)
        if have != want:
            errors.append("benchmark_provenance.panels[%s] is %r, expected %r"
                          % (name, have, want))
    return errors


def input_sha_errors(doc, root):
    """Re-derive the map/panel hashes from the bytes committed in this tree."""
    provenance = doc.get("benchmark_provenance") or {}
    errors = []
    mapping = provenance.get("map")
    if mapping:
        path = os.path.join(root, *str(mapping).split("/"))
        if not os.path.exists(path):
            errors.append("provenance.map %s is missing from %s" % (mapping, root))
        else:
            got = sha256_file_lf(path)
            if got != provenance.get("map_sha256"):
                errors.append("map_sha256 %r does not reproduce from %s (LF-normalised: %s)"
                              % (provenance.get("map_sha256"), mapping, got))
    panels = provenance.get("panels") or {}
    panel_dir = os.path.join(root, "docs", "strategy_hub", "class_benchmarks")
    for name, want in sorted(panels.items()):
        path = os.path.join(panel_dir, name)
        if not os.path.exists(path):
            errors.append("provenance panel %s is missing from %s" % (name, panel_dir))
            continue
        got = sha256_file_lf(path)
        if got != want:
            errors.append("panel %s sha256 %r does not reproduce from the committed bytes "
                          "(LF-normalised: %s)" % (name, want, got))
    return errors


def pins_from(doc):
    """The identity block suitable for tools/hub_identity_pins.json."""
    ident = identity(doc)
    return {
        "_doc": ("Expected identity of docs/strategies_hub.json's benchmark half. "
                 "Compared by tools/check_hub_freshness.py instead of comparing "
                 "generated_at across repositories. Regenerate with "
                 "`python tools/check_hub_freshness.py --pin` after a deliberate "
                 "generator or input change."),
        "generator_commit": ident.get("generator_commit"),
        "generator_blob_sha1": ident.get("generator_blob_sha1"),
        "map": ident.get("map"),
        "map_sha256": ident.get("map_sha256"),
        "panels": ident.get("panels"),
        "class_benchmarks": ident.get("class_benchmarks"),
    }


def format_of(path):
    """(kind, indent, trailing_newline) of the JSON already on disk."""
    if not os.path.exists(path):
        return "indent", 1, True
    with open(path, encoding="utf-8", newline="") as fh:
        head = fh.read(4096)
        fh.seek(0)
        trailing = fh.read()[-1:] == "\n"
    if head.count("\n") == 0:
        return "compact", None, trailing
    second = head.split("\n")[1] if "\n" in head else ""
    lead = len(second) - len(second.lstrip(" "))
    return "indent", (lead or 1), trailing


def write_like(path, doc):
    """Write JSON in the shape the file already has (no 1.5M-line shape churn)."""
    kind, indent, trailing = format_of(path)
    if kind == "compact":
        text = json.dumps(doc, ensure_ascii=True, separators=(",", ":"))
    else:
        text = json.dumps(doc, ensure_ascii=True, indent=indent)
    if trailing and not text.endswith("\n"):
        text += "\n"
    directory = os.path.dirname(os.path.abspath(path))
    tmp = os.path.join(directory, ".%s.tmp-%d" % (os.path.basename(path), os.getpid()))
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    last = None
    for attempt in range(6):
        try:
            os.replace(tmp, path)
            return path
        except OSError as exc:  # a scanner/indexer can hold the target on Windows
            last = exc
            import time
            time.sleep(0.4 * (attempt + 1))
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise last


def stamp_path(path, now=None):
    """Load a hub, advance its freshness field and write it back in place."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    value = advance(doc, now)
    write_like(path, doc)
    return value
