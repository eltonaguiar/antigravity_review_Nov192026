"""Probe candidate free-provider endpoints without credentials (read-only, no keys).

Purpose: separate "endpoint exists and speaks OpenAI JSON" from "dead host / HTML only".
An unauthenticated /v1/models normally answers 401 (auth gate) or 200 (public catalogue);
404/HTML means the base URL in the candidate note is wrong.

  python diag/free_provider_probe_2026-12-07.py
"""
import json
import pathlib
import ssl
import urllib.error
import urllib.request

CANDIDATES = [
    # name, base URL as advertised, notes-source confidence
    ("Nebius Token Factory", "https://api.tokenfactory.nebius.com/v1"),
    ("Dahl Inference", "https://inference.dahl.global/v1"),
    ("Hetzner Inference", "https://inference.hetzner.com/v1"),
    ("HPC-AI Model APIs", "https://api.hpc-ai.com/inference/v1"),
    ("CrowLLM", "https://crowllm.com/v1"),
    ("Tencent TokenHub (Hunyuan)", "https://api.hunyuan.cloud.tencent.com/v1"),
    ("Sarvam AI", "https://api.sarvam.ai/v1"),
    ("MiniMax", "https://api.minimax.io/v1"),
    ("AgentRouter", "https://agentrouter.org/v1"),
    ("Apertis", "https://apertis.ai/v1"),
    ("Tokeness", "https://tokeness.ai/v1"),
    ("Atessa", "https://atessa.top/v1"),
    ("VoidAI", "https://api.voidai.app/v1"),
    ("MNN", "https://api.mnnai.ru/v1"),
    ("zukijourney", "https://api.zukijourney.com/v1"),
    # already-known platforms and public catalogues used as controls / due diligence
    ("Together (public models list)", "https://api.together.xyz/v1/models"),
    ("DeepInfra (public models list)", "https://api.deepinfra.com/v1/openai/models"),
    ("Chutes", "https://llm.chutes.ai/v1/models"),
    ("SambaNova", "https://api.sambanova.ai/v1/models"),
    ("Scaleway Generative APIs", "https://api.scaleway.ai/v1/models"),
    ("GitHub Models", "https://models.github.ai/inference/models"),
    ("Novita (public models list)", "https://api.novita.ai/v3/openai/models"),
    ("Fireworks", "https://api.fireworks.ai/inference/v1/models"),
    ("Hyperbolic", "https://api.hyperbolic.xyz/v1/models"),
]

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"


def probe(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=12, context=ctx) as r:
            body = r.read(4000)
            return {"http": r.status, "ctype": r.headers.get("content-type", ""),
                    "bytes": len(body), "snippet": body[:300].decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        body = e.read(2000)
        return {"http": e.code, "ctype": e.headers.get("content-type", ""),
                "bytes": len(body), "snippet": body[:300].decode("utf-8", "replace")}
    except Exception as e:
        return {"http": None, "error": "%s: %s" % (type(e).__name__, str(e)[:160])}


def main():
    out = []
    for name, base in CANDIDATES:
        url = base.rstrip("/") + "/models" if not base.endswith("/models") else base
        res = probe(url)
        res.update({"name": name, "url": url})
        out.append(res)
        print("%-32s %-6s %-22s %s" % (name, res.get("http"), (res.get("ctype") or "")[:22],
                                       (res.get("error") or res.get("snippet", "")[:90]).replace("\n", " ")))
    p = pathlib.Path(__file__).with_suffix(".json")
    p.write_text(json.dumps({"schema": "free-provider-probe/v1", "probes": out}, indent=1), encoding="utf-8")
    print("wrote", p)


if __name__ == "__main__":
    main()
