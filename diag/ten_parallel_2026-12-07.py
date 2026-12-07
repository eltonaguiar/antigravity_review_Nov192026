"""Can the fleet serve 10 simultaneous working calls?

Design, because the naive test lies:
  * every prompt carries a unique nonce, so the router's response_cache cannot
    turn a burst into one cached answer (20 concurrent identical prompts would
    otherwise "succeed" from a single upstream call);
  * phase 0 establishes a WORKING SET sequentially -- a model that is enabled
    in the DB is not a model that serves;
  * phase 1 fires the working set all at once;
  * phase 2 retries only the failures, with a stagger (2 s, then 10 s), which is
    the user's suggested fallback;
  * phase 3 measures the quota wall directly: 10 concurrent calls on ONE model,
    which is the contrast that explains any phase-1 result.

The client key is read from the app's own settings table and never printed.
Output: diag/ten_parallel_2026-12-07.json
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
OUT = pathlib.Path("diag/ten_parallel_2026-12-07.json")
BASE = "http://127.0.0.1:31415"

# distinct model ids, distinct platforms, tools capable, context >= 100k
CANDIDATES = [
    (52, "groq", "openai/gpt-oss-120b"),
    (3, "google", "gemini-2.5-flash-lite"),
    (427, "kilo", "nvidia/nemotron-3.5-lightning:free"),
    (23, "zhipu", "glm-4.5-flash"),
    (331, "agnes", "agnes-2.5-flash"),
    (357, "bazaarlink", "qwen/qwen3.7-flash:free"),
    (656, "electronhub", "gpt-4o-mini"),
    (16, "mistral", "codestral-latest"),
    (172, "cohere", "command-r7b-12-2024"),
    (570, "xkiro", "sensenova/sensenova-6.8-flash-lite"),
    (3212, "siliconflow", "MiniMaxAI/MiniMax-M3.1-Flash"),
    (269, "cloudflare", "@cf/mistralai/mistral-small-3.1-24b-instruct"),
    (675, "septor", "qwen3-next-80b-a3b-instruct-free"),
    (536, "unorouter", "glm-5.3:free"),
    (441, "nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"),
    (429, "requesty", "nvidia/nemotron-3.5-lightning-30b-a3b"),
]


def api_key():
    con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    v = con.execute("select value from settings where key='unified_api_key'").fetchone()
    con.close()
    return v[0] if v else None


def nonce(k=8):
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(k))


def call(key, model, timeout=150, tag=""):
    n = nonce()
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": f"Reply with exactly OK. nonce {n} {tag}"}],
        "max_tokens": 16, "temperature": 1.0,
    }).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key,
                                          "User-Agent": "ten-parallel/1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read(30_000))
            ch = (d.get("choices") or [{}])[0]
            return {"ok": True, "model": model, "asked": model,
                    "served": d.get("model"), "ms": round((time.time() - t0) * 1000),
                    "content": (ch.get("message", {}).get("content") or "")[:40],
                    "prompt_tokens": (d.get("usage") or {}).get("prompt_tokens")}
    except urllib.error.HTTPError as e:
        raw = e.read(800).decode("utf-8", "replace")
        return {"ok": False, "model": model, "status": e.code,
                "ms": round((time.time() - t0) * 1000), "error": raw[:220]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "model": model, "status": "ERR",
                "ms": round((time.time() - t0) * 1000), "error": f"{type(e).__name__}: {e}"[:200]}


def summarize(tag, results, wall):
    ok = [r for r in results if r["ok"]]
    print("  %-28s %2d/%2d ok  wall=%5.1fs  lat ok: %s" % (
        tag, len(ok), len(results), wall,
        sorted(r["ms"] for r in ok)[:10]))
    for r in results:
        if not r["ok"]:
            print("      FAIL %-46s %s %s" % (r["model"], r.get("status"), (r.get("error") or "")[:110]))
    return {"tag": tag, "ok": len(ok), "total": len(results),
            "wall_s": round(wall, 2), "results": results}


def main():
    key = api_key()
    if not key:
        raise SystemExit("no unified_api_key in settings")
    out = {"schema": "ten-parallel/v1",
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "note": "unique nonce per call defeats the response cache", "phases": []}

    print("PHASE 0 — establish a working set, sequential (8 tokens each)")
    working = []
    for mid, plat, model in CANDIDATES:
        r = call(key, model, timeout=90, tag="probe")
        r["model_db_id"], r["platform"] = mid, plat
        print("  %-46s %-5s %s %sms" % (model, plat, "OK" if r["ok"] else r.get("status"), r["ms"]))
        if r["ok"]:
            working.append(r)
        if len(working) >= 12:
            break
    out["phases"].append({"tag": "phase0_working_set", "working": [
        {"model_db_id": r["model_db_id"], "platform": r["platform"], "model": r["model"],
         "ms": r["ms"], "served": r.get("served")} for r in working]})

    if len(working) < 10:
        print("\nOnly %d working models found; cannot test 10-way spread honestly." % len(working))
        out["phases"][0]["insufficient_working_set"] = True
        OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
        return 1

    picks = working[:10]
    print("\nPHASE 1 — 10 SIMULTANEOUS, one call per distinct model")
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(call, key, p["model"], 150, "p1") for p in picks]
        res = [f.result() for f in futs]
    out["phases"].append(summarize("phase1_spread_10", res, time.time() - t0))

    failed = [r for r in res if not r["ok"]]
    if failed:
        print("\nPHASE 2a — retry only the %d failures, staggered 2 s apart" % len(failed))
        t0 = time.time()
        res2 = []
        for i, r in enumerate(failed):
            time.sleep(2 if i else 0)
            res2.append(call(key, r["model"], 150, "p2a"))
        out["phases"].append(summarize("phase2a_retry_2s", res2, time.time() - t0))
        still = [r for r in res2 if not r["ok"]]
        if still:
            print("\nPHASE 2b — retry the remainder, staggered 10 s apart")
            t0 = time.time()
            res3 = []
            for i, r in enumerate(still):
                time.sleep(10 if i else 0)
                res3.append(call(key, r["model"], 150, "p2b"))
            out["phases"].append(summarize("phase2b_retry_10s", res3, time.time() - t0))

    print("\nPHASE 3 — quota wall: 10 SIMULTANEOUS on ONE model (%s)" % picks[0]["model"])
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(call, key, picks[0]["model"], 150, "p3") for _ in range(10)]
        res4 = [f.result() for f in futs]
    out["phases"].append(summarize("phase3_same_model_10", res4, time.time() - t0))

    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("\nwrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
