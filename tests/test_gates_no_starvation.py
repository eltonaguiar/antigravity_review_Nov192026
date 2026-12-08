#!/usr/bin/env python3
"""Invariant: no step in gates.yml may starve the steps after it.

Measured 2026-12-08: the class-benchmark step died on `import pytest` -- nothing in
the job installed it -- and steps 23-27 were SKIPPED, not failed: dispersion
freshness, gate acceptance tests, the EQ-05 re-scope gate, the live-picks book and
the fail-closed render-time gate. "Deploy GitHub Pages" was green throughout, so the
site shipped with no render gate running at all, and the skipped gates had been
reporting nothing for days. A gate that cannot run is not a gate.

The rule this pins: every NAMED step in the job runs `if: always()`, so the job's
status is the AND of every gate's own exit code and the order of the steps is
documentation rather than a dependency. The single exception is the step that
installs a prerequisite (`Install test dependencies`): it must not run when
`actions/checkout` failed, because there is nothing to install against.

    python tests/test_gates_no_starvation.py    # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "gates.yml")

#: Steps that must NOT be forced to run: prerequisites, not gates. Every entry has
#: to be justified -- adding one weakens the invariant for the whole job.
PREREQUISITES = {
    "Install test dependencies",
}

STEP_RE = re.compile(r"^      - name: (.*)$")
USES_RE = re.compile(r"^      - uses: ")
IF_RE = re.compile(r"^        if:")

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


def named_steps(text):
    """[(name, body_lines)] for every `- name:` step, in file order."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = STEP_RE.match(line)
        if not m:
            continue
        body = []
        for nxt in lines[i + 1:]:
            if STEP_RE.match(nxt) or USES_RE.match(nxt):
                break
            body.append(nxt)
        out.append((m.group(1).strip(), body))
    return out


def starving_steps(text):
    """Named steps that run without `if: always()`, minus the justified prerequisites."""
    return [name for name, body in named_steps(text)
            if name not in PREREQUISITES
            and not any(IF_RE.match(line) for line in body)]


def read_workflow():
    with open(WORKFLOW, encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------- the invariant
def case_every_gate_step_runs_whatever_is_red_above_it():
    offenders = starving_steps(read_workflow())
    assert not offenders, (
        "these steps would be SKIPPED by any red gate above them: %s" % offenders)


def case_the_render_gate_is_named_and_protected():
    """The publish gate is the one that must never be silently skipped."""
    names = [name for name, _ in named_steps(read_workflow())]
    assert "Render-time gate (fail closed)" in names, (
        "the fail-closed render gate step is gone from gates.yml")
    steps = dict(named_steps(read_workflow()))
    body = steps["Render-time gate (fail closed)"]
    assert any(IF_RE.match(line) for line in body), (
        "the render gate still runs only when every earlier step passed")


def case_the_two_gates_that_starved_the_tail_are_protected():
    steps = dict(named_steps(read_workflow()))
    for name in ("Class benchmarks come from the class panel, not a SPY proxy",
                 "EQ-05 re-scope gate (proxy claim withdrawn)",
                 "Live picks book aggregation (pinned snapshot)"):
        assert name in steps, "step gone from gates.yml: %s" % name
        assert any(IF_RE.match(line) for line in steps[name]), (
            "%s can still starve the steps below it" % name)


def case_only_declared_prerequisites_may_skip_running():
    """A prerequisite is a step that installs what later steps execute; nothing else."""
    steps = dict(named_steps(read_workflow()))
    for name in PREREQUISITES:
        assert name in steps, (
            "the prerequisite allowlist names a step that does not exist: %s" % name)
        assert any(line.strip().startswith("run:") for line in steps[name]), (
            "%s is not a run step" % name)


# --------------------------------------------------- the check must be able to fail
def case_check_fails_when_one_step_loses_its_guard():
    """Mutation: dropping one `if: always()` must be detected, step by step."""
    text = read_workflow()
    for name in ("Verify action plan", "EQ-05 re-scope gate (proxy claim withdrawn)",
                 "Render-time gate (fail closed)"):
        m = re.search(r"^      - name: %s\n        if: always\(\)\n" % re.escape(name),
                      text, re.M)
        assert m, "fixture could not find the guarded step: %s" % name
        mutated = text[:m.start()] + m.group(0).replace("        if: always()\n", "", 1) \
            + text[m.end():]
        offenders = starving_steps(mutated)
        assert offenders == [name], (
            "mutation of %r was not isolated: %s" % (name, offenders))


def case_a_new_unguarded_step_is_reported():
    """The common regression is not a removal: it is a NEW gate written without a guard."""
    text = read_workflow()
    mutated = text.replace(
        "      - name: Render-time gate (fail closed)\n        if: always()\n",
        "      - name: Brand new gate nobody guarded\n        run: python tools/nope.py\n"
        "      - name: Render-time gate (fail closed)\n        if: always()\n", 1)
    assert mutated != text, "fixture did not add a step"
    assert "Brand new gate nobody guarded" in starving_steps(mutated), (
        "a new step without `if: always()` was not reported")


CASES = [v for k, v in sorted(globals().items()) if k.startswith("case_") and callable(v)]


def main():
    for case in CASES:
        check(case.__name__, case)
    failures = [name for ok, name, _ in results if not ok]
    for ok, name, err in results:
        print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok else ": " + err))
    print("%d/%d cases passed" % (len(CASES) - len(failures), len(CASES)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
