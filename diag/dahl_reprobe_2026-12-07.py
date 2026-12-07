"""Dahl round 11b: retry the two ids that returned 429 concurrency capacity.

A 429 is a HOLD signal, not a dead endpoint, so this asks again (3 attempts,
Retry-After honoured) before deciding whether the rows belong in the fallback
chain. Key comes from DAHL_API_KEY; nothing is printed or written.
"""
import json
import os
import pathlib
import time
import urllib.error
import urllib.request

BASE = "https://inference.dahl.global/v1"
IDS = ["deepseek-ai/DeepSeek-V4-Flash-0731", "zai-org/GLM-5.3-Flash", "MiniMaxAI/MiniMax-M2.7"]
OUT = pathlib.Path("diag/dahl_reprobe_2026-12-07.json")


def call(key, model):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply with OK"}],
                       "max_tokens": 8, "stream": False}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + key,
                                          "Content-Type": "application/json",
                                          "Accept": "application/json"})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read(200_000).decode("utf-8", "replace")
            return {"http": r.status, "served": True, "retry_after": r.headers.get("Retry-After"),
                    "latency_ms": int((time.monotonic() - t0) * 1000), "raw": raw[:200]}
    except urllib.error.HTTPError as e:
        return {"http": e.code, "served": False, "retry_after": e.headers.get("Retry-After"),
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "error": e.read(4_000).decode("utf-8", "replace")[:400]}
    except Exception as e:  # noqa: BLE001
        return {"http": None, "served": False, "error": "%s: %s" % (type(e).__name__, e)}


def main():
    key = os.environ.get("DAHL_API_KEY", "").strip()
    if not key:
        print("DAHL_API_KEY not set")
        return 2
    out = {}
    for model in IDS:
        tries = []
        for n in range(3):
            r = call(key, model)
            tries.append({k: v for k, v in r.items() if k != "raw"})
            print("%-38s try%d HTTP %-4s served=%s retry_after=%s" % (
                model, n + 1, r["http"], r["served"], r.get("retry_after")), flush=True)
            if r["served"]:
                break
            wait = r.get("retry_after")
            try:
                wait = min(int(wait), 20)
            except (TypeError, ValueError):
                wait = 5
            time.sleep(max(wait, 3))
        served = sum(1 for t in tries if t["served"])
        out[model] = {"attempts": tries, "served": served, "verdict":
                      "serves" if served else ("hold" if any(t["http"] == 429 for t in tries) else "dead")}
        time.sleep(2)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", OUT)
    for m, v in out.items():
        print("  %-38s %s (%d/3)" % (m, v["verdict"], v["served"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
