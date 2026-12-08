#!/usr/bin/env python3
"""Acceptance cases for tools/check_workflow_hygiene.py.

The gate exists because six defect classes each survived in
eltonaguiar/findtorontoevents_antigravity.ca for weeks with no CI signal, and
because the obvious tests for them are wrong:

  * H3 must catch `hashFiles(...)-${{ github.run_id }}`. The earlier scan asked
    "does the key contain hashFiles()" and passed it, which is how a fourth
    run_id-keyed cache (alpha-engine-live.yml) stayed invisible.
  * H5 must not call `*.py` a dead path. Reading globs as concrete paths turned
    2 real findings into 13.
  * H1 is 140 (workflow, secret) pairs but 89 distinct names. Gating per pair
    fails once per user of a missing name; gating per name fails once per
    decision. The baseline records which granularity built it and a mismatched
    run is refused rather than silently re-interpreted.

Cases
  A H1/H2 detection     undefined secret (incl. no-`||` rule), dead workflow_run
  B H3                    run_id after hashFiles, per-step, in actions/cache*
  C H4/H5                 asymmetric concurrency; globs and `!` negations skipped
  D fingerprints          per-name collapses users, per-pair does not; stable
                          ordinals for two identical cache steps in one job
  E baseline              green on the known set, red on one new finding, and
                          stale entries fail only under --strict-baseline
  F setup errors          granularity mismatch, unreadable secret list, and a
                          snapshot covering <90% of the listed workflows
  G step summary          the markdown CI publishes names every NEW finding and
                          refuses to let an unverified class look verified
  H regression            one new workflow bringing one defect of three different
                          classes fails the run with exactly those three
  I duplicate concurrency  a second (job-level) `concurrency:` block is a finding
                          even when both blocks are valid YAML; a job-level block
                          on its own is not, and neither is a comment that merely
                          mentions the key

Runs standalone (python tests/test_workflow_hygiene.py) and under pytest.
No network: every case supplies --snapshot and --facts.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_workflow_hygiene as m  # noqa: E402

results = []


def check(name, fn):
    try:
        fn()
    except AssertionError as exc:
        results.append((False, name, str(exc)))
    except Exception as exc:  # noqa: BLE001 - report, do not mask
        results.append((False, name, "%s: %s" % (type(exc).__name__, exc)))
    else:
        results.append((True, name, ""))


def wf(body: str) -> str:
    return body


GOOD = wf("""name: good
on:
  push:
    paths: ['src/**', '!docs/x.md']
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/cache@v4
        with:
          path: ~/.cache
          key: deps-${{ hashFiles('**/requirements.txt') }}
      - run: echo "${{ secrets.KNOWN_SECRET }}"
      - run: echo "${{ secrets.OPTIONAL_SECRET || 'none' }}"
""")

BAD_SECRET = wf("""name: bad secret
on: push
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - run: echo "${{ secrets.MISSING_SECRET }}"
""")

DEAD_TRIGGER = wf("""name: dead trigger
on:
  workflow_run:
    workflows: ["No Such Workflow"]
    types: [completed]
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
""")

NONCE_AFTER_HASH = wf("""name: nonce after hash
on: push
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/cache@v4
        with:
          path: p
          key: pead-${{ hashFiles('a.json') }}-${{ github.run_id }}
      - uses: actions/cache@v4
        with:
          path: q
          key: pead-${{ hashFiles('a.json') }}-${{ github.run_id }}
