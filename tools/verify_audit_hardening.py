#!/usr/bin/env python3
"""Final gate for the two audit_hardening contradictions (AH-1, AH-2).

Re-runs, against the live artifacts on disk, the two checks that produced
docs/audit_hardening_verification.json:

  AH-1  every survivor count on docs/audit_hardening.html equals the value in
        docs/audit_hardening_survivor_counts.json, which is copied from
        docs/gate_thresholds.json -> dsr.trial_count_sensitivity / dsr.note
        (frozen 2026-12-07T04:58:48+00:00, dsr.threshold 0.95).
  AH-2  the page's cost claims equal docs/strategies_hub.json (KYT-01..04 = 20,
        FU_MULTI_TREND explicit non-null), and the cost gate that reads these
        rows rejects a null cost instead of pricing it at zero.

The banner on the page is removed by --final-gate and ONLY when every gating
check passes. A red run leaves the banner in place and records the failures as
outstanding with expected vs actual values.

Usage:
  python tools/verify_audit_hardening.py --final-gate   # run checks, remove banner iff green, write the record
  python tools/verify_audit_hardening.py --check        # re-run checks, exit 1 if the stored record is stale
  python tools/verify_audit_hardening.py                # run checks and print them, write nothing
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "audit_hardening.html")
SURVIVORS = os.path.join(ROOT, "docs", "audit_hardening_survivor_counts.json")
RECORD = os.path.join(ROOT, "docs", "audit_hardening_verification.json")
GATE_THRESHOLDS = os.path.join(ROOT, "docs", "gate_thresholds.json")
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
AUDIT_JS = os.path.join(ROOT, "docs", "audit.js")

BANNER_ID = "audit_hardening-verification"
RANGE_VERBATIM = "1 at N\u2264100, 0 from N=296 through 48,577"
FIVE_IDS = ("KYT-01", "KYT-02", "KYT-03", "KYT-04", "FU_MULTI_TREND")
STALE_PHRASES = (
    "5 survivors", "five survivors", "13 at N=48,577", "13 Pass DSR",
    "16 of 24", "21 of 24", "Full-gate survivors (5)", "All clear 0.95 at N=296",
    "24 Pass DSR", "24 pass", "24 DSR", "24 survivors", "of 24",
)
# A null cost must never become 0 on the path that prices a row.
ZERO_DEFAULT_PATTERNS = (
    re.compile(r"""\.get\(\s*["']cost_bps_rt["']\s*,\s*0\s*\)"""),
    re.compile(r"""cost_bps_rt["']?\]?\s+or\s+(?:0|0\.0)\b"""),
    re.compile(r"""\bor\s+0(?:\.0)?\s*\)?"""),
)


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def page_text(raw=None):
    raw = raw if raw is not None else _read(PAGE)
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    text = _html.unescape(re.sub(r"<[^>]+>", " ", body))
    return re.sub(r"\s+", " ", text).strip()


def page_sha256():
    """sha256 in the git-blob domain (LF-normalized).

    The checkout writes CRLF when core.autocrlf=true, so hashing the raw working
    file would not compare with `git show <rev>:docs/audit_hardening.html`. The
    hash recorded here does.
    """
    raw = open(PAGE, "rb").read().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def t1_table():
    """{N: survivors} from the T1 frozen table (numeric first cell, pos/neg second)."""
    rows = re.findall(r'<tr><td>([\d,]+)</td><td class="(?:pos|neg)">(\d+)</td>', _read(PAGE))
    return {int(n.replace(",", "")): int(v) for n, v in rows}


def kpi_cells():
    out = {}
    for m in re.finditer(r'<div class="v">([^<]*)</div><div class="l">([^<]*)</div>', _read(PAGE)):
        out[_html.unescape(m.group(2)).strip()] = _html.unescape(m.group(1)).strip()
    return out


def find_fte_repo():
    cand = os.environ.get("AUDIT_FTE_REPO")
    options = [cand] if cand else []
    options += [
        r"C:\Users\zerou\findtorontoevents_repo",
        os.path.join(os.path.dirname(ROOT), "findtorontoevents_antigravity.ca"),
    ]
    for path in options:
        if path and os.path.exists(os.path.join(path, "tools", "cost_gate_validation.py")):
            return path
    return None


def fte_head(repo):
    try:
        r = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                           capture_output=True, text=True, check=True)
        return r.stdout.strip()
    except Exception:
        return None


