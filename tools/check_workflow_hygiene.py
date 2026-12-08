#!/usr/bin/env python3
"""Workflow hygiene gate for eltonaguiar/findtorontoevents_antigravity.ca.

Fails when a GitHub Actions workflow exhibits one of six defect classes that
each survived in this repository for weeks without any CI signal:

  H1 undefined-secret    secrets.X where X is not a repo secret, not a builtin,
                         and has no `||` fallback -> resolves to empty string
  H2 dead-workflow-run   on.workflow_run.workflows names a workflow that does
                         not exist -> that trigger can never fire
  H3 nonce-cache-key     actions/cache key contains github.run_id -> the exact
                         key can never match; a new entry is written every run
  H4 asymmetric-concurrency  a literal concurrency group shared by >1 workflow
                         where cancel-in-progress differs -> one can kill the other
  H5 dead-path-filter    push/pull_request paths entry naming a path that does
                         not exist at the repo root (negations `!` excluded)
  H6 duplicate-concurrency  more than one `concurrency:` block in one workflow
                         file. A job-level block does not inherit the
                         workflow-level flag and cannot switch off run-level
                         cancellation, so the second block is a second,
                         silently authoritative source of truth (asterdex: the
                         workflow said true, the job said `event == 'push'`,
                         and the true one won)

Why the run_id check exists in this shape: `pead-cache-${{ hashFiles(...) }}-
${{ github.run_id }}` passes every "does the key hash its inputs" test while
never hitting cache. H3 therefore looks for `run_id` anywhere in the key, not
for the absence of `hashFiles()`.

Usage
  python tools/check_workflow_hygiene.py --repo OWNER/REPO --json out.json
  python tools/check_workflow_hygiene.py --repo OWNER/REPO \\
      --baseline tools/workflow_hygiene_baseline.json --strict-baseline
  python tools/check_workflow_hygiene.py --snapshot wf_texts.json \\
      --facts facts.json --baseline b.json      # fully offline (tests)
  python tools/check_workflow_hygiene.py --repo OWNER/REPO \\
      --update-baseline tools/workflow_hygiene_baseline.json

Gating model (this is what CI runs)
  Every finding gets a fingerprint. With --baseline, findings whose fingerprint
  is in the allowlist are *known* (reported, not fatal) and everything else is
  *new* (fatal). --strict-baseline additionally fails when an allowlisted entry
  no longer reproduces, so the allowlist can only shrink: fixing a defect
  requires deleting its entry in the same commit, and re-introducing it
  afterwards fails instead of hiding behind a stale grandfather. Without
  --baseline every finding is new, which is the pre-wiring behaviour.

H1 granularity: fingerprints are per secret NAME by default (--h1-granularity
name). One undefined name used in 12 workflows is one decision ("define it or
stop referencing it"), so gating per pair would fail 12 times for one defect and
would also fail every new legitimate use of a known-missing name. Per-pair is
available for reporting comparison; the baseline file records which one it was
built with and the run refuses a mismatched granularity.

Exit codes: 0 clean, 1 gate failure (new findings, or stale entries under
--strict-baseline), 2 setup error (fetch/parse/granularity mismatch).

Requires pyyaml. Network access is only needed when --snapshot/--facts are not
supplied; the token (GH_TOKEN or GITHUB_TOKEN) is optional for a public repo and
required only to enumerate secrets (H1), which GitHub exposes to admins only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

BUILTIN_SECRETS = {"GITHUB_TOKEN"}
API = "https://api.github.com"

CLASSES = ("H1_undefined_secret", "H2_dead_workflow_run", "H3_nonce_cache_key",
           "H4_asymmetric_concurrency", "H5_dead_path_filter",
           "H6_duplicate_concurrency")

# A block header at any indent (workflow = 0, job = 4+): `concurrency:` alone on
# its line, or the flow-mapping form `concurrency: {group: x, ...}`. An inline
# scalar (`concurrency: true`) is not valid schema and is deliberately not
# counted; the other classes would not read it either.
CONCURRENCY_BLOCK = re.compile(r"^(\s*)concurrency:\s*(\{[^}]*\})?\s*(#.*)?$")


def load_yaml():
    try:
        import yaml
    except ImportError:
        sys.exit("pyyaml is required: pip install pyyaml")
    return yaml


# --------------------------------------------------------------------------- #
# fetching
# --------------------------------------------------------------------------- #
def _token():
    for var in ("GH_TOKEN", "GITHUB_TOKEN"):
        t = os.environ.get(var)
        if t:
            return t
    return None


def api_get(path: str):
    """GET {API}/{path}. Returns parsed JSON, or None on 404/403 (not visible)."""
    req = urllib.request.Request(API + path)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "check-workflow-hygiene")
    tok = _token()
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    try:
        with urllib.request.urlopen(req, timeout=60) as fh:
            return json.loads(fh.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403, 404):
            # secrets are admin-only and a missing/expired token answers 401: both mean
            # "this caller cannot see it", which is a coverage statement, not a crash
            return None
        raise RuntimeError("GET %s -> HTTP %d" % (path, exc.code))
    except urllib.error.URLError as exc:
        raise RuntimeError("GET %s -> %s" % (path, exc.reason))


def list_workflows(repo: str):
    """[(name, path, state)] for every workflow record, or raise RuntimeError."""
    out, page = [], 1
    while True:
        d = api_get("/repos/%s/actions/workflows?per_page=100&page=%d" % (repo, page))
        if d is None:
            raise RuntimeError("workflow list for %s is not readable" % repo)
        wfs = d.get("workflows", [])
        out.extend((w.get("name", ""), w.get("path", ""), w.get("state", "")) for w in wfs)
        if len(wfs) < 100:
            break
        page += 1
    return out


def is_real_workflow_path(path: str) -> bool:
    """`dynamic/copilot-swe-agent/copilot` et al. are platform pseudo-workflows."""
    return path.startswith(".github/workflows/")


def fetch_snapshot(repo: str, ref: str, workflows):
    """{path: text} for real workflow files plus the list nobody could fetch."""
    texts, stale_records, errors = {}, [], []
    for _name, path, _state in workflows:
        if not is_real_workflow_path(path):
            continue
        url = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, ref, path)
        try:
            with urllib.request.urlopen(url, timeout=60) as fh:
                texts[path] = fh.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                # The API keeps a record after the file is deleted from the branch.
                stale_records.append(path)
            else:
                errors.append("%s -> HTTP %d" % (path, exc.code))
        except Exception as exc:  # noqa: BLE001 - network
            errors.append("%s -> %s" % (path, exc))
    return texts, sorted(stale_records), sorted(errors)


def repo_facts(repo: str):
    # None means "not readable by this caller" and is different from an empty list:
    # an unreadable list leaves H1/H5 unverified, and a gate that silently reports
    # "clean" because it could not look is the defect this file exists to prevent.
    facts = {"secret_names": None, "workflow_names": [], "root_entries": None,
             "workflow_states": {}, "workflows": [],
             "secrets_visible": False, "root_visible": False}
    for name, path, state in list_workflows(repo):
        facts["workflow_names"].append(name)
        facts["workflow_states"][os.path.basename(path)] = state
        facts["workflows"].append({"name": name, "path": path, "state": state})
    facts["workflow_names"] = sorted(set(facts["workflow_names"]))
    d = api_get("/repos/%s/actions/secrets?per_page=100" % repo)
    if d is not None:
        page, names = 1, [s["name"] for s in d.get("secrets", [])]
        while len(d.get("secrets", [])) == 100:
            page += 1
            d = api_get("/repos/%s/actions/secrets?per_page=100&page=%d" % (repo, page)) or {}
            names.extend(s["name"] for s in d.get("secrets", []))
        facts["secret_names"] = sorted(set(names))
        facts["secrets_visible"] = True
    d = api_get("/repos/%s/git/trees/main" % repo)
    if d is not None:
        facts["root_entries"] = sorted(t["path"] for t in d.get("tree", []))
        facts["root_visible"] = True
    return facts


# --------------------------------------------------------------------------- #
# checks  (detection semantics unchanged from the verified 2026-12-07 run)
# --------------------------------------------------------------------------- #
def check(texts: dict, facts: dict):
    yaml = load_yaml()
    findings = {k: [] for k in CLASSES}
    findings["parse_error"] = []
    secret_names_raw = facts.get("secret_names")
    secret_names = set(secret_names_raw or [])
    workflow_names = set(facts.get("workflow_names") or [])
    root_entries = set(facts.get("root_entries") or [])
    groups = {}

    for path, text in sorted(texts.items()):
        wf = os.path.basename(path)
        # H6: at most one concurrency block per file. Counted on the raw text
        # because a duplicate top-level `concurrency:` key is silently collapsed
        # by every YAML parser, and a job-level one is invisible to the workflow
        # mapping the other checks read.
        blocks = [(n, len(m.group(1))) for n, line in enumerate(text.splitlines(), 1)
                  for m in (CONCURRENCY_BLOCK.match(line),) if m]
        if len(blocks) > 1:
            findings["H6_duplicate_concurrency"].append(
                {"workflow": wf, "count": len(blocks),
                 "blocks": [{"line": n, "indent": ind} for n, ind in blocks]})
        try:
            doc = yaml.safe_load(text) or {}
        except Exception as exc:  # noqa: BLE001 - a broken file is its own finding
            findings["parse_error"].append({"workflow": wf, "error": str(exc)[:120]})
            continue
        # H1: undefined secrets without a fallback. Skipped when the secret list is
        # unreadable (None) - with an empty set every reference looks undefined, which
        # turned one unverified class into 774 fabricated findings and 634 "new" ones.
        for line in text.splitlines() if secret_names_raw is not None else []:
            for m in re.finditer(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", line):
                name = m.group(1)
                if name in secret_names or name in BUILTIN_SECRETS:
                    continue
                if "||" in line:
                    continue
                findings["H1_undefined_secret"].append(
                    {"workflow": wf, "secret": name, "line": line.strip()[:140]})
        on = doc.get("on") or doc.get(True) or {}
        jobs = doc.get("jobs") or {}
        if not isinstance(jobs, dict):
            continue
        # H2: dead workflow_run targets
        if isinstance(on, dict) and "workflow_run" in on:
            wr = on["workflow_run"] or {}
            targets = wr.get("workflows") if isinstance(wr, dict) else wr
            if isinstance(targets, str):
                targets = [targets]
            for t in targets or []:
                if t not in workflow_names:
                    findings["H2_dead_workflow_run"].append({"workflow": wf, "target": t})
        # H3: cache keyed on a per-run nonce
        for jn, job in jobs.items():
            if not isinstance(job, dict):
                continue
            for st in job.get("steps") or []:
                if not isinstance(st, dict):
                    continue
                uses = str(st.get("uses") or "")
                if uses.startswith("actions/cache"):
                    key = str((st.get("with") or {}).get("key") or "")
                    if "run_id" in key:
                        findings["H3_nonce_cache_key"].append(
                            {"workflow": wf, "job": jn, "key": key[:120]})
        # H5: path filters naming a non-existent root entry
        if isinstance(on, dict) and root_entries:
            for trig in ("push", "pull_request"):
                cfg = on.get(trig)
                if not isinstance(cfg, dict):
                    continue
                for p in list(cfg.get("paths") or []) + list(cfg.get("paths-ignore") or []):
                    # negations and glob patterns are legitimate and cannot be resolved
                    # to a single root entry - only concrete paths are checked
                    if p.startswith("!") or "*" in p or "?" in p:
                        continue
                    head = p.split("/")[0]
                    if head and head not in root_entries:
                        findings["H5_dead_path_filter"].append(
                            {"workflow": wf, "trigger": trig, "path": p})
        # H4: collect literal concurrency groups
        c = doc.get("concurrency")
        if isinstance(c, dict):
            g = str(c.get("group") or "")
            if g and "{{" not in g:
                groups.setdefault(g, []).append(
                    {"workflow": wf, "cancel": str(c.get("cancel-in-progress")).lower() == "true"})
    for g, members in groups.items():
        if len(members) > 1 and len({m["cancel"] for m in members}) > 1:
            findings["H4_asymmetric_concurrency"].append({"group": g, "members": members})
    return findings


# --------------------------------------------------------------------------- #
# fingerprints and baseline
# --------------------------------------------------------------------------- #
def fingerprints(findings: dict, h1_granularity: str = "name"):
    """{class: [(fingerprint, finding)]} - stable across unrelated edits."""
    out = {}
    for cls in CLASSES:
        seen = {}
        items = []
        for f in findings.get(cls, []):
            if cls == "H1_undefined_secret":
                fp = ("H1|%s" % f["secret"]) if h1_granularity == "name" \
                    else ("H1|%s|%s" % (f["workflow"], f["secret"]))
            elif cls == "H2_dead_workflow_run":
                fp = "H2|%s|%s" % (f["workflow"], f["target"])
            elif cls == "H3_nonce_cache_key":
                base = "H3|%s|%s|%s" % (f["workflow"], f["job"], f["key"])
                # two cache steps with the same key in one job are two findings and
                # both must be baselined, but the ordinal must not move when a step
                # is inserted elsewhere -> count occurrences, do not index steps
                seen[base] = seen.get(base, 0) + 1
                fp = "%s#%d" % (base, seen[base])
            elif cls == "H4_asymmetric_concurrency":
                fp = "H4|%s" % f["group"]
            elif cls == "H6_duplicate_concurrency":
                # one finding per file, so the ordinal of the blocks cannot make
                # the fingerprint drift as lines move
                fp = "H6|%s" % f["workflow"]
            else:
                fp = "H5|%s|%s|%s" % (f["workflow"], f["trigger"], f["path"])
            items.append((fp, f))
        out[cls] = items
    return out


def display_path(p: str) -> str:
    """Repo-relative when it is inside the checkout: the committed report is portable."""
    if not p:
        return p
    try:
        rel = os.path.relpath(p)
    except ValueError:
        return p.replace("\\", "/")
    return (p if rel.startswith("..") else rel).replace("\\", "/")


def load_baseline(path: str):
    d = json.load(open(path, encoding="utf-8"))
    allowed = {cls: set(d.get("allowed", {}).get(cls, [])) for cls in CLASSES}
    return d, allowed


def write_baseline(path: str, repo: str, report: dict, fps: dict, h1_granularity: str):
    doc = {
        "version": 1,
        "tool": "tools/check_workflow_hygiene.py",
        "repo": repo,
        "h1_granularity": h1_granularity,
        "rationale": (
            "Allowlist of workflow defects that predate the gate (2026-12-07). "
            "CI fails on any finding NOT listed here, and --strict-baseline fails "
            "when a listed entry no longer reproduces, so this file can only shrink. "
            "Fixing a defect means deleting its entry; re-introducing it then fails. "
            "H1 entries are secret NAMES: one undefined name is one decision, "
            "however many workflows reference it."
        ),
        "generated_from": {
            "total_findings": report["total_findings"],
            "counts": report["counts"],
            "workflows_scanned": report["workflows_scanned"],
        },
        "allowed": {cls: sorted({fp for fp, _ in fps[cls]}) for cls in CLASSES},
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=False)
        fh.write("\n")
    return doc


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def build_report(texts, facts, findings, fetcher):
    counts = {k: len(findings[k]) for k in CLASSES}
    counts["parse_error"] = len(findings.get("parse_error", []))
    total = sum(counts[k] for k in CLASSES)
    h1_names = {x["secret"] for x in findings["H1_undefined_secret"]}
    states = facts.get("workflow_states") or {}
    active_names = {x["secret"] for x in findings["H1_undefined_secret"]
                    if states.get(x["workflow"]) == "active"}
    return {
        "repo": fetcher["repo"],
        "ref": fetcher["ref"],
        "workflows_listed": fetcher["workflows_listed"],
        "workflows_scanned": len(texts),
        "defined_secrets": (None if facts.get("secret_names") is None
                            else len(facts["secret_names"])),
        "known_workflow_names": len(facts.get("workflow_names") or []),
        "counts": counts,
        "total_findings": total,
        "H1_distinct_secret_names": len(h1_names),
        "H1_distinct_names_in_active_workflows": len(active_names),
        "unfetchable_stale_records": fetcher["stale_records"],
        "findings": findings,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--ref", default="main")
    ap.add_argument("--snapshot", help="JSON dict {path: text}; omit to fetch from GitHub")
    ap.add_argument("--facts", help="JSON repo facts {secret_names, workflow_names, "
                                    "root_entries, workflow_states}; omit to fetch")
    ap.add_argument("--save-facts", help="write the fetched facts here (for --facts reuse)")
    ap.add_argument("--json", help="write the full report here")
    ap.add_argument("--baseline", help="allowlist of known findings")
    ap.add_argument("--update-baseline", metavar="PATH",
                    help="write the current findings as the allowlist at PATH and exit 0")
    ap.add_argument("--strict-baseline", action="store_true",
                    help="fail when an allowlisted entry no longer reproduces (ratchet)")
    ap.add_argument("--h1-granularity", choices=["name", "pair"], default="name")
    ap.add_argument("--allow-missing-h1", action="store_true",
                    help="treat an unreadable secret list as 'H1 not verified' instead of "
                         "a setup error (CI without an admin token)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    # ---- facts ----------------------------------------------------------
    if a.facts:
        facts = json.load(open(a.facts, encoding="utf-8"))
        facts.setdefault("workflow_states", {})
        if facts.get("workflows"):
            workflows = [(w["name"], w["path"], w.get("state", "")) for w in facts["workflows"]]
        else:
            # hand-written facts for tests: the texts supply the path list
            paths = sorted(json.load(open(a.snapshot, encoding="utf-8"))) if a.snapshot else []
            workflows = [(os.path.basename(p), p, "") for p in paths]
        # a hand-written facts file need not enumerate the API's stale records
        workflows_listed = facts.get("workflows_listed", len(workflows))
    else:
        try:
            listed = list_workflows(a.repo)
        except RuntimeError as exc:
            print("setup error: %s" % exc, file=sys.stderr)
            return 2
        workflows_listed = len(listed)
        try:
            facts = repo_facts(a.repo)
        except RuntimeError as exc:
            print("setup error: %s" % exc, file=sys.stderr)
            return 2
        if a.save_facts:
            json.dump(facts, open(a.save_facts, "w", encoding="utf-8"), indent=1)
        workflows = listed

    unverified = []
    if facts.get("secret_names") is None:
        unverified.append(("H1_undefined_secret",
                           "secret list not readable (needs a token with admin on %s)" % a.repo))
    if facts.get("root_entries") is None:
        unverified.append(("H5_dead_path_filter", "root listing not readable"))
    if unverified and not a.allow_missing_h1:
        for cls, why in unverified:
            print("setup error: %s: %s. Pass --allow-missing-h1 to run the classes that "
                  "are verifiable and report these as unverified." % (cls, why), file=sys.stderr)
        return 2
    for cls, why in unverified:
        print("warning: %s NOT verified in this run - %s" % (cls, why), file=sys.stderr)

    # ---- texts ----------------------------------------------------------
    stale_records = []
    if a.snapshot:
        texts = json.load(open(a.snapshot, encoding="utf-8"))
    else:
        try:
            texts, stale_records, errors = fetch_snapshot(a.repo, a.ref, workflows)
        except RuntimeError as exc:
            print("setup error: %s" % exc, file=sys.stderr)
            return 2
        if errors:
            # a silent coverage shrink is the exact failure this gate exists to catch
            print("setup error: could not fetch %d workflow files: %s"
                  % (len(errors), "; ".join(errors[:5])), file=sys.stderr)
            return 2
    real_listed = sum(1 for w in workflows if is_real_workflow_path(w[1])) if workflows else len(texts)
    if real_listed and len(texts) < 0.9 * real_listed:
        print("setup error: scanned %d of %d workflow files - refusing to report on a "
              "partial snapshot" % (len(texts), real_listed), file=sys.stderr)
        return 2

    findings = check(texts, facts)
    fetcher = {"repo": a.repo, "ref": a.ref, "workflows_listed": workflows_listed,
               "stale_records": stale_records}
    report = build_report(texts, facts, findings, fetcher)
    class_status = {cls: dict(unverified).get(cls) or "verified" for cls in CLASSES}
    unverified_classes = {cls for cls, st in class_status.items() if st != "verified"}
    report["class_status"] = class_status
    fps = fingerprints(findings, a.h1_granularity)

    # ---- baseline diff --------------------------------------------------
    baseline_path = a.baseline
    if a.update_baseline:
        doc = write_baseline(a.update_baseline, a.repo, report, fps, a.h1_granularity)
        if not a.quiet:
            print("baseline written: %s (%s entries)"
                  % (a.update_baseline,
                     ", ".join("%s=%d" % (c.split("_")[0], len(doc["allowed"][c])) for c in CLASSES)))
        if a.json:
            json.dump(report, open(a.json, "w", encoding="utf-8"), indent=1)
        return 0

    new_items, stale = [], []
    allowed = None
    if baseline_path:
        if not os.path.isfile(baseline_path):
            print("setup error: baseline %s does not exist" % baseline_path, file=sys.stderr)
            return 2
        bdoc, allowed = load_baseline(baseline_path)
        if bdoc.get("h1_granularity", "name") != a.h1_granularity:
            print("setup error: baseline was built with H1 granularity %r, this run uses %r"
                  % (bdoc.get("h1_granularity"), a.h1_granularity), file=sys.stderr)
            return 2
        for cls in CLASSES:
            for fp, f in fps[cls]:
                if fp not in allowed[cls]:
                    new_items.append({"class": cls, "fingerprint": fp, "finding": f})
            if cls in unverified_classes:
                # a class this run could not look at cannot have "fixed" anything
                continue
            current = {fp for fp, _ in fps[cls]}
            for fp in sorted(allowed[cls] - current):
                stale.append({"class": cls, "fingerprint": fp})
    else:
        for cls in CLASSES:
            for fp, f in fps[cls]:
                new_items.append({"class": cls, "fingerprint": fp, "finding": f})

    report["gate"] = {
        "mode": "new-vs-baseline" if baseline_path else "all-findings",
        "baseline": display_path(baseline_path),
        "h1_granularity": a.h1_granularity,
        "strict_baseline": bool(a.strict_baseline),
        "new_count": len(new_items),
        "stale_count": len(stale),
        "class_status": class_status,
        "coverage": ("full" if not unverified_classes else
                     "partial: %s unverified" % ",".join(sorted(unverified_classes))),
    }
    report["new"] = new_items
    report["stale"] = stale if baseline_path else []
    failed = bool(new_items) or (a.strict_baseline and bool(stale))
    report["gate"]["verdict"] = "fail" if failed else "pass"

    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)

    if not a.quiet:
        print("workflows scanned: %d of %d listed | defined secrets: %s | workflow names: %d"
              % (len(texts), report["workflows_listed"],
                 report["defined_secrets"] if report["defined_secrets"] is not None else "n/a",
                 len(facts.get("workflow_names") or [])))
        for cls in CLASSES:
            n = report["counts"][cls]
            newn = sum(1 for x in new_items if x["class"] == cls)
            flag = "  <-- %d NEW" % newn if newn else ""
            print("  %-26s %3d findings%s" % (cls, n, flag))
            for item in (new_items if baseline_path else [])[:3]:
                if item["class"] == cls:
                    print("      NEW %s" % json.dumps(item["finding"])[:150])
        print("H1 distinct secret names: %d (active workflows only: %d)"
              % (report["H1_distinct_secret_names"],
                 report["H1_distinct_names_in_active_workflows"]))
        print("TOTAL FINDINGS: %d" % report["total_findings"])
        if report["unfetchable_stale_records"]:
            print("note: %d workflow file(s) are deleted on %s but the API still lists them: %s"
                  % (len(report["unfetchable_stale_records"]), a.ref,
                     ", ".join(os.path.basename(p) for p in report["unfetchable_stale_records"])))
        if baseline_path:
            print("gate: %d new, %d allowlisted, %d stale -> %s"
                  % (len(new_items), report["total_findings"] - len(new_items), len(stale),
                     report["gate"]["verdict"].upper()))
            if stale and a.strict_baseline:
                print("stale allowlist entries (delete these from %s):" % baseline_path)
                for s in stale:
                    print("    %s" % s["fingerprint"])
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
