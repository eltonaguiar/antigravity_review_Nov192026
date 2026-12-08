#!/usr/bin/env python3
"""Append-only, hash-chained trial registry.

One row per (round_id, family, variant). Variants are enumerated from the round's queue file
with the same itertools.product the runner uses, so the registry cannot disagree with the grid.
Rows are written in a fixed sort order; re-running appends only rows that were not already
recorded, and every row carries prev_hash -> hash so an edit or reorder is detectable.

Trial count: the registry reports BOTH numbers the source data supports:
  n_enumerated     distinct (family, variant) combinations, i.e. hypotheses actually written down
  trials_reported  sum of results.jsonl trials_total, i.e. evaluations the runner claims
They differ by two orders of magnitude; quoting one without the other is what made the old
120/154/362/658 numbers irreconcilable.
"""
from __future__ import annotations
import collections, glob, hashlib, itertools, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ROUNDS = os.environ.get("EDGE_ROUNDS_DIR") or r"C:/Users/zerou/diag/edge/rounds"
SNAPSHOT = os.path.join(ROOT, "data", "edge_rounds")
OUT = os.path.join(ROOT, "docs", "trial_registry.jsonl")
SUMMARY = os.path.join(ROOT, "docs", "trial_registry_summary.json")
ZERO = "0" * 64
SRC = None          # rounds dir actually used by this run; set in main()

sys.path.insert(0, HERE)
import trial_registry_reconcile  # noqa: E402  one definition of "the bytes git commits"

def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":"))

def digest(body):
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()

