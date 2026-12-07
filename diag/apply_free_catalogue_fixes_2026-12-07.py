#!/usr/bin/env python3
"""Apply the free-model catalogue corrections found by the 2026-12-07 cross-check.

Changes (all reversible through the same API):

  * nous   2010 stepfun/step-3.7-flash:free       provider: "This model is no longer free" (404)
  * nous   2011 upstage/solar-mini4:free           gone from the provider's live /models
  * nous   3133 upstage/solar-mini-4-5:free        live, but 400 "missing tags" on every request
  * kilo   1212 baidu/ernie-5.5-flash-preview:free  gone from the provider's live /models
  * cerebras                                       0 catalogue rows; add the 2 models the key can
                                                   see (gpt-oss-120b, qwen-3.8-27b) *disabled*,
                                                   because the account is billing-gated (402).

Disabling a row stops the router from spending attempts on a model that cannot
serve. Nothing is deleted.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"


def call(path: str, body=None, token=None, method="POST") -> tuple[int, dict]:
    req = urllib.request.Request(ROUTER + path,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 method=method,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8", "replace") or "{}"
            return r.status, json.loads(raw)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": raw[:300]}


DISABLE = [
    (2010, "custom", "stepfun/step-3.7-flash:free", "provider: model is no longer free (404)"),
    (2011, "custom", "upstage/solar-mini4:free", "gone from provider /models"),
    (3133, "custom", "upstage/solar-mini-4-5:free", "400 missing tags on every request"),
    (1212, "kilo", "baidu/ernie-5.5-flash-preview:free", "gone from provider /models"),
]

CREATE = [
    ("cerebras", "gpt-oss-120b", "GPT OSS 120B (Cerebras)"),
    ("cerebras", "qwen-3.8-27b", "Qwen 3.8 27B (Cerebras)"),
]


def main() -> None:
    status, session = call("/api/auth/desktop-session", {})
    token = session["token"]
    status, models = call("/api/models", token=token, method="GET")
    by_id = {m["id"]: m for m in models}
    existing = {(m["platform"], m["modelId"]) for m in models}

    print("== disable dead free rows ==")
    for model_id, platform, model_key, why in DISABLE:
        row = by_id.get(model_id)
        if not row:
            print(f"  #{model_id} absent - skipped")
            continue
        if row["modelId"] != model_key:
            print(f"  #{model_id} is {row['modelId']!r}, expected {model_key!r} - skipped")
            continue
        if not row.get("enabled"):
            print(f"  #{model_id} {model_key} already disabled")
            continue
        st, payload = call(f"/api/models/{model_id}", {"enabled": False}, token=token, method="PATCH")
        print(f"  #{model_id} {model_key}: HTTP {st} -> {str(payload)[:120]}  ({why})")

    print("== register cerebras models (disabled: account is billing-gated) ==")
    for platform, model_key, display in CREATE:
        if (platform, model_key) in existing:
            match = next(m for m in models if m["platform"] == platform and m["modelId"] == model_key)
            print(f"  {model_key} already present as #{match['id']}")
            continue
        st, payload = call("/api/models",
                           {"platform": platform, "modelId": model_key, "displayName": display},
                           token=token)
        print(f"  create {model_key}: HTTP {st} -> {str(payload)[:200]}")
        if st in (200, 201) and isinstance(payload, dict):
            new_id = (payload.get("model") or payload).get("id") if isinstance(payload.get("model") or payload, dict) else None
            if new_id:
                st2, p2 = call(f"/api/models/{new_id}", {"enabled": False}, token=token, method="PATCH")
                print(f"    disable #{new_id}: HTTP {st2} -> {str(p2)[:120]}")

    print("== verify ==")
    st, models = call("/api/models", token=token, method="GET")
    for row in models:
        if row["platform"] == "cerebras" or row["id"] in {i for i, *_ in DISABLE}:
            print(f"  #{row['id']:5} {row['platform']:9} {row['modelId']:38} enabled={row.get('enabled')}")


if __name__ == "__main__":
    main()
