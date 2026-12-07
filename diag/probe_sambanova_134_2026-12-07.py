#!/usr/bin/env python3
"""Provider-direct probe of custom/134 (api.sambanova.ai), 4 registered rows.

A router 200 only proves *some* key served a model id. This script reveals key
134 through the local router, then calls api.sambanova.ai itself, so each verdict
belongs to this credential and this base URL only.

  GET  /v1/models          -> live catalogue this key can see
  POST /v1/chat/completions-> 4 tiny messages, one per registered model id

Read-only against the router. The key is held in memory and cleared; it is never
printed or written, and response text is scrubbed before it reaches the JSON.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROUTER = "http://127.0.0.1:31415"
KEY_ID = 134
BASE = "https://api.sambanova.ai/v1"
TIMEOUT = 45
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-)[A-Za-z0-9_\-]{8,}")
ROWS = [
    (4178, "gemma-4-31B-it"),
    (4179, "GLM-5.3"),
    (4180, "gpt-oss-120b"),
    (4181, "MiniMax-M3.1-Flash"),
]


def scrub(text):
    if not text:
        return text
    return KEYLIKE.sub("[redacted]", str(text))[:600]


def post_json(path, body=None, token=None):
    req = urllib.request.Request(
        ROUTER + path, data=json.dumps(body or {}).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 **({"Authorization": "Bearer " + token} if token else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def reveal(token):
    st, payload = post_json("/api/keys/%d/reveal" % KEY_ID, token=token)
    if st != 200:
        return None
    for field in ("key", "apiKey", "value", "plaintext"):
        v = payload.get(field)
        if isinstance(v, str) and v:
            return v
    return None


def call(url, api_key, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET", headers={
        "Authorization": "Bearer " + api_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    })
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read(300_000).decode("utf-8", "replace"), int((time.monotonic() - started) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(80_000).decode("utf-8", "replace"), int((time.monotonic() - started) * 1000)
    except Exception as e:  # noqa: BLE001
        return None, "%s: %s" % (type(e).__name__, e), int((time.monotonic() - started) * 1000)


def err_of(text):
    try:
        p = json.loads(text)
    except json.JSONDecodeError:
        return scrub(text[:300])
    if isinstance(p, dict):
        node = p.get("error")
        if isinstance(node, dict):
            return scrub(node.get("message") or node.get("type") or json.dumps(node)[:300])
        if isinstance(node, str):
            return scrub(node)
        if isinstance(p.get("message"), str):
            return scrub(p["message"])
    return scrub(text[:300])


def main():
    st, session = post_json("/api/auth/desktop-session")
    token = session.get("token") if isinstance(session, dict) else None
    if st != 200 or not token:
        print("desktop-session failed HTTP %s" % st)
        return 2

    key = reveal(token)
    if not key:
        print("reveal failed for key %d" % KEY_ID)
        return 2

    out = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "key_id": KEY_ID, "base_url": BASE, "rows": [], "catalogue": {}}

    print("GET %s/models" % BASE, flush=True)
    st, text, ms = call(BASE + "/models", key)
    ids, ctx = [], {}
    try:
        p = json.loads(text)
        for item in p.get("data", []) if isinstance(p, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                ids.append(item["id"])
                if item.get("context_length"):
                    ctx[item["id"]] = item["context_length"]
    except json.JSONDecodeError:
        p = None
    out["catalogue"] = {"http": st, "count": len(ids), "ids": ids,
                        "context_length": ctx,
                        "error": None if st == 200 else err_of(text)}
    print("  HTTP %s count=%d %s" % (st, len(ids), out["catalogue"]["error"] or ""), flush=True)

    for db_id, model in ROWS:
        print("POST chat %s ..." % model, flush=True)
        st, text, ms = call(BASE + "/chat/completions", key, {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with OK"}],
            "max_tokens": 32, "stream": False,
        })
        served, detail, completion = False, None, None
        try:
            p = json.loads(text)
        except json.JSONDecodeError:
            p = None
        if isinstance(p, dict) and isinstance(p.get("choices"), list) and p["choices"]:
            served = st == 200
            ch = p["choices"][0]
            msg = ch.get("message") or {}
            completion = scrub((msg.get("content") or msg.get("reasoning_content") or "")[:120])
            detail = scrub(ch.get("finish_reason"))
        else:
            detail = err_of(text)
        rec = {"db_id": db_id, "model": model, "listed": model in ids,
               "http": st, "served": served, "latency_ms": ms if served else None,
               "finish_reason": detail if served else None,
               "completion_sample": completion,
               "error": None if served else detail}
        out["rows"].append(rec)
        print("  HTTP %s served=%s listed=%s %s" % (st, served, rec["listed"], rec["error"] or ""), flush=True)
        time.sleep(3.0)

    key = ""
    out["served_count"] = sum(1 for r in out["rows"] if r["served"])
    with open("diag/sambanova_134_probe_2026-12-07.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print("served %d/4 -> wrote diag/sambanova_134_probe_2026-12-07.json" % out["served_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
