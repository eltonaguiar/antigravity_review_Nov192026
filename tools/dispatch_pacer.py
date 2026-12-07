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
MAX_CONCURRENT = 6          # above this, relay accounts answer "one request at a time"
SPACING_S = 1.5             # jittered spawn spacing; a burst is what feeds the bench loop
PROBE_TOKENS = 12

# delegate option -> router model id (mirrors config delegation.backends.model_map)
ROUTE_MODEL = {
    "paid": "agnes-3.0-flash", "fr-chaiku": "claude-haiku-5.5", "fr-luna": "gpt-6-luna",
    "fr-mm": "minimax-m3.1-flash", "fr-nv": "nvidia/nemotron-3-ultra-550b-a55b",
    "fr-ds-direct": "deepseek-v4.1-flash-1017", "fr-qw4": "qwen4-max", "fr-hy4": "agnes-3.0-flash",
    "fr-cmd": "command-a", "fr-glm54": "glm-5.4", "fr-kimi": "moonshotai/kimi-k2.6",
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
    """Models with an ACTIVE cooldown row, read from the router db. Reading is free; probing is not -
    a probe against a benched model can itself write another key-wide bench."""
    if not os.path.exists(DB):
        return set()
    now = int(time.time() * 1000)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    # Only provider-stated Retry-After ('authoritative') is respected. 'credit' and 'tier' rows are
    # routinely written by the router's key-wide bench on a model-tier error, and clearing them is the
    # routine hygiene step - skipping them would make a recoverable fleet look dead.
    rows = con.execute("SELECT DISTINCT model_id FROM rate_limit_cooldowns "
                       "WHERE expires_at_ms>? AND source='authoritative'", (now,)).fetchall()
    con.close()
    return {r[0] for r in rows}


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
        if model in blocked or model.split("/")[-1] in {b.split("/")[-1] for b in blocked}:
            res = {"ok": False, "code": "BENCHED", "err": "active cooldown row; not probed to avoid writing another bench"}
            res.update({"route": r, "model": model}); results.append(res)
            print(f"  {r:14s} {model:34s} SKIP benched")
            continue
        res = probe(model, key)
        res.update({"route": r, "model": model})
        results.append(res)
        if res["ok"]:
            live_models.setdefault(res.get("served") or model, []).append(r)
        print(f"  {r:14s} {model:34s} {'OK ' + str(res['secs']) + 's' if res['ok'] else 'FAIL ' + str(res.get('code'))}")
    distinct = len(live_models)
    collapsed = {m: rs for m, rs in live_models.items() if len(rs) > 1}
    wave = min(distinct, MAX_CONCURRENT, a.need or distinct)
    plan = {"schema": "dispatch-plan/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "routes_probed": len(routes), "routes_live": sum(1 for x in results if x["ok"]),
            "distinct_served_models": distinct, "collapsed": collapsed,
            "wave_size": wave, "spacing_s": SPACING_S, "max_concurrent": MAX_CONCURRENT,
            "assign": [{"route": rs[0], "served": m} for m, rs in live_models.items()][:wave],
            "refuse": []}
    if a.need and distinct < a.need:
        plan["refuse"].append("only %d distinct live backends for %d tasks - stage %d now, re-probe later"
                              % (distinct, a.need, distinct))
    if collapsed:
        plan["refuse"].append("collapsed routes: %s" % json.dumps(collapsed))
    print("\n" + json.dumps(plan, indent=1))
    return 0 if distinct else 1

if __name__ == "__main__":
    sys.exit(main())
