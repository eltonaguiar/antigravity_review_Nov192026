#!/usr/bin/env python3
"""Chat-probe the models that the providers themselves list, for keys the router
could not test because it had no enabled model row.

    cerebras/26    router: 0 model rows        provider: 2 models
    orcarouter/41  router: 4 rows, all off     provider: 216 models
    speka/90       router: 14 rows, all off    provider: 10 models
    custom/135     router: 0 own rows          provider: 402, credits used up

One discovered `/models`, then a handful of one-message, small-completion
requests. This does not write to the router database: it answers "does this
credential serve anything today" without registering or enabling anything.

Credential handling: the key is revealed by the local router, held in memory,
used in a request header, and cleared. It is never printed or written to the
result file; response text is scrubbed before it is stored.

Usage:
    python chatprobe_no_model_keys_2026-12-07.py [--json out.json] [--max-per-provider 6]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone

import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
TIMEOUT = 30
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-)[A-Za-z0-9_\-]{8,}")

# Explicit shortlists: models the provider lists that are plausibly chat. Chosen
# by hand from the /models output rather than by guessing, so the probe stays
# small (13 calls total) and does not hammer a free tier.
TARGETS = [
    {
        "key_id": 26, "platform": "cerebras", "base_url": "https://api.cerebras.ai/v1",
        "candidates": ["gpt-oss-120b", "qwen-3.8-27b"],
    },
    {
        "key_id": 41, "platform": "orcarouter", "base_url": "https://api.orcarouter.ai/v1",
        "candidates": ["orcarouter/free", "orcarouter/pod", "orcarouter/fusion-flash"],
    },
    {
        "key_id": 90, "platform": "speka", "base_url": "https://speka.me/v1",
        "candidates": [
            "nvidia/nemotron-3-ultra-550b-a55b",
            "poolside/laguna-xs-2.1",
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "stepfun-ai/step-5-preview",
        ],
    },
    {
        "key_id": 135, "platform": "custom", "base_url": "https://api.hyperbolic.ai/inference/v1",
        "candidates": ["deepseek-ai/DeepSeek-V3"],
    },
]


def scrub(text: str | None) -> str | None:
    if not text:
        return text
    return KEYLIKE.sub("[redacted]", text)[:600]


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


def reveal(key_id: int, token: str) -> str | None:
    status, payload = post_json(f"/api/keys/{key_id}/reveal", token=token)
    if status != 200:
        return None
    for field in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(field), str) and payload[field]:
            return payload[field]
    return None


def chat(base_url: str, api_key: str, model: str) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 16,
        "stream": False,
    }).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            status = r.status
            text = r.read(120_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status = e.code
        text = e.read(60_000).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001 - network shapes vary
        return {"http": None, "served": False, "error": scrub(f"{type(e).__name__}: {e}"),
                "latency_ms": None}
    latency = int((time.monotonic() - started) * 1000)

    served = False
    detail = None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            served = True
        else:
            node = payload.get("error")
            if isinstance(node, dict):
                detail = node.get("message") or node.get("type")
            elif isinstance(node, str):
                detail = node
            elif isinstance(payload.get("message"), str):
                detail = payload["message"]
    out = {
        "http": status,
        "served": served and status == 200,
        "latency_ms": latency if served else None,
        "error": None if served else scrub(detail or text[:400]),
    }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="diag/chatprobe_no_model_keys_2026-12-07.json")
    ap.add_argument("--max-per-provider", type=int, default=6)
    ap.add_argument("--spacing", type=float, default=1.5)
    args = ap.parse_args()

    status, session = post_json("/api/auth/desktop-session")
    token = session.get("token") if isinstance(session, dict) else None
    if status != 200 or not token:
        print(f"desktop-session failed: HTTP {status} {scrub(json.dumps(session))}")
        return 2

    results = []
    for target in TARGETS:
        api_key = reveal(target["key_id"], token)
        if not api_key:
            results.append({**{k: target[k] for k in ("key_id", "platform", "base_url")},
                            "reveal": "failed", "attempts": []})
            print(f"[{target['platform']}/{target['key_id']}] reveal failed")
            continue
        attempts = []
        for model in target["candidates"][: args.max_per_provider]:
            print(f"[{target['platform']}/{target['key_id']}] {model} ...", flush=True)
            outcome = chat(target["base_url"], api_key, model)
            attempts.append({"model": model, **outcome})
            print(f"    HTTP {outcome['http']} served={outcome['served']} "
                  f"{str(outcome.get('error') or '')[:110]}", flush=True)
            time.sleep(args.spacing)
        api_key = ""
        served = [a for a in attempts if a["served"]]
        results.append({
            "key_id": target["key_id"],
            "platform": target["platform"],
            "base_url": target["base_url"],
            "attempts": attempts,
            "served": len(served),
            "verdict": "served" if served else _classify(attempts),
        })

    payload = {
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "router": ROUTER,
        "results": results,
    }
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    print(f"wrote {args.json}")
    return 0


def _classify(attempts: list[dict]) -> str:
    codes = [a.get("http") for a in attempts]
    if 402 in codes:
        return "payment_required"
    if 401 in codes or 403 in codes:
        return "dead_credential"
    if 429 in codes:
        return "rate_or_quota"
    if 404 in codes or 400 in codes:
        return "model_not_available"
    return "unreachable"


if __name__ == "__main__":
    sys.exit(main())
