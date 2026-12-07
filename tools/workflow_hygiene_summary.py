#!/usr/bin/env python3
"""Render a check_workflow_hygiene.py report as GitHub-flavoured markdown.

`python tools/workflow_hygiene_summary.py REPORT.json >> "$GITHUB_STEP_SUMMARY"`

Kept out of the workflow body on purpose: a shell heredoc inside a YAML block
scalar ends the scalar at column 0, and the failure mode is a workflow that does
not parse (silent, since a broken `on:` never runs). The step summary is also the
only surface most people read, so what it says is pinned by tests.
"""
from __future__ import annotations

import json
import sys

TARGET = "eltonaguiar/findtorontoevents_antigravity.ca"


def render(report: dict) -> str:
    g = report.get("gate", {})
    status = g.get("class_status", {})
    lines = ["### workflow hygiene - %s" % (report.get("repo") or TARGET), ""]
    lines.append("| class | findings | status |")
    lines.append("| --- | --- | --- |")
    for cls, n in report.get("counts", {}).items():
        if cls == "parse_error" and not n:
            continue
        lines.append("| %s | %d | %s |" % (cls, n, status.get(cls, "verified")))
    lines.append("")
    lines.append("workflows scanned **%s of %s listed** - secrets defined %s - workflow names %s"
                 % (report.get("workflows_scanned"), report.get("workflows_listed"),
                    "n/a" if report.get("defined_secrets") is None
                    else report.get("defined_secrets"),
                    report.get("known_workflow_names")))
    lines.append("")
    new = g.get("new_count", 0)
    lines.append("gate: **%d new**, %d allowlisted, %d stale -> %s"
                 % (new, report.get("total_findings", 0) - new, g.get("stale_count", 0),
                    str(g.get("verdict", "?")).upper()))
    for item in report.get("new", [])[:20]:
        lines.append("- NEW `%s` %s"
                     % (item.get("fingerprint"), json.dumps(item.get("finding"))[:160]))
    if len(report.get("new", [])) > 20:
        lines.append("- ... %d more (see the artifact)" % (len(report["new"]) - 20))
    stale = report.get("stale") or []
    if stale and g.get("strict_baseline"):
        lines.append("")
        lines.append("stale allowlist entries - delete these from "
                     "`tools/workflow_hygiene_baseline.json`:")
        for item in stale[:20]:
            lines.append("- `%s`" % item.get("fingerprint"))
    unverified = [c for c, s in status.items() if s != "verified"]
    if unverified:
        lines.append("")
        for cls in unverified:
            lines.append("> %s is **NOT verified** in this run: %s. The allowlisted "
                         "findings for it are not evidence that it is clean."
                         % (cls, status[cls]))
        if "H1_undefined_secret" in unverified:
            lines.append("> Add a repository secret `WORKFLOW_HYGIENE_TOKEN` with admin "
                         "on the target repo to enable H1.")
    lines.append("")
    lines.append("Baseline: `tools/workflow_hygiene_baseline.json` - fixing a defect means "
                 "deleting its entry; the allowlist may only shrink.")
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: workflow_hygiene_summary.py REPORT.json", file=sys.stderr)
        return 2
    report = json.load(open(argv[0], encoding="utf-8"))
    print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