def run_gate_fixture(repo):
    """Resolve real rows and a null fixture through the gate's own resolver."""
    program = r"""
import json, sys
sys.path.insert(0, ".")
from tools.cost_gate_validation import resolve_row_cost, MissingCostError
out = {}
for name, row in (("fu_null", {"id": "FU_MULTI_TREND", "cost_bps_rt": None}),
                  ("fu_absent", {"id": "FU_MULTI_TREND"}),
                  ("fu_8", {"id": "FU_MULTI_TREND", "cost_bps_rt": 8}),
                  ("kyt_20", {"id": "KYT-01", "cost_bps_rt": 20})):
    try:
        cost, where = resolve_row_cost(row, source="strategies_hub.json")
        out[name] = {"resolved": cost, "from": where}
    except MissingCostError as exc:
        out[name] = {"raised": type(exc).__name__, "message": str(exc)}
print(json.dumps(out))
"""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-c", program], cwd=repo,
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return {"error": r.stderr[-1500:] or r.stdout[-1500:]}
    return json.loads(r.stdout)


def run_gate_tests(repo):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
                        "-q", "tests/test_cost_gate_validation.py"],
                       cwd=repo, capture_output=True, text=True, env=env)
    tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()]
    return {"exit": r.returncode, "tail": tail[-1] if tail else ""}


def scan_zero_defaults(paths):
    hits = []
    for path in paths:
        if not os.path.exists(path):
            hits.append({"path": path, "error": "missing"})
            continue
        for i, line in enumerate(_read(path).splitlines(), 1):
            if "cost_bps_rt" not in line and "cost_bps" not in line:
                continue
            if any(p.search(line) for p in ZERO_DEFAULT_PATTERNS):
                hits.append({"path": os.path.relpath(path, ROOT), "line": i, "text": line.strip()})
    return hits


def check(check_id, topic, expected, actual, ok, evidence=None):
    return {"id": check_id, "topic": topic, "status": "PASS" if ok else "FAIL",
            "expected": expected, "actual": actual, "evidence": evidence or ""}


