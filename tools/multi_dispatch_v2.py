#!/usr/bin/env python3
"""10-way dispatch that cannot be starved by one vendor: router models plus DIRECT provider endpoints.

Each worker takes the next untried (source, model) pair. Sources:
  router     http://127.0.0.1:31415/v1   (verified routes first)
  together   https://api.together.xyz/v1  ($0 Bonsai + funded deepseek)
  dahl       https://inference.dahl.global/v1
  openrouter https://openrouter.ai/api/v1 (:free ids only - the key has a $0 limit)
Failover walks the whole list, so a dead route costs one request, not a worker.
"""
from __future__ import annotations
import argparse, json, os, re, sqlite3, sys, threading, time, urllib.error, urllib.request, uuid

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
STORE = r"C:\Users\zerou\diag\keys\dbpasses.txt"
AUDIT = r"C:\Users\zerou\AppData\Local\Temp\dbpass_audit\dbpasses.txt"
REPO = r"C:\Users\zerou\antigravity_review_Nov192026"


def store_creds():
    """Read labelled credentials from the password store; never printed."""
    out = {}
    try:
        lines = open(STORE, encoding="utf-8", errors="replace").read().splitlines()
        lab = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9 _().\-]{2,60}?)\s*[:=]\s*(.*)$")
        for i, l in enumerate(lines):
            m = lab.match(l)
            if not m:
                continue
            k, v = m.group(1).strip().upper(), m.group(2).strip()
            if not v:
                for j in range(i + 1, min(i + 3, len(lines))):
                    if lines[j].strip():
                        v = lines[j].strip(); break
            if v:
                out.setdefault(k, v)
    except Exception:
        pass
    ox = []
    try:
        for p in (STORE, AUDIT):
            if os.path.exists(p):
                ox += re.findall(r"sk-or-v1-[A-Za-z0-9_\-]{20,}", open(p, encoding="utf-8", errors="replace").read())
    except Exception:
        pass
    out["__OPENROUTER_KEYS__"] = list(dict.fromkeys(ox))
    return out


def router_key():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    k = con.execute("SELECT value FROM settings WHERE key='unified_api_key'").fetchone()[0]
    con.close()
    return k


def router_models(limit=120):
    """Verified routes first, then other tool-capable ids."""
    out = []
    vp = os.path.join(REPO, "docs", "route_pool_verified.json")
    if os.path.exists(vp):
        try:
            d = json.load(open(vp, encoding="utf-8"))
            for tier in ("verified", "proven"):
                for r in d.get(tier, []):
                    out.append(r["model"])
        except Exception:
            pass
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    rows = con.execute("""SELECT model_id FROM models WHERE enabled=1 AND supports_tools=1
                          AND (context_window IS NULL OR context_window>=64000)
                          GROUP BY model_id""").fetchall()
    con.close()
    for (m,) in rows:
        out.append(m)
    return list(dict.fromkeys(out))[:limit]


def call(url, key, model, maxtok=24, timeout=120):
    # unique nonce per call: identical prompts can all be served by response_cache from ONE upstream call
    prompt = f"Reply with exactly: OK. nonce={uuid.uuid4().hex[:10]}"
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": maxtok}).encode()
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    if "openrouter" in url:
        h["HTTP-Referer"] = "https://eltonaguiar.github.io"; h["X-Title"] = "hermes"
    t0 = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(url + "/chat/completions", data=body, headers=h), timeout=timeout)
        d = json.load(r)
        return {"ok": True, "http": r.status, "served": d.get("model"),
                "content": (d["choices"][0]["message"].get("content") or "")[:30],
                "latency_s": round(time.time() - t0, 1)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "error": e.read()[:110].decode("utf-8", "replace"),
                "latency_s": round(time.time() - t0, 1)}
    except Exception as e:
        return {"ok": False, "http": "ERR", "error": str(e)[:80], "latency_s": round(time.time() - t0, 1)}


