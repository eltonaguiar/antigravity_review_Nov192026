#!/usr/bin/env python3
"""Refresh the stale orcarouter/speka catalogue rows and validate the missing Kilo free model.

Phase `discover` (default): read-only. For orcarouter/41, speka/90 and kilo/6 it
reveals the stored key through the local router, reads the provider's live
`/models`, and prints the catalogue rows next to the live ids so the refresh is
decided from data rather than guesswork.

Phase `apply`: performs only the edits listed in PLAN, through POST/PATCH
/api/models (nothing deleted, everything reversible with enabled=true).

Keys are held in memory only and scrubbed from all output.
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
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-)[A-Za-z0-9_\-]{8,}")

PROVIDERS = [
    {"key_id": 41, "platform": "orcarouter", "base_url": "https://api.orcarouter.ai/v1"},
    {"key_id": 90, "platform": "speka", "base_url": "https://speka.me/v1"},
    {"key_id": 6, "platform": "kilo", "base_url": "https://api.kilo.ai/api/gateway/v1"},
]

# Filled in from the discover pass before apply is run.
PLAN = {
    "disable": [],   # (model_row_id, platform, model_id, reason)
    "create": [],    # (platform, model_id, display_name)
    "enable": [],    # (model_row_id, platform, model_id, reason)
}


def scrub(text) -> str:
    return KEYLIKE.sub("[redacted]", str(text or ""))[:400]


def api(path: str, body=None, token=None, method="POST"):
    req = urllib.request.Request(
        ROUTER + path,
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
            return e.code, {"raw": scrub(raw)}


def reveal(key_id: int, token: str) -> str | None:
    st, payload = api(f"/api/keys/{key_id}/reveal", {}, token=token)
    if st != 200:
        return None
    for f in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(f), str) and payload[f]:
            return payload[f]
    return None


def get_models(base: str, key: str):
    req = urllib.request.Request(base.rstrip("/") + "/models",
                                 headers={"Authorization": f"Bearer {key}", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def chat(base: str, key: str, model: str):
    body = {"model": model, "messages": [{"role": "user", "content": "Reply with OK"}],
            "max_tokens": 16, "stream": False}
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json",
                                          "Accept": "application/json", "User-Agent": UA})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            payload = json.loads(r.read().decode("utf-8", "replace") or "{}")
            ok = isinstance(payload.get("choices"), list) and bool(payload["choices"])
            return {"http": r.status, "served": ok,
                    "latency_ms": int((time.monotonic() - started) * 1000),
                    "error": None if ok else scrub(json.dumps(payload)[:300])}
    except urllib.error.HTTPError as e:
        return {"http": e.code, "served": False, "latency_ms": None,
                "error": scrub(e.read().decode("utf-8", "replace")[:300])}
    except Exception as e:  # noqa: BLE001
        return {"http": None, "served": False, "latency_ms": None,
                "error": scrub(f"{type(e).__name__}: {e}")}


def ids_of(raw: str) -> list[str]:
    try:
        data = json.loads(raw).get("data", [])
    except json.JSONDecodeError:
        return []
    return [m["id"] for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)]


def discover() -> dict:
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    st, rows = api("/api/models", token=token, method="GET")
    out = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "providers": []}

    for prov in PROVIDERS:
        key = reveal(prov["key_id"], token)
        rec = {"key_id": prov["key_id"], "platform": prov["platform"], "base_url": prov["base_url"]}
        cat = [{"id": r["id"], "modelId": r["modelId"], "enabled": r.get("enabled")}
               for r in rows if r["platform"] == prov["platform"]
               or (prov["platform"] == "kilo" and r["platform"] == "kilo")]
        rec["catalogue"] = cat
        if not key:
            rec["error"] = "reveal failed"
            out["providers"].append(rec)
            continue
        st, raw = get_models(prov["base_url"], key)
        key = ""
        live = ids_of(raw)
        rec["models_http"] = st
        rec["live_count"] = len(live)
        live_set = set(live)
        rec["stale_rows"] = [c for c in cat if c["modelId"] not in live_set]
        rec["live_not_in_catalogue"] = [m for m in live if m not in {c["modelId"] for c in cat}]
        rec["live_free"] = sorted(m for m in live
                                  if m.lower().endswith(":free") or "/free" in m.lower())
        out["providers"].append(rec)
        print(f"[{prov['platform']}/{prov['key_id']}] HTTP {st} live={len(live)} "
              f"cat={len(cat)} stale={len(rec['stale_rows'])} missing={len(rec['live_not_in_catalogue'])}",
              flush=True)
        print("  catalogue:", json.dumps(cat), flush=True)
        print("  stale:", json.dumps(rec["stale_rows"]), flush=True)
        print("  live not in catalogue (first 30):", json.dumps(rec["live_not_in_catalogue"][:30]), flush=True)
        print("  live free:", json.dumps(rec["live_free"]), flush=True)
    return out


def apply() -> None:
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    st, rows = api("/api/models", token=token, method="GET")
    by_id = {r["id"]: r for r in rows}
    existing = {(r["platform"], r["modelId"]) for r in rows}

    print("== disable stale rows ==")
    for row_id, platform, model_id, why in PLAN["disable"]:
        row = by_id.get(row_id)
        if not row or row["modelId"] != model_id:
            print(f"  #{row_id} absent/changed - skipped")
            continue
        if not row.get("enabled"):
            print(f"  #{row_id} {model_id} already disabled  ({why})")
            continue
        st, payload = api(f"/api/models/{row_id}", {"enabled": False}, token=token, method="PATCH")
        print(f"  #{row_id} {model_id}: HTTP {st}  ({why})")

    print("== create missing live rows ==")
    for platform, model_id, display in PLAN["create"]:
        if (platform, model_id) in existing:
            print(f"  {platform}/{model_id} already present - skipped")
            continue
        st, payload = api("/api/models", {"platform": platform, "modelId": model_id,
                                          "displayName": display}, token=token)
        print(f"  create {platform}/{model_id}: HTTP {st} -> {scrub(json.dumps(payload))[:160]}")

    print("== enable verified rows ==")
    for row_id, platform, model_id, why in PLAN["enable"]:
        row = by_id.get(row_id)
        if not row or row["modelId"] != model_id:
            print(f"  #{row_id} absent/changed - skipped")
            continue
        if row.get("enabled"):
            print(f"  #{row_id} {model_id} already enabled")
            continue
        st, payload = api(f"/api/models/{row_id}", {"enabled": True}, token=token, method="PATCH")
        print(f"  #{row_id} {model_id}: HTTP {st}  ({why})")

    print("== verify ==")
    st, rows = api("/api/models", token=token, method="GET")
    wanted = {p["platform"] for p in PROVIDERS}
    for r in rows:
        if r["platform"] in wanted:
            print(f"  #{r['id']:5} {r['platform']:11} {r['modelId']:42} enabled={r.get('enabled')}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json", default="diag/refresh_stale_rows_2026-12-07.json")
    args = ap.parse_args()
    if args.apply:
        apply()
        return 0
    out = discover()
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print("wrote", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