""")

DEAD_PATHS = wf("""name: dead paths
on:
  push:
    paths: ['conftest.py', '*.py', '!keep/me.py', 'real_dir/x.py']
  pull_request:
    paths-ignore: ['also/missing.py']
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
""")


def fixture(tmp, texts, secrets=("KNOWN_SECRET",), names=("good",), roots=("real_dir",)):
    """secrets=None / roots=None mean "this caller cannot see it" (unverified)."""
    sp = os.path.join(tmp, "snap.json")
    fp = os.path.join(tmp, "facts.json")
    json.dump(texts, open(sp, "w", encoding="utf-8"))
    json.dump({"secret_names": None if secrets is None else list(secrets),
               "workflow_names": list(names),
               "root_entries": None if roots is None else list(roots),
               "workflow_states": {os.path.basename(p): "active" for p in texts},
               "workflows": [{"name": os.path.basename(p), "path": p, "state": "active"}
                             for p in texts]}, open(fp, "w", encoding="utf-8"))
    return sp, fp


def run(tmp, texts, extra=(), **kw):
    sp, fp = fixture(tmp, texts, **kw)
    return m.main(["--repo", "o/r", "--snapshot", sp, "--facts", fp, "--quiet"] + list(extra))


def case_a():
    with tempfile.TemporaryDirectory() as tmp:
        texts = {".github/workflows/good.yml": GOOD,
                 ".github/workflows/bad.yml": BAD_SECRET}
        f = m.check(texts, {"secret_names": {"KNOWN_SECRET"},
                            "workflow_names": {"good", "bad"},
                            "root_entries": {"real_dir"}})
        assert [x["secret"] for x in f["H1_undefined_secret"]] == ["MISSING_SECRET"], \
            f["H1_undefined_secret"]
        # `||` fallback and a defined secret are not findings
        assert not any(x["secret"] in ("KNOWN_SECRET", "OPTIONAL_SECRET")
                       for x in f["H1_undefined_secret"])
        f2 = m.check({".github/workflows/dead.yml": DEAD_TRIGGER},
                     {"workflow_names": {"good"}, "root_entries": set(), "secret_names": set()})
        assert [x["target"] for x in f2["H2_dead_workflow_run"]] == ["No Such Workflow"]
        # a target that exists is not a finding
        f3 = m.check({".github/workflows/dead.yml": DEAD_TRIGGER},
                     {"workflow_names": {"No Such Workflow"}, "root_entries": set(),
                      "secret_names": set()})
        assert not f3["H2_dead_workflow_run"]


def case_b():
    f = m.check({".github/workflows/n.yml": NONCE_AFTER_HASH},
                {"secret_names": set(), "workflow_names": set(), "root_entries": set()})
    keys = [x["key"] for x in f["H3_nonce_cache_key"]]
    assert len(keys) == 2, keys  # both steps, not just the first
    assert all("hashFiles" in k and "run_id" in k for k in keys), keys
    # a hashed key without a nonce is clean
    f2 = m.check({".github/workflows/good.yml": GOOD},
                 {"secret_names": {"KNOWN_SECRET"}, "workflow_names": set(),
                  "root_entries": set()})
    assert not f2["H3_nonce_cache_key"]


def case_c():
    asym = {"a.yml": wf("name: a\non: push\nconcurrency:\n  group: shared-pages\n  cancel-in-progress: true\n"
                        "jobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n"),
            "b.yml": wf("name: b\non: push\nconcurrency:\n  group: shared-pages\n  cancel-in-progress: false\n"
                        "jobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n")}
    f = m.check({".github/workflows/" + k: v for k, v in asym.items()},
                {"secret_names": set(), "workflow_names": set(), "root_entries": set()})
    assert len(f["H4_asymmetric_concurrency"]) == 1, f["H4_asymmetric_concurrency"]
    # differing literal groups are not a collision
    ok = {"a.yml": asym["a.yml"], "b.yml": asym["b.yml"].replace("shared-pages", "other-pages")}
    f2 = m.check({".github/workflows/" + k: v for k, v in ok.items()},
                 {"secret_names": set(), "workflow_names": set(), "root_entries": set()})
    assert not f2["H4_asymmetric_concurrency"]
    # H5: concrete missing roots only; globs and negations are not resolvable
    f3 = m.check({".github/workflows/p.yml": DEAD_PATHS},
                 {"secret_names": set(), "workflow_names": set(),
                  "root_entries": {"real_dir"}})
    got = {(x["trigger"], x["path"]) for x in f3["H5_dead_path_filter"]}
    assert got == {("push", "conftest.py"), ("pull_request", "also/missing.py")}, got
    # no root listing -> the check is skipped, not guessed
    f4 = m.check({".github/workflows/p.yml": DEAD_PATHS},
                 {"secret_names": set(), "workflow_names": set(), "root_entries": set()})
    assert not f4["H5_dead_path_filter"]


def case_d():
    findings = {"H1_undefined_secret": [{"workflow": "a.yml", "secret": "X", "line": ""},
                                        {"workflow": "b.yml", "secret": "X", "line": ""}],
                "H2_dead_workflow_run": [], "H3_nonce_cache_key": [
                    {"workflow": "a.yml", "job": "j", "key": "k-${{ github.run_id }}"},
                    {"workflow": "a.yml", "job": "j", "key": "k-${{ github.run_id }}"}],
                "H4_asymmetric_concurrency": [], "H5_dead_path_filter": []}
    per_name = m.fingerprints(findings, "name")
    assert [fp for fp, _ in per_name["H1_undefined_secret"]] == ["H1|X", "H1|X"]
    assert len({fp for fp, _ in per_name["H1_undefined_secret"]}) == 1
    per_pair = m.fingerprints(findings, "pair")
    assert {fp for fp, _ in per_pair["H1_undefined_secret"]} == {"H1|a.yml|X", "H1|b.yml|X"}
    # identical cache keys in one job keep distinct, stable ordinals
    assert [fp for fp, _ in per_name["H3_nonce_cache_key"]] == [
        "H3|a.yml|j|k-${{ github.run_id }}#1", "H3|a.yml|j|k-${{ github.run_id }}#2"]


def case_e():
    texts = {".github/workflows/good.yml": GOOD, ".github/workflows/bad.yml": BAD_SECRET}
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "baseline.json")
        assert run(tmp, texts, ["--update-baseline", base]) == 0
        doc = json.load(open(base, encoding="utf-8"))
        assert doc["h1_granularity"] == "name"
        assert doc["allowed"]["H1_undefined_secret"] == ["H1|MISSING_SECRET"], doc["allowed"]
        # green on exactly the baseline
        assert run(tmp, texts, ["--baseline", base]) == 0
        assert run(tmp, texts, ["--baseline", base, "--strict-baseline"]) == 0
        # one new finding fails, and names itself
        report = os.path.join(tmp, "r.json")
        assert run(tmp, dict(texts, **{".github/workflows/new.yml": BAD_SECRET.replace(
            "MISSING_SECRET", "ANOTHER_MISSING")}),
            ["--baseline", base, "--json", report]) == 1
        rep = json.load(open(report, encoding="utf-8"))
        assert [x["fingerprint"] for x in rep["new"]] == ["H1|ANOTHER_MISSING"], rep["new"]
        assert rep["gate"]["verdict"] == "fail" and rep["counts"]["H1_undefined_secret"] == 2
        # fixing the defect without touching the baseline: green unless --strict-baseline
        fixed = {k: v for k, v in texts.items() if not k.endswith("bad.yml")}
        assert run(tmp, fixed, ["--baseline", base]) == 0
        assert run(tmp, fixed, ["--baseline", base, "--strict-baseline"]) == 1


def case_f():
    texts = {".github/workflows/good.yml": GOOD}
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "b.json")
        assert run(tmp, texts, ["--update-baseline", base]) == 0
        # a baseline built per name cannot be read by a per-pair run
        assert run(tmp, texts, ["--baseline", base, "--h1-granularity", "pair"]) == 2
        # unreadable secret list is a setup error unless the caller says it is unverified
        sp, fp = fixture(tmp, texts, secrets=None)
        assert m.main(["--repo", "o/r", "--snapshot", sp, "--facts", fp, "--quiet",
                       "--baseline", base]) == 2
        report = os.path.join(tmp, "u.json")
        rel = ["--repo", "o/r", "--snapshot", sp, "--facts", fp, "--quiet",
               "--baseline", base, "--allow-missing-h1"]
        # Unverified is not the same as broken: H1 contributes no findings (an empty
        # secret set would make every reference "undefined" - 774 fabricated findings
        # in the first CI dry run), so nothing is new and nothing is stale, even
        # under --strict-baseline, while coverage says so out loud.
        assert m.main(rel + ["--json", report, "--strict-baseline"]) == 0
        rep = json.load(open(report, encoding="utf-8"))
        assert rep["counts"]["H1_undefined_secret"] == 0, rep["counts"]
        assert rep["defined_secrets"] is None
        assert rep["gate"]["class_status"]["H1_undefined_secret"].startswith("secret list"), \
            rep["gate"]["class_status"]
        assert rep["gate"]["class_status"]["H2_dead_workflow_run"] == "verified"
        assert rep["gate"]["coverage"].startswith("partial"), rep["gate"]["coverage"]
        assert rep["gate"]["verdict"] == "pass" and rep["stale"] == []
        # an empty-but-readable list is a different statement: every reference is undefined
        sp2, fp2 = fixture(tmp, texts, secrets=())
        assert m.main(["--repo", "o/r", "--snapshot", sp2, "--facts", fp2, "--quiet",
                       "--baseline", base]) == 1
        # a snapshot covering <90% of the listed workflows is refused, not averaged
        facts = json.load(open(fp, encoding="utf-8"))
        facts["workflows"] = [{"name": "w%d" % i, "path": ".github/workflows/w%d.yml" % i,
                               "state": "active"} for i in range(20)]
        json.dump(facts, open(fp, "w", encoding="utf-8"))
        assert m.main(["--repo", "o/r", "--snapshot", sp, "--facts", fp, "--quiet"]) == 2


def case_h():
    """A workflow that lands with three defects must fail with exactly three."""
    bad = wf("""name: bad