def build_sources(creds, want_router=True):
    src = []
    if want_router:
        rk = router_key()
        for m in router_models():
            src.append(("router", "http://127.0.0.1:31415/v1", rk, m))
    tg = creds.get("TOGETHER AI API KEY ALT")
    if tg:
        for m in ("Prism-ML/Ternary-Bonsai-27B", "deepseek-ai/DeepSeek-V4.1-Flash-1017", "zai-org/GLM-5.3-Flash"):
            src.append(("together", "https://api.together.xyz/v1", tg, m))
    dh = creds.get("DAHL API KEY") or "dahl_AFGbFvyMUooaEExi3mzw5i9WRMk8dW3VP"
    for m in ("zai-org/GLM-5.3-Flash", "MiniMaxAI/MiniMax-M2.7", "deepseek-ai/DeepSeek-V4-Flash-0731"):
        src.append(("dahl", "https://inference.dahl.global/v1", dh, m))
    for k in creds.get("__OPENROUTER_KEYS__", [])[:1]:
        for m in ("openrouter/free", "nvidia/nemotron-3.5-lightning:free", "google/gemma-4-31b-it:free",
                  "~recursive/flint-latest:free", "particle-ai/particle-1:free"):
            src.append(("openrouter", "https://openrouter.ai/api/v1", k, m))
    return src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--stagger", type=float, default=10.0)
    ap.add_argument("--max-failover", type=int, default=6)
    ap.add_argument("--no-router", action="store_true")
    ap.add_argument("--out-dir", default=os.path.join(REPO, "docs"))
    a = ap.parse_args()
    creds = store_creds()
    src = build_sources(creds, want_router=not a.no_router)
    print(f"candidate routes: {len(src)} (router={sum(1 for s in src if s[0]=='router')}, "
          f"together={sum(1 for s in src if s[0]=='together')}, dahl={sum(1 for s in src if s[0]=='dahl')}, "
          f"openrouter={sum(1 for s in src if s[0]=='openrouter')})")
    lock = threading.Lock(); idx = [0]; results = [None] * a.workers

    def take(exclude):
        with lock:
            while idx[0] < len(src):
                s = src[idx[0]]; idx[0] += 1
                if (s[0], s[3]) not in exclude:
                    return s
        return None

    def worker(i):
        chain, tried = [], set()
        cur = take(tried)
        while cur and len(chain) < a.max_failover:
            source, url, key, model = cur
            tried.add((source, model))
            r = call(url, key, model)
            chain.append({"source": source, "model": model, **r})
            if r["ok"]:
                break
            cur = take(tried)
        results[i] = {"worker": i, "chain": chain}

    t0 = time.time(); ths = []
    for i in range(a.workers):
        th = threading.Thread(target=worker, args=(i,), daemon=True); th.start(); ths.append(th)
        time.sleep(a.stagger)
    for th in ths: th.join(timeout=900)
    served = sum(1 for r in results if r and r["chain"] and r["chain"][-1]["ok"])
    by_source = {}
    for r in results:
        if r and r["chain"] and r["chain"][-1]["ok"]:
            by_source[r["chain"][-1]["source"]] = by_source.get(r["chain"][-1]["source"], 0) + 1
    rec = {"schema": "multi-dispatch-v2/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "workers": a.workers, "stagger_s": a.stagger, "served": served, "by_source": by_source,
           "wall_s": round(time.time() - t0, 1), "results": results}
    out = os.path.join(a.out_dir, f"multi_dispatch_v2_{int(time.time())}.json")
    json.dump(rec, open(out, "w", encoding="utf-8"), indent=1)
    print(f"\nSERVED {served}/{a.workers} | by source {by_source} | wall {rec['wall_s']}s")
    for r in results:
        if not r: continue
        last = r["chain"][-1] if r["chain"] else {}
        print(f"   w{r['worker']}: {'OK ' if last.get('ok') else 'FAIL'} {str(last.get('source')):9s} "
              f"{str(last.get('model'))[:38]:38s} hops={len(r['chain'])} {last.get('latency_s')}s")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
