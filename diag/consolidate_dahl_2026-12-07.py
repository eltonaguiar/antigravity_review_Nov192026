#!/usr/bin/env python3
"""Consolidate the two Dahl credentials (custom keys 163 and 164) onto one route.

Why a consolidation is needed: the operator's Dahl grant was wired twice on the
same base URL -- key 163 by `integrate_dahl_2026-12-07.py` (owns the three model
rows 6564/6566/6567) and key 164 by hermes' commit 4599791 (no rows at all).
Two live keys on one endpoint is a duplicate credential, not extra capacity:
`custom` keys pool by `base_url`, so both would be dispatched against the same
free pool and the same concurrency cap.

This script decides on evidence, not on creation order:
  1. reveal both stored credentials through the local router and compare them by
     SHA-256 *in memory* -- the plaintext is never printed and never written, only
     a boolean "identical" and the byte length;
  2. count real dispatches per key (the DB's requests table);
  3. probe the keeper provider-direct, one short chat, so the surviving route is
     known to serve right now rather than assumed from a 13:24Z log line;
  4. with --apply, PATCH the redundant key to enabled=false. Nothing is deleted:
     the row stays as a documented, one-toggle-back spare.

Dry run by default. Read-only unless --apply is passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
BASE = "https://inference.dahl.global/v1"
MODEL = "zai-org/GLM-5.3-Flash"
OUT = "diag/dahl_consolidation_2026-12-07.json"
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-)[A-Za-z0-9_\-]{8,}")


def scrub(text) -> str | None:
    if not text:
        return text
    return KEYLIKE.sub("[redacted]", str(text))[:400]


def call(path: str, body=None, token=None, method="POST", timeout=30):
    req = urllib.request.Request(
        ROUTER + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": scrub(raw)}
    except Exception as e:  # noqa: BLE001
        return None, {"error": f"{type(e).__name__}: {e}"}


def reveal(key_id: int, token: str) -> str | None:
    st, payload = call(f"/api/keys/{key_id}/reveal", {}, token, timeout=20)
    if st != 200:
        return None
    for field in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(field), str) and payload[field]:
            return payload[field]
    return None


def chat(key: str, model: str, tries: int = 3):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply with OK"}],
                       "max_tokens": 8, "stream": False}).encode()
    last = None
    for n in range(tries):
        req = urllib.request.Request(BASE + "/chat/completions", data=body, method="POST",
                                     headers={"Authorization": "Bearer " + key,
                                              "Content-Type": "application/json",
                                              "Accept": "application/json"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                r.read(200_000)
                return {"attempt": n + 1, "http": r.status, "served": True,
                        "latency_ms": int((time.monotonic() - t0) * 1000)}
        except urllib.error.HTTPError as e:
            wait = e.headers.get("Retry-After")
            last = {"attempt": n + 1, "http": e.code, "served": False,
                    "latency_ms": int((time.monotonic() - t0) * 1000),
                    "retry_after": wait,
                    "error": scrub(e.read(4_000).decode("utf-8", "replace"))}
            if e.code != 429:
                return last
        except Exception as e:  # noqa: BLE001
            last = {"attempt": n + 1, "http": None, "served": False,
                    "error": f"{type(e).__name__}: {e}"}
        try:
            wait = min(int(last.get("retry_after") or 8), 20)
        except (TypeError, ValueError):
            wait = 8
        time.sleep(max(wait, 3))
    return last


def db_state():
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    c.row_factory = sqlite3.Row
    keys = {}
    for r in c.execute("select id,label,base_url,enabled,status,created_at,verification_basis "
                       "from api_keys where id in (163,164)"):
        d = dict(r)
        d["model_rows"] = [dict(x) for x in c.execute(
            "select id,model_id,enabled from models where key_id=? order by id", (d["id"],))]
        d["requests"] = c.execute("select count(*) from requests where key_id=?", (d["id"],)).fetchone()[0]
        keys[d["id"]] = d
    enabled_rows = c.execute("select count(*) from models m join api_keys k on k.id=m.key_id "
                             "where k.enabled=1").fetchone()[0]
    c.close()
    return keys, enabled_rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="disable the redundant key")
    ap.add_argument("--spare", type=int, default=164, help="key to retire (default 164)")
    ap.add_argument("--keep", type=int, default=163, help="key to keep (default 163)")
    args = ap.parse_args()

    keys, enabled_before = db_state()
    print("== DB state ==")
    for kid in sorted(keys):
        k = keys[kid]
        print("  %d %-22s enabled=%d rows=%d requests=%d %s" % (
            kid, k["label"], k["enabled"], len(k["model_rows"]), k["requests"], k["created_at"]))

    st, session = call("/api/auth/desktop-session", {})
    if st != 200:
        print("desktop-session failed:", scrub(str(session)))
        return 2
    token = session["token"]

    kt = (keys.get(args.keep) or {})
    kp = (keys.get(args.spare) or {})
    secret_keep = reveal(args.keep, token)
    secret_spare = reveal(args.spare, token)
    if not secret_keep or not secret_spare:
        print("reveal failed:", bool(secret_keep), bool(secret_spare))
        return 2
    same = (hashlib.sha256(secret_keep.encode()).hexdigest()
            == hashlib.sha256(secret_spare.encode()).hexdigest())
    print("\n== credential compare ==")
    print("  keep  %d len=%d" % (args.keep, len(secret_keep)))
    print("  spare %d len=%d" % (args.spare, len(secret_spare)))
    print("  identical=%s  (sha256 compared in memory, plaintext never printed)" % same)

    probe = chat(secret_keep, MODEL)
    print("\n== provider-direct probe of the keeper ==")
    print("  %s -> HTTP %s served=%s %s ms (attempt %s)" % (
        MODEL, probe["http"], probe["served"], probe.get("latency_ms"), probe.get("attempt")))
    if probe.get("error"):
        print("  error:", probe["error"][:200])

    result = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "keep": args.keep, "spare": args.spare,
        "keep_label": kt.get("label"), "spare_label": kp.get("label"),
        "keep_model_rows": len(kt.get("model_rows") or []),
        "spare_model_rows": len(kp.get("model_rows") or []),
        "keep_requests": kt.get("requests"), "spare_requests": kp.get("requests"),
        "credentials_identical": same,
        "probe": probe, "applied": False,
    }

    ready = (len(kt.get("model_rows") or []) > 0 and not kp.get("model_rows")
             and kt.get("enabled") == 1)
    print("\n  consolidation justified: keep has rows, spare has none -> %s" % ready)
    if not probe["served"]:
        print("  keeper did not answer just now; not disabling anything")
    elif args.apply and ready:
        st, resp = call(f"/api/keys/{args.spare}", {"enabled": False}, token, method="PATCH")
        result["applied"] = st == 200
        result["patch_http"] = st
        result["patch_response"] = {k: v for k, v in (resp or {}).items()
                                    if k not in ("encryptedKey", "key", "apiKey")}
        print("  PATCH /api/keys/%d enabled=false -> HTTP %s" % (args.spare, st))
    elif args.apply:
        print("  --apply given but preconditions failed; nothing changed")
    else:
        print("  dry run: no router change")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)

    after, enabled_after = db_state()
    print("\n== after ==")
    for kid in sorted(after):
        print("  %d enabled=%d" % (kid, after[kid]["enabled"]))
    print("  fleet enabled rows: %d -> %d" % (enabled_before, enabled_after))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
