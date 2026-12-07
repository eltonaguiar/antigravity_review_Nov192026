#!/usr/bin/env python3
"""Apply the fleet free-row refresh: disable verified-404 rows, register Kilo scaledown toolcall.

Input is the chat-probe verdict file, not the /models diff: a row is disabled only
when the provider itself answered 404 (or an explicit invalid-model 400). KEEP and
HOLD rows are left exactly as they are.

Kilo `scaledown/toolcall:free` is registered **disabled**: it is live and served
2/2 tool-call requests, but it returns 400 "requires a non-empty 'tools' array" on
plain chat, so an enabled row would be a guaranteed-failing hop for normal traffic.

Every edit is a single reversible toggle through POST/PATCH /api/models.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"
VERDICTS = "diag/verify_stale_free_rows_2026-12-07.json"


def call(path: str, body=None, token=None, method="POST"):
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
            return e.code, {"raw": raw[:300]}


def main() -> None:
    st, session = call("/api/auth/desktop-session", {})
    token = session["token"]
    st, models = call("/api/models", token=token, method="GET")
    by_id = {m["id"]: m for m in models}
    existing = {(m["platform"], m["modelId"]) for m in models}

    verdicts = json.load(open(VERDICTS, encoding="utf-8"))["results"]
    todo = [v for v in verdicts if v["verdict"] == "DISABLE"]
    print(f"== disable {len(todo)} chat-verified 404 rows ==")
    done = failed = 0
    for v in todo:
        row = by_id.get(v["model_row_id"])
        if not row:
            print(f"  #{v['model_row_id']} absent - skipped")
            continue
        if not row.get("enabled"):
            print(f"  #{v['model_row_id']} {v['modelId'][:44]} already disabled")
            continue
        st, payload = call(f"/api/models/{v['model_row_id']}", {"enabled": False},
                           token=token, method="PATCH")
        ok = st in (200, 201)
        done += ok
        failed += not ok
        print(f"  {'OK ' if ok else 'ERR'} #{v['model_row_id']:5} {v['platform']:9} "
              f"{v['modelId'][:48]:48} HTTP {st}")

    print("== register kilo scaledown/toolcall:free (tools required, disabled) ==")
    if ("kilo", "scaledown/toolcall:free") in existing:
        match = next(m for m in models if m["platform"] == "kilo"
                     and m["modelId"] == "scaledown/toolcall:free")
        print(f"  already present as #{match['id']} enabled={match.get('enabled')}")
    else:
        st, payload = call("/api/models", {"platform": "kilo",
                                          "modelId": "scaledown/toolcall:free",
                                          "displayName": "ScaleDown Toolcall (tools required)"},
                           token=token)
        print(f"  create: HTTP {st} -> {str(payload)[:180]}")
        if st in (200, 201):
            node = payload.get("model") if isinstance(payload.get("model"), dict) else payload
            new_id = node.get("id") if isinstance(node, dict) else None
            if new_id:
                st2, p2 = call(f"/api/models/{new_id}", {"enabled": False}, token=token, method="PATCH")
                print(f"  disable #{new_id}: HTTP {st2}")

    print(f"== apply summary: disabled_ok={done} failed={failed} ==")
    print("== verify ==")
    st, models = call("/api/models", token=token, method="GET")
    want = {v["model_row_id"] for v in todo} | {
        m["id"] for m in models if m["modelId"] == "scaledown/toolcall:free"}
    for m in models:
        if m["id"] in want:
            print(f"  #{m['id']:5} {m['platform']:9} {m['modelId'][:46]:46} enabled={m.get('enabled')}")
    still_on = [m for m in models if m["id"] in want and m.get("enabled")]
    print(f"rows_still_enabled={len(still_on)}")


if __name__ == "__main__":
    main()
