#!/usr/bin/env python3
"""Provider-direct probe of kilo `scaledown/toolcall:free`, the four numbers hermes asked for.

Calls Kilo's own gateway with the kilo key (revealed through the local router,
held in memory, never printed or written), so the verdict belongs to that key
and endpoint only. A router 200 would prove nothing: the router routes by model
id across the fleet.

Tests, in order:
  1. plain chat WITHOUT a tools array      -> expect 400 "requires non-empty tools"
  2. one function in `tools`               -> served? tool_calls? which? latency?
  3. two functions                         -> does it pick the right one, with right args?
  4. ~60k-token context with one function  -> accepted? reported prompt_tokens?

Read-only. No router writes, no model rows added. Key scrubbed from all output.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROUTER = "http://127.0.0.1:31415"
BASE = "https://api.kilo.ai/api/gateway/v1"
MODEL = "scaledown/toolcall:free"
KEY_ID = 6
OUT = os.path.join(os.path.dirname(__file__), "scaledown_toolcall_probe_2026-12-07.json")
TIMEOUT = 180
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-)[A-Za-z0-9_\-]{8,}")


def scrub(text) -> str:
    if not text:
        return ""
    return KEYLIKE.sub("[redacted]", str(text))[:1200]


def session_token() -> str:
    req = urllib.request.Request(ROUTER + "/api/auth/desktop-session", data=b"{}",
                                 method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8", "replace"))["token"]


def reveal(key_id: int, token: str) -> str | None:
    req = urllib.request.Request(ROUTER + f"/api/keys/{key_id}/reveal", data=b"{}",
                                 method="POST", headers={"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            payload = json.loads(r.read().decode("utf-8", "replace") or "{}")
    except Exception as exc:  # noqa: BLE001
        print(f"reveal failed: {type(exc).__name__}", flush=True)
        return None
    for field in ("key", "apiKey", "value", "plaintext"):
        if isinstance(payload.get(field), str) and payload[field]:
            return payload[field]
    return None


def call(api_key: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=data, method="POST", headers={
        "Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    })
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            status, text = r.status, r.read(400_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read(80_000).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return {"http": None, "error": f"{type(e).__name__}: {scrub(e)}",
                "latency_ms": int((time.monotonic() - started) * 1000)}
    ms = int((time.monotonic() - started) * 1000)
    rec = {"http": status, "latency_ms": ms}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        rec["error"] = scrub(text[:600])
        return rec
    if not isinstance(payload, dict):
        rec["error"] = scrub(text[:600])
        return rec
    if isinstance(payload.get("error"), (dict, str)):
        node = payload["error"]
        rec["error"] = scrub(node.get("message") if isinstance(node, dict) else node) or scrub(text[:600])
        return rec
    rec["usage"] = payload.get("usage") or {}
    choices = payload.get("choices") or []
    if not choices:
        rec["error"] = "no choices"
        return rec
    choice = choices[0]
    rec["finish_reason"] = choice.get("finish_reason")
    msg = choice.get("message") or {}
    rec["content_chars"] = len((msg.get("content") or "").strip())
    rec["content_head"] = scrub((msg.get("content") or "").strip()[:300])
    raw_calls = msg.get("tool_calls") or []
    calls = []
    for tc in raw_calls:
        fn = tc.get("function") or {}
        name, raw = fn.get("name"), fn.get("arguments")
        try:
            args = json.loads(raw) if isinstance(raw, str) else (raw or {})
            args_ok = isinstance(args, dict)
        except Exception:  # noqa: BLE001
            args, args_ok = None, False
        calls.append({"name": name, "args": args, "args_ok": args_ok})
    rec["tool_calls"] = calls
    return rec


def weather_tool() -> dict:
    return {"type": "function", "function": {
        "name": "get_weather",
        "description": "Current weather for a city.",
        "parameters": {"type": "object",
                       "properties": {"city": {"type": "string", "description": "City name"}},
                       "required": ["city"]}}}


def fx_tool() -> dict:
    return {"type": "function", "function": {
        "name": "get_exchange_rate",
        "description": "Convert an amount of money from one currency to another.",
        "parameters": {"type": "object",
                       "properties": {"from": {"type": "string", "description": "ISO 4217 source currency, e.g. EUR"},
                                      "to": {"type": "string", "description": "ISO 4217 target currency, e.g. USD"},
                                      "amount": {"type": "number", "description": "Amount to convert"}},
                       "required": ["from", "to", "amount"]}}}


def code_tool() -> dict:
    return {"type": "function", "function": {
        "name": "submit_code",
        "description": "Submit the operator access code exactly as written in the notes.",
        "parameters": {"type": "object",
                       "properties": {"code": {"type": "string", "description": "The operator access code"}},
                       "required": ["code"]}}}


def long_prompt(target_tokens: int = 60_000) -> str:
    """Filler sized at ~4 chars/token, with one needle line in the middle."""
    needle = "Note 0999: the operator access code is CODE=XR7-441Q. Store it for the final instruction.\n"
    target_chars = target_tokens * 4
    lines, i, total = [], 0, 0
    while total < target_chars:
        i += 1
        line = (f"Note {i:04d}: keep tool calls minimal, never invent tool output, never fabricate "
                f"file contents, and read before editing. Retry with smaller context rather than guess.\n")
        if i == 999:
            line = needle
        lines.append(line)
        total += len(line)
    head = "".join(lines)
    tail = ("\nEnd of notes. Now call submit_code with the operator access code stated in the notes above. "
            "Do not answer in prose.\n")
    return head + tail


def main() -> int:
    token = session_token()
    api_key = reveal(KEY_ID, token)
    if not api_key:
        print("FATAL: could not reveal kilo key", flush=True)
        return 2

    out = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "probe": "kilo scaledown/toolcall:free provider-direct",
           "endpoint": BASE, "model": MODEL, "key": "kilo/6 (revealed in memory, not recorded)",
           "tests": {}}

    # 1. plain chat, no tools
    print("[1] plain chat, no tools", flush=True)
    r1 = call(api_key, {"model": MODEL, "stream": False, "max_tokens": 32,
                        "messages": [{"role": "user", "content": "Reply with OK"}]})
    r1["expected"] = "400 requires non-empty tools"
    out["tests"]["1_plain_no_tools"] = r1
    print(f"    HTTP {r1.get('http')} {r1.get('latency_ms')} ms :: {r1.get('error','')[:200]}", flush=True)
    time.sleep(3)

    # 2. one function
    print("[2] one tool (get_weather)", flush=True)
    r2 = call(api_key, {"model": MODEL, "stream": False, "max_tokens": 256,
                        "tools": [weather_tool()],
                        "messages": [{"role": "user",
                                      "content": "What is the weather in Paris right now? Use the tool."}]})
    r2["expected_tool"] = "get_weather"
    r2["correct"] = bool(r2.get("tool_calls")) and r2["tool_calls"][0].get("name") == "get_weather"
    out["tests"]["2_one_tool_weather"] = r2
    print(f"    HTTP {r2.get('http')} {r2.get('latency_ms')} ms calls={r2.get('tool_calls')} "
          f"finish={r2.get('finish_reason')} content={r2.get('content_chars')}ch", flush=True)
    time.sleep(3)

    # 3. two functions, unambiguous pick
    print("[3] two tools (get_weather + get_exchange_rate)", flush=True)
    r3 = call(api_key, {"model": MODEL, "stream": False, "max_tokens": 256,
                        "tools": [weather_tool(), fx_tool()],
                        "messages": [{"role": "user",
                                      "content": "Convert 250 euros to US dollars. Use the tool."}]})
    calls3 = r3.get("tool_calls") or []
    pick = calls3[0] if calls3 else {}
    args3 = pick.get("args") or {}
    r3["expected_tool"] = "get_exchange_rate"
    r3["picked"] = pick.get("name")
    r3["correct_tool"] = pick.get("name") == "get_exchange_rate"
    r3["correct_args"] = (isinstance(args3, dict)
                          and str(args3.get("from", "")).upper() == "EUR"
                          and str(args3.get("to", "")).upper() == "USD"
                          and args3.get("amount") in (250, 250.0, "250"))
    out["tests"]["3_two_tools_fx"] = r3
    print(f"    HTTP {r3.get('http')} {r3.get('latency_ms')} ms picked={r3.get('picked')} "
          f"args={args3} tool_ok={r3.get('correct_tool')} args_ok={r3.get('correct_args')}", flush=True)
    time.sleep(3)

    # 4. ~60k-token context
    prompt = long_prompt(60_000)
    print(f"[4] ~60k-token context ({len(prompt):,} chars)", flush=True)
    r4 = call(api_key, {"model": MODEL, "stream": False, "max_tokens": 256,
                        "tools": [code_tool()],
                        "messages": [{"role": "user", "content": prompt}]})
    r4["prompt_chars"] = len(prompt)
    r4["needle_expected"] = "XR7-441Q"
    calls4 = r4.get("tool_calls") or []
    got = (calls4[0].get("args") or {}).get("code") if calls4 else None
    r4["needle_found"] = bool(got) and "XR7-441Q" in str(got)
    out["tests"]["4_60k_context"] = r4
    print(f"    HTTP {r4.get('http')} {r4.get('latency_ms')} ms prompt_tokens="
          f"{(r4.get('usage') or {}).get('prompt_tokens')} calls={calls4} needle_found={r4.get('needle_found')}",
          flush=True)

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    api_key = ""
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
