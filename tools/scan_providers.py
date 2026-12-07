#!/usr/bin/env python3
"""Hourly sweep for free LLM API providers we do not already hold.

Sources: the gpt4free/pa-providers issue list + the free-api trackers on GitHub (fetched via gh api when available).
For each candidate domain it records, without any LLM: reachability, whether an OpenAI-compatible /v1/models answers
(and whether it needs auth - an auth-gated catalogue is a real provider, an open one is usually a mirror), model ids,
context windows, tool flags when the payload exposes them, and a China-only-signup heuristic.

Never invents a result: an unreadable page is recorded as unknown, never as a provider.
"""
from __future__ import annotations
import json, os, re, socket, ssl, subprocess, sys, time, urllib.error, urllib.request

OUT = r"C:\Users\zerou\antigravity_review_Nov192026\docs\provider_scan_latest.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
      "Accept": "application/json,text/html;q=0.9,*/*;q=0.8"}
CTX = ssl.create_default_context()

HELD_HOSTS = set()
HELD_BASES = set()


def registrable(host):
    """Last two labels: api.voidai.app -> voidai.app, so a key stored as 'api.voidai.app' matches 'voidai.app'."""
    h = str(host or "").lower().replace("https://", "").replace("http://", "").split("/")[0]
    parts = [p for p in h.split(".") if p]
    return ".".join(parts[-2:]) if len(parts) >= 2 else h

SEEDS = """yuanbao.tencent.com coarena.ai agent.minimax.io kimi.com rusherai.com ptero.pro cloudy.chat gjam.in
freeaimodels.online freemodels.pro ai-sister.com chagpt.ai freetochat.app ai.cehpoint.co.in xeg.io chatmultipleai.com
yiaho.com aeliusai.com chatfreeai.com glm5.app flaq.ai aihubmix.com zenmux.ai use.ai duck.ai gmicloud.ai b.ai free.ai
superapp.chat requesty.ai anyapi.ai yingsuan.top valorgpt.com subnp.com ohmygpt.com console.meganova.ai blazeapi.org
aihorde.net longcat.ai chat.poolside.ai agentrouter.org tokeness.ai nadanada.me gratisfy.xyz voidai.app miniapps.ai
omnirush.ai tokenfactory.nebius.com inference.hetzner.com api.hpc-ai.com api.opentyphoon.ai api.sarvam.ai
freeinference.org crowllm.com api.mnnai.ru api.zukijourney.com""".split()

CN_MARKERS = ("支付宝", "微信支付", "微信扫码", "实名认证", "中国大陆", "手机号", "+86", "居民身份证", "港澳台")
HAVE = ("groq", "cerebras", "google", "mistral", "cohere", "nvidia", "cloudflare", "openrouter", "together",
        "sambanova", "deepinfra", "novita", "electronhub", "naga", "literouter", "onerouter", "agnes", "ovh",
        "siliconflow", "scaleway", "zhipu", "moonshot", "kilo", "pollinations", "aihorde", "requesty", "simplellm",
        "modelscope", "navy", "ollama", "sealion", "longcat", "blaze", "airforce", "kenari", "kiosapi", "typhoon")


def http(url, timeout=12, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=CTX)
        return r.status, r.read()[:400_000], dict(r.headers), round(time.time() - t0, 1)
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:20_000], dict(e.headers or {}), round(time.time() - t0, 1)
    except Exception as e:
        return "ERR", str(e)[:80].encode(), {}, round(time.time() - t0, 1)



GH_REPOS = ("YoannDev90/awesome-free-ai-api", "cheahjs/free-llm-api-resources", "zukixa/cool-ai-stuff",
            "mvalentsev/awesome-free-ai-coding", "gpt4free/g4f.dev", "xtekky/gpt4free")

def harvest_repos(limit=25):
    """Pull candidate domains out of free-API tracker repos (README/docs). GitHub CLI carries our token."""
    import subprocess
    found, seen = [], set(SEEDS)
    for repo in GH_REPOS:
        try:
            r = subprocess.run(["gh", "api", f"repos/{repo}/readme", "--jq", ".content"],
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                continue
            import base64
            text = base64.b64decode(r.stdout.strip()).decode("utf-8", "replace")
        except Exception:
            continue
        for m in re.finditer(r"https?://([A-Za-z0-9.\-]+\.[A-Za-z]{2,})", text):
            host = m.group(1).lower().strip(".")
            if host in seen or len(host) > 40:
                continue
            if any(x in host for x in ("github.com", "githubusercontent", "shields.io", "badge", "license",
                                       "twitter", "discord.gg", "youtube", "reddit.com", "npmjs", "pypi.org")):
                continue
            seen.add(host); found.append(host)
            if len(found) >= limit:
                return found
    return found

def probe_models(host):
    """Try the usual OpenAI-compatible catalogue paths."""
    for base in (f"https://{host}/v1", f"https://{host}/api/v1", f"https://{host}/openai/v1"):
        s, body, hdrs, el = http(base + "/models")
        if s in (200, 401, 403):
            txt = body.decode("utf-8", "replace")
            ids, ctxs, tools = [], [], None
            if s == 200 and txt.strip().startswith(("{", "[")):
                try:
                    d = json.loads(txt)
                    items = d if isinstance(d, list) else d.get("data", [])
                    for m in items[:200]:
                        if isinstance(m, dict):
                            mid = m.get("id") or m.get("name")
                            if mid:
                                ids.append(str(mid))
                            for k in ("context_length", "context_window", "max_context_tokens", "ctx"):
                                if isinstance(m.get(k), int):
                                    ctxs.append(m[k]); break
                            sp = m.get("supported_parameters") or m.get("capabilities") or ""
                            if "tool" in str(sp).lower() or m.get("supports_tools") is True:
                                tools = True
                except Exception:
                    pass
            return {"base": base, "http": s, "auth_gated": s in (401, 403), "models": len(ids),
                    "sample": ids[:8], "max_ctx": max(ctxs) if ctxs else None, "tools_seen": tools}
    return None


def chat_ok(base, model):
    """The only test that proves a provider serves: a real completion."""
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply exactly: OK"}],
                       "max_tokens": 16}).encode()
    s, raw, _, el = http(base + "/chat/completions", timeout=45,
                         headers={"Content-Type": "application/json"})
    if s != 200:
        return {"http": s, "ok": False, "latency_s": el, "error": raw[:110].decode("utf-8", "replace")}
    try:
        d = json.loads(raw.decode("utf-8", "replace"))
        txt = (d["choices"][0]["message"].get("content") or "")[:40]
        return {"http": s, "ok": True, "latency_s": el, "content": txt, "served": d.get("model")}
    except Exception:
        return {"http": s, "ok": False, "latency_s": el, "error": "unparsable body"}