on:
  push:
    paths: ['no-such-root/file.py', '*.md']
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/cache@v4
        with:
          path: x
          key: k-${{ hashFiles('x') }}-${{ github.run_id }}
      - run: echo "${{ secrets.TOTALLY_NEW_SECRET }}"
""")
    base_texts = {".github/workflows/good.yml": GOOD}
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "b.json")
        assert run(tmp, base_texts, ["--update-baseline", base]) == 0
        report = os.path.join(tmp, "r.json")
        landed = dict(base_texts, **{".github/workflows/zz-bad.yml": bad})
        assert run(tmp, landed, ["--baseline", base, "--strict-baseline",
                                 "--json", report]) == 1
        rep = json.load(open(report, encoding="utf-8"))
        got = {x["fingerprint"] for x in rep["new"]}
        assert got == {"H1|TOTALLY_NEW_SECRET",
                       "H3|zz-bad.yml|j|k-${{ hashFiles('x') }}-${{ github.run_id }}#1",
                       "H5|zz-bad.yml|push|no-such-root/file.py"}, got
        # the glob `*.md` in the same filter is not a finding
        assert not any(x["finding"].get("path") == "*.md" for x in rep["new"]), rep["new"]
        assert rep["gate"]["new_count"] == 3 and rep["gate"]["verdict"] == "fail"


def case_g():
    import workflow_hygiene_summary as s
    report = {
        "repo": "o/r", "workflows_scanned": 415, "workflows_listed": 425,
        "defined_secrets": 89, "known_workflow_names": 424, "total_findings": 152,
        "counts": {"H1_undefined_secret": 140, "H2_dead_workflow_run": 4,
                   "H3_nonce_cache_key": 5, "H4_asymmetric_concurrency": 1,
                   "H5_dead_path_filter": 2, "parse_error": 0},
        "gate": {"new_count": 1, "stale_count": 0, "verdict": "fail",
                 "strict_baseline": True,
                 "class_status": {"H1_undefined_secret": "secret list not readable",
                                  "H2_dead_workflow_run": "verified",
                                  "H3_nonce_cache_key": "verified",
                                  "H4_asymmetric_concurrency": "verified",
                                  "H5_dead_path_filter": "verified"}},
        "new": [{"class": "H3_nonce_cache_key",
                 "fingerprint": "H3|x.yml|j|k-${{ github.run_id }}#1",
                 "finding": {"workflow": "x.yml", "job": "j", "key": "k-${{ github.run_id }}"}}],
        "stale": [],
    }
    md = s.render(report)
    assert "**1 new**" in md and "FAIL" in md, md
    assert "H3|x.yml|j|k-${{ github.run_id }}#1" in md
    assert "H1_undefined_secret is **NOT verified**" in md and "WORKFLOW_HYGIENE_TOKEN" in md, md
    assert "parse_error" not in md
    # a clean, fully verified report must not carry the warning
    ok = json.loads(json.dumps(report))
    ok["gate"].update({"new_count": 0, "verdict": "pass",
                       "class_status": {k: "verified" for k in report["counts"]}})
    ok["new"] = []
    assert "NOT verified" not in s.render(ok)


DUP_CONCURRENCY = wf("""name: dup
on:
  schedule:
    - cron: '12 * * * *'
