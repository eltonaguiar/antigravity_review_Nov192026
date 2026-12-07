"""Follow-up to ten_parallel: does 10-way concurrency hold under real load?

Phase 1 proved 10 concurrent 16-token replies succeed. That is a liveness result,
not a work result. This measures four things the fleet actually cares about:

  A. repeatability  -- 3 independent 10-way spreads, same working set;
  B. output length  -- 10 concurrent calls asking for 200 tokens;
  C. agent context  -- 10 concurrent calls with ~8k-token prompts, which is where
                        per-model TPM limits (Groq free is 8k TPM) should bite;
  D. headroom       -- 20 concurrent calls spread over the 12 working models.

Every call carries a unique nonce so the response cache cannot fake a hit.
Key is read from settings and never printed.
"""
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
OUT = pathlib.Path("diag/ten_parallel_load_2026-12-07.json")
BASE = "http://127.0.0.1:31415"
FILLER = "The quick brown fox jumps over the lazy dog. " * 60


def api_key():
    con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    v = con.execute("select value from settings where key='unified_api_key'").fetchone()
    con.close()
    return v[0] if v else None


def nonce(k=8):
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(k))


def call(key, model, max_tokens=16, ctx_reps=0, timeout=200):
    n = nonce()
    content = (FILLER * ctx_reps) + f"Reply with exactly OK. nonce {n}"
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": content}],
                       "max_tokens": max_tokens, "temperature": 1.0}).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key,
                                          "User-Agent": "ten-parallel-load/1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read(40_000))
            ch = (d.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            u = d.get("usage") or {}
            return {"ok": True, "asked": model, "served": d.get("model"),
                    "ms": round((time.time() - t0) * 1000),
                    "completion_tokens": u.get("completion_tokens"),
                    "prompt_tokens": u.get("prompt_tokens"),
                    "chars": len(msg.get("content") or "")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "asked": model, "status": e.code,
                "ms": round((time.time() - t0) * 1000),
                "error": e.read(400).decode("utf-8", "replace")[:200]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "asked": model, "status": "ERR",
                "ms": round((time.time() - t0) * 1000), "error": f"{type(e).__name__}: {e}"[:180]}


def run(tag, key, models, max_tokens=16, ctx_reps=0, timeout=200):
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=len(models)) as ex:
        futs = [ex.submit(call, key, m, max_tokens, ctx_reps, timeout) for m in models]
        res = [f.result() for f in futs]
    wall = time.time() - t0
    ok = [r for r in res if r["ok"]]
    ptoks = sorted({r.get("prompt_tokens") for r in ok})
    max_lat = max((r["ms"] for r in res), default=0)
    print("  %-34s %2d/%2d ok  wall=%5.1fs  max_lat=%6dms  p_tok=%s"
          % (tag, len(ok), len(res), wall, max_lat, ptoks))
    for r in res:
        if not r["ok"]:
            print("      FAIL %-44s %s %s" % (r["asked"], r.get("status"), (r.get("error") or "")[:100]))
    return {"tag": tag, "ok": len(ok), "total": len(res), "wall_s": round(wall, 2),
            "results": res}


def main():
    key = api_key()
    working = [m["model"] for m in json.load(
        open("diag/ten_parallel_2026-12-07.json", encoding="utf-8"))["phases"][0]["working"]]
    print("working set (%d): %s" % (len(working), working))
    out = {"schema": "ten-parallel-load/v1",
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "working_set": working, "phases": []}

    print("\nA — repeatability: 3 independent 10-way spreads")
    for i in range(3):
        out["phases"].append(run("A%d_repeat10" % (i + 1), key, working[:10]))

    print("\nB — 10 concurrent, 200-token outputs")
    out["phases"].append(run("B_10way_200tok", key, working[:10], max_tokens=200))

    print("\nC — 10 concurrent, ~8k-token prompts (agent context)")
    out["phases"].append(run("C_10way_8kctx", key, working[:10], max_tokens=48, ctx_reps=12, timeout=240))

    print("\nD — 20 concurrent over %d models (headroom)" % len(working))
    twenty = (working * 2)[:20]
    out["phases"].append(run("D_20way", key, twenty, max_tokens=16))

    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("\nwrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
