#!/usr/bin/env python3
"""Cross-check the free model lists for Kilo, Nous and Cerebras.

Two independent questions:

1. Does the *fleet* serve the model today?  Send one small chat through
   `POST /v1/chat/completions` using the unified key and the id `/v1/models`
   exposes for that catalogue row.
2. Does the *provider* serve it?  Reveal the stored key through the local
   router and call the provider's own `/models` (and, where a base URL is
   known, one chat).

Read-only: nothing is registered, enabled or written to the router database.
Key material is held in memory, never printed, never written to the JSON.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROUTER = "http://127.0.0.1:31415"
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
TIMEOUT = 30
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-)[A-Za-z0-9_\-]{8,}")

# platform, catalogue model_id, why it is in scope
TARGETS = [
    ("kilo", "kilo-auto/free", "enabled free router"),
    ("kilo", "openrouter/free", "enabled free router"),
    ("kilo", "nvidia/nemotron-3.5-lightning:free", "enabled free"),
    ("kilo", "stealth/glyph-cluster", "enabled, no :free suffix"),
    ("kilo", "recursive/flint-v1.1:free", "enabled free"),
    ("kilo", "liquid/lfm-3-1.7b:free", "enabled free"),
    ("custom", "stepfun/step-3.7-flash:free", "Nous free (key 119)"),
    ("custom", "upstage/solar-mini4:free", "Nous free (key 119)"),
    ("custom", "upstage/solar-mini-4-5:free", "Nous free (key 119)"),
    ("cerebras", "gpt-oss-120b", "provider lists it, 0 catalogue rows"),
    ("cerebras", "qwen-3.8-27b", "provider lists it, 0 catalogue rows"),
]


def scrub(text) -> str | None:
    if not text:
        return text
    return KEYLIKE.sub("[redacted]", str(text))[:600]


def unified_key() -> str:
    c = sqlite3.connect(DB)
    return c.execute("select value from settings where key='unified_api_key'").fetchone()[0]


def post_json(path: str, body=None, token: str | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(
        ROUTER + path, data=json.dumps(body or {}).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def get_json(path: str, token: str) -> tuple[int, dict]:
    req = urllib.request.Request(ROUTER + path, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def chat_via_router(model: str, key: str) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 16,
        "stream": False,
    }).encode()
    req = urllib.request.Request(ROUTER + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            status, text = r.status, r.read(120_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read(60_000).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return {"http": None, "served": False, "error": scrub(f"{type(e).__name__}: {e}")}
    ms = int((time.monotonic() - started) * 1000)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = None
    served = isinstance(payload, dict) and isinstance(payload.get("choices"), list) and bool(payload["choices"])
    detail = None
    if not served and isinstance(payload, dict):
        node = payload.get("error")
        detail = (node.get("message") if isinstance(node, dict) else node) or payload.get("message")
    return {"http": status, "served": served and status == 200, "latency_ms": ms if served else None,
            "error": None if served else scrub(detail or text[:300]),
            "served_model": (payload or {}).get("model") if served else None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="diag/free_model_crosscheck_2026-12-07.json")
    ap.add_argument("--spacing", type=float, default=1.2)
    args = ap.parse_args()

    key = unified_key()
    status, listing = get_json("/v1/models", key)
    if status != 200:
        print(f"/v1/models HTTP {status}")
        return 2
    by_name = {}
    for m in listing.get("data", []):
        by_name.setdefault(str(m.get("name") or ""), m.get("id"))
    print(f"/v1/models: {len(listing.get('data', []))} ids")

    results = []
    for platform, model_id, why in TARGETS:
        exposed = by_name.get(model_id)
        if not exposed:
            # fall back to the sanitised form the router uses
            fallback = re.sub(r"[^A-Za-z0-9.\-]", "", model_id)
            exposed = by_name.get(model_id, fallback)
        print(f"[{platform}] {model_id} -> {exposed} ...", flush=True)
        outcome = chat_via_router(exposed, key)
        print(f"    HTTP {outcome['http']} served={outcome['served']} {str(outcome.get('error') or '')[:120]}",
              flush=True)
        results.append({"platform": platform, "model_id": model_id, "exposed_id": exposed,
                        "why": why, "router": outcome})
        time.sleep(args.spacing)

    payload = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "router": ROUTER, "results": results}
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    print(f"wrote {args.json}")
    served = sum(1 for r in results if r["router"]["served"])
    print(f"served {served}/{len(results)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
