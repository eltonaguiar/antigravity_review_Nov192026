#!/usr/bin/env python3
"""Integrate Dahl Inference (https://inference.dahl.global/v1) into FreeLLMAPI.

Dahl grants 100M tokens once per account; the key starts at 0 and tokens must be
allocated in the Dahl account page before inference works. Signup is browser-only
and Dahl's ToS forbids automated account creation, so this script never signs up:
it takes a key you already hold and integrates it.

Flow:
  1. probe the key provider-direct (GET /models, then one 16-token chat per id)
  2. abort without writing anything if the key is rejected (401)
  3. register the endpoint through POST /api/keys/custom, including ONLY the ids
     that actually served
  4. if the key is valid but nothing serves yet (tokens not allocated), register
     all ids and immediately disable those rows, so the key is kept without
     adding guaranteed-failing hops to the fallback chain
  5. verify from GET /api/models and write an artefact (no key material)

Usage:
  DAHL_API_KEY=... python diag/integrate_dahl_2026-12-07.py [--dry-run]

  --dry-run   probe only; never touches the router database

The key is read from the environment (never argv, so it stays out of shell
history), held in memory, and cleared. It is never printed or written.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROUTER = "http://127.0.0.1:31415"
BASE = "https://inference.dahl.global/v1"
LABEL = "inference.dahl.global"
TIMEOUT = 45
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|dhl-)[A-Za-z0-9_\-]{8,}")
# Public /v1/models currently returns exactly these three; the script still
# re-reads the listing rather than trusting this list.
FALLBACK_IDS = [
    "MiniMaxAI/MiniMax-M2.7",
    "deepseek-ai/DeepSeek-V4-Flash-0731",
    "zai-org/GLM-5.3-Flash",
]


def scrub(text) -> str:
    if not text:
        return text
    return KEYLIKE.sub("[redacted]", str(text))[:600]


def http(url, method="GET", body=None, headers=None, timeout=TIMEOUT):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        **(headers or {}),
    })
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(300_000).decode("utf-8", "replace"), int((time.monotonic() - started) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(80_000).decode("utf-8", "replace"), int((time.monotonic() - started) * 1000)
    except Exception as e:  # noqa: BLE001
        return None, "%s: %s" % (type(e).__name__, e), int((time.monotonic() - started) * 1000)


def err_of(text) -> str:
    try:
        p = json.loads(text)
    except json.JSONDecodeError:
        return scrub(text[:300])
    if isinstance(p, dict):
        node = p.get("error")
        if isinstance(node, dict):
            return scrub(node.get("message") or node.get("code") or node.get("type") or json.dumps(node)[:300])
        if isinstance(node, str):
            return scrub(node)
        if isinstance(p.get("message"), str):
            return scrub(p["message"])
    return scrub(text[:300])


def session_token():
    st, text, _ = http(ROUTER + "/api/auth/desktop-session", method="POST", body={})
    if st != 200:
        raise SystemExit("desktop-session failed HTTP %s" % st)
    token = json.loads(text).get("token")
    if not token:
        raise SystemExit("desktop-session returned no token")
    return token


def api(path, method="GET", body=None, token=None):
    st, text, _ = http(ROUTER + path, method=method, body=body,
                       headers={"Authorization": "Bearer " + token} if token else None)
    try:
        payload = json.loads(text or "{}")
    except json.JSONDecodeError:
        payload = {"raw": scrub(text)}
    return st, payload


def probe(api_key):
    st, text, ms = http(BASE + "/models", headers={"Authorization": "Bearer " + api_key})
    ids, ctx = [], {}
    try:
        p = json.loads(text)
        for item in (p.get("data") if isinstance(p, dict) else []) or []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                ids.append(item["id"])
                if item.get("context_length"):
                    ctx[item["id"]] = item["context_length"]
    except json.JSONDecodeError:
        pass
    catalogue = {"http": st, "count": len(ids), "ids": ids, "context_length": ctx,
                 "error": None if st == 200 else err_of(text)}
    print("GET /models -> %s, %d ids" % (st, len(ids)), flush=True)

    results = []
    for model in (ids or FALLBACK_IDS):
        st, text, ms = http(BASE + "/chat/completions", method="POST",
                            headers={"Authorization": "Bearer " + api_key},
                            body={"model": model,
                                  "messages": [{"role": "user", "content": "Reply with OK"}],
                                  "max_tokens": 16, "stream": False})
        served, completion, detail = False, None, None
        try:
            p = json.loads(text)
        except json.JSONDecodeError:
            p = None
        if isinstance(p, dict) and isinstance(p.get("choices"), list) and p["choices"]:
            served = st == 200
            msg = (p["choices"][0] or {}).get("message") or {}
            completion = scrub((msg.get("content") or msg.get("reasoning_content") or "")[:80])
        else:
            detail = err_of(text)
        results.append({"model": model, "http": st, "served": served,
                        "latency_ms": ms if served else None,
                        "completion_sample": completion,
                        "error": None if served else detail})
        print("  %-38s HTTP %-4s served=%s %s" % (model, st, served, (detail or "")[:90]), flush=True)
        time.sleep(2.0)
    return catalogue, results


def find_key(token, base_url):
    st, rows = api("/api/keys", token=token)
    if st != 200 or not isinstance(rows, list):
        return None
    for r in rows:
        if isinstance(r, dict) and (r.get("baseUrl") or r.get("base_url") or "").rstrip("/") == base_url.rstrip("/"):
            return r.get("id")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", default="diag/dahl_integration_2026-12-07.json")
    args = ap.parse_args()

    api_key = os.environ.get("DAHL_API_KEY", "").strip()
    if not api_key:
        print("DAHL_API_KEY is not set. Export it for this command only, e.g.:\n"
              "  DAHL_API_KEY='...' python diag/integrate_dahl_2026-12-07.py --dry-run\n"
              "The key is read from the environment so it never enters argv or shell history.")
        return 2

    out = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "provider": "Dahl Inference", "base_url": BASE, "dry_run": args.dry_run}

    catalogue, results = probe(api_key)
    out["catalogue"] = catalogue
    out["attempts"] = results

    codes = {r["http"] for r in results}
    served = [r["model"] for r in results if r["served"]]
    out["served"] = served

    # A rejected credential is the only reason to stop entirely.
    if 401 in codes and not served:
        api_key = ""
        out["verdict"] = "key_rejected"
        _write(args.json, out)
        print("\nVERDICT: key rejected (401). Nothing was written to the router.")
        return 1

    if not served and (402 in codes or 429 in codes):
        out["verdict"] = "valid_but_unallocated"
    elif served:
        out["verdict"] = "served"
    else:
        out["verdict"] = "inconclusive"

    print("\nverdict=%s served=%d" % (out["verdict"], len(served)), flush=True)

    if args.dry_run:
        api_key = ""
        _write(args.json, out)
        print("dry run: no router writes")
        return 0

    token = session_token()
    existing = find_key(token, BASE)
    out["existing_key_id"] = existing

    if existing:
        print("endpoint already registered as key %s; registering/refreshing models" % existing)
    models = served if served else (catalogue["ids"] or FALLBACK_IDS)
    body = {"baseUrl": BASE, "apiKey": api_key, "label": LABEL,
            "models": [{"model": m} for m in models]}
    st, payload = api("/api/keys/custom", method="POST", body=body, token=token)
    out["register"] = {"http": st, "created": payload.get("created"),
                       "alreadyRegistered": payload.get("alreadyRegistered"),
                       "keyId": payload.get("keyId"), "maskedKey": payload.get("maskedKey"),
                       "error": payload.get("error")}
    if st not in (200, 201):
        api_key = ""
        out["verdict"] = "register_failed"
        _write(args.json, out)
        print("registration failed HTTP %s: %s" % (st, scrub(json.dumps(payload.get("error") or payload))[:300]))
        return 1
    key_id = payload.get("keyId") or existing
    rows = payload.get("models") or []

    # Valid key, nothing serving: keep the credential, keep the rows off. A row
    # that cannot answer is a guaranteed-failing hop, not spare capacity.
    disabled = []
    if not served:
        for r in rows:
            mid = r.get("modelDbId")
            if not mid:
                continue
            st2, _ = api("/api/models/%d" % mid, method="PATCH",
                         body={"enabled": False, "fallbackEnabled": False}, token=token)
            disabled.append({"modelDbId": mid, "model": r.get("model"), "http": st2})
        out["disabled_rows"] = disabled
        print("registered %d row(s) DISABLED — allocate tokens in the Dahl account page, "
              "then re-run to enable the ones that answer" % len(disabled))

    # Verify from the router's own listing.
    st, listing = api("/api/models", token=token)
    scope = BASE.rstrip("/")
    mine = [m for m in listing if isinstance(m, dict) and (m.get("endpointScope") or "").rstrip("/") == scope] \
        if isinstance(listing, list) else []
    out["verified"] = [{"id": m.get("id"), "modelId": m.get("modelId"),
                        "enabled": m.get("enabled"), "fallbackEnabled": m.get("fallbackEnabled")}
                       for m in mine]
    out["key_id"] = key_id
    api_key = ""
    _write(args.json, out)

    print("key=%s models=%d enabled=%d disabled=%d" % (
        key_id, len(out["verified"]),
        sum(1 for m in out["verified"] if m["enabled"]),
        len(disabled)))
    return 0


def _write(path, payload):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    print("wrote %s" % path)


if __name__ == "__main__":
    sys.exit(main())
