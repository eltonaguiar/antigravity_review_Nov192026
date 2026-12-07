"""Re-probe stale zero-quota keys through the router's own per-key test path.

Why this instrument: provider_quota_state records a zero from an error body and then
nothing re-checks it. The router's cooldown probe only looks at *active* cooldowns, so
an expired quota zero is never revisited. POST /api/models/:id/test does what we need:
it pins a model to its key (models.key_id), makes one tiny real completion, and reports
success / latency / error, or a diagnosis (pausedKeyCount) if the key is benched.

Read-only until it dispatches. Each probe is one 256-token "ping" on a model already
bound to the target key.

Usage:
  python diag/reprobe_stale_zero_keys_2026-12-07.py --max-age-hours 24 [--limit N] [--json out.json]
"""
import argparse
import datetime
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request

try:  # provider error bodies are not always cp1252 on a Windows console
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = os.environ.get("FREELM_BASE", "http://127.0.0.1:31415")
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
SPACING_S = 2.0  # between probes; queue follows the TCP-like spacing we used all along


def ro():
    return sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True, timeout=10)


def admin_token():
    req = urllib.request.Request(
        BASE + "/api/auth/desktop-session", data=b"{}",
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["token"]


def post(path, token, timeout=120):
    req = urllib.request.Request(
        BASE + path, data=b"{}", method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace")), round(time.time() - started, 1)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body)
        except Exception:
            body = {"raw": body[:300]}
        return e.code, body, round(time.time() - started, 1)
    except Exception as e:
        return None, {"error": repr(e)[:200]}, round(time.time() - started, 1)


def targets(max_age_h):
    """Keys whose every quota row is <= 0 and whose newest observation is stale."""
    now_ms = int(time.time() * 1000)
    con = ro()
    try:
        rows = list(con.execute(
            "select platform, key_id, remaining_value, observed_at from provider_quota_state"))
        per_key = {}
        for plat, kid, rem, obs in rows:
            per_key.setdefault((plat, kid), []).append((rem, obs))

        def age_h(obs):
            if not obs:
                return 1e9
            try:
                s = str(obs).replace("Z", "+00:00")
                d = datetime.datetime.fromisoformat(s)
                if d.tzinfo is None:
                    d = d.replace(tzinfo=datetime.timezone.utc)
                return (datetime.datetime.now(datetime.timezone.utc) - d).total_seconds() / 3600.0
            except Exception:
                return 1e9

        # quota rows sometimes carry key_id 0/NULL as a sentinel; map those onto the
        # platform's real key when there is exactly one.
        real = {}
        for pid, plat in con.execute("select id, platform from api_keys where enabled=1"):
            real.setdefault(plat, []).append(pid)

        out = []
        for (plat, kid), vals in per_key.items():
            if kid not in real.get(plat, []):
                cands = real.get(plat, [])
                if len(cands) == 1:
                    kid = cands[0]
                else:
                    continue
            nums = [v[0] for v in vals if isinstance(v[0], (int, float))]
            if not nums or any(n > 0 for n in nums):
                continue
            newest = max(age_h(v[1]) for v in vals)
            out.append(dict(platform=plat, key_id=kid, rows=len(vals),
                            age_h=round(newest, 1), stale=newest >= max_age_h))
        # quota sentinels can resolve two rows onto the same key; keep the newest one
        merged = {}
        for r in out:
            k = (r["platform"], r["key_id"])
            if k not in merged or r["age_h"] < merged[k]["age_h"]:
                merged[k] = r
        out = sorted(merged.values(), key=lambda r: -r["age_h"])
        return out
    finally:
        con.close()


def pick_model(platform, key_id):
    """An enabled model for this key. Single-key platforms store key_id NULL."""
    con = ro()
    try:
        rows = list(con.execute(
            "select id, model_id from models where key_id=? and platform=? and enabled=1 "
            "order by (supports_tools is not null) desc, id", (key_id, platform)))
        if not rows:
            rows = list(con.execute(
                "select id, model_id from models where key_id is null and platform=? and enabled=1 "
                "order by (supports_tools is not null) desc, id", (platform,)))
        for mid, name in rows:
            sib = con.execute("select count(*) from models where platform=? and model_id=? and enabled=1",
                              (platform, name)).fetchone()[0]
            if sib == 1:
                return mid, name
        return (rows[0][0], rows[0][1]) if rows else (None, None)
    finally:
        con.close()


def snapshot():
    con = ro()
    try:
        quota = {(p, k): (rem, obs) for p, k, rem, obs in con.execute(
            "select platform, key_id, remaining_value, observed_at from provider_quota_state")}
        status = {r[0]: (r[1], r[2]) for r in con.execute(
            "select id, status, last_healthy_at from api_keys")}
        return quota, status
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age-hours", type=float, default=24.0,
                    help="staleness floor; use 0 to include every zero-quota key")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--spacing", type=float, default=SPACING_S)
    ap.add_argument("--exclude", default="", help="earlier result json whose keys to skip")
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    tok = admin_token()
    allc = targets(a.max_age_hours)
    todo = [t for t in allc if t["stale"]]
    if a.exclude:
        done = {(r["platform"], r["key_id"]) for r in json.load(open(a.exclude))["results"]}
        todo = [t for t in todo if (t["platform"], t["key_id"]) not in done]
        print("excluding %d already-probed keys" % len(done))
    stale_keys = [t for t in allc if t["stale"]]
    if a.limit:
        todo = todo[:a.limit]
    print("all-zero quota keys: %d | stale >= %.0fh: %d | probing: %d"
          % (len(allc), a.max_age_hours, len(stale_keys), len(todo)), flush=True)

    before_quota, before_status = snapshot()
    results = []
    t_start = time.time()
    for i, t in enumerate(todo):
        if i:
            time.sleep(a.spacing)
        mid, name = pick_model(t["platform"], t["key_id"])
        rec = dict(t)
        rec["model_row_id"], rec["model"] = mid, name
        if mid is None:
            rec.update(outcome="no_enabled_model", http=None, detail="key has no enabled model")
            results.append(rec)
            print("  SKIP %-14s key=%-4s no enabled model" % (t["platform"], t["key_id"]), flush=True)
            continue
        h, hbody, hs = post("/api/health/check/%d" % t["key_id"], tok, timeout=90)
        rec["health_http"], rec["health"] = h, hbody
        http, body, wall = post("/api/models/%d/test" % mid, tok, timeout=150)
        ok = bool(isinstance(body, dict) and body.get("success"))
        rec.update(http=http, wall_s=wall, success=ok,
                   latency_ms=body.get("latencyMs") if isinstance(body, dict) else None,
                   error=(body.get("error") if isinstance(body, dict) else None),
                   reason=(body.get("reason") if isinstance(body, dict) else None),
                   paused=(body.get("pausedKeyCount") if isinstance(body, dict) else None))
        rec["outcome"] = ("served" if ok else
                          "blocked_by_router" if rec["paused"] else
                          "failed")
        results.append(rec)
        print("  %-9s %-14s key=%-4s %-28s %5ss %s"
              % (rec["outcome"], t["platform"], t["key_id"], (name or "")[:28], wall,
                 "" if ok else "| " + str(rec["error"] or rec["reason"])[:90]), flush=True)

    wall_total = round(time.time() - t_start, 1)
    after_quota, after_status = snapshot()

    changed = []
    for r in results:
        k = (r["platform"], r["key_id"])
        b, af = before_quota.get(k), after_quota.get(k)
        if b != af:
            changed.append(dict(platform=k[0], key_id=k[1], before=b, after=af))
    health_changed = [
        dict(key_id=k, before=before_status.get(k), after=after_status.get(k))
        for k in {r["key_id"] for r in results}
        if before_status.get(k) != after_status.get(k)]

    served = [r for r in results if r["outcome"] == "served"]
    blocked = [r for r in results if r["outcome"] == "blocked_by_router"]
    failed = [r for r in results if r["outcome"] == "failed"]
    print("\n== summary over %ss" % wall_total)
    print("  probed: %d | served (quota back): %d | failed (still out): %d | blocked by router: %d | no model: %d"
          % (len(results), len(served), len(failed), len(blocked),
             sum(1 for r in results if r["outcome"] == "no_enabled_model")))
    print("  quota rows rewritten: %d | key status changed: %d" % (len(changed), len(health_changed)))
    for c in changed[:12]:
        print("    %-14s key=%-4s %s -> %s" % (c["platform"], c["key_id"], c["before"], c["after"]))
    if served:
        print("  recovered keys:", ", ".join("%s/%s" % (r["platform"], r["key_id"]) for r in served))

    if a.json:
        json.dump(dict(
            at=datetime.datetime.now().isoformat(timespec="seconds"),
            max_age_hours=a.max_age_hours, wall_s=wall_total, spacing_s=a.spacing,
            all_zero_keys=len(allc), stale_keys=len(stale_keys), probed=len(results),
            served=len(served), failed=len(failed), blocked_by_router=len(blocked),
            quota_rows_rewritten=changed, key_status_changed=health_changed,
            results=results), open(a.json, "w", encoding="utf-8"), indent=1)
        print("  json ->", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
