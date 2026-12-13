#!/usr/bin/env python3
"""panel.py - ask one prompt to many models over OpenAI-compatible APIs, in parallel; record the SERVED model.

Keys come from the environment only (never files): FREEELLMAPI_UNIFIED_KEY, APINEX_API_KEY, NVIDIA_API_KEY.
Usage: python -X utf8 panel.py <prompt_file> <out_dir> [--workers 5] [--models a,b,...] [--max-tokens 6000]
"""
import argparse, concurrent.futures as cf, json, os, pathlib, re, time, urllib.request, urllib.error

PROVIDERS = {
    "freellmapi": ("http://127.0.0.1:31415/v1", "FREEELLMAPI_UNIFIED_KEY"),
    "apinex": ("https://api.apinex.bond/v1", "APINEX_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
}
# provider/model  (free routes only)
DEFAULT = [
    "apinex/free/claude-opus-4.6", "apinex/free/claude-sonnet-4.6", "apinex/free/gemini-3.1-pro",
    "apinex/free/kimi-k3", "apinex/free/qwen-3.8-max", "apinex/free/deepseek-v4-pro-0813",
    "apinex/free/glm-5.3", "apinex/free/minimax-m3",
    "nvidia/mistralai/mistral-large-4-1t-a52b", "nvidia/moonshotai/kimi-k3.1-pro",
    "nvidia/nvidia/nemotron-3-ultra-550b-a55b", "nvidia/stepfun-ai/step-5-preview",
    "freellmapi/auto",
]


def call(spec, prompt, max_tokens, timeout=420):
    prov, model = spec.split("/", 1)
    base, envk = PROVIDERS[prov]
    key = os.environ.get(envk, "")
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0.2}
    h = {"Authorization": "Bearer " + key, "Content-Type": "application/json",
         "User-Agent": "Mozilla/5.0 Chrome/130 Safari/537.36"}
    t0 = time.time()
    rec = {"spec": spec, "requested_model": model, "provider": prov}
    try:
        r = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(), headers=h)
        with urllib.request.urlopen(r, timeout=timeout) as x:
            d = json.loads(x.read())
        ch = d["choices"][0]
        rec.update(status=200, served=d.get("model"), finish=ch.get("finish_reason"),
                   text=(ch["message"].get("content") or "").strip(), usage=d.get("usage"))
    except urllib.error.HTTPError as e:
        rec.update(status=e.code, error=e.read()[:300].decode("utf-8", "replace"))
    except Exception as e:
        rec.update(status=-1, error=str(e)[:300])
    rec["secs"] = round(time.time() - t0, 1)
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt_file"); ap.add_argument("out_dir")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--models", default=",".join(DEFAULT))
    ap.add_argument("--max-tokens", type=int, default=6000)
    a = ap.parse_args()
    prompt = open(a.prompt_file, encoding="utf-8").read()
    out = pathlib.Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    specs = [s for s in a.models.split(",") if s]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(call, s, prompt, a.max_tokens): s for s in specs}
        for f in cf.as_completed(futs):
            rec = f.result()
            rec["prompt_file"] = a.prompt_file
            rec["asked_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            fn = out / (re.sub(r"[^A-Za-z0-9._-]+", "_", rec["spec"]) + ".json")
            json.dump(rec, open(fn, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
            print(rec["status"], rec["secs"], rec["spec"], "->", rec.get("served"), len(rec.get("text", "")), flush=True)