def build_checks():
    gt = _load(GATE_THRESHOLDS)
    art = _load(SURVIVORS)
    hub = _load(HUB)
    raw = _read(PAGE)
    text = page_text(raw)
    checks = []

    # ---------------- AH-1 ----------------
    frozen = {int(k): v for k, v in gt["dsr"]["trial_count_sensitivity"].items()}
    table = t1_table()
    checks.append(check(
        "ah1_page_table_equals_frozen",
        "T1 survivor table on the page equals gate_thresholds.dsr.trial_count_sensitivity",
        {str(k): v for k, v in sorted(frozen.items())},
        {str(k): v for k, v in sorted(table.items())},
        table == frozen,
        "rows parsed from docs/audit_hardening.html T1; frozen source docs/gate_thresholds.json frozen_at %s"
        % gt["frozen_at"]))

    kpis = kpi_cells()
    kpi_spec = {
        "Pass DSR\u22650.95 at N=296 (frozen)": "0",
        "Pass DSR\u22650.95 at N=48,577 (frozen)": "0",
        "Full-gate survivors at N\u2264522 (frozen; 1 only at N\u2264100)": "0",
    }
    kpi_actual = {k: kpis.get(k) for k in kpi_spec}
    checks.append(check(
        "ah1_kpi_cells",
        "KPI grid states the frozen counts (0 at N=296, N=48,577, N\u2264522)",
        kpi_spec, kpi_actual, kpi_actual == kpi_spec,
        "parsed from the four-cell KPI grid"))

    n296 = table.get(296)
    n24 = len(re.findall(r"\b24\b", text))
    checks.append(check(
        "ah1_zero_at_296_and_no_24",
        "page says ZERO at N=296 and no longer says 24 anywhere",
        {"survivors_at_N_296": 0, "standalone_24_occurrences": 0},
        {"survivors_at_N_296": n296, "standalone_24_occurrences": n24},
        n296 == 0 and n24 == 0,
        "N=296 from the T1 table; '24' counted with \\b24\\b over the visible text"))

    wording = {
        "range_sentence": RANGE_VERBATIM in text,
        "words_RANGE_test": "RANGE test" in text,
        "gap_101_295_stated": ("101\u2013295" in text) or ("101-295" in text),
    }
    checks.append(check(
        "ah1_range_wording_intact",
        "the frozen range-test sentence and the unstated 101..295 gap are intact",
        {"range_sentence": True, "words_RANGE_test": True, "gap_101_295_stated": True},
        wording, all(wording.values()),
        "verbatim: 'Survivor count is a RANGE test: %s (docs/dsr_sensitivity.json).'" % RANGE_VERBATIM))

    trace = {
        "artifact_map_equals_frozen": art["trial_count_sensitivity"]["map"] == gt["dsr"]["trial_count_sensitivity"],
        "artifact_headline_n296": art["headline"]["survivors_at_N_296"],
        "artifact_headline_n296_source": art["headline"]["survivors_at_N_296_source_key"],
        "artifact_range_branches": [(b["N_range"], b["survivors"], b["source_key"]) for b in art["range_test"]["branches"]],
        "dsr_sensitivity_disagreements_stated": sorted(int(d["N"]) for d in art["cross_check"]["disagreements"]),
    }
    trace_ok = (trace["artifact_map_equals_frozen"] and trace["artifact_headline_n296"] == 0
                and trace["artifact_range_branches"] == [("N<=100", 1, "dsr.note"), ("N=296..48577", 0, "dsr.note")]
                and trace["dsr_sensitivity_disagreements_stated"] == [46, 296])
    checks.append(check(
        "ah1_artifact_traces_to_frozen",
        "survivor artifact copies gate_thresholds and states its dsr_sensitivity disagreements",
        {"map_equals_frozen": True, "headline_n296": 0,
         "range_branches": [["N<=100", 1, "dsr.note"], ["N=296..48577", 0, "dsr.note"]],
         "disagreement_Ns": [46, 296]},
        trace, trace_ok,
        "docs/audit_hardening_survivor_counts.json generated by tools/derive_survivor_counts.py"))

    stale = [s for s in STALE_PHRASES if s in text]
    checks.append(check(
        "ah1_no_stale_survivor_phrases",
        "no withdrawn survivor phrase survives on the page",
        [], stale, not stale,
        "candidate phrases: %s" % ", ".join(repr(s) for s in STALE_PHRASES)))

    # ---------------- AH-2 ----------------
    by_id = {}
    for row in hub["strategies"]:
        rid = row.get("id") or row.get("strategy_id")
        if rid in FIVE_IDS:
            by_id[rid] = row
    kyt_actual = {k: by_id.get(k, {}).get("cost_bps_rt") for k in FIVE_IDS[:4]}
    kyt_expected = {k: 20 for k in FIVE_IDS[:4]}
    checks.append(check(
        "ah2_hub_kyt_costs",
        "strategies_hub.json charges KYT-01..04 at 20 bps round-trip",
        kyt_expected, kyt_actual, kyt_actual == kyt_expected,
        "docs/strategies_hub.json rows[%s].cost_bps_rt" % ", ".join(FIVE_IDS[:4])))

    fu = by_id.get("FU_MULTI_TREND", {})
    fu_val = fu.get("cost_bps_rt")
    fu_actual = {"cost_bps_rt": fu_val, "type": type(fu_val).__name__ if fu_val is not None else "null"}
    checks.append(check(
        "ah2_hub_fu_cost_explicit",
        "FU_MULTI_TREND carries an explicit numeric cost_bps_rt (null cannot read as zero)",
        {"cost_bps_rt": "non-null int", "not": "null"}, fu_actual,
        isinstance(fu_val, int) and not isinstance(fu_val, bool),
        "docs/strategies_hub.json row FU_MULTI_TREND"))

    page_tokens = {
        "kyt_20": "KYT-01..04 each carry cost_bps_rt=20" in text,
        "fu_8": "FU_MULTI_TREND now carries an explicit cost_bps_rt=8" in text,
        "no_op_refuted": 'The "zero-cost survivors" claim is false' in text or "not a no-op" in text,
    }
    checks.append(check(
        "ah2_page_states_costs",
        "the page states the hub costs (KYT=20, FU=8) and refutes the no-op claim",
        {"kyt_20": True, "fu_8": True, "no_op_refuted": True}, page_tokens,
        all(page_tokens.values()), "T3 cost paragraph on docs/audit_hardening.html"))

    fte = find_fte_repo()
    fixture = run_gate_fixture(fte) if fte else {"error": "cost_gate_validation.py not found"}
    tests = run_gate_tests(fte) if fte else {"error": "cost_gate_validation.py not found"}
    fixture_ok = (fixture.get("fu_null", {}).get("raised") == "MissingCostError"
                  and fixture.get("fu_absent", {}).get("raised") == "MissingCostError"
                  and fixture.get("fu_8", {}).get("resolved") == 8.0
                  and fixture.get("kyt_20", {}).get("resolved") == 20.0
                  and tests.get("exit") == 0)
    checks.append(check(
        "ah2_gate_rejects_null",
        "the cost gate raises MissingCostError on a null/absent cost and resolves the real rows",
        {"fu_null": "MissingCostError", "fu_absent": "MissingCostError",
         "fu_8": 8.0, "kyt_20": 20.0, "unit_tests_exit": 0},
        {"fu_null": fixture.get("fu_null", {}).get("raised") or fixture.get("fu_null"),
         "fu_absent": fixture.get("fu_absent", {}).get("raised") or fixture.get("fu_absent"),
         "fu_8": fixture.get("fu_8", {}).get("resolved"),
         "kyt_20": fixture.get("kyt_20", {}).get("resolved"),
         "unit_tests_exit": tests.get("exit"),
         "unit_tests_tail": tests.get("tail")},
        fixture_ok,
        "tools/pick_rigor_gates.py -> tools/cost_gate_validation.resolve_row_cost in %s at %s"
        % (fte, fte_head(fte) if fte else "n/a")))

    gate_paths = ([os.path.join(fte, "tools", "pick_rigor_gates.py"),
                   os.path.join(fte, "tools", "cost_gate_validation.py")] if fte else [])
    gate_hits = scan_zero_defaults(gate_paths)
    audit_js_ok = "if (!isFiniteNumber(value)) return \"Unavailable\";" in _read(AUDIT_JS)
    checks.append(check(
        "ah2_no_null_to_zero_on_gate_path",
        "no zero-default can price a null cost at 0 on the gate path, and the page renders non-finite costs as Unavailable",
        {"gate_zero_defaults": [], "audit_js_non_finite_is_unavailable": True},
        {"gate_zero_defaults": gate_hits, "audit_js_non_finite_is_unavailable": audit_js_ok,
         "files_scanned": [os.path.relpath(p, ROOT) if p.startswith(ROOT) else p for p in gate_paths] + ["docs/audit.js"]},
        not gate_hits and audit_js_ok,
        "regex scan for .get('cost_bps_rt', 0) and 'cost_bps_rt ... or 0' in the two gate files"))

    return checks, gt, art


