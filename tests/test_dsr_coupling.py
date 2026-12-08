#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acceptance tests for measure_dsr_dispersion.py --couple.

The gate exists because the dispersion snapshot goes stale on its own: the tracked
ledger gains trades hourly, nothing in CI regenerates the artifact, and
check_dsr_pins.py cannot see the drift (it only proves the sensitivity's pin still
cites the measurement on disk - a self-consistency check, not a freshness check).
CI cannot measure the gitignored canonical ledger, but it can see whether the
commit moved docs/all_trades.json. --couple enforces that in the diff:

  ledger changed, measurement unchanged        -> FAIL, both sd values named
  ledger changed, measurement regenerated      -> PASS (only if it describes the ledger)
  ledger changed, measurement touched/stale    -> FAIL (a generated_at bump is not a fix)
  ledger changed, measurement deleted          -> FAIL
  measurement-only change (a tool fix)         -> PASS
  neither changed (unrelated work)             -> PASS
  no base / unresolvable base                  -> exit 2 (cannot evaluate, never a pass)
  base branch advanced its own ledger          -> PASS (merge-base diff, no false positive)

The last case is a mutation test over the REAL ledger: it replays the documented
2026-12-08 delta (106,781 trades / sd 0.1734994090294762 -> 106,785 / sd
0.17357989880435423) from the commits that carry those blobs, and asserts the gate
fails naming both values. It SKIPS on a checkout that does not have those objects.

Run:  python tests/test_dsr_coupling.py
Prints one PASS/FAIL/SKIP line per case and exits 1 if any executable case fails.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
TOOL = os.path.join(TOOLS, "measure_dsr_dispersion.py")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "gates.yml")

RESULTS = []
GIT = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"


def record(name, passed, detail="", skip=False):
    RESULTS.append((name, passed, skip))
    print("%-72s %s%s" % (name, "SKIP" if skip else ("PASS" if passed else "FAIL"),
                          ("" if passed or skip else ": " + detail)))


# ------------------------------------------------------------------ fixtures
def _value(strategy, i, variant):
    """Deterministic net_pct with a per-strategy scale, so the cross-sectional sd
    of per-trade Sharpe is a real number that moves when the ledger moves."""
    scale = {"A": 1.0, "B": 2.0, "C": 3.0 + 0.2 * variant}[strategy]
    return round(scale * math.sin(i * 0.7) + 0.05 * variant * (i % 3), 6)


def ledger_doc(variant=1, n=40):
    trades = []
    for strategy in ("A", "B", "C"):
        for i in range(n):
            trades.append({
                "strategy_id": "S-" + strategy,
                "entry_ts": "2026-12-01T00:00:00Z",
                "exit_ts": "2026-12-01T01:00:00Z",
                "net_pct": _value(strategy, i, variant),
            })
    return {"trades": trades}


def new_repo():
    d = tempfile.mkdtemp(prefix="dsr-couple-")
    subprocess.run([GIT, "init", "-q", "-b", "main"], cwd=d, check=True)
    subprocess.run([GIT, "config", "user.email", "gate@example.invalid"], cwd=d, check=True)
    subprocess.run([GIT, "config", "user.name", "gate"], cwd=d, check=True)
    subprocess.run([GIT, "config", "core.autocrlf", "false"], cwd=d, check=True)
    return d


