#!/usr/bin/env python3
"""Multi-dispatch harness: N parallel model calls with stagger and failover, no agent loop.

Why this exists: delegate_task gives each child a full agent loop (every tool call = another LLM request), so
10 children is 100-300 requests and the free quotas die. Here each "worker" is ONE http request. Ten workers is
ten requests. Failover is explicit: if a model 429s or errors, the worker takes the next untried model from the
pool and retries, so a single dead route costs one request instead of a task.

Modes:
  --trial        probe untested enabled models (no request history) that clear ctx/tools filters
  --dispatch     fan out K workers over distinct models, each doing a real completion
Both write docs/multi_dispatch_<mode>_<ts>.json and print a compact table.

Usage:
  python multi_dispatch.py --mode trial --limit 20
  python multi_dispatch.py --mode dispatch --workers 10 --stagger 8
"""
from __future__ import annotations
import argparse, json, os, sqlite3, sys, threading, time, urllib.error, urllib.request

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
BASE = "http://127.0.0.1:31415"
REPO = r"C:\Users\zerou\antigravity_review_Nov192026"


def unified_key():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    k = con.execute("SELECT value FROM settings WHERE key='unified_api_key'").fetchone()[0]
    con.close()
    return k


def pool(limit=None, min_ctx=64000, tools_only=True, untested_only=False):
    """Candidate routes: one row per model id, preferring ids that historically succeed."""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    q = """
    SELECT m.model_id,
           max(m.context_window) ctx,
           count(DISTINCT m.platform) plats,
           coalesce((SELECT sum(r.status='success') FROM requests r WHERE r.model_id=m.model_id
                     AND r.created_at > datetime('now','-7 days')), 0) ok7,
           coalesce((SELECT count(*) FROM requests r WHERE r.model_id=m.model_id
                     AND r.created_at > datetime('now','-7 days')), 0) n7
    FROM models m
    WHERE m.enabled=1 AND (m.context_window IS NULL OR m.context_window >= ?)
      AND (? = 0 OR m.supports_tools=1)
    GROUP BY m.model_id
    """
    rows = con.execute(q, (min_ctx, 1 if tools_only else 0)).fetchall()
    con.close()
    out = []
    for mid, ctx, plats, ok7, n7 in rows:
        if untested_only and n7 > 0:
            continue
        rate = (ok7 / n7) if n7 else 0.0
        out.append({"model": mid, "ctx": ctx, "platforms": plats, "ok7": ok7, "attempts7": n7, "rate": round(rate, 3)})
    # verified first, then untested, then the rest
    out.sort(key=lambda r: (-r["rate"], -r["ok7"], -(r["ctx"] or 0)))
    return out[:limit] if limit else out


def call(key, model, prompt="Reply with exactly: OK", maxtok=24, timeout=120):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": maxtok}).encode()
    t0 = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            BASE + "/v1/chat/completions", data=body,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}), timeout=timeout)
        d = json.load(r)
        served = d.get("model")
        content = (d["choices"][0]["message"].get("content") or "")[:40]
        return {"ok": True, "http": r.status, "served": served, "content": content,
                "tokens": (d.get("usage") or {}).get("total_tokens"), "latency_s": round(time.time() - t0, 1)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": e.read()[:120].decode("utf-8", "replace"),
                "latency_s": round(time.time() - t0, 1)}
    except Exception as e:
        return {"ok": False, "http": "ERR", "error": str(e)[:90], "latency_s": round(time.time() - t0, 1)}


def mode_trial(key, limit, min_ctx):
    cands = pool(limit=limit, min_ctx=min_ctx, tools_only=False, untested_only=True)
    print(f"trial: {len(cands)} untested models (ctx>={min_ctx})\n")
    results = []
    for c in cands:
        r = call(key, c["model"], maxtok=16)
        r.update({"model": c["model"], "ctx": c["ctx"], "platforms": c["platforms"]})
        results.append(r)
        flag = "OK " if r["ok"] else str(r.get("http"))
        print(f"  {flag:6s} {c['model'][:44]:44s} {r.get('latency_s')}s {str(r.get('error') or r.get('content'))[:40]}")
    return {"schema": "multi-dispatch-trial/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "tested": len(results), "served": sum(1 for r in results if r["ok"]), "results": results}


def mode_dispatch(key, workers, stagger, min_ctx, max_failover):
    cands = pool(min_ctx=min_ctx, tools_only=True)
    if not cands:
        print("no candidates"); return {"schema": "multi-dispatch/v1", "error": "no candidates"}
    lock = threading.Lock()
    taken = set()
    results = [None] * workers
    order = list(range(workers))

    def next_model(exclude):
        with lock:
            for c in cands:
                if c["model"] not in taken and c["model"] not in exclude:
                    taken.add(c["model"])
                    return c
        return None

    def worker(i):
        chain, tried = [], set()
        model = next_model(tried)
        while model and len(chain) < max_failover:
            tried.add(model["model"])
            r = call(key, model["model"])
            chain.append({"model": model["model"], **r})
            if r["ok"]:
                break
            # failover: take the next distinct model
            model = next_model(tried)
        results[i] = {"worker": i, "chain": chain}

    threads = []
    t_start = time.time()
    for i in order:
        th = threading.Thread(target=worker, args=(i,), daemon=True)
        th.start(); threads.append(th)
        time.sleep(stagger)          # 5-10 s spacing between dispatch starts
    for th in threads:
        th.join(timeout=600)
    served = sum(1 for r in results if r and r["chain"] and r["chain"][-1]["ok"])
    return {"schema": "multi-dispatch/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "workers": workers, "stagger_s": stagger, "served": served,
            "wall_s": round(time.time() - t_start, 1),
            "distinct_models_attempted": len(taken), "results": results}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("trial", "dispatch"), default="dispatch")
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--stagger", type=float, default=8.0)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--min-ctx", type=int, default=64000)
    ap.add_argument("--max-failover", type=int, default=3)
    ap.add_argument("--out-dir", default=os.path.join(REPO, "docs"))
    a = ap.parse_args()
    key = unified_key()
    if a.mode == "trial":
        rec = mode_trial(key, a.limit, a.min_ctx)
    else:
        rec = mode_dispatch(key, a.workers, a.stagger, a.min_ctx, a.max_failover)
    out = os.path.join(a.out_dir, f"multi_dispatch_{a.mode}_{int(time.time())}.json")
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump(rec, open(out, "w", encoding="utf-8"), indent=1)
    print(f"\nwrote {out}")
    if a.mode == "dispatch":
        print(f"served {rec['served']}/{rec['workers']} workers | distinct models attempted {rec['distinct_models_attempted']} | wall {rec['wall_s']}s")
        for r in rec["results"]:
            if not r: continue
            last = r["chain"][-1] if r["chain"] else {}
            print(f"   worker {r['worker']}: {'OK ' if last.get('ok') else 'FAIL'} {str(last.get('model') or last.get('served'))[:40]:40s} hops={len(r['chain'])} {last.get('latency_s')}s")
    else:
        print(f"trial: {rec['served']}/{rec['tested']} models served")
    return 0


if __name__ == "__main__":
    sys.exit(main())
