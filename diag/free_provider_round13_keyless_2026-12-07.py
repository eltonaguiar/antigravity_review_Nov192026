"""Round 13: no-signup chat probe of card-free providers.

Round 12 proved only that a listing answers. The SambaNova lesson is that a 200
catalogue proves nothing about entitlement, so this round sends ONE real
16-token completion per candidate with a **dummy bearer** (`sk-free-probe`),
which is not a credential and cannot be one. A 200 here means a route the
operator could wire today with no account; a 401/402/403 means signup is
required (or payment). Nothing is written to the fleet, no real key is read.

`/models` is fetched first, unauthenticated, to learn the ids; the chat call
then uses the first non-embedding id the listing itself returned.
"""
import json
import pathlib
import re
import sqlite3
import time
import urllib.error
import urllib.request

DB = r"C:\Users\zerou\AppData\Roaming\FreeLLMAPI\freeapi.db"
OUT = pathlib.Path("diag/free_provider_round13_keyless_2026-12-07.json")
DUMMY = "Bearer sk-free-probe"
UA = "free-provider-probe/13 (no-account test)"

# name, base, listing path, note
CANDS = [
    ("FreeInference (Harvard)", "https://freeinference.org/v1", "/models", "email signup, no card, standing free"),
    ("Kado", "https://api.kado.so/v1", "/models", "1000 req/day/end user, 60 RPM"),
    ("Synap402 (Linkrra)", "https://synap402.com/v1", "/models", "100k tok/day first 7 days"),
    ("Qiniu Conatus", "https://openai.qiniu.com/v1", "/models", "campaign to 2026-12-31"),
    ("OpenTyphoon", "https://api.opentyphoon.ai/v1", "/models", "200 RPM, no daily cap published"),
    ("BazaarLink", "https://api.bazaarlink.ai/v1", "/models", "60 weighted units/day"),
    ("Hanzo AI", "https://api.hanzo.ai/v1", "/models", "listing answered with empty body in r12"),
    ("Felo API", "https://openapi.felo.ai/v1", "/models", "20 zero-priced models, 500 in r12"),
    ("Friendli AI", "https://inference.friendli.ai/v1", "/models", "GLM left free tier 2026-11-29"),
    ("CrowLLM", "https://crowllm.com/v1", "/models", "170 ids, 10 req/min free"),
    ("Sarvam AI", "https://api.sarvam.ai/v1", "/models", "100 INR never expire"),
    ("LLM7.io (control)", "https://api.llm7.io/v1", "/models", "keyless historic control"),
    ("Pollinations (control)", "https://text.pollinations.ai/openai", "", "keyless historic control"),
    ("Ollama cloud (control)", "https://ollama.com/v1", "/models", "control: already keyed"),
]

SKIP_ID = ("embed", "bge", "rerank", "whisper", "tts", "stt", "moderation", "image", "vision-only")


def get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": UA, **(headers or {})})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(400_000), round((time.time() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(2_000), round((time.time() - t0) * 1000)
    except Exception as e:  # noqa: BLE001
        return "ERR", f"{type(e).__name__}: {e}".encode()[:200], round((time.time() - t0) * 1000)


def post_chat(url, model, timeout=45):
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                       "max_tokens": 16}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": DUMMY,
                                          "User-Agent": UA})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(20_000), round((time.time() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(2_000), round((time.time() - t0) * 1000)
    except Exception as e:  # noqa: BLE001
        return "ERR", f"{type(e).__name__}: {e}".encode()[:200], round((time.time() - t0) * 1000)


def trim(b):
    t = b.decode("utf-8", "replace")
    return re.sub(r"\s+", " ", t)[:260]


def fleet_map():
    con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    plats = {p.lower(): n for p, n in
             con.execute("select platform, count(*) from api_keys group by platform")}
    hosts = {}
    for pid, plat, base in con.execute("select id, platform, base_url from api_keys"):
        if base and base.startswith("http"):
            m = re.match(r"https?://([^/]+)", base)
            if m:
                hosts.setdefault(m.group(1).lower(), []).append((pid, plat))
    con.close()
    return plats, hosts


def main():
    plats, hosts = fleet_map()
    out = {"schema": "free-provider-round13-keyless/v1",
           "method": "unauthenticated /models, then ONE 16-token chat with dummy bearer sk-free-probe",
           "dummy_bearer": "sk-free-probe (not a credential)",
           "candidates": {}}
    for name, base, path, note in CANDS:
        h = re.match(r"https?://([^/]+)", base).group(1).lower()
        rec = {"base": base, "host": h, "note": note,
               "in_fleet_by_host": hosts.get(h, []),
               "platform_key": plats.get(h.split(".")[0])}
        if path:
            s, b, ms = get(base.rstrip("/") + path)
            rec["models_status"] = s
            rec["models_ms"] = ms
            ids = []
            if s == 200:
                try:
                    d = json.loads(b.decode("utf-8", "replace"))
                    items = d if isinstance(d, list) else (d.get("data") or d.get("models") or [])
                    ids = [str(m.get("id")) for m in items if isinstance(m, dict) and m.get("id")]
                except Exception:
                    pass
            rec["model_count"] = len(ids) if s == 200 else None
            rec["sample"] = ids[:6]
            pick = next((i for i in ids if not any(k in i.lower() for k in SKIP_ID)), None)
        else:
            rec["models_status"] = "n/a (single-model endpoint)"
            pick = None
        chat_base = base.rstrip("/")
        if pick or name.startswith("Pollinations"):
            cs, cb, cms = post_chat(chat_base + "/chat/completions",
                                    pick or "openai")
            rec["chat_status"] = cs
            rec["chat_ms"] = cms
            rec["chat_body"] = trim(cb)
            if cs == 200:
                try:
                    d = json.loads(cb.decode("utf-8", "replace"))
                    rec["chat_content"] = (d["choices"][0]["message"].get("content") or "")[:60]
                    rec["served_model"] = d.get("model")
                except Exception:
                    rec["chat_content"] = None
        else:
            rec["chat_status"] = "no model id from listing"
        out["candidates"][name] = rec
        print("%-24s models=%-4s n=%-4s chat=%-4s %sms  fleet=%s" % (
            name, rec["models_status"], rec.get("model_count"),
            rec["chat_status"], rec.get("chat_ms"), rec["in_fleet_by_host"] or "-"))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    served = [k for k, v in out["candidates"].items() if v.get("chat_status") == 200]
    print("\nSERVES WITH NO ACCOUNT (%d): %s" % (len(served), served))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