def write_ledger(repo, variant):
    os.makedirs(os.path.join(repo, "docs"), exist_ok=True)
    with open(os.path.join(repo, "docs", "all_trades.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(ledger_doc(variant), fh, indent=2)
        fh.write("\n")


def write_measurement(repo):
    """Regenerate the artifact the way the real tool does (no --check)."""
    p = subprocess.run([sys.executable, TOOL, "--repo", repo], cwd=repo,
                       capture_output=True, text=True)
    assert p.returncode == 0, "measurement regeneration failed: %s%s" % (p.stdout, p.stderr)


def measurement(repo):
    with open(os.path.join(repo, "docs", "dsr_dispersion_measurement.json"), encoding="utf-8") as fh:
        return json.load(fh)


def tracked(repo):
    return measurement(repo)["measurements"]["tracked_flat_ledger"]


def ledger_sd(repo):
    """The sd the committed ledger implies, measured by the same function the tool uses."""
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    import measure_dsr_dispersion as M
    M.REPO = repo
    return M.measure(os.path.join(repo, "docs", "all_trades.json"), False, "tracked_flat_ledger")["sd"]


def fmt(v):
    return repr(float(v))


def commit(repo, message):
    subprocess.run([GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([GIT, "commit", "-q", "-m", message], cwd=repo, check=True)
    return subprocess.run([GIT, "rev-parse", "HEAD"], cwd=repo, capture_output=True,
                          text=True, check=True).stdout.strip()


def couple(repo, base):
    p = subprocess.run([sys.executable, TOOL, "--repo", repo, "--couple", "--base", base],
                       cwd=repo, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def _seed(repo):
    """Any repo starts from a committed ledger + measurement, and returns that commit."""
    write_ledger(repo, 1)
    write_measurement(repo)
    return commit(repo, "ledger v1 + measurement v1")


# ------------------------------------------------------------------ the cases
def case_ledger_changed_without_measurement_fails():
    repo = new_repo()
    c1 = _seed(repo)
    published = tracked(repo)["sd"]
    write_ledger(repo, 2)
    commit(repo, "ledger v2 only")
    implied = ledger_sd(repo)
    rc, out = couple(repo, c1)
    record("ledger changed, measurement unchanged -> exit 1", rc == 1, "rc=%s\n%s" % (rc, out))
    record("failure names the stale and the implied sd",
           fmt(published) in out and fmt(implied) in out, out)
    record("failure names both artifact paths",
           "docs/all_trades.json" in out and "docs/dsr_dispersion_measurement.json" in out, out)
    record("failure says how to fix it (regenerate, not re-pin)",
           "measure_dsr_dispersion.py" in out and "do not hand-edit sd" in out, out)
    shutil.rmtree(repo, ignore_errors=True)


def case_both_changed_passes():
    repo = new_repo()
    c1 = _seed(repo)
    write_ledger(repo, 2)
    write_measurement(repo)
    commit(repo, "ledger v2 + regenerated measurement")
    rc, out = couple(repo, c1)
    record("ledger + regenerated measurement -> exit 0", rc == 0, "rc=%s\n%s" % (rc, out))
    record("pass reports the new sd the artifact carries",
           fmt(tracked(repo)["sd"]) in out, out)
    shutil.rmtree(repo, ignore_errors=True)


def case_neither_changed_passes():
    repo = new_repo()
    c1 = _seed(repo)
    with open(os.path.join(repo, "notes.txt"), "w", encoding="utf-8") as fh:
        fh.write("unrelated work\n")
    commit(repo, "unrelated")
    rc, out = couple(repo, c1)
    record("unrelated commit touching neither artifact -> exit 0", rc == 0,
           "rc=%s\n%s" % (rc, out))
    shutil.rmtree(repo, ignore_errors=True)


def case_measurement_only_change_passes():
    repo = new_repo()
    c1 = _seed(repo)
    m = measurement(repo)
    m["generated_at"] = "2026-12-08T23:59:59Z"   # a re-run with the same ledger
    with open(os.path.join(repo, "docs", "dsr_dispersion_measurement.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(m, fh, indent=2)
        fh.write("\n")
    commit(repo, "measurement regenerated, ledger untouched")
    rc, out = couple(repo, c1)
    record("measurement-only regeneration (tool fix) -> exit 0", rc == 0,
           "rc=%s\n%s" % (rc, out))
    shutil.rmtree(repo, ignore_errors=True)


def case_touched_but_stale_measurement_fails():
    """The loophole the diff alone would leave: bump generated_at, keep the sd."""
    repo = new_repo()
    c1 = _seed(repo)
    stale = measurement(repo)
    write_ledger(repo, 2)
    stale["generated_at"] = "2026-12-09T00:00:00Z"
    with open(os.path.join(repo, "docs", "dsr_dispersion_measurement.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(stale, fh, indent=2)
        fh.write("\n")
    commit(repo, "ledger v2 + a generated_at bump")
    rc, out = couple(repo, c1)
    record("ledger changed + measurement touched but stale sd -> exit 1", rc == 1,
           "rc=%s\n%s" % (rc, out))
    record("stale-touch failure still names both sd values",
           fmt(stale["measurements"]["tracked_flat_ledger"]["sd"]) in out
           and fmt(ledger_sd(repo)) in out, out)
    shutil.rmtree(repo, ignore_errors=True)


def case_missing_measurement_fails():
    repo = new_repo()
    c1 = _seed(repo)
    write_ledger(repo, 2)
    os.remove(os.path.join(repo, "docs", "dsr_dispersion_measurement.json"))
    commit(repo, "ledger v2, measurement deleted")
    rc, out = couple(repo, c1)
    record("ledger changed, measurement deleted -> exit 1", rc == 1,
           "rc=%s\n%s" % (rc, out))
    record("missing measurement is named as absent, not as a number",
           "absent" in out and "unpublished" in out, out)
    shutil.rmtree(repo, ignore_errors=True)


def case_unrelated_base_advance_is_not_attributed():
    """A busy main moves the ledger constantly; a PR must not inherit that delta."""
    repo = new_repo()
    c1 = _seed(repo)
    subprocess.run([GIT, "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
    subprocess.run([GIT, "checkout", "-q", "main"], cwd=repo, check=True)
    write_ledger(repo, 3)
    write_measurement(repo)
    main_tip = commit(repo, "main: ledger moved on its own")
    subprocess.run([GIT, "checkout", "-q", "feature"], cwd=repo, check=True)
    with open(os.path.join(repo, "feature.txt"), "w", encoding="utf-8") as fh:
        fh.write("feature work\n")
    commit(repo, "feature: unrelated change")
    rc, out = couple(repo, main_tip)
    record("base branch's own ledger delta is not attributed to the branch -> exit 0",
           rc == 0, "rc=%s\n%s" % (rc, out))
    shutil.rmtree(repo, ignore_errors=True)


def case_snapshot_history_is_still_evaluated():
    """main here is force-pushed snapshot roots with no merge base; the tree-diff
    fallback must still answer the question (and not answer "cannot evaluate")."""
    repo = new_repo()
    c1 = _seed(repo)
    subprocess.run([GIT, "checkout", "-q", "--orphan", "snapshot2"], cwd=repo, check=True)
    write_ledger(repo, 2)
    commit(repo, "snapshot root: ledger v2, measurement not regenerated")
    mb = subprocess.run([GIT, "merge-base", c1, "HEAD"], cwd=repo, capture_output=True)
    record("fixture really has no merge base", mb.returncode != 0, mb.stdout)
    rc, out = couple(repo, c1)
    record("snapshot history: tree-diff fallback fires on the stale measurement",
           rc == 1 and "tree diff" in out, "rc=%s\n%s" % (rc, out))

    subprocess.run([GIT, "checkout", "-q", "--orphan", "snapshot3"], cwd=repo, check=True)
    write_ledger(repo, 3)
    write_measurement(repo)
    commit(repo, "snapshot root: ledger v3 + measurement v3")
    rc, out = couple(repo, c1)
    record("snapshot history: a coupled snapshot passes", rc == 0, "rc=%s\n%s" % (rc, out))
    shutil.rmtree(repo, ignore_errors=True)


def case_no_base_is_cannot_evaluate():
    repo = new_repo()
    _seed(repo)
    p = subprocess.run([sys.executable, TOOL, "--repo", repo, "--couple"],
                       cwd=repo, capture_output=True, text=True)
    record("--couple without --base -> exit 2 (cannot evaluate)", p.returncode == 2,
           "rc=%s\n%s" % (p.returncode, p.stdout + p.stderr))
    shutil.rmtree(repo, ignore_errors=True)


def case_unresolvable_base_is_cannot_evaluate():
    repo = new_repo()
    _seed(repo)
    with open(os.path.join(repo, "notes.txt"), "w", encoding="utf-8") as fh:
        fh.write("x\n")
    commit(repo, "unrelated")
    rc, out = couple(repo, "0123456789abcdef0123456789abcdef01234567")
    record("unresolvable base -> exit 2, not a pass", rc == 2 and "COULD NOT EVALUATE" in out,
           "rc=%s\n%s" % (rc, out))
    shutil.rmtree(repo, ignore_errors=True)


# ------------------------------------------------- the workflow must run the gate
def _step_body(text, name):
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == "- name: " + name:
            start = i
            break
    if start is None:
        return ""
    body = []
    for line in lines[start + 1:]:
        if line.startswith("      - name: ") or line.startswith("      - uses: "):
            break
        body.append(line)
    return "\n".join(body)


def case_workflow_runs_the_coupling_gate():
    text = open(WORKFLOW, encoding="utf-8").read()
    name = "A ledger change regenerates the dispersion measurement (coupling)"
    body = _step_body(text, name)
    record("gates.yml carries the coupling step", bool(body), name)
    record("the coupling acceptance suite runs in gates.yml",
           "python tests/test_dsr_coupling.py" in text, "suite not referenced")
    record("the coupling step is protected by `if: always()`",
           "        if: always()" in body, body)
    record("the coupling step diffs against a resolved base",
           "--couple --base" in body and "COUPLE_BASE" in body, body)


def case_check_stays_a_warning():
    """The card forbids promoting --check: it cannot run without the canonical ledger."""
    text = open(WORKFLOW, encoding="utf-8").read()
    body = _step_body(text, "Dispersion measurement freshness (reports, does not block)")
    record("the --check freshness warning step still exists", bool(body), "step missing")
    record("--check still runs", "measure_dsr_dispersion.py --check" in body, body)
    record("--check is still non-blocking (set +e ... exit 0)",
           "set +e" in body and "exit 0" in body, body)
    record("the ::warning:: path survives", "::warning::" in body, body)


# -------------------------------------- mutation: the real 2026-12-08 ledger delta
OLD, NEW = "4a977b4", "2aa6cd6"          # 106,781 -> 106,785 trades
OLD_SD, NEW_SD = 0.1734994090294762, 0.17357989880435423


def _blob(sha):
    p = subprocess.run([GIT, "cat-file", "-e", "%s:docs/all_trades.json" % sha],
                       cwd=ROOT, capture_output=True)
    if p.returncode != 0:
        return None
    out = subprocess.run([GIT, "show", "%s:docs/all_trades.json" % sha],
                         cwd=ROOT, capture_output=True)
    return out.stdout if out.returncode == 0 else None


def case_mutation_real_ledger_delta_fires():
    old, new = _blob(OLD), _blob(NEW)
    if old is None or new is None:
        record("mutation: real 106,781 -> 106,785 ledger delta fires the gate",
               True, skip=True)
        return
    repo = new_repo()
    os.makedirs(os.path.join(repo, "docs"), exist_ok=True)
    ledger = os.path.join(repo, "docs", "all_trades.json")
    with open(ledger, "wb") as fh:
        fh.write(old)
    write_measurement(repo)
    recorded = tracked(repo)["sd"]
    c1 = commit(repo, "real ledger at %s" % OLD)
    with open(ledger, "wb") as fh:
        fh.write(new)
    commit(repo, "real ledger at %s" % NEW)
    rc, out = couple(repo, c1)
    record("mutation: real 106,781 -> 106,785 ledger delta fires the gate",
           rc == 1, "rc=%s\n%s" % (rc, out))
    record("mutation: both real sd values are named",
           fmt(OLD_SD) in out and fmt(NEW_SD) in out and fmt(recorded) in out, out)
    record("mutation: both real trade counts are named", "106781" in out and "106785" in out, out)
    shutil.rmtree(repo, ignore_errors=True)


CASES = [v for k, v in sorted(globals().items()) if k.startswith("case_") and callable(v)]


def main():
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001 - report, do not mask
            record(case.__name__, False, "%s: %s" % (type(exc).__name__, exc))
    failed = [n for n, ok, skip in RESULTS if not ok]
    skipped = [n for n, ok, skip in RESULTS if skip]
    print()
    print("TOTAL %d  PASS %d  FAIL %d  SKIP %d"
          % (len(RESULTS), len(RESULTS) - len(failed) - len(skipped), len(failed), len(skipped)))
    for name in failed:
        print("  FAILED:", name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
