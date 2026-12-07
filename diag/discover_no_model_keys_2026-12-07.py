#!/usr/bin/env python3
"""Ask each provider's own /models endpoint for its catalogue.

Covers the four keys the 51-key probe could not test because the router had no
enabled model row for them:

    cerebras/26      (0 model rows at all)
    orcarouter/41    (4 rows, all disabled)
    speka/90         (14 rows, all disabled)
    custom/135       (0 rows of its own, shares a base URL with custom/115)

Read-only against the router: it signs in locally, asks the router to reveal the
stored credential (`POST /api/keys/:id/reveal`), and uses it for one GET to the
provider's `/models`. Key material stays in this process: it is never printed,
never written to the result file, and every string that goes into the JSON is
scrubbed of anything that could be a credential.

Usage:
    python discover_no_model_keys_2026-12-07.py [--json out.json]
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
TIMEOUT = 25

TARGETS = [
    # key_id, platform, base_url to try, why we believe this is the base URL
    (26, "cerebras", "https://api.cerebras.ai/v1", "registry default (no stored base_url)"),
    (41, "orcarouter", "https://api.orcarouter.ai/v1", "registry default (no stored base_url)"),
    (90, "speka", "https://speka.me/v1", "registry default (no stored base_url)"),
    (135, "custom", "https://api.hyperbolic.ai/inference/v1", "stored api_keys.base_url"),
]

KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-)[A-Za-z0-9_\-]{8,}")


def scrub(text: str) -> str:
    if not text:
        return text
    text = KEYLIKE.sub("[redacted]", text)
    return text[:600]


def post_json(path: str, body=None, token: str | None = None) -> tuple[int, dict]:
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(
        ROUTER + path, data=data, method="POST",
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


def get_models(base_url: str, api_key: str) -> dict:
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "FreeLLMAPI-diagnostic/1.0",
    })
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body = r.read(400_000).decode("utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        body = e.read(80_000).decode("utf-8", "replace")
        status = e.code
    except Exception as e:  # noqa: BLE001 - network shape varies
        return {
            "url": url,
            "http": None,
            "error": scrub(f"{type(e).__name__}: {e}"),
            "wall_s": round(time.monotonic() - started, 2),
        }
    wall = round(time.monotonic() - started, 2)

    ids: list[str] = []
    shape = "unparsed"
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        for field in ("data", "models", "result"):
            if isinstance(payload.get(field), list):
                shape = f"dict[{field}]"
                for item in payload[field]:
                    if isinstance(item, dict) and isinstance(item.get("id"), str):
                        ids.append(item["id"])
                    elif isinstance(item, dict) and isinstance(item.get("name"), str):
                        ids.append(item["name"])
                    elif isinstance(item, str):
                        ids.append(item)
                break
        if not ids and isinstance(payload.get("error"), (str, dict)):
            shape = "error"
    elif isinstance(payload, list):
        shape = "list"
        for item in payload:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                ids.append(item["id"])
            elif isinstance(item, str):
                ids.append(item)

    out = {
        "url": url,
        "http": status,
        "shape": shape,
        "count": len(ids),
        "sample": ids[:10],
        "wall_s": wall,
    }
    if status >= 400 or not ids:
        detail = body
        try:
            parsed = json.loads(body)
            for path in (("error", "message"), ("message",), ("detail",)):
                node = parsed
                for part in path:
                    node = node.get(part) if isinstance(node, dict) else None
                    if node is None:
                        break
                if isinstance(node, str):
                    detail = node
                    break
        except json.JSONDecodeError:
            pass
        out["detail"] = scrub(detail)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="diag/discover_no_model_keys_2026-12-07.json")
    args = ap.parse_args()

    status, session = post_json("/api/auth/desktop-session")
    token = session.get("token") if isinstance(session, dict) else None
    if status != 200 or not token:
        print(f"desktop-session failed: HTTP {status} {scrub(json.dumps(session))}")
        return 2

    results = []
    for key_id, platform, base_url, basis in TARGETS:
        status, reveal = post_json(f"/api/keys/{key_id}/reveal", token=token)
        if status != 200:
            results.append({
                "key_id": key_id, "platform": platform, "base_url": base_url,
                "reveal_http": status, "reveal_error": scrub(json.dumps(reveal)), "models": None,
            })
            continue
        api_key = ""
        for field in ("key", "apiKey", "value", "plaintext"):
            if isinstance(reveal.get(field), str):
                api_key = reveal[field]
                break
        if not api_key:
            results.append({
                "key_id": key_id, "platform": platform, "base_url": base_url,
                "reveal_http": status, "reveal_error": "no plaintext field in reveal response",
                "reveal_fields": sorted(reveal)[:8], "models": None,
            })
            continue

        print(f"[{platform}/{key_id}] GET {base_url}/models ...", flush=True)
        models = get_models(base_url, api_key)
        results.append({
            "key_id": key_id,
            "platform": platform,
            "base_url": base_url,
            "base_url_basis": basis,
            "reveal_http": status,
            "models": models,
        })
        api_key = ""
        print(f"    HTTP {models.get('http')} count={models.get('count', 0)} "
              f"{models.get('detail', '')[:120]}", flush=True)

    payload = {
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "router": ROUTER,
        "targets": len(results),
        "results": results,
    }
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
