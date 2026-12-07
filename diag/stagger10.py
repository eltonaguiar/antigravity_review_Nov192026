#!/usr/bin/env python3
"""Post-upgrade staggered probe: 10 dispatches, 5 s between starts, measure cooldown fan-out.

What we are testing on 0.16.67: an ordinary per-model credit failure must bench only that model,
not every enabled model on the platform (the 0.16.55 burst wrote 300-400 rows per key).
"""
import concurrent.futures as cf, datetime, json, os, sqlite3, time, urllib.error, urllib.request

BASE = os.environ.get("FREELM_BASE", "http://127.0.0.1:31415")
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
STAGGER = 5.0
ROUTES = {
    "fr-luna": "gpt-6-luna", "fr-nv": "nvidia/nemotron-3-ultra-550b-a55b",
    "fr-ds-direct": "deepseek-v4.1-flash-1017", "fr-qw4": "qwen4-max", "fr-hy4": "hy4-flash",
    "fr-cmd": "command-a", "fr-glm54": "glm-5.4", "fr-kimi": "kimi-k2.6",
    "fr-step": "stepfun/step-3.7-flash", "fr-q37": "qwen3.7-flash",
}

def key():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=8)
    try: return c.execute("select value from settings where key='unified_api_key'").fetchone()[0]
    finally: c.close()

def cool_rows():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=8)
    try:
        return {tuple(r) for r in c.execute(
            "select platform,key_id,model_id,expires_at_ms,source from rate_limit_cooldowns")}
    finally: c.close()

def call(route, model):
    t0 = time.time()
    body = json.dumps({"model": model, "messages": [
        {"role": "user", "content": "Reply with exactly: OK"}], "max_tokens": 8}).encode()
    req = urllib.request.Request(f"{BASE}/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key()}",
                                          "Content-Type": "application/json"})
    http, ok, snippet, served = None, False, "", None
    try:
        with urllib.request.urlopen(req, timeout=130) as r:
            http = r.status; raw = r.read(4000).decode("utf-8", "replace")
            try:
                j = json.loads(raw); served = j.get("model")
                ok = bool(j.get("choices") and j["choices"][0].get("message"))
                snippet = (j["choices"][0]["message"].get("content") or "")[:60] if ok else raw[:120]
            except Exception: snippet = raw[:120]
    except urllib.error.HTTPError as e:
        http, snippet = e.code, e.read()[:300].decode("utf-8", "replace")
    except Exception as e:
        snippet = f"{type(e).__name__}: {e}"
    return {"route": route, "requested": model, "served": served, "http": http, "ok": ok,
            "wall_s": round(time.time() - t0, 1), "body": snippet}

before = cool_rows()
print(f"start {datetime.datetime.now():%H:%M:%S} | 10 calls | stagger {STAGGER}s | cooldowns before={len(before)}")
started = []
with cf.ThreadPoolExecutor(max_workers=10) as ex:
    futs = []
    for i, (route, model) in enumerate(ROUTES.items()):
        if i: time.sleep(STAGGER)
        started.append(time.time())
        futs.append(ex.submit(call, route, model))
        print(f"  dispatch {i+1:2d} {route:13s} {model}  (+{time.time()-started[0]:.0f}s)")
    rows = [f.result() for f in futs]

after = cool_rows()
new = after - before
print(f"\nfinish {datetime.datetime.now():%H:%M:%S} | elapsed {time.time()-started[0]:.0f}s | ok {sum(r['ok'] for r in rows)}/10")
print(f"cooldowns before={len(before)} after={len(after)} new={len(new)}\n")
for r in rows:
    print(f"  {r['route']:13s} http={str(r['http']):4s} ok={str(r['ok']):5s} {r['wall_s']:6.1f}s served={r['served']} :: {r['body'][:80]!r}")

if new:
    print("\nnew cooldown rows by key:")
    agg = {}
    for p, k, m, exp, src in new:
        agg.setdefault((p, k, src), []).append(m)
    for (p, k, src), ms in sorted(agg.items(), key=lambda x: -len(x[1])):
        print(f"  {p}/key{k} src={src}: {len(ms)} model(s) -> {sorted(set(ms))[:6]}{' ...' if len(set(ms))>6 else ''}")
    print("\nmodel list size per platform (what a platform-wide bench would write):")
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    for (p,) in c.execute("select distinct platform from models"):
        n = c.execute("select count(*) from models where platform=? and enabled=1", (p,)).fetchone()[0]
        if n: print(f"  {p}: {n} enabled models")
    c.close()
json.dump({"rows": rows, "new_cooldowns": [list(x) for x in new],
           "at": datetime.datetime.now().isoformat(timespec="seconds")},
          open("diag/stagger10_result.json", "w", encoding="utf-8"), indent=1)