def snapshot_sha256(path, root=ROOT):
    """sha256 of the snapshot's COMMITTED bytes, plus where those bytes came from.

    Hashing the working file recorded a digest only this host could reproduce: it was read as
    CRLF here while git stores the blob as LF, so the summary cited f934f2c7... for a blob that
    hashes 7211dfdb... and a Linux clone (CI) concluded the unchanged snapshot had changed.
    The digest now comes from the blob git stores for the path. A snapshot freshly copied from
    the live ledger is not committed yet, so its LF-normalised working bytes -- exactly what the
    next commit stores for this -text path -- are recorded, labelled uncommitted.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    lf = raw.replace(b"\r\n", b"\n")
    if lf != raw:                       # never let this host's line endings reach the digest
        with open(path, "wb") as fh:
            fh.write(lf)
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    blob = trial_registry_reconcile.git_blob(root, rel)
    if blob is not None and blob == lf:
        return hashlib.sha256(blob).hexdigest(), "git blob %s" % rel
    return hashlib.sha256(lf).hexdigest(), "working copy (uncommitted, LF-normalised)"

def default_rounds():
    """Prefer the committed snapshot; fall back to the host's live rounds dir.

    The registry is a committed artifact, so its inputs must be committed too: otherwise no
    reader (and no CI job) can reproduce trials_reported from anything in the repo, and the
    reconciliation check silently skipped wherever the host path was absent.
    """
    return SNAPSHOT if os.path.exists(os.path.join(SNAPSHOT, "results.jsonl")) else ROUNDS

def results():
    out = {}
    p = os.path.join(SRC, "results.jsonl")
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            out[(r["round_id"], r["family"])] = r
    return out

def queues():
    """round_id -> {family: params} from every queue file."""
    q = collections.defaultdict(dict)
    for path in glob.glob(os.path.join(SRC, "queue_*.json")):
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        rid = d.get("round_id") or os.path.basename(path)[len("queue_"):-len(".json")]
        for fam in d.get("families") or []:
            q[rid][fam["family"]] = fam.get("params") or {}
    return q

def expand(params):
    if not params:
        return []
    keys = sorted(params)
    grids = [params[k] if isinstance(params[k], (list, tuple)) else [params[k]] for k in keys]
    return ["|".join(["%s=%s" % (k, v) for k, v in zip(keys, combo)]) for combo in itertools.product(*grids)]

def build_rows():
    res, q = results(), queues()
    rows = []
    for (rid, fam), r in res.items():
        params = q.get(rid, {}).get(fam)
        if params is None:
            for cand_rid, fams in q.items():
                if cand_rid == rid or cand_rid.startswith(rid) or rid.startswith(cand_rid):
                    if fam in fams:
                        params = fams[fam]
                        break
        variants = expand(params or {})
        if not variants:
            variants = ["*"]        # queue not found: record the aggregate only, never invent params
        for v in variants:
            rows.append({"ts": r.get("ts") or "", "round_id": rid, "family": fam,
                         "variant": v, "verdict": r.get("verdict"),
                         "trials_total": r.get("trials_total"),
                         "params_hash": digest({"family": fam, "variant": v})})
    rows.sort(key=lambda x: (x["round_id"], x["family"], x["variant"]))
    return rows

def load_existing():
    if not os.path.exists(OUT):
        return []
    out = []
    with open(OUT, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out

def chain(rows):
    """Return (ok, problem, list_of_rows_with_hashes)."""
    prev, out, seen = ZERO, [], set()
    for i, r in enumerate(rows):
        key = (r.get("round_id"), r.get("family"), r.get("variant"))
        if key in seen:
            return False, "duplicate row at %d: %s" % (i, key), out
        seen.add(key)
        body = {k: v for k, v in r.items() if k not in ("hash", "prev_hash")}
        if r.get("prev_hash") != prev:
            return False, "prev_hash mismatch at %d" % i, out
        if r.get("hash") != digest(dict(body, prev_hash=prev)):
            return False, "hash mismatch at %d" % i, out
        out.append(r)
        prev = r["hash"]
    return True, None, out

def main():
    global SRC
    from_live = "--from-live" in sys.argv[1:]
    SRC = ROUNDS if from_live else default_rounds()
    print("trial-registry source: %s%s" % (SRC, " (live)" if from_live else ""))
    fresh = build_rows()
    existing = load_existing()
    if existing:
        ok, problem, _ = chain(existing)
        if not ok:
            print("existing registry is invalid (%s); rebuilding from scratch" % problem)
            existing = []
    seen = {(r["round_id"], r["family"], r["variant"]) for r in existing}
    appended = [r for r in fresh if (r["round_id"], r["family"], r["variant"]) not in seen]
    prev = existing[-1]["hash"] if existing else ZERO
    for r in appended:
        body = dict(r, prev_hash=prev)
        r["prev_hash"] = prev
        r["hash"] = digest(body)
        prev = r["hash"]
    rows = existing + appended
    ok, problem, _ = chain(rows)
    if not ok:
        print("FAILED to build a valid chain: %s" % problem)
        return 1
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
    fams = {(r["round_id"], r["family"]) for r in rows}
    n_enum = len(rows)
    trials_reported = sum(int(r.get("trials_total") or 0)
                          for r in {(x["round_id"], x["family"]): x for x in rows}.values())
    if from_live and os.path.abspath(SRC) != os.path.abspath(SNAPSHOT):
        os.makedirs(SNAPSHOT, exist_ok=True)
        names = ["results.jsonl"] + [os.path.basename(x) for x in glob.glob(os.path.join(SRC, "queue_*.json"))]
        for name in names:
            shutil.copy2(os.path.join(SRC, name), os.path.join(SNAPSHOT, name))
        print("refreshed committed snapshot %s from %s (%d files)"
              % (os.path.relpath(SNAPSHOT, ROOT), SRC, len(names)))
    snap_results = os.path.join(SNAPSHOT, "results.jsonl")
    if os.path.exists(snap_results):
        results_sha256, results_sha256_basis = snapshot_sha256(snap_results)
        with open(snap_results, "rb") as fh:
            results_rows = sum(1 for line in fh if line.strip())
    else:
        results_sha256, results_sha256_basis, results_rows = None, None, 0
    inputs = {"snapshot_dir": os.path.relpath(SNAPSHOT, ROOT).replace(os.sep, "/"),
              "results_rows": results_rows,
              "results_sha256": results_sha256,
              "results_sha256_basis": results_sha256_basis,
              "queue_files": len(glob.glob(os.path.join(SNAPSHOT, "queue_*.json"))),
              "source": "live" if from_live else "snapshot"}
    summary = {"schema": "trial-registry/v1", "rows": n_enum,
               "family_rounds": len(fams), "families": len({f for _, f in fams}),
               "rounds": len({rid for rid, _ in fams}),
               "appended_this_run": len(appended),
               "chain_valid": ok, "last_hash": rows[-1]["hash"] if rows else None,
               "n_enumerated": n_enum, "trials_reported": trials_reported,
               "inputs": inputs}
    json.dump(summary, open(SUMMARY, "w", encoding="utf-8"), indent=2)
    print(json.dumps(summary, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
