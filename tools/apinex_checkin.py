#!/usr/bin/env python3
"""APINex daily check-in helper.

The APINex free allowance requires a **daily website check-in** claimed in the
dashboard. There is no programmatic endpoint for it: the check-in flow is a
browser action behind Cloudflare Turnstile, which is why every headless attempt
in the wild (see the magpie-apinex-auth plugin) falls back to a real browser
window. What this tool does instead:

  1. reveals key 24 through the local router (memory only, never printed, never
     written to disk) and makes one provider-direct chat call;
  2. classifies the 402 into one of four real states, because they need
     different human actions:
        checkin           -> visit the dashboard and click check-in (today)
        subscription_only -> this "free/" row is not free; it is mislabelled
        wallet_empty      -> free tier needs its one-time top-up first
        ok                -> the row serves
  3. opens the check-in page for you if asked, then polls until the call
     succeeds or the deadline passes.

The router already treats a check-in 402 correctly (cooldown source='checkin',
15 min, model not demoted), so a single 402 is a waiting state, not a dead row.
Do not disable apinex rows for it.

Usage:
    python tools/apinex_checkin.py
    python tools/apinex_checkin.py --model free/glm-5.3 --open --wait 900
    python tools/apinex_checkin.py --report docs/apinex_checkin_2026-12-07.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROUTER = "http://127.0.0.1:31415"
BASE = "https://api.apinex.bond/v1"
DASHBOARD = "https://apinex.bond/"
FREE_MODEL = "free/glm-5.3"


def _post(url: str, payload: dict, token: str | None = None, timeout: int = 60):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(4000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(600)
    except Exception as e:  # noqa: BLE001 - network shape is the point
        return 0, str(e)[:300].encode()


def desktop_token() -> str:
    status, body = _post(f"{ROUTER}/api/auth/desktop-session", {})
    if status != 200:
        raise SystemExit(f"router session failed: HTTP {status}")
    return json.loads(body)["token"]


def reveal(token: str, key_id: int) -> str:
    status, body = _post(f"{ROUTER}/api/keys/{key_id}/reveal", {}, token)
    if status != 200:
        raise SystemExit(f"reveal failed for key {key_id}: HTTP {status}")
    payload = json.loads(body)
    for field in ("key", "apiKey", "plaintext", "value", "secret"):
        if isinstance(payload.get(field), str) and payload[field]:
            return payload[field]
    raise SystemExit("reveal response carried no plaintext field")


def classify(status: int, text: str) -> tuple[str, str]:
    low = text.lower()
    if status == 200:
        return "ok", "serves"
    if "check-in required" in low or "checkin required" in low:
        return "checkin", "daily website check-in not claimed today"
    if "only with a subscription" in low or "subscription" in low:
        return "subscription_only", "row is not free despite its free/ prefix"
    if "insufficient credits" in low or status == 402:
        return "wallet_empty", "free tier is gated behind its one-time top-up"
    if status == 401:
        return "bad_key", "credential refused"
    return "error", (text.strip().replace("\n", " ")[:160] or f"HTTP {status}")


def probe(key: str, model: str) -> tuple[int, str, int]:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK."}],
        "max_tokens": 8,
    }
    started = time.time()
    req = urllib.request.Request(
        f"{BASE}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, r.read(2000).decode("utf-8", "replace"), int((time.time() - started) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(600).decode("utf-8", "replace"), int((time.time() - started) * 1000)
    except Exception as e:  # noqa: BLE001
        return 0, str(e)[:200], int((time.time() - started) * 1000)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-id", type=int, default=24, help="router key id for apinex")
    ap.add_argument("--model", default=FREE_MODEL)
    ap.add_argument("--open", action="store_true", help="open the dashboard for the human check-in")
    ap.add_argument("--wait", type=int, default=0, help="seconds to poll after check-in (0 = one shot)")
    ap.add_argument("--poll", type=int, default=30)
    ap.add_argument("--report", help="write a JSON report here")
    args = ap.parse_args()

    key = reveal(desktop_token(), args.key_id)
    masked = f"key{args.key_id}:…{key[-4:]}"
    print(f"[apinex] probing {args.model} with {masked} (provider-direct)")

    status, body, ms = probe(key, args.model)
    state, why = classify(status, body)
    print(f"[apinex] {status} in {ms} ms -> {state}: {why}")

    if state == "checkin":
        print(f"[apinex] claim it at {DASHBOARD} (browser, Turnstile-protected).")
        print("[apinex] the router benches that model for 15 min with source='checkin' —")
        print("[apinex] that is a waiting state, not a dead row. Do not disable it.")
        if args.open:
            webbrowser.open(DASHBOARD)
        deadline = time.time() + max(args.wait, 0)
        while state == "checkin" and time.time() < deadline:
            print(f"[apinex] re-probing in {args.poll}s …", flush=True)
            time.sleep(args.poll)
            status, body, ms = probe(key, args.model)
            state, why = classify(status, body)
            print(f"[apinex] {status} in {ms} ms -> {state}: {why}")

    report = {
        "schema": "apinex-checkin/v1",
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "key": masked,
        "model": args.model,
        "http": status,
        "state": state,
        "detail": why,
        "latency_ms": ms,
        "dashboard": DASHBOARD,
    }
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
        print(f"[apinex] report -> {args.report}")

    if state == "ok":
        return 0
    if state == "subscription_only":
        return 4
    return 3


if __name__ == "__main__":
    sys.exit(main())
