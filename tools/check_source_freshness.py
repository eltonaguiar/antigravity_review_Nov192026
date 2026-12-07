#!/usr/bin/env python3
"""Fail loudly when a page's source artifact has stopped being refreshed.

The failure this guards against: a scheduled job dies quietly, the page keeps
shipping, and nobody notices for two weeks. Three checks, cheapest first:

  1. Artifact staleness - every source in tools/refresh_config.json must carry a
     timestamp newer than its max_age_hours. Roles differ on purpose:
       live             recomputed every run, so a short limit is fair
       market_survey    refreshed data feeding a page that is re-rendered less
                        often; only the DATA age fails, the render lag is a warning
       historical_votes a frozen record; the re-mark must be fresh, and the vote
                        timestamp must still equal the frozen copy (a re-stamped
                        contest date is corruption, not freshness)
  2. Pipeline heartbeat - docs/data/freshness_heartbeat.json must be recent, which
     proves the pipeline itself is running and not merely that data is young.
  3. Remote heartbeat - `--remote` reads the PUBLISHED heartbeat over HTTP, so a
     machine that is not the runner can catch a dead scheduler (the dead-man's
     switch used by the local watchdog cron).

Usage:
    python tools/check_source_freshness.py
    python tools/check_source_freshness.py --json
    python tools/check_source_freshness.py --require-heartbeat
    python tools/check_source_freshness.py --remote <url>

Exit codes: 0 all good, 1 at least one FAIL, 3 config/IO problem.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "tools" / "refresh_config.json"


def now_utc() -> dt.datetime:
    return dt.datetime.now(tz=dt.timezone.utc)


def parse_stamp(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        stamp = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return stamp.astimezone(dt.timezone.utc)


def age_hours(stamp, now=None):
    if stamp is None:
        return None
    return max(0.0, ((now or now_utc()) - stamp).total_seconds() / 3600.0)


def first_stamp(payload, keys):
    for key in keys:
        stamp = parse_stamp(payload.get(key))
        if stamp is not None:
            return key, stamp
    return None, None


def check_source(name, spec, config, now):
    path = ROOT / spec["path"].replace("\\", "/")
    result = {
        "source": name, "path": spec["path"], "role": spec.get("role"),
        "max_age_hours": spec.get("max_age_hours"), "status": "FAIL",
        "detail": "", "as_of": None, "age_hours": None, "warnings": [],
    }
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        result["detail"] = "artifact missing"
        return result
    except (OSError, ValueError) as exc:
        result["detail"] = "unreadable: %s" % exc
        return result

    key, stamp = first_stamp(payload, spec.get("timestamp_keys") or ["generated_at"])
    if stamp is None:
        result["detail"] = "no usable timestamp in %s" % (spec.get("timestamp_keys"),)
        return result
    age = age_hours(stamp, now)
    result.update({
        "as_of": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "age_hours": round(age, 2),
        "timestamp_key": key,
    })

    limit = float(spec["max_age_hours"])
    if age <= limit:
        result["status"] = "OK"
        result["detail"] = "%.1f h old (limit %.0f h)" % (age, limit)
    else:
        result["detail"] = "STALE: %.1f h old (limit %.0f h)" % (age, limit)

    # Survey pages are re-rendered separately; report the lag, do not fail on it.
    if spec.get("render_key"):
        rkey, rstamp = first_stamp(payload, [spec["render_key"]])
        if rstamp is not None:
            rage = age_hours(rstamp, now)
            result["render_as_of"] = rstamp.strftime("%Y-%m-%dT%H:%M:%SZ")
            result["render_age_hours"] = round(rage, 2)
            if rage > float(spec.get("render_max_age_hours", 168)):
                result["warnings"].append(
                    "page not re-rendered since %s (%.1f d): the artifact is fresh, the page is not"
                    % (rstamp.date().isoformat(), rage / 24.0))

    # A frozen record that suddenly carries a new vote date has been tampered with.
    if spec.get("frozen_key"):
        frozen_path = ROOT / "docs" / "data" / "contest_round01_2026-11-23.json"
        if frozen_path.exists():
            try:
                frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
                if frozen.get("generated_utc") != payload.get(spec["frozen_key"]):
                    result["status"] = "FAIL"
                    result["detail"] = ("vote timestamp changed: %r != frozen %r - historical "
                                        "record must not be re-stamped"
                                        % (payload.get(spec["frozen_key"]), frozen.get("generated_utc")))
            except (OSError, ValueError):
                result["warnings"].append("frozen contest copy unreadable")
    return result


def check_heartbeat_file(config, now):
    path = ROOT / config["heartbeat_path"].replace("\\", "/")
    out = {"source": "heartbeat", "path": str(config["heartbeat_path"]), "status": "FAIL",
           "detail": "", "as_of": None, "age_hours": None}
    if not path.exists():
        out["detail"] = "no heartbeat file - pipeline has never run here"
        return out
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        out["detail"] = "unreadable: %s" % exc
        return out
    stamp = parse_stamp(payload.get("completed_utc"))
    if stamp is None:
        out["detail"] = "heartbeat has no completed_utc"
        return out
    age = age_hours(stamp, now)
    out.update({"as_of": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"), "age_hours": round(age, 2)})
    limit = float(config["heartbeat_max_age_hours"])
    if age <= limit:
        out["status"] = "OK"
        out["detail"] = "last pipeline run %.1f h ago (limit %.0f h)" % (age, limit)
    else:
        out["detail"] = "pipeline silent for %.1f h (limit %.0f h)" % (age, limit)
    return out


def fetch_remote(url, timeout=20):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "hermes-freshness-check"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main(argv=None) -> int:
    global CONFIG
    ap = argparse.ArgumentParser(description="Check that page source artifacts are still being refreshed.")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--require-heartbeat", action="store_true",
                    help="also fail when the pipeline heartbeat is missing or old")
    ap.add_argument("--remote", metavar="URL",
                    help="check the PUBLISHED heartbeat instead of local files")
    ap.add_argument("--config", metavar="PATH", help="alternate refresh_config.json (testing, drills)")
    args = ap.parse_args(argv)

    if args.config:
        CONFIG = Path(args.config)
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("config unreadable: %s" % exc, file=sys.stderr)
        return 3

    now = now_utc()
    results = []
    if args.remote:
        try:
            payload = fetch_remote(args.remote)
        except Exception as exc:  # noqa: BLE001 - network
            results.append({"source": "remote-heartbeat", "path": args.remote, "status": "FAIL",
                            "detail": "fetch failed: %s" % exc, "as_of": None, "age_hours": None})
        else:
            stamp = parse_stamp(payload.get("completed_utc"))
            age = age_hours(stamp, now)
            limit = float(config["heartbeat_max_age_hours"])
            ok = age is not None and age <= limit
            results.append({
                "source": "remote-heartbeat", "path": args.remote,
                "status": "OK" if ok else "FAIL",
                "detail": ("published heartbeat %.1f h old (limit %.0f h)" % (age, limit)) if age is not None
                          else "published heartbeat has no completed_utc",
                "as_of": stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if stamp else None,
                "age_hours": round(age, 2) if age is not None else None,
            })
    else:
        for name, spec in config["sources"].items():
            results.append(check_source(name, spec, config, now))
        if args.require_heartbeat:
            results.append(check_heartbeat_file(config, now))

    failed = [r for r in results if r["status"] == "FAIL"]
    warnings = [w for r in results for w in r.get("warnings", [])]

    if args.json:
        print(json.dumps({"checked_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "status": "FAIL" if failed else "OK",
                          "results": results, "warnings": warnings}, indent=2))
    else:
        for r in results:
            print("%-5s %-16s %-45s %s" % (r["status"], r["source"], r.get("as_of") or "-", r["detail"]))
        for w in warnings:
            print("WARN  %s" % w)
        print("RESULT: %s" % ("FAIL (%d)" % len(failed) if failed else "OK"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
