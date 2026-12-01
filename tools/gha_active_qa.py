#!/usr/bin/env python3
"""Active GitHub Actions QA sweep.

Usage:
  python tools/gha_active_qa.py --repo owner/name [--repo ...] --runs 40 --out reports/GHA_QA.md

Read-only. Inventories workflow files from the default branch, reads recent runs,
checks step outcomes, and scans failed logs for errors, warnings, skips, deploy
failures and symbol/database problems. No tokens or secrets are printed.
"""
import argparse
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def gh(args, timeout=60):
    p = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        return None, (p.stderr or p.stdout or "").strip()[:300]
    try:
        return json.loads(p.stdout), None
    except Exception:
        return p.stdout, None


def gh_text(args, timeout=90):
    p = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=timeout)
    return (p.stdout or "") + (p.stderr or "")


def api(repo, path, timeout=60):
    return gh(["api", f"repos/{repo}/{path}"], timeout=timeout)


def log_findings(text, limit=12):
    patterns = {
        "error": r"(##\[error\]|::error::|Traceback \(most recent call last\)|ModuleNotFoundError|KeyError|ValueError|No space left|timed out|timeout)",
        "warning": r"(##\[warning\]|::warning::)",
        "skip": r"(SKIP|skipped|No data|0 rows|0 symbols|nothing to do|not configured|missing secret)",
        "deploy": r"(No artifacts named|Found 0 artifact|Found 2 artifact|deploy-pages|github-pages)",
        "symbol": r"(Quote not found|Invalid symbol|HTTP 404|HTTP 451|symbol|USDT|BTC-USD|=X|=F)",
        "data": r"(NaN|Infinity|strict JSON|duplicate|stale|schema mismatch|last import)",
    }
    out = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        for kind, pat in patterns.items():
            if re.search(pat, line, re.I):
                ctx = " | ".join(x.strip() for x in lines[max(0, i - 1):i + 2] if x.strip())
                out.append((kind, ctx[:500]))
                break
        if len(out) >= limit:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", action="append", required=True)
    ap.add_argument("--runs", type=int, default=40)
    ap.add_argument("--out", default="reports/GHA_ACTIVE_QA.md")
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    lines = [f"# Active GitHub Actions QA — {now.strftime('%Y-%m-%dT%H:%MZ')}", ""]
    for repo in args.repo:
        lines.append(f"## {repo}")
        wf, err = api(repo, "contents/.github/workflows?ref=main")
        if err or not isinstance(wf, list):
            lines.append(f"- INVENTORY FAILED: {err or 'unexpected response'}")
            lines.append("")
            continue
        files = sorted(x["name"] for x in wf if x.get("type") == "file" and x["name"].endswith((".yml", ".yaml")))
        lines.append(f"- Workflow files on `main`: **{len(files)}**")

        runs, err = api(repo, f"actions/runs?per_page={min(args.runs, 100)}&branch=main")
        if err or not isinstance(runs, dict):
            lines.append(f"- RUN LIST FAILED: {err or 'unexpected response'}")
            lines.append("")
            continue
        rows = runs.get("workflow_runs", [])
        latest = {}
        for r in rows:
            key = r.get("workflow_id") or r.get("name")
            latest.setdefault(key, r)
        lines.append(f"- Runs reviewed: **{len(rows)}**; distinct workflows: **{len(latest)}**")
        lines.append("")
        lines.append("| Workflow | Latest run | State | Created | Open? |")
        lines.append("|---|---|---|---|---|")
        open_count = 0
        for key, r in sorted(latest.items(), key=lambda kv: kv[1].get("created_at", ""), reverse=True):
            wname = r.get("name") or r.get("workflow_id")
            state = r.get("conclusion") or r.get("status")
            open_ = state in ("failure", "cancelled", "timed_out", "action_required")
            if open_:
                open_count += 1
            lines.append(f"| {wname} | `{r.get('id')}` | {state} | {r.get('created_at','')[:16]} | {'OPEN' if open_ else 'no'} |")
        lines.append("")
        lines.append(f"- Open latest-state workflows: **{open_count}**")
        lines.append("")

        findings = []
        for r in rows:
            if r.get("conclusion") not in ("failure", "cancelled", "timed_out", "action_required"):
                continue
            rid = r.get("id")
            jobs, jerr = api(repo, f"actions/runs/{rid}/jobs")
            steps = []
            if isinstance(jobs, dict):
                for j in jobs.get("jobs", []):
                    for s in j.get("steps", []):
                        if s.get("conclusion") not in (None, "success", "skipped"):
                            steps.append(f"{j.get('name')} / {s.get('number')} {s.get('name')}: {s.get('conclusion')}")
            log = gh_text(["run", "view", str(rid), "--log-failed"], timeout=90)
            for kind, ctx in log_findings(log):
                findings.append((r.get("name"), rid, kind, ctx, "; ".join(steps[:3])))
            if len(findings) >= 30:
                break

        if findings:
            lines.append("### Findings")
            lines.append("| Workflow | Run | Class | Evidence | Failed steps |")
            lines.append("|---|---|---|---|---|")
            for wname, rid, kind, ctx, steps in findings[:30]:
                ctx = ctx.replace("|", "\\|")
                steps = steps.replace("|", "\\|")
                lines.append(f"| {wname} | `{rid}` | {kind} | {ctx} | {steps[:300]} |")
        else:
            lines.append("### Findings")
            lines.append("No error/warning/skip/symbol patterns found in the reviewed failed logs.")
        lines.append("")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {out} ({len(lines)} lines)")
    print("\n".join(lines[:40]))


if __name__ == "__main__":
    main()
