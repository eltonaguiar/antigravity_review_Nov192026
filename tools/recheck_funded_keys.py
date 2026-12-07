#!/usr/bin/env python3
"""Re-check Upstage and Jina, and wire whichever has been funded.

Both keys are VALID but unfunded as of 2026-12-07: Upstage answers 403
"API key suspended due to insufficient credit" and Jina answers 402
"Insufficient account balance" on every endpoint.  This script is the
follow-up: run it after a top-up and it will register the key only if a
real call now succeeds.

    UPSTAGE_API_KEY=... JINA_API_KEY=... python tools/recheck_funded_keys.py
    python tools/recheck_funded_keys.py --provider upstage --key-file .keys/upstage.txt

Rules honoured:
  * the key is never printed, logged or written to the repo;
  * a provider is only wired after a 200 from its own API (a router 200
    proves nothing about one credential);
  * re-running is safe - an already-wired key is detected by label +
    masked-key suffix and skipped;
  * nothing is wired on 401/403/402/429 (that is a wallet or auth state,
    not a funded account).
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ROUTER = "http://127.0.0.1:31415"

PROVIDERS = {
    "upstage": {
        "env": "UPSTAGE_API_KEY",
        "base": "https://api.upstage.ai/v1",
        "label": "upstage-solar",
        "probe": ("https://api.upstage.ai/v1/chat/completions",
                  {"model": "solar-mini4",
                   "messages": [{"role": "user", "content": "ping"}],
                   "max_tokens": 8}),
    },
    "jina": {
        "env": "JINA_API_KEY",
        "base": "https://api.jina.ai/v1",
        "label": "jina-rerank",
        "probe": ("https://api.jina.ai/v1/embeddings",
                  {"model": "jina-embeddings-v3", "input": ["ping"]}),
    },
}


def http(url, payload, token=None, method=None, timeout=60):
    headers = {"Content-Type": "application/json", "User-Agent": "recheck-funded/1"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # network failure is "unknown", never "funded"
        return "ERR", str(e).encode()


def router_token():
    status, body = http(ROUTER + "/api/auth/desktop-session", {})
    if status != 200:
        raise SystemExit("router rejected desktop session: %s" % status)
    return json.loads(body)["token"]


def read_key(name, key_file):
    if key_file:
        with open(key_file, encoding="utf-8") as fh:
            return fh.read().strip()
    value = os.environ.get(PROVIDERS[name]["env"], "").strip()
    if not value:
        raise SystemExit("no key for %s: set %s or pass --key-file"
                         % (name, PROVIDERS[name]["env"]))
    return value


def probe(name, key):
    url, payload = PROVIDERS[name]["probe"]
    status, body = http(url, payload, token=key)
    detail = body.decode("utf-8", "replace")[:160]
    return status, detail


def already_wired(token, name, key):
    status, body = http(ROUTER + "/api/keys", None, token=token)
    if status != 200:
        return False
    data = json.loads(body)
    keys = data if isinstance(data, list) else data.get("keys", [])
    want_tail = key[-6:]
    base = PROVIDERS[name]["base"]
    for entry in keys:
        if entry.get("platform") != "custom":
            continue
        same_base = (entry.get("baseUrl") or "").rstrip("/") == base
        masked = entry.get("maskedKey") or ""
        if same_base and masked.endswith(want_tail):
            return True
    return False


def wire(token, name, key):
    payload = {
        "platform": "custom",
        "label": PROVIDERS[name]["label"],
        "baseUrl": PROVIDERS[name]["base"],
        "apiKey": key,
    }
    for path, body in (("/api/keys/custom", payload),
                       ("/api/keys", dict(payload, key=key))):
        status, resp = http(ROUTER + path, body, token=token)
        if status in (200, 201):
            return True, resp.decode("utf-8", "replace")[:200]
    return False, resp.decode("utf-8", "replace")[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=list(PROVIDERS) + ["all"], default="all")
    ap.add_argument("--key-file", help="file holding the key (keep it gitignored)")
    ap.add_argument("--dry-run", action="store_true",
                    help="probe only, never register")
    args = ap.parse_args()

    names = list(PROVIDERS) if args.provider == "all" else [args.provider]
    token = None if args.dry_run else router_token()
    results = []

    for name in names:
        key = read_key(name, args.key_file if len(names) == 1 else None)
        status, detail = probe(name, key)
        if status != 200:
            results.append((name, status, "still blocked", detail))
            continue

        results.append((name, status, "FUNDED", detail))
        if args.dry_run:
            continue
        if already_wired(token, name, key):
            results[-1] = (name, status, "already wired", detail)
            continue
        ok, resp = wire(token, name, key)
        results[-1] = (name, status, "wired" if ok else "wire failed: " + resp, detail)

    width = max(len(r[0]) for r in results)
    for name, status, verdict, detail in results:
        print("%-*s %-4s %-16s %s" % (width, name, status, verdict, detail))

    # exit 0 only when something was confirmed funded for every requested provider
    return 0 if all(r[2] in ("FUNDED", "wired", "already wired") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
