#!/usr/bin/env python3
"""Build a dispatchable route pool from the router's OWN catalogue instead of our 20 pinned tokens.

Why: our delegate tokens cluster on `custom`, which is effectively one relay account. The router has
4,428 catalog models across 98 platforms and 129 enabled keys, and 12 platforms have served real requests
in the last six hours. A wave of ten is only impossible if we keep asking the same key ten times.

Selects candidates from platforms with recent successes, skips models with out_of_credits/forbidden
history or an active cooldown row, probes them concurrently with a 2-token completion, and writes
docs/route_pool.json with the verified list grouped by quota domain.
"""
from __future__ import annotations
import argparse, collections, concurrent.futures as cf, json, os, sqlite3, sys, time, urllib.error, urllib.request

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
ROUTER = "http://127.0.0.1:31415"

def router_key():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    row = con.execute("SELECT value FROM settings WHERE key='unified_api_key'").fetchone()
    con.close()
    return row[0] if row else None

def candidates(per_platform=3, hours=6):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    now = int(time.time() * 1000)
    # requests.created_at is stored in UTC; using localtime silently widened the window (11h for a
    # "6 hour" filter on this UTC-5 host)
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - hours * 3600))
    good = [r[0] for r in con.execute(
        "SELECT platform FROM requests WHERE status='success' AND created_at>? "
        "GROUP BY platform ORDER BY count(*) DESC", (since,))]
    # window the exclusion: a credit wall months ago must not blacklist a model forever
    cap_since = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - 48 * 3600))
    capped = {r[0] for r in con.execute(
        "SELECT DISTINCT a.model_id FROM request_attempts a JOIN requests r ON r.id=a.request_id "
        "WHERE a.outcome IN ('out_of_credits','forbidden') AND r.created_at>?", (cap_since,))}
    benched = {r[0] for r in con.execute(
        "SELECT DISTINCT model_id FROM rate_limit_cooldowns WHERE expires_at_ms>?", (now,))}
    out, seen = [], set()
    MIN_CTX = 64000  # Hermes refuses any child model with a smaller window
    for plat in good:
        # supports_tools is not optional for us: a delegate child that cannot call tools answers the
        # first prompt and then fails with "model lacks tool-calling" - two children died that way on
        # 2026-12-07 after passing a plain-completion probe.
        rows = con.execute("SELECT model_id FROM models WHERE platform=? AND enabled=1 "
                           "AND COALESCE(context_window,0)>=? AND COALESCE(supports_tools,0)=1 "
                           "ORDER BY COALESCE(intelligence_rank, 999) LIMIT 80",
                           (plat, MIN_CTX)).fetchall()
        picked = 0
        for (m,) in rows:
            # @cf/* ids are Workers AI deployments whose SERVED window (6,553 on this host) is smaller
            # than the catalogue row claims; Hermes rejects them at spawn, so exclude them here
            if m.startswith("@cf/"):
                continue
            if m in capped or m in benched or m in seen:
                continue
            out.append({"platform": plat, "model": m})
            seen.add(m); picked += 1
            if picked >= per_platform:
                break
    con.close()
    return out