def cn_only(host, html):
    if host.endswith(".cn"):
        return True
    hits = [m for m in CN_MARKERS if m in html]
    return len(hits) >= 2


def main():
    known = {}
    try:
        import sqlite3
        db = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=20)
        known = {p: c for p, c in con.execute("SELECT platform, count(*) FROM api_keys GROUP BY platform")}
        con.close()
    except Exception:
        pass
    seeds = list(SEEDS)
    try:
        extra = harvest_repos(25)
        seeds += [h for h in extra if h not in seeds]
        print(f"repo harvest added {len(extra)} hosts", file=sys.stderr)
    except Exception as e:
        print("harvest skipped:", e, file=sys.stderr)
    try:
        import sqlite3
        db2 = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
        c2 = sqlite3.connect(f"file:{db2}?mode=ro", uri=True, timeout=20)
        hosts = set()
        for (esc,) in c2.execute("SELECT DISTINCT endpoint_scope FROM models WHERE endpoint_scope IS NOT NULL AND endpoint_scope != ''"):
            h = str(esc).replace("https://", "").replace("http://", "").split("/")[0].lower()
            if h:
                hosts.add(h)
        for (bu, lb) in c2.execute("SELECT base_url, label FROM api_keys"):
            for v in (bu, lb):
                if not v:
                    continue
                v = str(v).replace("https://", "").replace("http://", "").split("/")[0].lower()
                if "." in v:
                    hosts.add(v)
        c2.close()
        HELD_HOSTS = hosts
        HELD_BASES = {registrable(h) for h in hosts}
        print(f"held endpoints loaded: {len(HELD_HOSTS)} ({len(HELD_BASES)} registrable)", file=sys.stderr)
    except Exception as e:
        HELD_HOSTS = set()
        HELD_BASES = set()
        print("held-endpoint load failed:", e, file=sys.stderr)
    results = []
    for host in seeds:
        rec = {"host": host, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        try:
            socket.gethostbyname(host)
        except Exception as e:
            rec.update({"status": "dns_fail", "error": str(e)[:60]}); results.append(rec); continue
        s, body, hdrs, el = http(f"https://{host}/")
        html = body.decode("utf-8", "replace")[:200_000]
        title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        rec.update({"home_http": s, "title": (title.group(1).strip()[:70] if title else ""), "latency_s": el,
                    "cn_only": cn_only(host, html)})
        cat = probe_models(host)
        if cat:
            rec["api"] = cat
            rec["status"] = "api_auth_gated" if cat["auth_gated"] else "api_open"
            if not cat["auth_gated"] and cat["sample"]:
                rec["chat"] = chat_ok(cat["base"], cat["sample"][0])
                if rec["chat"].get("ok") and (cat.get("max_ctx") or 0) >= 64000:
                    rec["candidate"] = True
            elif cat["auth_gated"]:
                rec["signup_needed"] = True
        else:
            rec["status"] = "no_api_found"
        # already held?
        # dedupe on ANY endpoint we already hold, not just platform names:
        # most of our providers live as platform='custom' with the host in base_url/label/endpoint_scope
        rec["already_held"] = registrable(host) in HELD_BASES or any(registrable(host) == registrable(h) for h in HELD_HOSTS)
        results.append(rec)
    results.sort(key=lambda r: (not r.get("candidate"), r["host"]))
    summary = {
        "schema": "provider-scan-latest/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "scanned": len(results), "seeds": len(seeds),
        "counts": {k: sum(1 for r in results if r.get("status") == k) for k in
                   ("api_auth_gated", "api_open", "no_api_found", "dns_fail")},
        "candidates": [r for r in results if r.get("candidate") and not r.get("cn_only") and not r["already_held"]],
        "signup_needed": [r for r in results if r.get("signup_needed") and not r.get("cn_only") and not r["already_held"]],
        "cn_or_held": [{"host": r["host"], "why": "cn_only" if r.get("cn_only") else "already held"}
                       for r in results if r.get("cn_only") or r.get("already_held")],
        "all": results,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(summary, open(OUT, "w", encoding="utf-8"), indent=1)
    print(f"scanned {summary['scanned']} | {summary['counts']} | proven keyless {len(summary['candidates'])} | signup needed {len(summary['signup_needed'])}")
    for c in summary["signup_needed"][:12]:
        print(f"   SIGNUP  {c['host'][:34]:34s} base={c.get('api',{}).get('base')}")
    for c in summary["candidates"][:10]:
        a = c.get("api", {})
        print(f"   {c['host'][:32]:32s} models={a.get('models')} max_ctx={a.get('max_ctx')} tools={a.get('tools_seen')} base={a.get('base')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