permissions:
  contents: write
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: false
jobs:
  trade:
    runs-on: ubuntu-latest
    concurrency:
      group: dup-${{ github.event_name }}
      cancel-in-progress: ${{ github.event_name == 'push' }}
    steps:
      - run: echo hi
""")

JOB_ONLY_CONCURRENCY = wf("""name: job only
on: push
jobs:
  deploy:
    runs-on: ubuntu-latest
    # concurrency: the comment above a block is not a second block
    concurrency:
      group: shared-ftp
      cancel-in-progress: false
    steps:
      - run: echo hi
""")

FLOW_CONCURRENCY = wf("""name: flow
on: push
concurrency: {group: shared-ftp, cancel-in-progress: false}
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
""")


def case_i():
    empty = {"secret_names": set(), "workflow_names": set(), "root_entries": set()}
    # asterdex shape: workflow block + job block -> exactly one finding, both lines
    f = m.check({".github/workflows/dup.yml": DUP_CONCURRENCY}, empty)
    rows = f["H6_duplicate_concurrency"]
    assert len(rows) == 1, rows
    assert rows[0]["workflow"] == "dup.yml" and rows[0]["count"] == 2, rows
    assert [b["line"] for b in rows[0]["blocks"]] == [7, 13], rows[0]
    assert [b["indent"] for b in rows[0]["blocks"]] == [0, 4], rows[0]
    # one block, however it is indented, is the rule's happy path
    for text in (JOB_ONLY_CONCURRENCY, FLOW_CONCURRENCY):
        assert not m.check({".github/workflows/one.yml": text}, empty)[
            "H6_duplicate_concurrency"], text
    # a flow mapping counts as a block too: two of them is still two sources of truth
    both_flow = FLOW_CONCURRENCY.replace(
        "    runs-on: ubuntu-latest",
        "    runs-on: ubuntu-latest\n    concurrency: {group: other, cancel-in-progress: true}")
    rows = m.check({".github/workflows/f.yml": both_flow}, empty)["H6_duplicate_concurrency"]
    assert len(rows) == 1 and rows[0]["count"] == 2, rows
    # fingerprint is per file: moving the block must not read as a new defect
    fps = m.fingerprints(f, "name")["H6_duplicate_concurrency"]
    assert [fp for fp, _ in fps] == ["H6|dup.yml"], fps


CASES = [("A H1/H2 detection", case_a), ("B H3 nonce cache key", case_b),
         ("C H4/H5 concurrency and path filters", case_c),
         ("D fingerprints", case_d), ("E baseline and ratchet", case_e),
         ("F setup errors", case_f), ("G step summary", case_g),
         ("H regression: a new defect cannot land", case_h),
         ("I duplicate concurrency block", case_i)]

def test_all_cases():
    """pytest entry point - the standalone runner below reports instead of raising."""
    for _name, fn in CASES:
        fn()


if __name__ == "__main__":
    for name, fn in CASES:
        check(name, fn)
    width = max(len(n) for n, _ in CASES)
    for ok, name, err in results:
        print("%-*s  %s%s" % (width, name, "PASS" if ok else "FAIL",
                              "" if ok else "  " + err[:300]))
    failed = [r for r in results if not r[0]]
    print("\n%d/%d cases pass" % (len(results) - len(failed), len(results)))
    sys.exit(1 if failed else 0)
