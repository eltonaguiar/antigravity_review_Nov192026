#!/usr/bin/env python3
"""Provider-direct check of the free model lists for Kilo, Nous and Cerebras.

A 200 from the router is not evidence that a *particular* key works: the router
routes by model id across the whole fleet, so `gpt-oss-120b` can be served by
another provider while the cerebras key is still billing-gated. This script
therefore reveals each key through the local router and calls the provider's own
endpoint, so the verdict belongs to that key and that base URL only.

For each provider:
  1. GET  {base}/models                 -> the live catalogue this key can see
  2. POST {base}/chat/completions       -> one 16-token message per free model

Read-only against the router; the key is held in memory, never printed or
written. Response text is scrubbed before it reaches the result file.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROUTER = "http://127.0.0.1:31415"
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
TIMEOUT = 40
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-)[A-Za-z0-9_\-]{8,}")

PROVIDERS = [
    {
        "key_id": 6, "platform": "kilo", "base_url": "https://api.kilo.ai/api/gateway/v1",
        # every enabled kilo catalogue row that looks free
        "candidates": [
            "kilo-auto/free", "openrouter/free", "nvidia/nemotron-3.5-lightning:free",
            "liquid/lfm-3-1.7b:free", "stealth/glyph-cluster", "recursive/flint-v1.1:free",
        ],
    },
    {
        "key_id": 119, "platform": "custom", "label": "nous",
        "base_url": "https://inference-api.nousresearch.com/v1",
        "candidates": [
            "stepfun/step-3.7-flash:free", "upstage/solar-mini4:free",
            "upstage/solar-mini-4-5:free",
        ],
    },
    {
        "key_id": 26, "platform": "cerebras", "base_url": "https://api.cerebras.ai/v1",
        "candidates": ["gpt-oss-120b", "qwen-3.8-27b"],
    },
]


def scrub(text) -> str | None:
    if not text:
        return text
    return KEYLIKE.sub("[redacted]", str(text))[:600]


def reveal(key_id: int, token: str) -> str | None:
    req = urllib.request.Request(ROUTER + f"/api/keys/{key_id}/reveal", data=b"{}",
                                 method="POST", headers={"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            payload = json.loads(r.read().decode("utf-8", "replace") or "{}")
    except Exception:  # noqa: BLE001
        return None
    for field in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(field), str) and payload[field]:
            return payload[field]
    return None


def call(url: str, api_key: str, body=None) -> tuple[int | None, str, int]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET", headers={
        "Authorization": f"Bearer {api_key}", "Accept": "application/json",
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
        return None, f"{type(e).__name__}: {e}", int((time.monotonic() - started) * 1000)


def parse_ids(text: str) -> list[str]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(payload, dict):
        for field in ("data", "models", "result"):
            if isinstance(payload.get(field), list):
                out = []
                for item in payload[field]:
                    if isinstance(item, dict):
                        mid = item.get("id") or item.get("name")
                        if isinstance(mid, str):
                            out.append(mid)
                    elif isinstance(item, str):
                        out.append(item)
                return out
    if isinstance(payload, list):
        return [i.get("id") if isinstance(i, dict) else i for i in payload if isinstance(i, (dict, str))]
    return []


def error_of(text: str) -> str | None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return scrub(text[:300])
    if isinstance(payload, dict):
        node = payload.get("error")
        if isinstance(node, dict):
            return scrub(node.get("message") or node.get("type") or json.dumps(node)[:300])
        if isinstance(node, str):
            return scrub(node)
        if isinstance(payload.get("message"), str):
            return scrub(payload["message"])
    return scrub(text[:300])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="diag/provider_direct_free_2026-12-07.json")
    ap.add_argument("--spacing", type=float, default=2.0)
    args = ap.parse_args()

    status, session_text, _ = call(ROUTER + "/api/auth/desktop-session", "")
    token = json.loads(session_text).get("token") if status == 200 else None
    if not token:
        # desktop-session is unauthenticated POST
        req = urllib.request.Request(ROUTER + "/api/auth/desktop-session", data=b"{}",
                                     method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            token = json.loads(r.read().decode("utf-8", "replace"))["token"]

    results = []
    for prov in PROVIDERS:
        api_key = reveal(prov["key_id"], token)
        entry = {"key_id": prov["key_id"], "platform": prov["platform"],
                 "label": prov.get("label", prov["platform"]), "base_url": prov["base_url"]}
        if not api_key:
            entry["reveal"] = "failed"
            results.append(entry)
            print(f"[{prov['platform']}/{prov['key_id']}] reveal failed", flush=True)
            continue
        entry["reveal"] = "ok"

        print(f"[{prov['platform']}/{prov['key_id']}] GET /models", flush=True)
        st, text, ms = call(prov["base_url"].rstrip("/") + "/models", api_key)
        ids = parse_ids(text)
        entry["models"] = {"http": st, "count": len(ids), "wall_ms": ms,
                           "free_looking": sorted([i for i in ids if "free" in i.lower()])[:40],
                           "sample": ids[:12]}
        if st != 200:
            entry["models"]["error"] = error_of(text)
        print(f"    HTTP {st} count={len(ids)} {str(entry['models'].get('error') or '')[:100]}", flush=True)

        attempts = []
        for model in prov["candidates"]:
            print(f"    chat {model} ...", flush=True)
            st, text, ms = call(prov["base_url"].rstrip("/") + "/chat/completions", api_key,
                                {"model": model,
                                 "messages": [{"role": "user", "content": "Reply with OK"}],
                                 "max_tokens": 16, "stream": False})
            served = False
            try:
                payload = json.loads(text)
                served = isinstance(payload, dict) and isinstance(payload.get("choices"), list) and bool(payload["choices"])
            except json.JSONDecodeError:
                payload = None
            rec = {"model": model, "http": st, "served": served and st == 200,
                   "latency_ms": ms if served else None,
                   "error": None if served else error_of(text)}
            attempts.append(rec)
            print(f"      HTTP {st} served={rec['served']} {str(rec['error'] or '')[:120]}", flush=True)
            time.sleep(args.spacing)
        api_key = ""
        entry["attempts"] = attempts
        entry["served"] = sum(1 for a in attempts if a["served"])
        results.append(entry)

    payload = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "router": ROUTER, "results": results}
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
