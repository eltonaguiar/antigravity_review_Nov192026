#!/usr/bin/env python3
"""Probe live free ids the fleet cannot route at all, and add the ones that serve.

Source: diag/fleet_free_row_refresh_2026-12-07.json -> missing_live_free per endpoint.
Candidate = free id absent from /api/models fleet-wide, not obviously non-chat
(image/sd, embedding, tts, ocr, search, translate-only), deduped by id.

Each candidate is tried on the platforms that list it, provider-direct, one plain
16-token chat. The first platform that returns 200 + choices gets one row,
created enabled. Nothing is added on a listing alone, and a failed probe adds nothing.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROUTER = "http://127.0.0.1:31415"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")
SRC = "diag/fleet_free_row_refresh_2026-12-07.json"
OUT = "diag/add_missing_free_models_2026-12-07.json"

NON_CHAT = ("embed", "tts", "-ocr", "ocr-", "/ocr", "image", "search", "whisper",
            "transcribe", "rerank", "moderation", "vision-ocr", "stable-diffusion",
            "sdxl", "flux", "dall-e", "seedream", "kling", "veo", "sora")
NON_CHAT_WORDS = ("absolutereality", "albedobase", "amponyxl", "anything-v5",
                  "cyberrealistic", "dreamshaper", "flat-2d-animerge", "fustercluck",
                  "pony", "anime")


def scrub(text, n=240):
    return KEYLIKE.sub("[redacted]", str(text or ""))[:n]


def api(path, body=None, token=None, method=None):
    req = urllib.request.Request(
        ROUTER + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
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


def chat(api_url, key, model_id):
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
        with urllib.request.urlopen(req, timeout=60) as r:
            raw, http = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, http = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001
        return {"http": None, "ok": False,
                "error": scrub(f"{type(e).__name__}: {e}"),
                "wall_ms": int((time.monotonic() - started) * 1000)}
    ok = False
    if http == 200:
        try:
            p = json.loads(raw)
            ok = isinstance(p.get("choices"), list) and bool(p["choices"])
        except json.JSONDecodeError:
            pass
    return {"http": http, "ok": ok,
            "error": None if ok else scrub(raw),
            "wall_ms": int((time.monotonic() - started) * 1000)}


def non_chat(mid):
    low = (mid or "").lower()
    if any(t in low for t in NON_CHAT):
        return True
    return any(w in low for w in NON_CHAT_WORDS)


def display_name(mid):
    name = mid.split(":")[0]
    name = re.sub(r"^(free/|openrouter/)", "", name)
    name = re.sub(r"srv_[a-z0-9]+:", "", name)
    name = re.sub(r"[-_:]+", " ", name).strip()
    return (name[:60] + " (free)") if "free" not in name.lower() else name[:68]


def main():
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    st, models = api("/api/models", token=token, method="GET")
    st, keys = api("/api/keys", token=token, method="GET")
    have = {m["modelId"] for m in models}
    key_by_id = {k["id"]: k for k in keys if k.get("enabled") != 0}
    api_url = {k["id"]: (k.get("apiUrl") or k.get("baseUrl") or "") for k in keys}

    enabled_platforms = {k["platform"] for k in key_by_id.values()}
    scan = json.load(open(SRC, encoding="utf-8"))
    candidates = {}
    skipped_non_chat = 0
    skipped_no_key = 0
    for rec in scan["results"]:
        kid = rec["key_id"]
        if kid not in key_by_id or rec["platform"] not in enabled_platforms:
            skipped_no_key += 1
            continue
        for mid in rec.get("missing_live_free") or []:
            if mid in have:
                continue
            if non_chat(mid):
                skipped_non_chat += 1
                continue
            candidates.setdefault(mid, [])
            if (rec["platform"], kid) not in candidates[mid]:
                candidates[mid].append((rec["platform"], kid))

    print("candidates=%d (skipped non-chat by name=%d)" % (len(candidates), skipped_non_chat))
    for mid in sorted(candidates):
        print("  %-64s %s" % (mid, candidates[mid]))

    key_cache = {}

    def task(item):
        mid, endpoints = item
        trail = []
        for plat, kid in endpoints:
            if kid not in key_cache:
                key_cache[kid] = reveal(kid, token)
            key = key_cache[kid]
            if not key:
                trail.append({"platform": plat, "key_id": kid, "http": None,
                              "error": "reveal failed"})
                continue
            r = chat(api_url.get(kid) or "", key, mid)
            trail.append({"platform": plat, "key_id": kid, **r})
            if r["ok"]:
                return {"modelId": mid, "platform": plat, "key_id": kid,
                        "ok": True, "trail": trail}
        return {"modelId": mid, "ok": False, "trail": trail}

    prior = {}
    if os.path.exists(OUT):
        try:
            prev = json.load(open(OUT, encoding="utf-8"))
            if prev.get("partial"):
                prior = {r["modelId"]: r for r in prev.get("results", [])}
                print("resuming: %d candidates already probed" % len(prior))
        except Exception:  # noqa: BLE001
            prior = {}

    results = []
    todo = [it for it in candidates.items() if it[0] not in prior]
    results.extend(prior.values())
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(task, it) for it in todo]
        for fut in as_completed(futs):
            r = fut.result()
            results.append(r)
            with open(OUT, "w", encoding="utf-8") as fh:
                json.dump({"partial": True, "results": results}, fh, indent=1,
                          ensure_ascii=False)
            if r["ok"]:
                print("  SERVE %-58s on %s" % (r["modelId"][:58], r["platform"]), flush=True)
            else:
                last = r["trail"][-1] if r["trail"] else {}
                print("  ---- %-58s HTTP %s" % (r["modelId"][:58], last.get("http")),
                      flush=True)
    for k in key_cache:
        key_cache[k] = ""

    added, failed = [], []
    for r in sorted(results, key=lambda x: x["modelId"]):
        if not r["ok"]:
            failed.append({"modelId": r["modelId"], "trail": r["trail"]})
            continue
        name = display_name(r["modelId"])
        st, payload = api("/api/models", {"platform": r["platform"],
                                          "modelId": r["modelId"],
                                          "displayName": name}, token)
        rid = payload.get("id") if isinstance(payload, dict) else None
        added.append({"modelId": r["modelId"], "platform": r["platform"],
                      "key_id": r["key_id"], "displayName": name,
                      "create_http": st, "row_id": rid,
                      "trail": r["trail"]})
        print("  ADD %-56s %s -> HTTP %s id=%s" % (r["modelId"][:56], r["platform"], st, rid))

    st, models_after = api("/api/models", token=token, method="GET")
    state = {m["id"]: {"modelId": m["modelId"], "enabled": m.get("enabled"),
                       "platform": m["platform"]} for m in models_after}
    for a in added:
        a["state"] = state.get(a["row_id"])

    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": SRC, "candidates": len(candidates),
           "skipped_non_chat": skipped_non_chat,
           "skipped_no_key": skipped_no_key,
           "added": added, "added_count": len(added), "failed": failed,
           "undo": "PATCH /api/models/<row_id> {\"enabled\": false} for each added row"}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({"candidates": len(candidates), "served": len(added),
                      "added": sum(1 for a in added if a["create_http"] == 201),
                      "failed": len(failed)}))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
