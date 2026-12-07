#!/usr/bin/env python3
"""Fleet-wide free-model name refresh: catalogue free rows vs each provider's live /models.

For every platform holding free-looking catalogue rows, reveal one healthy key,
GET the provider's own `{apiUrl}/models`, and diff:

  stale  = catalogue free id the key can no longer see upstream
  missing = live free id the catalogue does not carry

Provider-direct by design (see ledger §3f): a router 200 proves routing, not that
this key serves this id. Custom rows are scanned per key endpoint, because custom
keys pool by base URL rather than by platform.

Read-only. Keys stay in memory; output is scrubbed.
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
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

ROUTER = "http://127.0.0.1:31415"
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")
TIMEOUT = 45


def scrub(text) -> str:
    return KEYLIKE.sub("[redacted]", str(text or ""))[:300]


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


def freeish(model_id: str) -> bool:
    low = (model_id or "").lower()
    return low.endswith(":free") or "/free" in low or low.endswith("-free") or "free" in low.split("/")[0]


def fetch_models(api_url: str, key: str) -> dict:
    url = api_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}",
                                               "Accept": "application/json", "User-Agent": UA})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body, status = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        body, status = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"http": None, "ids": [], "error": scrub(f"{type(e).__name__}: {e}"),
                "wall_ms": int((time.monotonic() - started) * 1000)}
    ids = []
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        for field in ("data", "models", "result"):
            if isinstance(payload.get(field), list):
                for item in payload[field]:
                    if isinstance(item, dict) and isinstance(item.get("id"), str):
                        ids.append(item["id"])
                    elif isinstance(item, str):
                        ids.append(item)
                break
    elif isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                ids.append(item["id"])
            elif isinstance(item, str):
                ids.append(item)
    out = {"http": status, "ids": ids, "count": len(ids),
           "wall_ms": int((time.monotonic() - started) * 1000)}
    if status != 200:
        detail = body
        try:
            parsed = json.loads(body)
            for f in ("error", "message", "detail"):
                node = parsed.get(f) if isinstance(parsed, dict) else None
                if isinstance(node, str):
                    detail = node
                elif isinstance(node, dict) and isinstance(node.get("message"), str):
                    detail = node["message"]
        except json.JSONDecodeError:
            pass
        out["error"] = scrub(detail)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="diag/fleet_free_row_refresh_2026-12-07.json")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()

    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    st, keys = api("/api/keys", token=token, method="GET")
    st, models = api("/api/models", token=token, method="GET")
    key_by_id = {k["id"]: k for k in keys}

    # group catalogue free rows by the endpoint that can actually list them
    groups = defaultdict(list)
    no_key = []
    for m in models:
        if not freeish(m["modelId"]):
            continue
        if m["platform"] == "custom":
            kid = m.get("keyId") or m.get("key_id")
            if kid and kid in key_by_id:
                groups[(m["platform"], kid)].append(m)
            else:
                no_key.append(m["id"])
        else:
            plat = m["platform"]
            cands = [k for k in keys if k["platform"] == plat and k.get("enabled") != 0]
            if not cands:
                no_key.append(m["id"])
                continue
            cands.sort(key=lambda k: (k.get("status") != "healthy", k["id"]))
            groups[(plat, cands[0]["id"])].append(m)

    def scan(item):
        (platform, key_id), rows = item
        keyinfo = key_by_id[key_id]
        api_url = keyinfo.get("apiUrl") or keyinfo.get("baseUrl") or ""
        rec = {"platform": platform, "key_id": key_id, "api_url": api_url,
               "enabled_keys_on_platform": sum(1 for k in keys if k["platform"] == platform
                                               and k.get("enabled") != 0),
               "catalogue_free_rows": [{"id": r["id"], "modelId": r["modelId"],
                                        "enabled": r.get("enabled")} for r in rows]}
        key = reveal(key_id, token)
        if not key:
            rec["error"] = "reveal failed"
            return rec
        live = fetch_models(api_url, key)
        key = ""
        rec.update({"http": live.get("http"), "live_count": live.get("count"),
                    "wall_ms": live.get("wall_ms")})
        if live.get("error"):
            rec["error"] = live["error"]
        ids = live["ids"]
        idset = set(ids)
        rec["stale_rows"] = [r for r in rec["catalogue_free_rows"] if r["modelId"] not in idset]
        cat_ids = {r["modelId"] for r in rows}
        rec["missing_live_free"] = sorted({i for i in ids if freeish(i)} - cat_ids)[:25]
        return rec

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(scan, item): item for item in groups.items()}
        for fut in as_completed(futs):
            rec = fut.result()
            results.append(rec)
            print(f"[{rec['platform']}/{rec['key_id']}] HTTP {rec.get('http')} "
                  f"live={rec.get('live_count')} cat={len(rec['catalogue_free_rows'])} "
                  f"stale={len(rec.get('stale_rows', []))} "
                  f"missing={len(rec.get('missing_live_free', []))} "
                  f"{rec.get('error', '')}", flush=True)

    results.sort(key=lambda r: (r["platform"], r["key_id"]))
    payload = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "router": ROUTER, "endpoints": len(results),
               "rows_without_key": len(no_key), "results": results}
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    total_stale = sum(len(r.get("stale_rows", [])) for r in results)
    print(f"endpoints={len(results)} stale_total={total_stale} rows_without_key={len(no_key)}")
    print("wrote", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
