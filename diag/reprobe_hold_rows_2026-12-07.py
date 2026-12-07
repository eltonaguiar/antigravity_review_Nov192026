#!/usr/bin/env python3
"""Re-probe the 18 HOLD rows from verify_stale_free_rows_2026-12-07.json.

HOLD meant 401/402/403/429/5xx at 11:15Z, not a bad model name. Re-run each on its
own endpoint now that the limits have had time to clear:

  200 + choices            -> KEEP    (listing is incomplete; leave it)
  404 / invalid-model 400  -> DISABLE (id really gone)
  everything else          -> HOLD    (still inconclusive, no change)

Sequential with a 3 s gap, so the probe is not itself the reason for a 429.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")
SRC = "diag/verify_stale_free_rows_2026-12-07.json"
OUT = "diag/reprobe_hold_rows_2026-12-07.json"
SPACING = 3.0


def scrub(text, n=260):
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


def classify(http, body):
    if http == 200:
        try:
            p = json.loads(body)
            if isinstance(p.get("choices"), list) and p["choices"]:
                return "KEEP", "listing incomplete; row serves"
        except (json.JSONDecodeError, AttributeError):
            pass
        return "HOLD", "200 without choices"
    text = (body or "").lower()
    if http == 404:
        return "DISABLE", "404"
    if http == 400 and any(k in text for k in (
            "invalid model", "model not found", "no such model", "not supported",
            "unknown model", "does not exist", "no longer free", "model unavailable")):
        return "DISABLE", "invalid-model 400"
    return "HOLD", "inconclusive"


def probe(api_url, key, model_id):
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
        with urllib.request.urlopen(req, timeout=45) as r:
            raw, http = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, http = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"http": None, "body": f"{type(e).__name__}: {e}",
                "wall_ms": int((time.monotonic() - started) * 1000)}
    return {"http": http, "body": raw, "wall_ms": int((time.monotonic() - started) * 1000)}


def main():
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    src = json.load(open(SRC, encoding="utf-8"))
    held = [r for r in src["results"] if r["verdict"] == "HOLD"]

    st, models = api("/api/models", token=token, method="GET")
    st, keys = api("/api/keys", token=token, method="GET")
    api_url = {k["id"]: (k.get("apiUrl") or k.get("baseUrl") or "") for k in keys}
    row_of = {}
    for m in models:
        row_of[(m["platform"], m["modelId"])] = m

    def save():
        interim = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "source": SRC, "held_in": len(held), "partial": True,
                   "verdicts": {v: sum(1 for r in results if r["verdict"] == v)
                                for v in ("KEEP", "DISABLE", "HOLD", "SKIP")},
                   "results": results}
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(interim, fh, indent=1, ensure_ascii=False)

    prior = {}
    if os.path.exists(OUT):
        try:
            prev = json.load(open(OUT, encoding="utf-8"))
            if prev.get("partial"):
                prior = {(r.get("platform"), r.get("modelId")): r
                         for r in prev.get("results", []) if r.get("verdict")}
                print("resuming: %d rows already probed" % len(prior))
        except Exception:  # noqa: BLE001
            prior = {}

    key_cache = {}
    results = []
    for rec in held:
        kid, plat, mid = rec["key_id"], rec["platform"], rec["modelId"]
        if (plat, mid) in prior:
            results.append(prior[(plat, mid)])
            continue
        row = row_of.get((plat, mid))
        if not row:
            results.append({"platform": plat, "key_id": kid, "modelId": mid,
                            "row_id": None, "verdict": "SKIP",
                            "error": "no catalogue row found"})
            print("  SKIP %s/%s %s (no row)" % (plat, kid, mid))
            continue
        if kid not in key_cache:
            key_cache[kid] = reveal(kid, token)
        key = key_cache[kid]
        if not key:
            results.append({"platform": plat, "key_id": kid, "modelId": mid,
                            "row_id": row["id"], "verdict": "SKIP",
                            "error": "reveal failed"})
            continue
        r = probe(api_url.get(kid) or "", key, mid)
        verdict, why = classify(r["http"], r["body"])
        results.append({"platform": plat, "key_id": kid, "modelId": mid,
                        "row_id": row["id"], "row_enabled": row.get("enabled"),
                        "http": r["http"], "verdict": verdict, "why": why,
                        "error": None if verdict == "KEEP" else scrub(r["body"]),
                        "latency_ms": r["wall_ms"]})
        print("  %-9s/%-4s %-56s HTTP %-4s -> %s (%s)" %
              (plat, kid, mid[:56], r["http"], verdict, why), flush=True)
        save()
        time.sleep(SPACING)
    for k in key_cache:
        key_cache[k] = ""

    disabled = []
    for rec in results:
        if rec["verdict"] != "DISABLE":
            continue
        st, payload = api(f"/api/models/{rec['row_id']}",
                          {"enabled": False}, token, method="PATCH")
        rec["disable_http"] = st
        disabled.append({"row_id": rec["row_id"], "http": st})
        print("  disabled row %s -> HTTP %s" % (rec["row_id"], st))

    st, models_after = api("/api/models", token=token, method="GET")
    after = {m["id"]: m.get("enabled") for m in models_after}
    for rec in results:
        if "disable_http" in rec:
            rec["enabled_after"] = after.get(rec["row_id"])

    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": SRC, "held_in": len(held),
           "verdicts": {v: sum(1 for r in results if r["verdict"] == v)
                        for v in ("KEEP", "DISABLE", "HOLD", "SKIP")},
           "disabled": disabled, "results": results,
           "undo": "PATCH /api/models/<row_id> {\"enabled\": true} for each disabled row"}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps(out["verdicts"]))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
