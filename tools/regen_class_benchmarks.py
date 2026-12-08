#!/usr/bin/env python3
"""Regenerate the review hub's class benchmark blocks from the shipped panels.

The review hub of record (docs/strategies_hub.json) is a mirror of FTE's hub with
review-side transforms, so its rows are NOT copied from upstream. Its `benchmark`
blocks, however, are a measurement of each row's own ledger against the
buy-and-hold series of the row's asset class. On 2026-12-08T00:26Z those blocks
were regenerated on a host without the class panels: every class fell back to a
10-year SPY series and 223 rows were retagged "<CLASS> buy-and-hold unavailable -
SPY used". The review page then published PC-09 as 11.9 LAGS while the hub of
record called it 10.7 BEATS against IWC.

This tool recomputes every row's benchmark block with FTE's gated generator
(tools/strategy_hub.py: benchmark_vs_spy + class_benchmark_gate), reading the
series from the panels committed under docs/strategy_hub/class_benchmarks/ - so
the number that ships is the number the repository can re-derive. It never copies
a JSON block and never falls back to another class's series: a mapped class whose
panel is missing is a hard failure.

    python tools/regen_class_benchmarks.py --builder <fte>/tools/strategy_hub.py
    python tools/regen_class_benchmarks.py --builder <path> --check
    python tools/regen_class_benchmarks.py --artifact-check   # no builder needed

--artifact-check is the CI gate: with no generator and no data/cache, it
re-derives every stored bench_ann_pct from the committed panel over the row's own
declared window (the README formula) and fails on any mismatch, fallback string,
wrong series, or missing class_benchmarks block.

Timestamps: this tool owns ``benchmark_provenance.regenerated_at`` and, because
it rewrites the benchmark half of the hub, it also advances the top-level
``regenerated_at`` (see tools/hub_freshness.py). Leaving the top-level date at
the mirror's value is the a84cb76 defect - content newer than the only date a
consumer reads.

Input hashes are sha256 over LF-normalised bytes. The first vintage hashed raw
working-tree bytes, so the recorded map/panel hashes reproduced only on a CRLF
checkout; ``--rehash`` re-states an existing provenance block under the
checkout-independent definition without re-running the generator.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import hub_freshness as HF  # noqa: E402  (timestamp ownership, see tools/hub_freshness.py)

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
PANEL_DIR = os.path.join(ROOT, "docs", "strategy_hub", "class_benchmarks")
CLASS_MAP = os.path.join(HERE, "class_benchmarks.json")
GIT = r"C:\Program Files\Git\cmd\git.exe"
TOLERANCE = 0.15  # pp, same tolerance the anchor-parity guard uses


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_atomic(path, text):
    tmp = path + ".tmp-%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _sha256(path):
    """sha256 of the file's bytes with CRLF folded to LF.

    Git stores LF; a Windows checkout materialises CRLF. Hashing the raw file
    made the provenance reproducible on exactly one platform - the panels'
    recorded hashes matched a CRLF working tree and no committed blob, so a
    Linux CI checkout could not re-derive the identity it was asked to trust.
    """
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk.replace(b"\r\n", b"\n"))
    return h.hexdigest()


def class_map():
    doc = _load(CLASS_MAP)
    classes = {c: (v["series"], v["label"], v.get("panel")) for c, v in doc["classes"].items()}
    no_class = {c: v["reason"] for c, v in doc.get("no_class_benchmark", {}).items()}
    return classes, no_class


def load_builder(path):
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise SystemExit("builder not found: %s" % path)
    root = os.path.dirname(os.path.dirname(path))
    for p in (root, os.path.join(root, "tools"), os.path.dirname(path)):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("fte_gated_generator", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


def seed_panels(mod):
    """Fill the generator's series cache from the COMMITTED panels, fail closed."""
    mod.CLASS_PANEL_DIR = PANEL_DIR
    missing, seeded = [], {}
    for cls, (sym, _label) in mod.CLASS_BENCH.items():
        series = mod._published_panel_series(sym)
        if not series:
            missing.append("%s -> %s (no panel under %s)" % (cls, sym, PANEL_DIR))
            continue
        mod._SERIES[sym] = series
        mod._SERIES_SRC[sym] = os.path.join(PANEL_DIR, mod.CLASS_PANELS.get(sym, ""))
        seeded[sym] = len(series)
    if missing:
        raise SystemExit("class panels missing - refusing to publish a substituted baseline:\n  "
                         + "\n  ".join(missing))
    return seeded


