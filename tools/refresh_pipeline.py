#!/usr/bin/env python3
"""One run of the data-refresh pipeline: refresh artifacts, verify, heartbeat, commit.

This is the single entry point both schedulers call:
  * .github/workflows/refresh-sources.yml  (every 6 h, independent of this host)
  * the local watchdog cron              (tools/refresh_pipeline.py --watchdog)

`--watchdog` first reads the PUBLISHED heartbeat. If the CI run is healthy it
exits 0 without touching anything, so there is never more than one writer. It only
takes over when the remote pipeline has gone quiet, which is the dead-man's switch
for a GitHub schedule that silently stops firing.

Every run writes docs/data/freshness_heartbeat.json, success or failure, because
"ran and failed" and "never ran" are different alarms.

Exit codes: 0 ok, 1 freshness check failed, 2 a refresh step failed, 3 git failed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "tools" / "refresh_config.json"


def utcnow() -> dt.datetime:
    return dt.datetime.now(tz=dt.timezone.utc)


def iso(stamp: dt.datetime) -> str:
    return stamp.strftime("%Y-%m-%dT%H:%MZ")


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def git_bin() -> str:
    """git on PATH, else the known Git for Windows binary (MSYS one is blocked here)."""
    found = shutil.which("git")
    if found:
        return found
    for cand in (r"C:/Program Files/Git/cmd/git.exe", r"C:/Program Files/Git/bin/git.exe"):
        if Path(cand).exists():
            return cand
    raise RuntimeError("git not found")


def run_git(args, check=True):
    p = subprocess.run([git_bin(), "-C", str(ROOT)] + args, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError("git %s failed: %s%s" % (" ".join(args), p.stdout, p.stderr))
    return p


def step(name, argv_fn, timeout=900):
    started = time.time()
    log("== %s" % name)
    try:
        proc = subprocess.run(argv_fn(), cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if out:
            log(out[-2000:])
        if err:
            log(err[-3000:])
        return {"name": name, "returncode": proc.returncode,
                "seconds": round(time.time() - started, 1),
                "ok": proc.returncode == 0,
                "stdout_tail": out[-800:], "stderr_tail": err[-1500:],
                "_stdout": out}
    except subprocess.TimeoutExpired:
        return {"name": name, "returncode": 124, "seconds": round(time.time() - started, 1),
                "ok": False, "stderr_tail": "timed out after %ss" % timeout}


def remote_heartbeat(url, timeout=20):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache",
                                               "User-Agent": "hermes-refresh-pipeline"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def remote_is_healthy(config):
    """True when a published heartbeat is young enough to trust the CI runner.

    Tries each configured URL in order. raw.githubusercontent.com comes first on
    purpose: it reflects what the scheduler committed, while the Pages copy can
    lag behind a slow or failed deployment.
    """
    urls = config.get("heartbeat_urls") or ([config["published_heartbeat_url"]]
                                           if config.get("published_heartbeat_url") else [])
    if not urls:
        return False, "no heartbeat_urls configured"
    payload = None
    errors = []
    for url in urls:
        try:
            payload = remote_heartbeat(url)
            break
        except Exception as exc:  # noqa: BLE001 - network
            errors.append("%s: %s" % (url, exc))
    if payload is None:
        return False, "published heartbeat unreachable: %s" % "; ".join(errors)
    stamp = payload.get("completed_utc")
    try:
        text = stamp.replace("Z", "+00:00")
        when = dt.datetime.fromisoformat(text)
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return False, "published heartbeat has unparseable completed_utc: %r" % stamp
    age = (utcnow() - when).total_seconds() / 3600.0
    limit = float(config["heartbeat_max_age_hours"])
    if age <= limit and payload.get("status") in ("ok", "fail"):
        return True, "published heartbeat %.1f h old, status %s" % (age, payload.get("status"))
    return False, "published heartbeat %.1f h old (limit %.0f h), status %s" % (
        age, limit, payload.get("status"))


def write_heartbeat(config, started, steps, check_payload, status):
    path = ROOT / config["heartbeat_path"].replace("\\", "/")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "completed_utc": iso(utcnow()),
        "started_utc": iso(started),
        "duration_s": round((utcnow() - started).total_seconds(), 1),
        "status": status,
        "cadence_hours": config.get("cadence_hours"),
        "host": socket.gethostname(),
        "user": getpass.getuser(),
        "python": sys.version.split()[0],
        "steps": steps,
        "sources": (check_payload or {}).get("results", []),
        "warnings": (check_payload or {}).get("warnings", []),
        "written_by": "tools/refresh_pipeline.py",
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path, payload


def commit(paths, message):
    run_git(["add", "--"] + paths)
    diff = run_git(["diff", "--cached", "--quiet"], check=False)
    if diff.returncode == 0:
        log("nothing to commit")
        return True
    run_git(["commit", "-m", message])
    for attempt in range(3):
        pull = run_git(["pull", "--rebase", "origin", "main"], check=False)
        if pull.returncode != 0:
            log("pull --rebase attempt %d failed: %s" % (attempt + 1, pull.stderr[-500:]))
            time.sleep(3)
            continue
        push = run_git(["push", "origin", "HEAD:main"], check=False)
        if push.returncode == 0:
            log("pushed %s" % message)
            return True
        log("push attempt %d failed: %s" % (attempt + 1, push.stderr[-500:]))
        time.sleep(3)
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Refresh page source artifacts, verify, heartbeat.")
    ap.add_argument("--watchdog", action="store_true",
                    help="skip the run when the published heartbeat is healthy")
    ap.add_argument("--skip-survey", action="store_true")
    ap.add_argument("--skip-picks", action="store_true")
    ap.add_argument("--render-page", action="store_true",
                    help="also rewrite the speculative page's data regions")
    ap.add_argument("--commit", action="store_true", help="git add/commit/push the artifacts")
    ap.add_argument("--commit-pages", action="store_true",
                    help="include rendered HTML in the commit (CI only; local editors may have it open)")
    ap.add_argument("--dry-run", action="store_true", help="run steps, write no heartbeat, no commit")
    args = ap.parse_args(argv)

    config = load_config()
    started = utcnow()

    if args.watchdog:
        healthy, why = remote_is_healthy(config)
        log("watchdog: %s" % why)
        if healthy:
            return 0

    py = sys.executable
    steps = []

    if not args.skip_survey:
        survey_argv = [py, str(ROOT / "tools" / "refresh_market_survey.py")]
        if args.render_page:
            survey_argv.append("--render-page")
        steps.append(step("market_survey", lambda: survey_argv))
    if not args.skip_picks:
        steps.append(step("best_picks", lambda: [py, str(ROOT / "tools" / "refresh_best_picks.py")]))

    # index.html is hand-written prose around marked data blocks, so it has no
    # whole-page generator and used to freeze at its last hand edit (2026-12-08)
    # while state.json moved every 2 h. Re-render its LIVE_STATE block from the
    # live artifact, the same marked-block pattern as VALID_PICKS.
    if args.render_page and (ROOT / "docs" / "state.json").exists():
        steps.append(step("index_live",
                          lambda: [py, str(ROOT / "tools" / "build_index_live.py"), "--apply"],
                          timeout=120))

    # The badge is derived from the artifact, so it must be re-stamped after the
    # artifact moves; otherwise the page reads stale for a reason that no longer holds.
    if args.render_page and (ROOT / "tools" / "freshness.py").exists():
        page = "docs/speculative-markets.html"
        steps.append(step("freshness_stamp",
                          lambda: [py, str(ROOT / "tools" / "freshness.py"), "--stamp", "--only", page],
                          timeout=120))

    check = step("freshness_check",
                 lambda: [py, str(ROOT / "tools" / "check_source_freshness.py"), "--json",
                          "--require-heartbeat"] if (ROOT / config["heartbeat_path"]).exists()
                 else [py, str(ROOT / "tools" / "check_source_freshness.py"), "--json"],
                 timeout=120)
    steps.append(check)
    check_payload = None
    try:
        check_payload = json.loads(check.get("_stdout") or "{}")
    except ValueError:
        log("check did not return JSON")

    refresh_failed = [s for s in steps if not s["ok"] and s["name"] != "freshness_check"]
    check_failed = check.get("returncode") != 0
    status = "fail" if (refresh_failed or check_failed) else "ok"

    if args.dry_run:
        log("dry run: status %s" % status)
        return 1 if status == "fail" else 0

    for s in steps:
        s.pop("_stdout", None)  # full stdout is for parsing only; tails go in the heartbeat
    heartbeat_path, heartbeat = write_heartbeat(config, started, steps, check_payload, status)
    log("heartbeat %s -> %s" % (status, heartbeat_path.relative_to(ROOT)))

    if args.commit:
        paths = ["docs/data/speculative_snapshot.json", "docs/best_picks.json",
                 "docs/data/contest_round01_2026-11-23.json",
                 config["heartbeat_path"]]
        if args.commit_pages:
            paths.append("docs/speculative-markets.html")
            paths.append("docs/index.html")
        existing = [p for p in paths if (ROOT / p).exists()]
        message = "data(refresh): %s pipeline run %s" % (config.get("cadence_hours", "?"), iso(started))
        if not commit(existing, message):
            return 3

    if refresh_failed or check_failed:
        print(json.dumps({"status": status,
                          "failed_steps": [s["name"] for s in refresh_failed] +
                                          (["freshness_check"] if check_failed else [])}))
        return 1 if check_failed and not refresh_failed else 2
    print(json.dumps({"status": "ok", "heartbeat": str(heartbeat_path.relative_to(ROOT))}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
