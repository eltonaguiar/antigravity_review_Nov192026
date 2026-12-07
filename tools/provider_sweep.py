#!/usr/bin/env python3
"""Deterministic provider sweep: no LLM in the loop, so it cannot 429 or overflow.

Give it hosts (CLI args or a file) and it does what a research child would need 30 LLM turns to do:
  - DNS + homepage reachability
  - OpenAI-compatible catalogue probe at /v1/models, /api/v1/models, /openai/v1/models
  - auth-gate detection (401/403 = a real provider, 200 = usually a public mirror)
  - keyless chat attempt (the only test that proves service)
  - China-only signup heuristics
  - dedupe against every endpoint we already hold (models.endpoint_scope + api_keys.base_url/label)
and appends one JSON record per host to the output file. Safe to run concurrently from several children
because each host is independent and writes are appended per record.

Usage: python provider_sweep.py --out docs/sweep_a.json host1 host2 ...   |   --hosts-file hosts.txt
"""
from __future__ import annotations
import argparse, json, os, re, socket, ssl, sys, time, urllib.error, urllib.request

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36",
      "Accept": "application/json,text/html;q=0.9,*/*;q=0.8"}
CTX = ssl.create_default_context()
CN_MARKERS = ("支付宝", "微信支付", "实名认证", "中国大陆", "+86", "居民身份证")


def held_domains():
    import sqlite3
    out = set()
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=20)
        vals = [r[0] for r in con.execute(
            "SELECT DISTINCT endpoint_scope FROM models WHERE endpoint_scope IS NOT NULL AND endpoint_scope!=''")]
        vals += [r[0] for r in con.execute("SELECT base_url FROM api_keys")]
        vals += [r[0] for r in con.execute("SELECT label FROM api_keys")]
        con.close()
    except Exception:
        vals = []
    for v in vals:
        h = str(v or "").lower().replace("https://", "").replace("http://", "").split("/")[0]
        parts = [p for p in h.split(".") if p]
        if len(parts) >= 2:
            out.add(".".join(parts[-2:]))
    return out


def fetch(url, timeout=12, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=CTX)
        return r.status, r.read()[:200_000], dict(r.headers), round(time.time() - t0, 1)
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:20_000], dict(e.headers or {}), round(time.time() - t0, 1)
    except Exception as e:
        return "ERR", str(e)[:80].encode(), {}, round(time.time() - t0, 1)


def catalogue(host):
    for path in ("/v1/models", "/api/v1/models", "/openai/v1/models", "/api/models"):
        s, body, _, el = fetch(f"https://{host}{path}")
        if s not in (200, 401, 403):
            continue
        rec = {"path": path, "http": s, "auth_gated": s in (401, 403)}
        if s == 200:
            txt = body.decode("utf-8", "replace")
            if txt.strip().startswith(("{", "[")):
                try:
                    d = json.loads(txt)
                    items = d if isinstance(d, list) else d.get("data", [])
                    ids, ctxs = [], []
                    for m in items[:300]:
                        if isinstance(m, dict) and m.get("id"):
                            ids.append(str(m["id"]))
                            for k in ("context_length", "context_window"):
                                if isinstance(m.get(k), int):
                                    ctxs.append(m[k]); break
                    rec.update({"models": len(ids), "sample": ids[:6], "max_ctx": max(ctxs) if ctxs else None})
                except Exception:
                    rec["models"] = None
            else:
                rec["models"] = None
        return rec
    return None


def keyless_chat(base_path, model):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply exactly: OK"}],
                       "max_tokens": 12}).encode()
    s, raw, _, el = fetch(f"https://{base_path}/chat/completions", timeout=40, data=body,
                          headers={"Content-Type": "application/json"})
    if s == 200:
        try:
            d = json.loads(raw.decode("utf-8", "replace"))
            return {"http": 200, "ok": True, "latency_s": el,
                    "content": (d["choices"][0]["message"].get("content") or "")[:30]}
        except Exception:
            return {"http": 200, "ok": False, "note": "unparsable"}
    return {"http": s, "ok": False, "latency_s": el}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--hosts-file")
    ap.add_argument("hosts", nargs="*")
    a = ap.parse_args()
    hosts = list(a.hosts)
    if a.hosts_file and os.path.exists(a.hosts_file):
        hosts += [l.strip() for l in open(a.hosts_file, encoding="utf-8") if l.strip() and not l.startswith("#")]
    held = held_domains()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    rows = []
    for host in dict.fromkeys(hosts):
        rec = {"host": host, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        parts = [p for p in host.lower().split(".") if p]
        rec["already_held"] = ".".join(parts[-2:]) in held if len(parts) >= 2 else False
        try:
            socket.gethostbyname(host)
        except Exception as e:
            rec.update({"status": "dns_fail", "error": str(e)[:60]}); rows.append(rec); continue
        s, body, _, el = fetch(f"https://{host}/")
        html = body.decode("utf-8", "replace")[:120_000]
        rec.update({"home_http": s, "latency_s": el,
                    "cn_only": host.endswith(".cn") or sum(1 for m in CN_MARKERS if m in html) >= 2})
        cat = catalogue(host)
        if cat:
            rec["api"] = cat
            rec["status"] = "auth_gated" if cat["auth_gated"] else "catalogue_open"
            if not cat["auth_gated"] and cat.get("sample"):
                base = f"{host}{cat['path'][:-len('/models')]}"
                rec["keyless_chat"] = keyless_chat(base, cat["sample"][0])
                if rec["keyless_chat"].get("ok"):
                    rec["status"] = "KEYLESS_WORKS"
        else:
            rec["status"] = "no_api"
        rows.append(rec)
        with open(a.out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    usable = [r for r in rows if r["status"] == "KEYLESS_WORKS"]
    def needs_key(r):
        if r.get("already_held") or r.get("cn_only"):
            return False
        if r["status"] == "auth_gated":
            return True
        chat = r.get("keyless_chat") or {}
        return r["status"] == "catalogue_open" and chat.get("http") in (401, 403, 400)
    gated = [r for r in rows if needs_key(r)]
    print(f"swept {len(rows)} | keyless_works {len(usable)} | auth_gated_new {len(gated)} | wrote {a.out}")
    for r in gated[:10]:
        print(f"   SIGNUP {r['host']:34s} models={r['api'].get('models')} ctx={r['api'].get('max_ctx')}")
    for r in usable[:5]:
        print(f"   FREE   {r['host']:34s} {r['keyless_chat'].get('latency_s')}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