def recompute(hub, mod):
    rows = hub.get("strategies") or []
    changed, nowindow = [], 0
    for s in rows:
        new = mod.benchmark_vs_spy(s)
        old = s.get("benchmark")
        if new is None:
            if old is not None:
                changed.append((s.get("id"), old.get("bench_ann_pct"), None))
            s["benchmark"] = None
            nowindow += 1
            continue
        if old != new:
            changed.append((s.get("id"),
                            (old or {}).get("bench_ann_pct"), new.get("bench_ann_pct")))
        s["benchmark"] = new
    hub["class_benchmarks"] = mod.class_benchmarks_block(rows)
    # The summary answers "what is BOND measured against?" from the same map.
    descs = mod.class_benchmark_descriptors(rows)
    for cls, rec in (hub.get("class_performance") or {}).items():
        desc = descs.get(cls)
        if desc is not None:
            rec["benchmark"] = desc
    gate = mod.class_benchmark_gate(rows)
    if gate:
        raise SystemExit("class benchmark gate refused %d row(s):\n  %s"
                         % (len(gate), "\n  ".join(gate[:20])))
    return changed, nowindow


def normalize_panel_files(hub):
    """Publish the panel path a reader can open, never the builder's own relpath.

    class_benchmarks_block() derives `panel_file` as os.path.relpath(src, ROOT) inside
    the FTE checkout that built it. On this mirror the series is seeded from THIS repo's
    docs/strategy_hub/class_benchmarks, so the relpath escapes the review tree
    ("../wt-review-.../docs/..."). The bytes measured are the committed panels (provenance
    .panels sha256 proves it), so the honest repository path is `published_panel`; the
    path the run actually loaded is kept as a basename only, never an escaping path.
    """
    fixed = []
    for cls, rec in (hub.get("class_benchmarks") or {}).items():
        pub = str(rec.get("published_panel") or "")
        cur = str(rec.get("panel_file") or "")
        if not pub:
            continue
        cur_n = cur.replace("\\", "/")
        if cur and (os.path.isabs(cur) or cur_n.startswith("..")):
            rec["loaded_panel_basename"] = os.path.basename(cur_n)
        if cur_n != pub or os.path.isabs(cur):
            rec["panel_file"] = pub
            fixed.append(cls)
    hub["panel_file_normalized"] = {
        "rule": "panel_file == published_panel (repository path of the bytes measured)",
        "classes_fixed": sorted(fixed)}
    return fixed


