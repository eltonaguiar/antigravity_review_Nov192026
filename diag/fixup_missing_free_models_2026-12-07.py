#!/usr/bin/env python3
"""Fix-up for the round-8 missing-model pass.

1. key 29: disable again AND turn off autoHealthCheck. The 11:36:56 health check
   re-enabled it after the first PATCH and stamped verification_basis=inference_verified,
   although /key and all 8 rows answer 401. Without autoHealthCheck the disable persists.
2. Remove the throwaway create-test row 6556 (disable).
3. Disable row 6555 (~recursive/flint-latest:free): openrouter has no enabled key,
   so the row cannot route. It stays in the catalogue, one toggle from use.
4. Create the 7 custom rows that served but whose POST lacked keyId, with keyId set.

All changes reversible with PATCH {enabled:true}.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
OUT = "diag/add_missing_free_models_fixups_2026-12-07.json"

CUSTOM_SERVED = [
    ("OpenRouterFree:openrouter/free", 111, "OpenRouter Free (custom relay)"),
    ("deepseek-v4-flash-0731-cheap:free", 150, "DeepSeek V4 Flash 0731 Cheap (free)"),
    ("deepseek-v4.1-flash-1017:free", 150, "DeepSeek V4.1 Flash 1017 (free)"),
    ("srv_mrdypihj16e8b1776409:community/scriptsnsenses-sys/minimax-m3.1-flash-free", 111,
     "MiniMax M3.1 Flash (free, custom relay)"),
    ("srv_mrgynwuz08a167112109:glm-4.6v-flash:free", 111, "GLM 4.6V Flash (free)"),
    ("srv_mrgynwuz08a167112109:glm-4.7-flash:free", 111, "GLM 4.7 Flash (free)"),
    ("srv_mrgynwuz08a167112109:laguna-xs-2.1:free", 111, "Laguna XS 2.1 (free)"),
]


def api(path, body=None, token=None, method=None):
    req = urllib.request.Request(
        ROUTER + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": raw[:300]}
    except Exception as e:  # noqa: BLE001
        return None, {"raw": f"{type(e).__name__}: {e}"}


def main():
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    log = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "steps": []}

    st, payload = api("/api/keys/29", {"enabled": False, "autoHealthCheck": False},
                      token, method="PATCH")
    log["steps"].append({"step": "key29_disable", "http": st,
                         "response": payload if isinstance(payload, dict) else str(payload)})
    print("PATCH key 29 enabled=false, autoHealthCheck=false ->", st)

    for row_id, why in ((6556, "create-test row"), (6555, "openrouter row with no enabled key")):
        st, payload = api(f"/api/models/{row_id}", {"enabled": False}, token, method="PATCH")
        log["steps"].append({"step": "disable_row", "row_id": row_id, "why": why,
                             "http": st})
        print("PATCH model %s enabled=false -> %s" % (row_id, st))

    created = []
    for model_id, key_id, display in CUSTOM_SERVED:
        st, payload = api("/api/models", {"platform": "custom", "modelId": model_id,
                                          "displayName": display, "keyId": key_id}, token)
        rid = payload.get("id") if isinstance(payload, dict) else None
        created.append({"modelId": model_id, "key_id": key_id, "displayName": display,
                        "create_http": st, "row_id": rid})
        print("POST custom %-58s key %s -> HTTP %s id=%s" % (model_id[:58], key_id, st, rid))

    st, keys = api("/api/keys", token=token, method="GET")
    k29 = next(k for k in keys if k["id"] == 29)
    st, models = api("/api/models", token=token, method="GET")
    by_id = {m["id"]: m for m in models}
    log["key29_after"] = {f: k29.get(f) for f in ("id", "status", "enabled", "autoHealthCheck",
                                                 "lastCheckedAt", "verificationBasis")}
    log["created"] = [{**c, "state": (
        {"modelId": by_id[c["row_id"]]["modelId"], "enabled": by_id[c["row_id"]].get("enabled"),
         "keyId": by_id[c["row_id"]].get("keyId")} if c["row_id"] in by_id else None)}
        for c in created]
    log["row_after"] = {str(r): ({"modelId": by_id[r]["modelId"],
                                  "enabled": by_id[r].get("enabled")} if r in by_id else None)
                        for r in (6555, 6556)}

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(log, fh, indent=1, ensure_ascii=False)
    print(json.dumps({"key29_enabled": log["key29_after"].get("enabled"),
                      "key29_auto": log["key29_after"].get("autoHealthCheck"),
                      "created_201": sum(1 for c in log["created"] if c["create_http"] == 201),
                      "created_enabled": sum(1 for c in log["created"]
                                             if (c.get("state") or {}).get("enabled"))}))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
