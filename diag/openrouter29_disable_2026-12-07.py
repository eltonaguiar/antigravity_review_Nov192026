#!/usr/bin/env python3
"""Re-verify openrouter/29 provider-direct, then disable the dead credential.

No replacement key exists on this seat, so the key (not the models) is what gets
turned off. Rows stay enabled: the ids are healthy, serve on other platforms, and
re-route automatically when the operator pastes a fresh OpenRouter key.

Steps
  1. GET /api/keys -> key 29 record (status, enabled, lastCheckedAt).
  2. GET {apiUrl}/key with the revealed credential, browser UA.
  3. One 16-token chat on every enabled openrouter free row, provider-direct.
  4. If every credential check is 401/403 -> PATCH /api/keys/29 {enabled:false}.
  5. Re-read the key and the rows, and /v1/models availability for the ids.
  6. Routed smoke on two ids that exist on other platforms.

Read-only on the model catalogue. Key stays in memory; output scrubbed.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
OUT = "diag/openrouter29_reverify_2026-12-07.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")


def scrub(text, n=400):
    return KEYLIKE.sub("[redacted]", str(text or ""))[:n]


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
            return e.code, {"raw": scrub(raw)}
    except Exception as e:  # noqa: BLE001
        return None, {"raw": scrub(f"{type(e).__name__}: {e}")}


def reveal(key_id, token):
    st, payload = api(f"/api/keys/{key_id}/reveal", {}, token)
    if st != 200:
        return None
    for f in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(f), str) and payload[f]:
            return payload[f]
    return None


def http_json(method, url, key=None, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Accept": "application/json",
                                          "User-Agent": UA,
                                          **({"Content-Type": "application/json"} if data else {}),
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, code = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"http": None, "error": scrub(f"{type(e).__name__}: {e}"),
                "wall_ms": int((time.monotonic() - started) * 1000)}
    return {"http": code, "body": raw, "wall_ms": int((time.monotonic() - started) * 1000)}


def freeish(mid):
    low = (mid or "").lower()
    return (low.endswith(":free") or "/free" in low or low.endswith("-free")
            or "free" in low.split("/")[0])


def unified_key():
    con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    try:
        return con.execute("select value from settings where key='unified_api_key'").fetchone()[0]
    finally:
        con.close()


def chat(api_url, key, model_id):
    r = http_json("POST", api_url.rstrip("/") + "/chat/completions", key,
                  {"model": model_id,
                   "messages": [{"role": "user", "content": "Reply with OK"}],
                   "max_tokens": 16, "stream": False})
    ok = False
    if r.get("http") == 200:
        try:
            p = json.loads(r["body"])
            ok = isinstance(p.get("choices"), list) and bool(p["choices"])
        except json.JSONDecodeError:
            ok = False
    out = {"modelId": model_id, "http": r.get("http"), "ok": ok,
           "wall_ms": r.get("wall_ms")}
    if r.get("body"):
        try:
            p = json.loads(r["body"])
            node = p.get("error") if isinstance(p, dict) else None
            if isinstance(node, dict):
                out["error"] = scrub(node.get("message") or node.get("code") or node, 200)
            elif isinstance(node, str):
                out["error"] = scrub(node, 200)
        except json.JSONDecodeError:
            out["error"] = scrub(r["body"], 200)
    if r.get("error"):
        out["error"] = r["error"]
    return out


def main():
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]

    st, keys = api("/api/keys", token=token, method="GET")
    key29 = next(k for k in keys if k["id"] == 29)
    before = {f: key29.get(f) for f in ("id", "platform", "label", "status", "enabled",
                                       "lastCheckedAt", "verificationBasis", "apiUrl")}

    st, models = api("/api/models", token=token, method="GET")
    rows = [m for m in models if m["platform"] == "openrouter" and freeish(m["modelId"])]
    enabled_rows = [m for m in rows if m.get("enabled")]
    print("openrouter free rows: %d, enabled: %d" % (len(rows), len(enabled_rows)))

    credential = reveal(29, token)
    if not credential:
        print("reveal failed; aborting before any change")
        return 2

    key_probe = http_json("GET", "https://openrouter.ai/api/v1/key", credential)
    key_probe_out = {"http": key_probe.get("http"), "wall_ms": key_probe.get("wall_ms")}
    if key_probe.get("body"):
        key_probe_out["error"] = scrub(key_probe["body"], 200)
    print("GET /key -> HTTP %s %s" % (key_probe.get("http"), key_probe_out.get("error", "")))

    chats = []
    for m in enabled_rows:
        c = chat(key29.get("apiUrl") or "https://openrouter.ai/api/v1", credential, m["modelId"])
        c["row_id"] = m["id"]
        c["keyId"] = m.get("keyId")
        chats.append(c)
        print("  row %-5s %-52s HTTP %s ok=%s" % (m["id"], m["modelId"], c["http"], c["ok"]))
    credential = ""

    cred_dead = key_probe.get("http") in (401, 403) and all(c["http"] in (401, 403) for c in chats)
    applied = None
    if cred_dead:
        st, payload = api("/api/keys/29", {"enabled": False}, token, method="PATCH")
        applied = {"patch_http": st, "response": payload if isinstance(payload, (str, int)) else "ok"}
        print("PATCH /api/keys/29 enabled=false -> HTTP %s" % st)
    else:
        print("credential not conclusively dead; leaving the key alone")

    st, keys_after = api("/api/keys", token=token, method="GET")
    key29_after = next(k for k in keys_after if k["id"] == 29)
    after = {f: key29_after.get(f) for f in ("id", "platform", "status", "enabled",
                                            "lastCheckedAt", "verificationBasis")}

    st, models_after = api("/api/models", token=token, method="GET")
    rows_after = [{"id": m["id"], "modelId": m["modelId"], "enabled": m.get("enabled"),
                   "keyId": m.get("keyId")}
                  for m in models_after if m["platform"] == "openrouter" and freeish(m["modelId"])]

    uk = unified_key()
    availability = {}
    st_list, listing = 0, {}
    r = http_json("GET", ROUTER + "/v1/models", uk)
    st_list = r.get("http")
    if st_list == 200:
        try:
            listing = json.loads(r["body"])
        except json.JSONDecodeError:
            listing = {}
    ids = {m["modelId"] for m in rows}
    data = listing.get("data") if isinstance(listing, dict) else None
    if isinstance(data, list):
        for item in data:
            mid = item.get("id") if isinstance(item, dict) else None
            if mid in ids:
                availability[mid] = {"available": item.get("available"),
                                     "providers": item.get("providers") or item.get("platforms")}

    # routed smoke: two ids that should also exist on another platform
    smoke = []
    for want in ("liquid/lfm-3-1.7b:free", "nvidia/nemotron-3.5-lightning:free"):
        route_id = None
        if isinstance(data, list):
            for item in data:
                mid = item.get("id") if isinstance(item, dict) else None
                if mid and want.replace(":", "").replace("/", "") in mid.replace(":", "").replace("/", ""):
                    route_id = mid
                    break
        if not route_id:
            smoke.append({"want": want, "http": None, "error": "not in /v1/models"})
            continue
        r = http_json("POST", ROUTER + "/v1/chat/completions", uk,
                      {"model": route_id,
                       "messages": [{"role": "user", "content": "Reply with OK"}],
                       "max_tokens": 16, "stream": False})
        ok = False
        if r.get("http") == 200:
            try:
                p = json.loads(r["body"])
                ok = isinstance(p.get("choices"), list) and bool(p["choices"])
            except json.JSONDecodeError:
                pass
        smoke.append({"want": want, "routed_id": route_id, "http": r.get("http"),
                      "choices": ok, "wall_ms": r.get("wall_ms"),
                      "error": None if ok else scrub(r.get("body") or r.get("error"), 200)})
        print("  routed smoke %-46s -> HTTP %s choices=%s" % (route_id, r.get("http"), ok))

    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "key_before": before, "key_endpoint": key_probe_out,
           "chats": chats, "credential_dead": cred_dead, "applied": applied,
           "key_after": after, "rows_after": rows_after,
           "v1_models_http": st_list, "availability": availability, "smoke": smoke,
           "undo": "PATCH /api/keys/29 {\"enabled\": true} after pasting a live key"}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({"credential_dead": cred_dead, "key_enabled_after": after.get("enabled"),
                      "chats_ok": sum(1 for c in chats if c["ok"]),
                      "chats_401": sum(1 for c in chats if c["http"] == 401),
                      "smoke_ok": sum(1 for s in smoke if s.get("choices"))}, ensure_ascii=False))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