def provenance(mod, builder_path, seeded):
    root = os.path.dirname(os.path.dirname(os.path.abspath(builder_path)))
    try:
        commit = subprocess.run([GIT, "-C", root, "rev-parse", "HEAD"],
                                capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = None
    raw = open(builder_path, "rb").read().replace(b"\r\n", b"\n")
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    return {
        "generator": "tools/strategy_hub.py (FTE gated generator)",
        "generator_path": os.path.relpath(builder_path, root).replace("\\", "/"),
        "generator_blob_sha1": blob,
        "generator_commit": commit or None,
        "map": "tools/class_benchmarks.json",
        "map_sha256": _sha256(CLASS_MAP),
        "panels": {name: _sha256(os.path.join(PANEL_DIR, name))
                   for name in sorted(os.listdir(PANEL_DIR)) if name.endswith(".csv")},
        "series_rows": seeded,
        "method": ("benchmark_vs_spy over each row's own ledger window, baseline = "
                   "the class panel's close series; class_benchmark_gate() must be empty"),
        "regenerated_at": datetime.datetime.now(datetime.timezone.utc)
                          .isoformat(timespec="seconds"),
    }


def rehash_provenance(hub):
    """Re-state map/panel hashes under the LF-normalised definition.

    The generator identity (``generator_commit`` / ``generator_blob_sha1``) is
    carried: only the input-hash definition changed, not the generator that
    produced the verdicts. Use after upgrading from the CRLF-hashed vintage.
    """
    prov = hub.get("benchmark_provenance")
    if not isinstance(prov, dict) or not prov:
        raise SystemExit("--rehash needs an existing benchmark_provenance block; "
                         "run the full regeneration instead")
    prov["map_sha256"] = _sha256(CLASS_MAP)
    prov["panels"] = {name: _sha256(os.path.join(PANEL_DIR, name))
                      for name in sorted(os.listdir(PANEL_DIR)) if name.endswith(".csv")}
    return prov


def write_hub(path, hub, now=None):
    """Write a regenerated hub and advance its freshness field.

    A regen changes every benchmark block, so it MUST move ``regenerated_at``.
    Leaving it at the previous value is the a84cb76 defect: content newer than
    the only date a consumer reads.
    """
    HF.advance(hub, now)
    _write_atomic(path, json.dumps(hub, indent=1, ensure_ascii=False) + "\n")
    return hub["regenerated_at"]


# ---------------------------------------------------------------------------
# builder-free artifact check
# ---------------------------------------------------------------------------
def read_panel(name):
    p = os.path.join(PANEL_DIR, name)
    if not os.path.exists(p):
        return {}
    out = {}
    with open(p, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        for r in rd:
            try:
                out[str(r["Date"])[:10]] = float(r["Close"])
            except (KeyError, ValueError):
                continue
    return out


def artifact_check(hub):
    classes, no_class = class_map()
    by_series = {v[0]: v[2] for v in classes.values() if v[2]}
    series_of = {c: v[0] for c, v in classes.items()}
    errors = []
    block = hub.get("class_benchmarks")
    block_present = isinstance(block, dict) and bool(block)
    if not block_present:
        # No block means no class baseline can be published. Say UNKNOWN; never
        # keep the last number the table could compute.
        errors.append("UNKNOWN: hub has no class_benchmarks block - the class "
                      "baseline cannot be derived and no number may be published")
        block = {}
    rows = hub.get("strategies") or []
    checked = 0
    panels = {}
    for r in rows:
        cls = str(r.get("asset_class") or "").upper()
        b = r.get("benchmark")
        rid = r.get("id")
        if not b:
            continue
        checked += 1
        label = str(b.get("benchmark") or "")
        low = label.lower()
        if "unavailable" in low or "spy used" in low:
            errors.append("%s (%s): fallback string %r" % (rid, cls, label))
        if cls in no_class:
            if b.get("verdict") is not None:
                errors.append("%s (%s): verdict %r for a class with no series"
                              % (rid, cls, b.get("verdict")))
            continue
        if cls not in classes:
            errors.append("%s: class %s is not declared in tools/class_benchmarks.json"
                          % (rid, cls))
            continue
        sym = series_of[cls]
        if b.get("bench_series") != sym:
            errors.append("%s (%s): bench_series=%r, class series is %r"
                          % (rid, cls, b.get("bench_series"), sym))
            continue
        window = str(b.get("window") or "")
        if " to " not in window:
            continue
        a, z = window.split(" to ", 1)
        name = by_series[sym]
        series = panels.get(sym)
        if series is None:
            series = read_panel(name)
            panels[sym] = series
        if not series:
            errors.append("%s: panel %s is missing or unreadable" % (rid, name))
            continue
        ks = sorted(k for k in series if a <= k <= z)
        if len(ks) < 2:
            errors.append("%s: panel %s has no rows in the declared window %s"
                          % (rid, name, window))
            continue
        d0 = datetime.date.fromisoformat(ks[0])
        d1 = datetime.date.fromisoformat(ks[-1])
        yrs = max((d1 - d0).days / 365.25, 1 / 365.25)
        ann = ((series[ks[-1]] / series[ks[0]]) ** (1 / yrs) - 1) * 100
        stored = b.get("bench_ann_pct")
        if stored is None or abs(float(stored) - ann) > TOLERANCE:
            errors.append("%s (%s): stored bench %r != panel recompute %.4f over %s..%s"
                          % (rid, cls, stored, ann, ks[0], ks[-1]))
    for cls, (sym, label, panel) in classes.items():
        rec = block.get(cls) or {}
        if not rec:
            errors.append("class_benchmarks has no entry for %s" % cls)
            continue
        if rec.get("series") != sym:
            errors.append("class_benchmarks[%s].series=%r, map says %r"
                          % (cls, rec.get("series"), sym))
        if not os.path.exists(os.path.join(PANEL_DIR, panel or "")):
            errors.append("class_benchmarks[%s] panel %s is not committed" % (cls, panel))
        pf = str(rec.get("panel_file") or "")
        pub = str(rec.get("published_panel") or "")
        pf_n = pf.replace("\\", "/")
        if not pf:
            errors.append("class_benchmarks[%s] publishes no panel_file; the bytes "
                          "cannot be located from the artifact" % cls)
        elif os.path.isabs(pf) or pf_n.startswith(".."):
            errors.append("class_benchmarks[%s].panel_file %r escapes the repository "
                          "- a reader cannot resolve it" % (cls, pf))
        elif pub and pf_n != pub.replace("\\", "/"):
            errors.append("class_benchmarks[%s].panel_file %r != published_panel %r"
                          % (cls, pf, pub))
    return errors, {"rows": len(rows), "benchmarked_rows": checked,
                    "block_present": block_present}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Regenerate the review hub's class benchmarks.")
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--builder", default=os.environ.get("FTE_HUB_BUILDER"),
                    help="FTE checkout's tools/strategy_hub.py (the gated generator)")
    ap.add_argument("--check", action="store_true", help="report drift, write nothing")
    ap.add_argument("--artifact-check", action="store_true",
                    help="builder-free: re-derive every stored benchmark from the panels")
    ap.add_argument("--repair-panel-paths", action="store_true",
                    help="rewrite class_benchmarks[].panel_file to the committed "
                         "repository path (no rebuild, no number changes)")
    ap.add_argument("--rehash", action="store_true",
                    help="builder-free: re-state map/panel sha256 under the LF-normalised "
                         "definition and advance regenerated_at (no verdict changes)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    hub = _load(a.hub)
    if a.repair_panel_paths:
        fixed = normalize_panel_files(hub)
        _write_atomic(a.hub, json.dumps(hub, indent=1, ensure_ascii=False) + "\n")
        print("panel_file normalised on %d class(es): %s"
              % (len(fixed), ", ".join(fixed) or "none"))
        return 0
    if a.rehash:
        rehash_provenance(hub)
        value = write_hub(a.hub, hub)
        print("rehashed %d panel(s) and map; regenerated_at -> %s"
              % (len(hub["benchmark_provenance"]["panels"]), value))
        return 0
    if a.artifact_check:
        errors, summary = artifact_check(hub)
        if a.json:
            print(json.dumps({"ok": not errors, "errors": errors, "summary": summary}, indent=2))
        else:
            for e in errors[:40]:
                print("ERROR", e)
            print("class baseline: %s"
                  % ("%d class(es)" % len(hub.get("class_benchmarks") or {})
                     if summary.get("block_present") else "UNKNOWN"))
            print("artifact check: %d row(s) benchmarked, %d error(s)"
                  % (summary["benchmarked_rows"], len(errors)))
        return 0 if not errors else 1

    if not a.builder:
        raise SystemExit("--builder <path/to/strategy_hub.py> is required "
                         "(or set FTE_HUB_BUILDER); use --artifact-check for the builder-free gate")
    mod, builder_path = load_builder(a.builder)
    seeded = seed_panels(mod)
    changed, nowindow = recompute(hub, mod)
    normalize_panel_files(hub)

    if a.check:
        print("benchmark drift: %d row(s) differ from the generator's recompute" % len(changed))
        for rid, old, new in changed[:20]:
            print("  %s: %r -> %r" % (rid, old, new))
        return 0 if not changed else 1

    hub["benchmark_provenance"] = provenance(mod, builder_path, seeded)
    write_hub(a.hub, hub)
    print("regenerated %d row(s) (%d without a window); class_benchmarks=%d classes"
          % (len(hub["strategies"]), nowindow, len(hub["class_benchmarks"])))
    print("generator blob %s commit %s"
          % (hub["benchmark_provenance"]["generator_blob_sha1"][:12],
             (hub["benchmark_provenance"]["generator_commit"] or "?")[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