def estate_residuals():
    """Non-gating: other tools that still default a missing cost to 0.

    Recorded so the finding is not hidden. None of these is on the gate path and
    none can turn a null hub-row cost into a cost-gate pass; the five rows under
    AH-2 no longer carry a null cost at all.
    """
    fte = find_fte_repo()
    if not fte:
        return []
    skip = {"pick_rigor_gates.py", "cost_gate_validation.py"}
    hits = []
    tools = os.path.join(fte, "tools")
    for name in sorted(os.listdir(tools)):
        if not name.endswith(".py") or name in skip:
            continue
        path = os.path.join(tools, name)
        for i, line in enumerate(_read(path).splitlines(), 1):
            if "cost_bps" not in line:
                continue
            if any(p.search(line) for p in ZERO_DEFAULT_PATTERNS):
                hits.append({"file": "tools/" + name, "line": i, "text": line.strip()})
    return hits


def run_entry(checks, gt, art, banner_state, removed_on, page_sha_before, page_sha_after):
    today = _dt.date.today().isoformat()
    failed = [c["id"] for c in checks if c["status"] != "PASS"]
    return {
        "run": 2,
        "date": today,
        "kind": "final gate (AH-1 + AH-2)",
        "verdict": "PASS" if not failed else "FAIL",
        "failed_checks": failed,
        "banner": {
            "id": BANNER_ID,
            "state": banner_state,
            "removed_on": removed_on,
            "gated_by": [c["id"] for c in checks],
            "page_sha256_before": page_sha_before,
            "page_sha256_after": page_sha_after,
            "page_sha256_domain": "git blob (LF-normalized); equals: git show <rev>:docs/audit_hardening.html | sha256sum",
        },
        "checks": checks,
        "frozen_sources": {
            "record": "docs/gate_thresholds.json",
            "frozen_at": gt["frozen_at"],
            "dsr_threshold": gt["dsr"]["threshold"],
            "keys": ["dsr.threshold", "dsr.trial_count_sensitivity", "dsr.note"],
            "survivor_numbers": [
                {"N": N, "survivors": v, "source_key": 'dsr.trial_count_sensitivity."%d"' % N}
                for N, v in sorted((int(k), v) for k, v in gt["dsr"]["trial_count_sensitivity"].items())
            ] + [
                {"N_range": "N<=100", "survivors": 1, "source_key": "dsr.note"},
                {"N_range": "N=296..48577", "survivors": 0, "source_key": "dsr.note"},
            ],
            "page_copies_from": "docs/audit_hardening_survivor_counts.json (generated_at %s)" % art["generated_at"],
        },
        "residual_findings": {
            "gating": False,
            "null_to_zero_paths_outside_gate": estate_residuals(),
            "note": ("Other tools still default a missing per-row/per-trade cost to 0 "
                     "(forward marks, row reconcile, theory-lab marks, forward-progress "
                     "rendering). None is on the cost-gate path, none can turn a null "
                     "hub-row cost into a gate pass, and the five AH-2 rows carry no null. "
                     "Recorded so the gap is visible; it does not contradict AH-1 or AH-2."),
        },
        "artifacts_touched": [],
    }


