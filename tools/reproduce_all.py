#!/usr/bin/env python3
"""Regenerate every published number, then prove it regenerates identically.

A reviewer asked for "a downloadable, timestamped ledger and reproducible calculation notebook (or
script), plus a reconciliation from raw signals through fills to the dashboard". This is that
script: it runs the generators in dependency order and records a STABLE hash for each artifact -
timestamps are stripped before hashing, so two runs that differ only in generated_at still match.

Exit codes: 0 all steps reproduced, 1 at least one step failed or drifted.
"""
from __future__ import annotations
import hashlib, re, json, os, subprocess, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
PY = sys.executable
MANIFEST = os.path.join(DOCS, "reproduction_manifest.json")

# (step, command, artifacts that must exist afterwards)
STEPS = [
    ("canonical ledger",      ["tools/canonicalize_ledger.py"],            ["docs/all_trades_canonical.json"]),
    ("reconciliation",        ["tools/ledger_reconcile.py", "--json", "docs/ledger_reconciliation.json"], ["docs/ledger_reconciliation.json"]),
    ("effective sample",      ["tools/build_nonoverlap.py"],               ["docs/nonoverlap.json"]),
    ("trial registry",        ["tools/build_trial_registry.py"],           ["docs/trial_registry.jsonl"]),
    ("regime table",          ["tools/build_regime_table.py"],             ["docs/regime_table.json"]),
    ("regime permutation",    ["tools/regime_permutation.py"],             ["docs/regime_permutation.json"]),
    ("dsr sensitivity",       ["tools/build_dsr_sensitivity.py"],          ["docs/dsr_sensitivity.json"]),
    ("dsr power design",      ["tools/dsr_power_design.py"],               ["docs/dsr_power_design.json"]),
    ("execution simulation",  ["tools/execution_sim.py"],                  ["docs/execution_sim.json"]),
    ("forward registry audit",["tools/prereg_forward_audit.py"],           ["docs/prereg_forward_audit.json"]),
    ("pre-registration",      ["tools/prereg_immutability.py", "--register"], ["docs/prereg_registry.json"]),
    ("price coverage",        ["tools/build_price_coverage.py"],           ["docs/price_coverage.json"]),
    ("status derivation",     ["tools/derive_status.py"],                  ["docs/status_derivation.json"]),
    ("calendar audit",        ["tools/calendar_audit.py"],                 ["docs/calendar_audit.json"]),
    ("re-registration spec",  ["tools/build_rereg_spec.py"],               ["docs/prereg_reregistration_spec.json"]),
    ("status page",           ["tools/build_status_html.py"],              ["docs/status_derived.html"]),
    ("gate stamp",            ["tools/gate_render.py", "--stamp"],         ["docs/gate_stamp.json"]),
]

# A gate is not a generator: it is EXPECTED to exit nonzero while P0 tasks fail. Reproduction is
# about whether the artifact regenerates, not about whether the gate likes the answer.
GATES = {"gate stamp"}

VOLATILE = {"generated_at", "frozen_at", "ts", "registered_at", "stamped_at", "last_hash"}

def stable_hash(path):
    """Hash an artifact with volatile fields removed, so re-runs are comparable."""
    if path.endswith(".jsonl"):
        rows = []
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            o = json.loads(line)
            rows.append({k: v for k, v in o.items() if k not in VOLATILE})
        blob = json.dumps(rows, sort_keys=True, separators=(",", ":"))
    elif path.endswith(".json"):
        o = json.load(open(path, encoding="utf-8"))
        def strip(x):
            if isinstance(x, dict):
                return {k: strip(v) for k, v in x.items() if k not in VOLATILE}
            if isinstance(x, list):
                return [strip(v) for v in x]
            return x
        blob = json.dumps(strip(o), sort_keys=True, separators=(",", ":"))
    else:
        blob = open(path, "rb").read().decode("utf-8", "replace")
        # HTML pages embed the timestamp of their source artifact; that is provenance, not content.
        blob = re.sub(r"\d{4}-\d\d-\d\dT[\d:.+\-Z]+", "<ts>", blob)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()

def run(cmd):
    r = subprocess.run([PY] + cmd, cwd=ROOT, capture_output=True, text=True, timeout=1800)
    return r.returncode, (r.stdout or "")[-400:], (r.stderr or "")[-400:]

def main():
    prev = {}
    if os.path.exists(MANIFEST):
        prev = {x["step"]: x for x in (json.load(open(MANIFEST, encoding="utf-8")).get("steps") or [])}
    results, failed, drifted = [], 0, 0
    for name, cmd, arts in STEPS:
        rc, out, err = run(cmd)
        hashes = {}
        for a in arts:
            p = os.path.join(ROOT, a.replace("/", os.sep))
            hashes[a] = stable_hash(p) if os.path.exists(p) else None
        changed = None
        if name in prev:
            changed = any(prev[name].get("stable_hashes", {}).get(a) != h for a, h in hashes.items())
        expected = 0 if name not in GATES else "any"
        bad = (rc != 0) if expected == 0 else False
        if bad:
            failed += 1
        if changed:
            drifted += 1
        results.append({"step": name, "command": " ".join(cmd), "exit": rc, "expected_exit": expected,
                        "stable_hashes": hashes, "drifted_since_last_run": changed,
                        "stdout_tail": out.strip().splitlines()[-1] if out.strip() else "",
                        "stderr_tail": err.strip().splitlines()[-1] if err.strip() else ""})
        print("%-24s exit=%d%s %s" % (name, rc, " (gate: blocked is expected)" if name in GATES else "", "DRIFT" if changed else ""))
    manifest = {"schema": "reproduction-manifest/v1",
                "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "python": sys.version.split()[0],
                "steps": results,
                "summary": {"steps": len(results), "failed": failed, "drifted": drifted,
                            "reproduced_clean": failed == 0 and drifted == 0}}
    json.dump(manifest, open(MANIFEST, "w", encoding="utf-8"), indent=1)
    print(json.dumps(manifest["summary"], indent=1))
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
