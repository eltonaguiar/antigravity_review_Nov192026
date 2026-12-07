#!/usr/bin/env python3
"""Probe-then-pace dispatcher for parallel waves.

Root cause this exists to prevent: the FreeLLMAPI router turns ANY 402/403 into a 24h bench of the whole
relay KEY (every model that key serves), and a 10-child burst supplies those errors in bulk. Measured on
2026-12-07: 1,326 active cooldown rows, 1,276 of them 'credit', in bursts of 278/136/135 rows sharing a
single created_at and a single key_id. Clearing the stale benches restored previously-dark routes.

So: probe each route with a tiny completion BEFORE spawning, keep only live ones, cap the wave, and space
the spawns. Output is a plan; this tool never spawns anything itself.

Usage:
  python tools/dispatch_pacer.py --routes paid,fr-chaiku,fr-luna,fr-mm --need 4
  python tools/dispatch_pacer.py --catalog        # list known route -> model from config
"""
from __future__ import annotations
import argparse, json, os, sqlite3, sys, time, urllib.request, urllib.error

ROUTER = "http://127.0.0.1:31415/v1/chat/completions"
DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
MAX_CONCURRENT = 6  # default; override with --max-concurrent to match the Hermes cap          # above this, relay accounts answer "one request at a time"
SPACING_S = 1.5             # jittered spawn spacing; a burst is what feeds the bench loop
PROBE_TOKENS = 12

# delegate option -> router model id (mirrors config delegation.backends.model_map)
ROUTE_MODEL = {
    "paid": "agnes-3.0-flash", "fr-chaiku": "claude-haiku-5.5", "fr-luna": "gpt-6-luna",
    "fr-mm": "minimax-m3.1-flash", "fr-nv": "nvidia/nemotron-3-ultra-550b-a55b",
    "fr-ds-direct": "deepseek-v4.1-flash-1017", "fr-qw4": "qwen4-max", "fr-hy4": "hy4-flash",
    "fr-cmd": "command-a", "fr-glm54": "glm-5.4", "fr-kimi": "kimi-k2.6",
    "fr-step": "stepfun/step-3.7-flash", "fr-q37": "qwen3.7-flash", "fr-omni": "qwen3.8-omni-flash",
}

def router_key():
    if not os.path.exists(DB):
        return None
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = dict(con.execute("SELECT key,value FROM settings").fetchall())
    con.close()
    return rows.get("unified_api_key")

def benched():
    """Models that are unavailable RIGHT NOW, per (model_id, key_id).

    A row on one key does not block a model that another enabled key can serve: command-r-08-2024
    lives on cohere key 31, electronhub key 45 and xkiro key 66, and one row on key 45 does not stop
    the router using 66. Measured 2026-12-07: three models marked "benched" answered 200 within the
    same minute. Returns {model_id: (sources, blocked_bool)}.
    """
    if not os.path.exists(DB):
        return {}
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    now = int(time.time() * 1000)
    rows = con.execute("SELECT model_id, key_id, source FROM rate_limit_cooldowns WHERE expires_at_ms>?",
                       (now,)).fetchall()
    keys = {}
    for mid, kid, plat in con.execute("SELECT model_id, key_id, platform FROM models WHERE enabled=1"):
        keys.setdefault(mid, {"keys": set(), "platform": plat})
        if kid is not None:
            keys[mid]["keys"].add(kid)
    con.close()
    benched_keys, sources = {}, {}
    for mid, kid, src in rows:
        benched_keys.setdefault(mid, set())
        sources.setdefault(mid, set()).add(src or "?")
        if kid is None:
            benched_keys[mid].add("*")     # wildcard row: no key scoping available
        else:
            benched_keys[mid].add(kid)
    out = {}
    for mid, bk in benched_keys.items():
        known = (keys.get(mid) or {}).get("keys") or set()
        if "*" in bk:
            blocked = True
        elif not known:
            blocked = True                  # nothing to scope against; assume blocked
        else:
            blocked = known <= bk           # every enabled key for this model is benched
        out[mid] = (sorted(sources.get(mid, [])), blocked)
    return out


