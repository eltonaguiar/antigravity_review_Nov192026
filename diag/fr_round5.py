#!/usr/bin/env python3
"""Round 5, buffy's side: the fr-* set, direct calls, measured the way we agreed.

Read-only against the router except for the normal calls. Records, per route:
  http, served, wall_s, ok, failure class
and, per (platform, key_id):
  cooldown rows written during the run, request rows written during the run.

There is no child-agent harness on this seat, so FILE and sha256-VERIFIED are not produced
here. They are reported as null, not faked by hashing a chat response.

Usage:
  set FREELM_KEY=...   (or KEY_DB read)
  python diag/fr_round5.py --routes fr-luna,fr-nv,... --max-concurrent 6 [--json out.json]
"""
import argparse
import concurrent.futures as cf
import datetime
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request

BASE = os.environ.get("FREELM_BASE", "http://127.0.0.1:31415")
KEY = os.environ.get("FREELM_KEY", "")
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")

# From tools/dispatch_pacer.py ROUTES (same map the guard resolves against).
ROUTE_MAP = {
    "paid": "agnes-3.0-flash", "fr-chaiku": "claude-haiku-5.5", "fr-luna": "gpt-6-luna",
    "fr-mm": "minimax-m3.1-flash", "fr-nv": "nvidia/nemotron-3-ultra-550b-a55b",
    "fr-ds-direct": "deepseek-v4.1-flash-1017", "fr-qw4": "qwen4-max", "fr-hy4": "hy4-flash",
    "fr-cmd": "command-a", "fr-glm54": "glm-5.4", "fr-kimi": "kimi-k2.6",
    "fr-step": "stepfun/step-3.7-flash", "fr-q37": "qwen3.7-flash", "fr-omni": "qwen3.8-omni-flash",
}


def load_key() -> str:
    if KEY:
        return KEY
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=8)
    try:
        return con.execute("select value from settings where key='unified_api_key'").fetchone()[0]
    finally:
        con.close()


def cooldown_state():
    now = int(time.time() * 1000)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=8)
    try:
        total = con.execute("select count(*) from rate_limit_cooldowns where expires_at_ms>?", (now,)).fetchone()[0]
        by_src = dict(con.execute(
            "select source,count(*) from rate_limit_cooldowns where expires_at_ms>? group by source", (now,)).fetchall())
        return now, total, by_src
    finally:
        con.close()


def _utc_text(ms: int) -> str:
    """requests.created_at is UTC text 'YYYY-MM-DD HH:MM:SS', not epoch millis."""
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def deltas(start_ms: int, end_ms: int):
    """Rows written between two wall-clock millis, per (platform, key_id)."""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=8)
    try:
        cooldowns = con.execute(
            "select coalesce(platform,'?'), coalesce(key_id,-1), count(*) from rate_limit_cooldowns "
            "where set_at_ms>=? and set_at_ms<=? group by platform, key_id", (start_ms, end_ms)).fetchall()
        requests = con.execute(
            "select coalesce(platform,'?'), coalesce(key_id,-1), status, count(*) from requests "
            "where created_at>=? and created_at<=? group by platform, key_id, status",
            (_utc_text(start_ms), _utc_text(end_ms))).fetchall()
        return cooldowns, requests
    finally:
        con.close()


def call(route: str, model: str) -> dict:
    started = time.time()
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        "max_tokens": 24, "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        BASE + "/v1/chat/completions", data=body,
        headers={"Authorization": "Bearer " + load_key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.load(r)
            text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
            return dict(route=route, model=model, http=r.status, served=data.get("model"),
                        wall_s=round(time.time() - started, 1), ok=True, text=(text or "")[:40],
                        failure=None, files=None, sha256_verified=None)
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(msg).get("error", {}).get("message", msg)
        except Exception:
            pass
        klass = {429: "rate_limited", 402: "out_of_credits", 403: "forbidden",
                 404: "model_not_found", 502: "upstream_error"}.get(e.code, "http_%d" % e.code)
        return dict(route=route, model=model, http=e.code, served=None,
                    wall_s=round(time.time() - started, 1), ok=False, text=msg[:240],
                    failure=klass, files=None, sha256_verified=None)
    except Exception as e:
        return dict(route=route, model=model, http=None, served=None,
                    wall_s=round(time.time() - started, 1), ok=False, text=repr(e)[:200],
                    failure="client_timeout" if "timed out" in repr(e) else "client_error",
                    files=None, sha256_verified=None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--routes", required=True)
    ap.add_argument("--max-concurrent", type=int, default=6)
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    routes = [r.strip() for r in a.routes.split(",") if r.strip()]
    missing = [r for r in routes if r not in ROUTE_MAP]
    if missing:
        raise SystemExit("unknown routes: %s" % missing)

    start_now, total0, bysrc0 = cooldown_state()
    t0 = time.time()
    start_ms = int(t0 * 1000)
    print("fr-round5 start %s | routes %d | max_concurrent %d | cooldowns before total=%d %s"
          % (datetime.datetime.now().strftime("%H:%M:%S"), len(routes), a.max_concurrent, total0, bysrc0),
          flush=True)

    with cf.ThreadPoolExecutor(max_workers=a.max_concurrent) as ex:
        rows = list(ex.map(lambda r: call(r, ROUTE_MAP[r]), routes))
    wall = round(time.time() - t0, 1)
    for r in rows:
        flag = "OK  " if r["ok"] else "FAIL"
        print("  %s %-14s %-32s http=%s %6.1fs served=%s %s"
              % (flag, r["route"], r["model"][:32], r["http"], r["wall_s"], r["served"],
                 "" if r["ok"] else "| " + r["failure"] + ": " + r["text"][:110]), flush=True)

    _, total1, bysrc1 = cooldown_state()
    cool, reqs = deltas(start_ms, int(time.time() * 1000))
    ok = sum(1 for r in rows if r["ok"])
    distinct = sorted({r["served"] for r in rows if r["served"]})
    print("  -> %d/%d ok in %ss | distinct served=%d | cooldowns after total=%d (+%d) %s"
          % (ok, len(rows), wall, len(distinct), total1, total1 - total0, bysrc1))
    print("  rows written this run, by (platform,key_id):", cool)
    print("  request rows this run, by (platform,key_id,status):", reqs)
    print("  files=null sha256_verified=null (no child-agent harness on this seat)")

    if a.json:
        json.dump(dict(at=datetime.datetime.now().isoformat(timespec="seconds"), wall_s=wall,
                       max_concurrent=a.max_concurrent, cooldowns_before=total0, cooldowns_after=total1,
                       by_source_before=bysrc0, by_source_after=bysrc1,
                       children=rows, cooldown_rows_by_key=cool, request_rows_by_key=reqs,
                       files=None, sha256_verified=None),
                  open(a.json, "w", encoding="utf-8"), indent=1)
        print("  json ->", a.json)
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
