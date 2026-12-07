"""Round 13b: leads from the 2026-12 search sweep.

Two claims worth testing because they would cost nothing to wire:
  1. SenseNova is one of seven providers a tracker calls a standing free tier
     with no end date, and the fleet has no sensenova platform and no host.
  2. Kilo's `ai-gateway.kilo.ai` is documented as permitting ANONYMOUS use on
     default free models (200 req/hour/IP). The fleet holds kilo key 6 against
     `api.kilo.ai/api/gateway/v1`, a different host -- so this is a second,
     keyless route, not a duplicate key.

Same discipline as round 13: `/models` unauthenticated, then ONE 16-token
completion with a dummy bearer, and the anonymous no-header case too.
"""
import json
import pathlib
import re
import urllib.error
import urllib.request

OUT = pathlib.Path("diag/free_provider_round13_leads_2026-12-07.json")
UA = "free-provider-probe/13b"
DUMMY = "Bearer sk-free-probe"

LEADS = [
    ("SenseNova compatible", "https://api.sensenova.cn/compatible-mode/v1", "/models"),
    ("SenseNova v1", "https://api.sensenova.cn/v1", "/models"),
    ("SenseNova token", "https://token.sensenova.cn/v1", "/models"),
    ("Kilo anonymous gw", "https://ai-gateway.kilo.ai/api/v1", "/models"),
    ("Novita (control, keyed-off)", "https://api.novita.ai/openai/v1", "/models"),
    ("Z.AI (control, keyed)", "https://api.z.ai/api/paas/v4", "/models"),
]
SKIP = ("embed", "bge", "rerank", "whisper", "tts", "stt", "moderation", "image")


def get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(300_000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(2_000)
    except Exception as e:  # noqa: BLE001
        return "ERR", f"{type(e).__name__}: {e}".encode()[:200]


def chat(url, model, auth):
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                       "max_tokens": 16}).encode()
    h = {"Content-Type": "application/json", "User-Agent": UA}
    if auth:
        h["Authorization"] = auth
    req = urllib.request.Request(url, data=body, method="POST", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, r.read(20_000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(2_000)
    except Exception as e:  # noqa: BLE001
        return "ERR", f"{type(e).__name__}: {e}".encode()[:200]


def trim(b):
    return re.sub(r"\s+", " ", b.decode("utf-8", "replace"))[:300]


def main():
    out = {"schema": "free-provider-round13b-leads/v1", "leads": {}}
    for name, base, path in LEADS:
        rec = {"base": base}
        s, b = get(base.rstrip("/") + path)
        rec["models_status"] = s
        ids = []
        if s == 200:
            try:
                d = json.loads(b.decode("utf-8", "replace"))
                items = d if isinstance(d, list) else (d.get("data") or d.get("models") or [])
                ids = [str(m.get("id")) for m in items if isinstance(m, dict) and m.get("id")]
            except Exception:
                rec["models_body"] = trim(b)
        else:
            rec["models_body"] = trim(b)
        rec["model_count"] = len(ids) if s == 200 else None
        rec["sample"] = ids[:8]
        pick = next((i for i in ids if not any(k in i.lower() for k in SKIP)), None)
        if pick:
            for label, auth in (("dummy_bearer", DUMMY), ("anonymous", None)):
                cs, cb = chat(base.rstrip("/") + "/chat/completions", pick, auth)
                rec[label] = {"status": cs, "body": trim(cb)[:200]}
                if cs == 200:
                    try:
                        d = json.loads(cb.decode("utf-8", "replace"))
                        rec[label]["content"] = (d["choices"][0]["message"].get("content") or "")[:60]
                        rec[label]["served_model"] = d.get("model")
                    except Exception:
                        pass
        out["leads"][name] = rec
        print("%-30s models=%-4s n=%-4s dummy=%-4s anon=%s" % (
            name, s, rec["model_count"],
            rec.get("dummy_bearer", {}).get("status"),
            rec.get("anonymous", {}).get("status")))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