def find_banner_span(raw):
    start = raw.find('<div id="%s"' % BANNER_ID)
    if start < 0:
        return None
    depth = 0
    for m in re.finditer(r"<div\b|</div>", raw[start:]):
        if m.group(0).startswith("</"):
            depth -= 1
            if depth == 0:
                return start, start + m.end()
        else:
            depth += 1
    raise SystemExit("unbalanced banner markup")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--final-gate", action="store_true", help="run checks, remove the banner iff green, write the record")
    ap.add_argument("--check", action="store_true", help="re-run checks and exit 1 if the stored record disagrees")
    args = ap.parse_args(argv)

    checks, gt, art = build_checks()
    failed = [c for c in checks if c["status"] != "PASS"]
    width = max(len(c["id"]) for c in checks)
    for c in checks:
        print("%-*s %s" % (width, c["id"], c["status"]))
        if c["status"] != "PASS":
            print("    expected: %r" % (c["expected"],))
            print("    actual:   %r" % (c["actual"],))
    print("\n%d/%d gating checks passed" % (len(checks) - len(failed), len(checks)))

    if args.check:
        record = _load(RECORD)
        stored = (record.get("verification_runs") or [{}])[-1]
        banner_state = "PRESENT" if (BANNER_ID in _read(PAGE)) else "REMOVED"
        stored_state = (stored.get("banner") or {}).get("state")
        ok = (stored.get("verdict") == ("PASS" if not failed else "FAIL")
              and stored.get("failed_checks") == [c["id"] for c in failed]
              and stored_state == ("RETAINED" if banner_state == "PRESENT" else "REMOVED"))
        print("banner on page:", banner_state, "| record:", stored_state)
        print("record check:", "MATCH" if ok else "STALE")
        return 0 if ok else 1

    if not args.final_gate:
        return 0 if not failed else 1

    record = _load(RECORD)
    page_sha_before = page_sha256()
    raw = _read(PAGE)
    span = find_banner_span(raw)
    if not failed and span:
        start, end = span
        tail = raw[end:end + 1]
        new_raw = raw[:start] + (raw[end + 1:] if tail == "\n" else raw[end:])
        with open(PAGE, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_raw)
    page_sha_after = page_sha256()
    banner_gone = find_banner_span(_read(PAGE)) is None
    if banner_gone and not failed:
        banner_state = "REMOVED"
    elif banner_gone:
        banner_state = "REMOVED_EARLIER_FAILING"
    else:
        banner_state = "RETAINED"
    prev = (record.get("verification_runs") or [{}])[-1].get("banner") or {}
    removed_on = (prev.get("removed_on") if banner_state == "REMOVED" else None) or (
        _dt.date.today().isoformat() if banner_state == "REMOVED" else None)
    # keep the first observed pre-removal hash; a re-run on an already-clean page
    # would otherwise overwrite the only evidence that the banner was ever there.
    preserved_before = page_sha_before
    if (banner_state == "REMOVED" and prev.get("state") == "REMOVED"
            and prev.get("page_sha256_before") not in (None, prev.get("page_sha256_after"))):
        preserved_before = prev["page_sha256_before"]

    entry = run_entry(checks, gt, art, banner_state, removed_on, preserved_before, page_sha_after)
    entry["artifacts_touched"] = [
        "docs/audit_hardening.html",
        "docs/audit_hardening_verification.json",
        "tools/verify_audit_hardening.py",
        "tests/test_audit_hardening_page_counts.py",
        "tests/test_audit_hardening_ah2_claims.py",
    ]
    record.setdefault("schema", "audit-hardening-verification/v1")
    record["current_status"] = "REMEDIATED_VERIFIED" if not failed else "OUTSTANDING"
    record["current_run_date"] = entry["date"]
    record["run_history_note"] = (
        "headline, confirmed, action and owner_action are run 1 (the 2026-12-07 pre-fix "
        "audit) preserved verbatim: they are what the fixes answer, not the current state. "
        "verification_runs[-1] is the current verdict.")
    runs = [r for r in record.get("verification_runs") or [] if r.get("run") != 2]
    runs.append(entry)
    runs.sort(key=lambda r: r.get("run", 0))
    record["verification_runs"] = runs
    with open(RECORD, "w", encoding="utf-8", newline="") as fh:
        json.dump(record, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("banner:", entry["banner"]["state"], "| page sha256:", page_sha_after)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
