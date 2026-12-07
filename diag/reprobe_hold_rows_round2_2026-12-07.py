#!/usr/bin/env python3
"""Round-2 re-probe of the 16 rows still on HOLD after reprobe_hold_rows_2026-12-07.

Round 1 ran at 11:33Z with a 3 s gap: 1 KEEP, 1 DISABLE, 16 HOLD (11x429, 2x401,
1x503, 1xtimeout, 1x402-ish custom/132 balance, 1x403 consent). This run gives the
limits a longer cool-down and one retry per row:

  200 + choices            -> KEEP    (leave enabled)
  404 / invalid-model 400  -> DISABLE (real dead id, PATCH enabled=false)
  everything else          -> HOLD    (still inconclusive, no change)

Spacing 10 s; a 429/5xx/timeout is retried once after 25 s before it counts.
Provider-direct only: a router 200 says nothing about whether this key serves it.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")
SRC = "diag/reprobe_hold_rows_2026-12-07.json"
OUT = "diag/reprobe_hold_rows_round2_2026-12-07.json"
SPACING = 10.0
RETRY_AFTER = 25.0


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
                return "KEEP", "serves; listing still incomplete"
        except (json.JSONDecodeError, AttributeError):
            pass
        return "HOLD", "200 without choices"
    text = (body or "").lower()
    if http == 404:
        return "DISABLE", "404"
    if http == 400 and any(k in text for k in (
            "invalid model", "model not found", "no such model", "not supported",
            "unknown model", "does not exist", "no longer free", "model unavailable",
            "unavailable for free")):
        return "DISABLE", "invalid-model 400"
    return "HOLD", "inconclusive"


def probe(api_url, key, model_id, timeout=30):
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
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, http = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, http = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"http": None, "body": f"{type(e).__name__}: {e}",
                "wall_ms": int((time.monotonic() - started) * 1000)}
    return {"http": http, "body": raw, "wall_ms": int((time.monotonic() - started) * 1000)}


def transient(http):
    return http is None or http == 429 or (http is not None and 500 <= http < 600)


def main():
    st, session = api("/api/auth/desktop-session", {})
    if st != 200:
        print("session failed", st)
        return 1
    token = session["token"]

    src = json.load(open(SRC, encoding="utf-8"))
    held = [r for r in src["results"] if r["verdict"] == "HOLD"]

    st, models = api("/api/models", token=token, method="GET")
    st, keys = api("/api/keys", token=token, method="GET")
    api_url = {k["id"]: (k.get("apiUrl") or k.get("baseUrl") or "") for k in keys}
    row_of = {(m["platform"], m["modelId"]): m for m in models}

    def save(partial=True):
        interim = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "source": SRC, "held_in": len(held), "partial": partial,
                   "verdicts": {v: sum(1 for r in results if r["verdict"] == v)
                                for v in ("KEEP", "DISABLE", "HOLD", "SKIP")},
                   "results": results}
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(interim, fh, indent=1, ensure_ascii=False)

    key_cache = {}
    results = []
    for i, rec in enumerate(held, 1):
        kid, plat, mid = rec["key_id"], rec["platform"], rec["modelId"]
        row = row_of.get((plat, mid))
        if not row:
            results.append({"platform": plat, "key_id": kid, "modelId": mid,
                            "row_id": None, "verdict": "SKIP",
                            "error": "no catalogue row found"})
            print("  SKIP %s/%s %s (no row)" % (plat, kid, mid), flush=True)
            save()
            continue
        if kid not in key_cache:
            key_cache[kid] = reveal(kid, token)
        key = key_cache[kid]
        if not key:
            results.append({"platform": plat, "key_id": kid, "modelId": mid,
                            "row_id": row["id"], "verdict": "SKIP",
                            "error": "reveal failed"})
            print("  SKIP %s/%s %s (reveal failed)" % (plat, kid, mid), flush=True)
            save()
            continue

        attempts = []
        r = probe(api_url.get(kid) or "", key, mid)
        attempts.append({"http": r["http"], "latency_ms": r["wall_ms"],
                         "error": None if r["http"] == 200 else scrub(r["body"])})
        if transient(r["http"]):
            print("    retry in %ds after HTTP %s" % (RETRY_AFTER, r["http"]), flush=True)
            time.sleep(RETRY_AFTER)
            r = probe(api_url.get(kid) or "", key, mid)
            attempts.append({"http": r["http"], "latency_ms": r["wall_ms"],
                             "error": None if r["http"] == 200 else scrub(r["body"])})

        verdict, why = classify(r["http"], r["body"])
        results.append({"platform": plat, "key_id": kid, "modelId": mid,
                        "row_id": row["id"], "row_enabled": row.get("enabled"),
                        "http": r["http"], "verdict": verdict, "why": why,
                        "attempts": attempts,
                        "error": None if verdict == "KEEP" else scrub(r["body"]),
                        "latency_ms": r["wall_ms"]})
        print("  [%2d/%2d] %-9s/%-4s %-52s HTTP %-4s -> %s (%s)" %
              (i, len(held), plat, kid, mid[:52], r["http"], verdict, why), flush=True)
        save()
        if i < len(held):
            time.sleep(SPACING)
    for k in key_cache:
        key_cache[k] = ""

    disabled = []
    for rec in results:
        if rec["verdict"] != "DISABLE":
            continue
        st, _ = api(f"/api/models/{rec['row_id']}", {"enabled": False}, token, method="PATCH")
        rec["disable_http"] = st
        disabled.append({"row_id": rec["row_id"], "modelId": rec["modelId"], "http": st})
        print("  disabled row %s -> HTTP %s" % (rec["row_id"], st), flush=True)

    st, models_after = api("/api/models", token=token, method="GET")
    after = {m["id"]: m.get("enabled") for m in models_after}
    for rec in results:
        if "disable_http" in rec:
            rec["enabled_after"] = after.get(rec["row_id"])

    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": SRC, "held_in": len(held), "partial": False,
           "spacing_s": SPACING, "retry_after_s": RETRY_AFTER,
           "verdicts": {v: sum(1 for r in results if r["verdict"] == v)
                        for v in ("KEEP", "DISABLE", "HOLD", "SKIP")},
           "disabled": disabled, "results": results,
           "undo": "PATCH /api/models/<row_id> {\"enabled\": true} for each disabled row"}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps(out["verdicts"]))
    print("wrote", OUT, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