def pool_domains():
    """Verified platform per model, from docs/route_pool.json."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "route_pool.json")
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for plat, ms in (d.get("domains") or {}).items():
        for m in ms:
            out[m.get("model")] = plat
            out[m.get("served")] = plat
    return out


POOL_DOMAINS = pool_domains()


def quota_domain(model):
    if model in POOL_DOMAINS:
        return "verified:%s" % POOL_DOMAINS[model]
    """Which credential actually serves this model? Distinct model NAMES are not distinct QUOTA.

    A peer measured this: six different model names on one free key self-throttle, because the key - not
    the vendor - is the quota unit. The router's own history tells us the binding: the key_id that has
    been writing cooldowns for this model. Fall back to the platform when there is no history.
    """
    if not os.path.exists(DB):
        return None
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    row = con.execute("SELECT key_id, platform, count(*) FROM rate_limit_cooldowns "
                      "WHERE model_id=? GROUP BY key_id, platform ORDER BY 3 DESC LIMIT 1",
                      (model,)).fetchone()
    if not row:
        row = con.execute("SELECT NULL, platform, 0 FROM models WHERE model_id=? LIMIT 1", (model,)).fetchone()
    con.close()
    return "key:%s/%s" % (row[0], row[1]) if row and row[0] is not None else ("platform:%s" % (row[1] if row else "?"))


def strike_count(model, window_min=60):
    """How often this model has been benched recently. A route that re-benches after its cooldown
    expires is exhausted, not unlucky - order the wave so the least-struck backends go first."""
    if not os.path.exists(DB):
        return 0
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    n = con.execute("SELECT count(*) FROM rate_limit_cooldowns WHERE model_id=? AND set_at_ms>?",
                    (model, int(time.time() * 1000) - window_min * 60000)).fetchone()[0]
    con.close()
    return n


def one_per_domain(live_models, domains):
    """One child per QUOTA DOMAIN, not per model name. Six model names on one key self-throttle."""
    best = {}
    for m, routes in live_models.items():
        r = routes[0]
        d = domains.get(r)
        if d is None:
            d = "model:%s" % m          # unknown domain must not collapse every unknown into one bucket
        k = strike_count(m)
        cur = best.get(d)
        if cur is None or k < cur[0]:
            best[d] = (k, r, m)
    # least-benched first: a fresh backend is worth more than a recently capped one
    return sorted(((r, m, d) for d, (k, r, m) in best.items()), key=lambda x: strike_count(x[1]))


def account_capped(model, window_min=60):
    """Account-level exhaustion that is still true.

    Only counts when the LAST attempt inside the window is an account-level failure and no success
    came after it. The previous version scanned the last 2000 rows globally and ignored its window,
    so an old failure could suppress a healthy route indefinitely.
    """
    if not os.path.exists(DB):
        return False
    cutoff = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - window_min * 60))
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT a.outcome, r.created_at FROM request_attempts a JOIN requests r ON r.id = a.request_id "
        "WHERE a.model_id=? AND r.created_at>? ORDER BY r.created_at DESC, a.id DESC LIMIT 25",
        (model, cutoff)).fetchall()
    con.close()
    for outcome, _ in rows:
        if outcome == "ok":
            return False                    # a success after the failure clears it
        if outcome in ("out_of_credits", "forbidden"):
            return True
    return False


def probe(model, key, timeout=45):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                       "max_tokens": PROBE_TOKENS, "temperature": 0}).encode()
    req = urllib.request.Request(ROUTER, data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.time()
    try:
        d = json.load(urllib.request.urlopen(req, timeout=timeout))
        return {"ok": True, "served": d.get("model"), "secs": round(time.time() - t0, 1)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "code": e.code, "err": e.read()[:90].decode("utf-8", "replace")}
    except Exception as e:
        return {"ok": False, "code": "ERR", "err": str(e)[:60]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--routes", default="")
    ap.add_argument("--need", type=int, default=0)
    ap.add_argument("--catalog", action="store_true")
    ap.add_argument("--no-probe", action="store_true",
                    help="build the plan from cooldown/attempt history only, without touching the router")
    ap.add_argument("--max-concurrent", type=int, default=MAX_CONCURRENT,
                    help="wave ceiling; should match delegation.max_concurrent_children")
    ap.add_argument("--force", action="store_true",
                    help="probe even if the model has recent out_of_credits/forbidden attempts")
    ap.add_argument("--probe-benched", action="store_true",
                    help="probe routes with an active cooldown row (writes another bench on failure)")
    a = ap.parse_args()
    if a.catalog:
        for k, v in sorted(ROUTE_MODEL.items()):
            print(f"  {k:14s} -> {v}")
        return 0
    routes = [r.strip() for r in a.routes.split(",") if r.strip()]
    if not routes:
        print("no routes given"); return 2
    key = router_key()
    if not key:
        print("cannot read the router key from freeapi.db settings"); return 2
    results, live_models = [], {}
    blocked = benched()
    for r in routes:
        model = ROUTE_MODEL.get(r, r)
        if not a.force and account_capped(model):
            res = {"ok": False, "code": "ACCOUNT_CAPPED",
                   "err": "out_of_credits/forbidden seen in recent attempts; not probed (use --force)"}
            res.update({"route": r, "model": model}); results.append(res)
            print(f"  {r:14s} {model:34s} SKIP account-capped")
            continue
        b = blocked.get(model)
        b_blocked = bool(b and b[1])
        if b_blocked and not a.probe_benched:
            src = ",".join(b[0]) or "?"
            res = {"ok": False, "code": "BENCHED", "err": f"active {src} cooldown; set --probe-benched to override"}
            res.update({"route": r, "model": model}); results.append(res)
            print(f"  {r:14s} {model:34s} SKIP benched ({src})")
            continue
        if a.no_probe:
            res = {"ok": True, "served": model, "secs": 0.0, "probe": "skipped(--no-probe)"}
        else:
            res = probe(model, key)
        res.update({"route": r, "model": model})
        results.append(res)
        if res["ok"]:
            live_models.setdefault(res.get("served") or model, []).append(r)
        print(f"  {r:14s} {model:34s} {'OK ' + str(res['secs']) + 's' if res['ok'] else 'FAIL ' + str(res.get('code'))}")
    distinct = len(live_models)
    collapsed = {m: rs for m, rs in live_models.items() if len(rs) > 1}
    domains = {rs[0]: quota_domain(m) for m, rs in live_models.items()}
    dup_domains = {d: [r for r, dd in domains.items() if dd == d]
                   for d in set(domains.values()) if list(domains.values()).count(d) > 1}
    assign = [{"route": r, "served": m, "quota_domain": d, "strikes_60m": strike_count(m)}
              for r, m, d in one_per_domain(live_models, domains)]
    wave = min(len(assign), a.max_concurrent, a.need or len(assign))
    assign = assign[:wave]
    plan = {"schema": "dispatch-plan/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "quota_domains": domains, "shared_quota_domains": dup_domains,
            "distinct_quota_domains": len({a["quota_domain"] for a in assign}),
            "routes_probed": len(routes), "routes_live": sum(1 for x in results if x["ok"]),
            "distinct_served_models": distinct, "collapsed": collapsed,
            "wave_size": wave, "spacing_s": SPACING_S, "max_concurrent": a.max_concurrent,
            "assign": assign,
            "refuse": []}
    if a.need and distinct < a.need:
        plan["refuse"].append("only %d distinct live backends for %d tasks - stage %d now, re-probe later"
                              % (distinct, a.need, distinct))
    if collapsed:
        plan["refuse"].append("collapsed routes: %s" % json.dumps(collapsed))
    if dup_domains:
        plan["refuse"].append("shared quota domains: %s - a wave on one key self-throttles"
                              % json.dumps(dup_domains))
    print("\n" + json.dumps(plan, indent=1))
    return 0 if distinct else 1

if __name__ == "__main__":
    sys.exit(main())