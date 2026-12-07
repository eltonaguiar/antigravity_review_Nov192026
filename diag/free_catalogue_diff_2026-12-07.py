#!/usr/bin/env python3
"""Diff each provider's live free-model list against the router's catalogue rows.

Providers publish large catalogues (Kilo ~640 KB, Nous ~585 KB), so responses
are read in full rather than truncated - the earlier `count=0` readings were a
reader limit, not an empty listing.

Read-only. The key is revealed through the local router, used for one GET, and
cleared; it is never printed or written.
"""
from __future__ import annotations

import json
import os
import sqlite3
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

PROVIDERS = [
    (6, "kilo", "https://api.kilo.ai/api/gateway/v1"),
    (119, "custom", "https://inference-api.nousresearch.com/v1", "nous"),
    (26, "cerebras", "https://api.cerebras.ai/v1"),
]


def post(path: str, body=None, token=None) -> tuple[int, dict]:
    req = urllib.request.Request(ROUTER + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"raw": e.read(500).decode("utf-8", "replace")}


def reveal(key_id: int, token: str) -> str | None:
    st, payload = post(f"/api/keys/{key_id}/reveal", token=token)
    if st != 200:
        return None
    for f in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(f), str) and payload[f]:
            return payload[f]
    return None


def is_free(model_id: str) -> bool:
    low = model_id.lower()
    return low.endswith(":free") or "/free" in low or low.endswith("-free")


def main() -> None:
    st, session = post("/api/auth/desktop-session")
    token = session["token"]
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    out = []

    for entry in PROVIDERS:
        key_id, platform, base = entry[0], entry[1], entry[2]
        label = entry[3] if len(entry) > 3 else platform
        api_key = reveal(key_id, token)
        row = {"key_id": key_id, "label": label, "base_url": base}
        if not api_key:
            row["error"] = "reveal failed"
            out.append(row)
            continue
        req = urllib.request.Request(base.rstrip("/") + "/models",
                                     headers={"Authorization": f"Bearer {api_key}", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode("utf-8", "replace")
                http = r.status
        except urllib.error.HTTPError as e:
            raw, http = e.read().decode("utf-8", "replace"), e.code
        api_key = ""
        try:
            data = json.loads(raw).get("data", [])
        except json.JSONDecodeError:
            data = []
        live = [m.get("id") for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)]
        live_free = sorted(m for m in live if is_free(m))

        cat = [dict(r) for r in conn.execute(
            "select id, model_id, enabled from models where platform=? and key_id is null", (platform,))]
        if platform == "custom":
            cat = [dict(r) for r in conn.execute(
                "select id, model_id, enabled from models where key_id=?", (key_id,))]
        cat_free = sorted((m for m in cat if is_free(m["model_id"])), key=lambda r: r["model_id"])

        row.update({
            "http": http,
            "live_total": len(live),
            "live_free_count": len(live_free),
            "live_free_sample": live_free[:20],
            "catalogue_rows": len(cat),
            "catalogue_free_rows": [{"id": r["id"], "model_id": r["model_id"], "enabled": r["enabled"]}
                                    for r in cat_free],
            "catalogue_free_missing_live": [r["model_id"] for r in cat_free
                                            if r["model_id"] not in set(live)],
            "live_free_not_in_catalogue": [m for m in live_free
                                           if m not in {r["model_id"] for r in cat}][:20],
        })
        out.append(row)
        print(f"[{label}] HTTP {http} live={len(live)} free={len(live_free)} "
              f"cat_rows={len(cat)} cat_free={len(cat_free)} "
              f"stale={len(row['catalogue_free_missing_live'])}",
              flush=True)

    with open("diag/free_catalogue_diff_2026-12-07.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print("wrote diag/free_catalogue_diff_2026-12-07.json")
    for row in out:
        print(json.dumps(row, indent=1)[:1200])


if __name__ == "__main__":
    main()
