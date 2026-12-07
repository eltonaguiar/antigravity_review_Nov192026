#!/usr/bin/env python3
"""Chat-probe every *enabled* free row that its provider no longer lists.

The /models listing is the reason to look, not the verdict: some gateways list a
subset for a given key. So each enabled stale row gets one 16-token chat on its
own endpoint, and is classified:

  KEEP     200 + choices        -> listing is incomplete; leave the row alone
  DISABLE  404 / model-not-found / invalid-model  -> id is really gone
  HOLD     401/402/429/5xx/timeout                -> inconclusive, no change

Read-only against the router (no DB writes). Keys in memory only; output scrubbed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROUTER = "http://127.0.0.1:31415"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")
SCAN = "diag/fleet_free_row_refresh_2026-12-07.json"


def scrub(text) -> str:
    return KEYLIKE.sub("[redacted]", str(text or ""))[:240]


def api(path: str, body=None, token=None, method="POST"):
    req = urllib.request.Request(
        ROUTER + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": scrub(raw)}
    except Exception as e:  # noqa: BLE001
        return None, {"raw": scrub(f"{type(e).__name__}: {e}")}


def reveal(key_id: int, token: str) -> str | None:
    st, payload = api(f"/api/keys/{key_id}/reveal", {}, token=token)
    if st != 200:
        return None
    for f in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(f), str) and payload[f]:
            return payload[f]
    return None


def classify(http, body: str) -> tuple[str, str | None]:
    text = (body or "").lower()
    if http == 200:
        try:
            payload = json.loads(body)
            if isinstance(payload.get("choices"), list) and payload["choices"]:
                return "KEEP", None
        except (json.JSONDecodeError, AttributeError):
            pass
        return "HOLD", "200 without choices"
    if http == 404:
        return "DISABLE", None
    if http == 400 and any(k in text for k in ("invalid model", "model not found", "no such model",
                                               "not supported", "unknown model", "does not exist",
                                               "no longer free")):
        return "DISABLE", None
    if http in (401, 402, 403, 429) or (http or 500) >= 500:
        return "HOLD", None
    return "HOLD", None


def probe(task):
    platform, key_id, api_url, model_row_id, model_id, key = task
    body = json.dumps({"model": model_id,
                       "messages": [{"role": "user", "content": "Reply with OK"}],
                       "max_tokens": 16, "stream": False}).encode()
    req = urllib.request.Request(api_url.rstrip("/") + "/chat/completions", data=body,
                                 method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json",
                                          "Accept": "application/json", "User-Agent": UA})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw, http = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, http = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"platform": platform, "key_id": key_id, "model_row_id": model_row_id,
                "modelId": model_id, "http": None, "verdict": "HOLD",
                "error": scrub(f"{type(e).__name__}: {e}"),
                "latency_ms": int((time.monotonic() - started) * 1000)}
    verdict, note = classify(http, raw)
    return {"platform": platform, "key_id": key_id, "model_row_id": model_row_id,
            "modelId": model_id, "http": http, "verdict": verdict,
            "error": None if verdict == "KEEP" else scrub(raw),
            "note": note,
            "latency_ms": int((time.monotonic() - started) * 1000)}


def main() -> int:
    scan = json.load(open(SCAN, encoding="utf-8"))
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]

    # one key per endpoint (the one that could list the catalogue)
    key_cache = {}
    tasks = []
    for rec in scan["results"]:
        enabled_stale = [r for r in rec.get("stale_rows", []) if r["enabled"]]
        if not enabled_stale:
            continue
        kid = rec["key_id"]
        if kid not in key_cache:
            key_cache[kid] = reveal(kid, token)
        key = key_cache[kid]
        if not key:
            continue
        for row in enabled_stale:
            tasks.append((rec["platform"], kid, rec["api_url"], row["id"], row["modelId"], key))

    print(f"probing {len(tasks)} enabled stale rows ...", flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(probe, t) for t in tasks]
        for fut in as_completed(futs):
            r = fut.result()
            results.append(r)
            print(f"  {r['platform']}/{r['key_id']} {r['modelId'][:52]:52} "
                  f"HTTP {r['http']} -> {r['verdict']}", flush=True)
    for k in key_cache:
        key_cache[k] = ""

    results.sort(key=lambda r: (r["platform"], r["modelId"]))
    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "probed": len(results),
           "verdicts": {v: sum(1 for r in results if r["verdict"] == v)
                        for v in ("KEEP", "DISABLE", "HOLD")},
           "results": results}
    with open("diag/verify_stale_free_rows_2026-12-07.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps(out["verdicts"]))
    print("wrote diag/verify_stale_free_rows_2026-12-07.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
