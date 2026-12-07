#!/usr/bin/env python3
"""Key 29 was replaced at 11:32:36Z (commit 223fb09) after this round probed the old dead key.

Re-enable the credential and re-verify every enabled openrouter free row provider-direct
with the NEW key, plus one routed smoke through the router.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
OUT = "diag/openrouter29_replacement_verify_2026-12-07.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")


def scrub(t, n=240):
    return KEYLIKE.sub("[redacted]", str(t or ""))[:n]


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
        return None, {"raw": f"{type(e).__name__}: {e}"}


def reveal(kid, token):
    st, p = api(f"/api/keys/{kid}/reveal", {}, token)
    return next((p.get(f) for f in ("key", "apiKey", "value", "plaintext") if p.get(f)), None)


def chat(api_url, key, model_id):
    body = json.dumps({"model": model_id,
                       "messages": [{"role": "user", "content": "Reply with OK"}],
                       "max_tokens": 16, "stream": False}).encode()
    req = urllib.request.Request(api_url.rstrip("/") + "/chat/completions", data=body,
                                 method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json",
                                          "Accept": "application/json", "User-Agent": UA})
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw, http = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, http = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"http": None, "ok": False, "error": scrub(f"{type(e).__name__}: {e}"),
                "wall_ms": int((time.monotonic() - t) * 1000)}
    ok = False
    if http == 200:
        try:
            p = json.loads(raw)
            ok = isinstance(p.get("choices"), list) and bool(p["choices"])
        except json.JSONDecodeError:
            pass
    return {"http": http, "ok": ok, "error": None if ok else scrub(raw),
            "wall_ms": int((time.monotonic() - t) * 1000)}


def main():
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    before_st, keys = api("/api/keys", token=token, method="GET")
    k29 = next(k for k in keys if k["id"] == 29)

    st, _ = api("/api/keys/29", {"enabled": True}, token, method="PATCH")
    print("PATCH key 29 enabled=true ->", st)

    st, keys = api("/api/keys", token=token, method="GET")
    k29b = next(k for k in keys if k["id"] == 29)
    key = reveal(29, token)
    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "key_before": {f: k29.get(f) for f in ("id", "label", "maskedKey", "status",
                                                  "enabled", "lastCheckedAt")},
           "patch_http": st,
           "key_after": {f: k29b.get(f) for f in ("id", "label", "maskedKey", "status",
                                                  "enabled", "lastCheckedAt",
                                                  "verificationBasis")},
           "rows": []}
    if not key:
        print("reveal failed")
        json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1)
        return 2

    st, models = api("/api/models", token=token, method="GET")
    rows = [m for m in models if m["platform"] == "openrouter"
            and (m["modelId"].lower().endswith(":free") or "/free" in m["modelId"].lower()
                 or m["modelId"].lower().endswith("-free"))
            and m.get("enabled")]
    print("enabled openrouter free rows:", len(rows))
    for m in rows:
        r = chat(k29b.get("apiUrl") or "https://openrouter.ai/api/v1", key, m["modelId"])
        r.update({"row_id": m["id"], "modelId": m["modelId"]})
        out["rows"].append(r)
        print("  row %-5s %-52s HTTP %-4s ok=%s %dms" %
              (m["id"], m["modelId"], r["http"], r["ok"], r["wall_ms"]))
        time.sleep(1.0)
    key = ""

    out["served"] = sum(1 for r in out["rows"] if r["ok"])
    out["probed"] = len(out["rows"])

    # routed smoke through the router, now that the key is enabled
    import os
    import sqlite3
    db = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    uk = con.execute("select value from settings where key='unified_api_key'").fetchone()[0]
    con.close()
    body = json.dumps({"model": "openrouter/free",
                       "messages": [{"role": "user", "content": "Reply with OK"}],
                       "max_tokens": 16, "stream": False}).encode()
    req = urllib.request.Request(ROUTER + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {uk}",
                                          "Content-Type": "application/json"})
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            p = json.loads(r.read().decode("utf-8", "replace"))
            out["routed_smoke"] = {"http": r.status,
                                   "choices": bool(p.get("choices")),
                                   "wall_ms": int((time.monotonic() - t) * 1000)}
    except urllib.error.HTTPError as e:
        out["routed_smoke"] = {"http": e.code, "choices": False,
                               "error": scrub(e.read()), "wall_ms":
                               int((time.monotonic() - t) * 1000)}
    print("routed smoke openrouter/free ->", json.dumps(out["routed_smoke"]))

    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({"enabled_after": out["key_after"].get("enabled"),
                      "served": out["served"], "probed": out["probed"]}))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