def probe(item, key, timeout=45):
    # probe WITH a tool: a model that only answers chat looks alive here and dies in a child
    tools = [{"type": "function", "function": {"name": "noop", "description": "no-op",
              "parameters": {"type": "object", "properties": {}}}}]
    body = json.dumps({"model": item["model"], "messages": [{"role": "user", "content": "s"}],
                       "max_tokens": 16, "tools": tools,
                       "tool_choice": {"type": "function", "function": {"name": "noop"}}}).encode()
    req = urllib.request.Request(ROUTER + "/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.time()
    try:
        d = json.load(urllib.request.urlopen(req, timeout=timeout))
        choices = d.get("choices") or []
        if not choices:
            return {**item, "ok": False, "code": "EMPTY", "err": "200 with no choices"}
        msg = (choices[0] or {}).get("message") or {}
        if not msg.get("tool_calls"):
            # a forced tool_choice that comes back without tool_calls means the route cannot call tools,
            # even if its catalogue row claims supports_tools=1
            return {**item, "ok": False, "code": "NO_TOOL_CALL",
                    "err": "forced tool_choice but no tool_calls in the response"}
        return {**item, "ok": True, "served": d.get("model"), "secs": round(time.time() - t0, 1)}
    except urllib.error.HTTPError as e:
        return {**item, "ok": False, "code": e.code, "err": e.read()[:120].decode("utf-8", "replace")}
    except Exception as e:
        return {**item, "ok": False, "code": "ERR", "err": str(e)[:80]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-platform", type=int, default=3)
    ap.add_argument("--hours", type=int, default=6)
    ap.add_argument("--workers", type=int, default=10)
    a = ap.parse_args()
    key = router_key()
    if not key:
        print("no unified key in settings"); return 2
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows_before = con.execute("SELECT count(*) FROM rate_limit_cooldowns").fetchone()[0]
    con.close()
    cand = candidates(a.per_platform, a.hours)
    print(f"candidates from {len({c['platform'] for c in cand})} platforms with recent successes: {len(cand)}")
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        results = list(ex.map(lambda it: probe(it, key), cand))
    # the SERVED model is what the child will run on, so its window is what Hermes checks
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    def ctx_ok(r):
        """EVERY known window for this model must clear the floor - the requested id and the served id.
        Returning on the first hit let @cf/meta/llama-4-scout pass on its 64K catalogue row while the
        served deployment was 6,553 tokens, which then failed at spawn."""
        seen = []
        for mid in (r["model"], r.get("served")):
            if not mid:
                continue
            row = con.execute("SELECT max(COALESCE(context_window,0)) FROM models "
                              "WHERE model_id=? AND platform=?", (mid, r["platform"])).fetchone()
            if row and row[0]:
                seen.append(row[0])
        return bool(seen) and min(seen) >= 64000
    ctx_rejected = [r for r in results if r["ok"] and not ctx_ok(r)]
    ok = [r for r in results if r["ok"] and ctx_ok(r)]
    # the probe itself writes cooldown rows; anything that just got benched must not be published
    now_ms = int(time.time() * 1000)
    benched_now = {r[0] for r in con.execute("SELECT DISTINCT model_id FROM rate_limit_cooldowns "
                                             "WHERE expires_at_ms>?", (now_ms,))}
    dropped_benched = [r for r in ok if r.get("served") in benched_now or r["model"] in benched_now]
    ok = [r for r in ok if r not in dropped_benched]
    con.close()
    by_domain = collections.defaultdict(list)
    for r in ok:
        by_domain[r["platform"]].append({"model": r["model"], "served": r.get("served"), "secs": r["secs"]})
    fails = collections.Counter((r.get("code") or "ERR") for r in results if not r["ok"])
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows_after = con.execute("SELECT count(*) FROM rate_limit_cooldowns").fetchone()[0]
    con.close()
    pool = {"schema": "route-pool/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "probed": len(results), "live": len(ok), "distinct_domains": len(by_domain),
            "rows_before": rows_before, "rows_after": rows_after,
            "failure_classes": dict(fails), "domains": by_domain,
            "dropped_benched_by_probe": [{"platform": r["platform"], "model": r["model"]} for r in dropped_benched],
            "rejected_small_context": [{"platform": r["platform"], "served": r.get("served")} for r in ctx_rejected]}
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "route_pool.json")
    json.dump(pool, open(out, "w", encoding="utf-8"), indent=1)
    print(f"live {len(ok)}/{len(results)} across {len(by_domain)} distinct domains; failures {dict(fails)}")
    print(f"cooldown rows {rows_before} -> {rows_after} (+{rows_after - rows_before})")
    for plat, ms in sorted(by_domain.items(), key=lambda x: -len(x[1])):
        print(f"   {plat:16s} {len(ms)} live  e.g. {ms[0]['served'] or ms[0]['model']}")
    print("wrote", out)
    return 0 if len(by_domain) >= 10 else 1

if __name__ == "__main__":
    raise SystemExit(main())
