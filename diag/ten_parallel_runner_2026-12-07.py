"""Guaranteed 10 simultaneous WORKING results, by per-call failover.

The measurement in ten_parallel_load showed the limit is not concurrency: 10
concurrent calls at 7.2k context gave 9/10, and the single failure was a route
whose key pool was paused (429 "35 keys are paused"), not a throttle on the
batch. A burst of 10 on one healthy model also passed 10/10.

So the reliable recipe is two rules:
  1. use a measured-stable pool, not "whatever is enabled";
  2. when a job's route fails, re-issue THAT job on a different model from the
     pool, so the batch still returns 10 working answers.

Modes:
  --mode burst     all 10 start together (default)
  --mode stagger   starts are phased 10 s apart, per the fallback you suggested

Every call has a unique nonce (cache-defeating). Key is read from settings and
never printed. Output: diag/ten_parallel_runner_2026-12-07.json
"""
import argparse
import concurrent.futures as cf
import json
import pathlib
import random
import sqlite3
import string
import time
import urllib.error
import urllib.request

DB = r"C:\Users\zerou\AppData\Roaming\FreeLLMAPI\freeapi.db"
OUT = pathlib.Path("diag/ten_parallel_runner_2026-12-07.json")  # replaced per mode below
BASE = "http://127.0.0.1:31415"
FILLER = "The quick brown fox jumps over the lazy dog. " * 60

# measured-stable: each of these answered in phase 0 and did not 429/502 in A-C
POOL = [
    "openai/gpt-oss-120b",                              # groq
    "gemini-2.5-flash-lite",                            # google
    "nvidia/nemotron-3.5-lightning:free",               # kilo
    "glm-4.5-flash",                                    # zhipu
    "agnes-2.5-flash",                                  # agnes
    "command-r7b-12-2024",                              # cohere
    "sensenova/sensenova-6.8-flash-lite",               # xkiro
    "@cf/mistralai/mistral-small-3.1-24b-instruct",     # cloudflare
    "nvidia/nemotron-3.5-lightning-30b-a3b",            # nvidia
    "qwen3-next-80b-a3b-instruct-free",                 # septor (kept as last resort)
]


def api_key():
    con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    v = con.execute("select value from settings where key='unified_api_key'").fetchone()
    con.close()
    return v[0] if v else None


def nonce(k=8):
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(k))


def call(key, model, timeout=200, max_tokens=16, ctx_reps=0):
    content = (FILLER * ctx_reps) + f"Reply with exactly OK. nonce {nonce()}"
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": content}],
                       "max_tokens": max_tokens, "temperature": 1.0}).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key,
                                          "User-Agent": "ten-runner/1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read(30_000))
            msg = ((d.get("choices") or [{}])[0].get("message") or {})
            return {"ok": True, "model": model, "served": d.get("model"),
                    "ms": round((time.time() - t0) * 1000),
                    "prompt_tokens": (d.get("usage") or {}).get("prompt_tokens"),
                    "completion_tokens": (d.get("usage") or {}).get("completion_tokens"),
                    "content": (msg.get("content") or "")[:20]}
    except urllib.error.HTTPError as e:
        return {"ok": False, "model": model, "status": e.code,
                "ms": round((time.time() - t0) * 1000),
                "error": e.read(300).decode("utf-8", "replace")[:160]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "model": model, "status": "ERR",
                "ms": round((time.time() - t0) * 1000), "error": f"{type(e).__name__}: {e}"[:140]}


def job(key, idx, pool, attempts=3, max_tokens=16, ctx_reps=0):
    """One logical job, re-issued on a different pool model after a failure."""
    tried = []
    for a in range(attempts):
        model = pool[(idx + a) % len(pool)]
        r = call(key, model, max_tokens=max_tokens, ctx_reps=ctx_reps)
        tried.append({"model": model, "ok": r["ok"], "status": r.get("status"),
                      "ms": r["ms"], "error": r.get("error"),
                      "prompt_tokens": r.get("prompt_tokens"),
                      "completion_tokens": r.get("completion_tokens")})
        if r["ok"]:
            return {"job": idx, "ok": True, "attempts": a + 1, "final_model": model,
                    "served": r.get("served"), "tried": tried}
    return {"job": idx, "ok": False, "attempts": attempts, "final_model": None, "tried": tried}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("burst", "stagger"), default="burst")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--phase", type=float, default=10.0)
    ap.add_argument("--max-tokens", type=int, default=16)
    ap.add_argument("--ctx", type=int, default=0, help="filler repetitions; 12 is about 8k prompt tokens")
    a = ap.parse_args()
    global OUT
    OUT = pathlib.Path(f"diag/ten_parallel_runner_{a.mode}_n{a.n}_mt{a.max_tokens}_ctx{a.ctx}_2026-12-07.json")

    key = api_key()
    pool = POOL[:]
    out = {"schema": "ten-parallel-runner/v1",
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "mode": a.mode, "n": a.n, "max_tokens": a.max_tokens, "ctx_reps": a.ctx,
           "prompt_tokens_seen": [], "pool": pool}

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=a.n) as ex:
        futs = []
        for i in range(a.n):
            if a.mode == "stagger" and i:
                time.sleep(a.phase)
            futs.append(ex.submit(job, key, i, pool, 3, a.max_tokens, a.ctx))
        jobs = [f.result() for f in futs]
    wall = time.time() - t0

    ok = [j for j in jobs if j["ok"]]
    failovers = [j for j in ok if j["attempts"] > 1]
    seen = sorted({t["prompt_tokens"] for j in jobs for t in j.get("tried", [])
                   if t.get("prompt_tokens")})
    out.update({"wall_s": round(wall, 2), "jobs_ok": len(ok), "jobs": a.n,
                "needed_failover": len(failovers), "results": jobs,
                "prompt_tokens_seen": seen})
    print("MODE %-7s n=%d -> %d/%d working  wall=%.1fs  failovers=%d"
          % (a.mode, a.n, len(ok), a.n, wall, len(failovers)))
    for j in jobs:
        print("  job %2d %-4s attempts=%d %-46s %s"
              % (j["job"], "OK" if j["ok"] else "FAIL", j["attempts"],
                 j["final_model"] or "-",
                 "" if j["ok"] else (j["tried"][-1].get("error") or "")[:80]))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", OUT)
    return 0 if len(ok) == a.n else 1


if __name__ == "__main__":
    raise SystemExit(main())
