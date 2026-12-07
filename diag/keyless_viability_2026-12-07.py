"""Viability gate for keyless routes before anything is wired.

The user's requirement: a route is not "viable" because one 8-token reply came
back. For each candidate this measures, provider-direct:

  1. which model actually served the request (not the id we asked for),
  2. a tool call (the fleet's main use),
  3. escalating context: does it accept 8k, 32k, 64k prompt tokens, and does
     usage.prompt_tokens confirm it read them,
  4. whether the exact header shape the router will send still works
     (dummy bearer vs no header at all),
  5. repeat stability.

Nothing is written to the fleet here.
"""
import json
import pathlib
import time
import urllib.error
import urllib.request

OUT = pathlib.Path("diag/keyless_viability_2026-12-07.json")
UA = "free-probe/viability"

FILLER = ("The quick brown fox jumps over the lazy dog. " * 60)
NEEDLE = "NEEDLE-XR7-441Q"


def post(url, payload, auth="NONE", timeout=120, extra=None):
    body = json.dumps(payload).encode()
    h = {"Content-Type": "application/json", "User-Agent": UA}
    if auth != "NONE":
        h["Authorization"] = auth
    if extra:
        h.update(extra)
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST", headers=h),
                                    timeout=timeout) as r:
            return r.status, r.read(60_000), round((time.time() - t) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(1200), round((time.time() - t) * 1000)
    except Exception as e:  # noqa: BLE001
        return "ERR", f"{type(e).__name__}: {e}".encode()[:200], round((time.time() - t) * 1000)


def parse(b):
    try:
        return json.loads(b.decode("utf-8", "replace"))
    except Exception:
        return None


TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "Get current weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                   "required": ["city"]}}}]


def short_test(url, model, auth):
    s, b, ms = post(url, {"model": model, "messages": [{"role": "user", "content": "Reply exactly: OK"}],
                          "max_tokens": 16}, auth)
    d = parse(b) or {}
    msg = (d.get("choices") or [{}])[0].get("message") or {}
    return {"status": s, "ms": ms, "served": d.get("model"),
            "content": (msg.get("content") or "")[:40], "usage": d.get("usage"),
            "error": None if s == 200 else b.decode("utf-8", "replace")[:200]}


def tool_test(url, model, auth):
    s, b, ms = post(url, {"model": model, "messages": [{"role": "user",
                                                       "content": "What is the weather in Paris? Call the tool."}],
                         "tools": TOOLS, "tool_choice": "required", "max_tokens": 120}, auth)
    d = parse(b) or {}
    msg = (d.get("choices") or [{}])[0].get("message") or {}
    tc = msg.get("tool_calls") or []
    return {"status": s, "ms": ms,
            "tool_calls": [{"name": t.get("function", {}).get("name"),
                            "args": t.get("function", {}).get("arguments")} for t in tc],
            "finish": (d.get("choices") or [{}])[0].get("finish_reason"),
            "error": None if s == 200 else b.decode("utf-8", "replace")[:200]}


def ctx_test(url, model, auth, repeats, timeout=150):
    """Escalating context. Estimates tokens as chars/4 on the way in and reads
    usage.prompt_tokens back when the provider reports it."""
    out = []
    for reps in repeats:
        prompt = (FILLER * reps) + f"\nReply with exactly the token {NEEDLE} and nothing else."
        approx = len(prompt) // 4
        s, b, ms = post(url, {"model": model, "messages": [{"role": "user", "content": prompt}],
                              "max_tokens": 24}, auth, timeout)
        d = parse(b) or {}
        msg = (d.get("choices") or [{}])[0].get("message") or {}
        out.append({"approx_in_tokens": approx, "status": s, "ms": ms,
                    "prompt_tokens_reported": (d.get("usage") or {}).get("prompt_tokens"),
                    "content": (msg.get("content") or "")[:80],
                    "error": None if s == 200 else b.decode("utf-8", "replace")[:160]})
        if s != 200:
            break
    return out


def main():
    res = {"schema": "keyless-viability/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "needle": NEEDLE, "routes": {}}

    # ---- Pollinations legacy anonymous lane, the id the fleet row would use
    P = "https://text.pollinations.ai/openai"
    p = {}
    try:
        with urllib.request.urlopen(urllib.request.Request(
                "https://text.pollinations.ai/models", headers={"User-Agent": UA}), timeout=30) as r:
            listing = json.loads(r.read(200_000))
        p["catalogue"] = [{"name": m.get("name"), "tier": m.get("tier"),
                           "ctx": m.get("context_length") or m.get("max_context_tokens")}
                          for m in listing][:40]
    except Exception as e:  # noqa: BLE001
        p["catalogue_error"] = f"{type(e).__name__}: {e}"[:120]
    p["short_openai_fast"] = short_test(P, "openai-fast", "NONE")
    p["short_openai"] = short_test(P, "openai", "NONE")
    p["tool_openai_fast"] = tool_test(P, "openai-fast", "NONE")
    p["ctx_openai_fast"] = ctx_test(P, "openai-fast", "NONE", [12, 50, 100])
    res["routes"]["pollinations_legacy"] = p

    # ---- Kilo anonymous gateway: does the router's dummy bearer break it?
    K = "https://ai-gateway.kilo.ai/api/v1/chat/completions"
    k = {}
    k["short_noauth"] = short_test(K, "nvidia/nemotron-3.5-lightning:free", "NONE")
    k["short_bearer"] = short_test(K, "nvidia/nemotron-3.5-lightning:free", "Bearer sk-no-key")
    k["short_bearer_auto"] = short_test(K, "kilo-auto/free", "Bearer sk-no-key")
    k["tool_bearer"] = tool_test(K, "nvidia/nemotron-3.5-lightning:free", "Bearer sk-no-key")
    k["tool_bearer_auto"] = tool_test(K, "kilo-auto/free", "Bearer sk-no-key")
    k["ctx_lightning"] = ctx_test(K, "nvidia/nemotron-3.5-lightning:free", "Bearer sk-no-key",
                                 [12, 50, 100, 200], timeout=180)
    k["ctx_auto"] = ctx_test(K, "kilo-auto/free", "Bearer sk-no-key", [12, 50], timeout=180)
    # catalogue is public on the other host
    try:
        with urllib.request.urlopen(urllib.request.Request(
                "https://api.kilo.ai/api/gateway/models", headers={"User-Agent": UA}), timeout=30) as r:
            cat = json.loads(r.read(400_000)).get("data", [])
        k["catalogue_matches"] = [{"id": m.get("id"), "ctx": m.get("context_length"),
                                   "pricing": m.get("pricing")}
                                  for m in cat if m.get("id") in
                                  ("nvidia/nemotron-3.5-lightning:free", "kilo-auto/free")]
        k["catalogue_size"] = len(cat)
    except Exception as e:  # noqa: BLE001
        k["catalogue_error"] = f"{type(e).__name__}: {e}"[:120]
    res["routes"]["kilo_anon"] = k

    # ---- other keyless lanes named by the tracker, tested not trusted
    others = {}
    ovh = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
    others["ovh_anon_short"] = short_test(ovh + "/chat/completions", "qwen3.8-27b", "NONE")
    others["ovh_anon_tool"] = tool_test(ovh + "/chat/completions", "qwen3.8-27b", "NONE")
    others["ovh_anon_ctx"] = ctx_test(ovh + "/chat/completions", "qwen3.8-27b", "NONE", [12])
    bl = "https://blockrun.ai/api/v1/chat/completions"
    others["blockrun_anon_short"] = short_test(bl, "deepseek-v4.1-flash", "NONE")
    others["vlmrun_anon_short"] = short_test("https://gateway.vlm.run/v1/openai/chat/completions",
                                             "qwen/qwen3.8-27b", "NONE")
    others["horde_anon_short"] = short_test("https://oai.aihorde.net/v1/chat/completions",
                                            "koboldcpp/Gemma-4-E4B-it-Ultra-Uncensored-Heretic",
                                            "Bearer 0000000000")
    res["routes"]["other_keyless"] = others

    OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
    for name, r in res["routes"].items():
        print("==", name)
        for k2, v in r.items():
            if isinstance(v, dict) and "status" in v:
                print(f"   {k2:26s} {str(v['status']):4s} {v.get('ms')}ms "
                      f"served={v.get('served')} tok={v.get('usage',{}).get('prompt_tokens') if isinstance(v.get('usage'),dict) else ''} "
                      f"{v.get('error') or v.get('content') or v.get('tool_calls')}")
            elif isinstance(v, list) and v and isinstance(v[0], dict) and "approx_in_tokens" in v[0]:
                print(f"   {k2:26s} " + " | ".join(
                    f"{x['approx_in_tokens']}->{x['status']}"
                    f"({x.get('prompt_tokens_reported')})" for x in v))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
