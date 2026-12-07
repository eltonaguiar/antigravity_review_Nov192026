#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pre-dispatch route probe (E3).

probe(option) POSTs a 16-token chat completion to the local FreeLLMAPI router
and reports the SERVED model id (the response 'model' field). probe_batch()
runs probe over several options and emits a verdict:

  distinct   - every option served a different model (served-set size == task count)
  collapsed  - fewer served models than options; the sharing options are named
  partial    - at least one option failed to resolve

Network is confined to _post_chat_completion(); tests monkeypatch that function,
so they run with zero outbound traffic.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_BASE = "http://127.0.0.1:31415/v1"
KEY_ENV = "FREEELLMAPI_UNIFIED_KEY"
DEFAULT_KEY_FILE = os.path.join(
    os.environ.get("LOCALAPPDATA", ""), "hermes", ".env")
PROBE_TOKENS = 16
PROBE_PROMPT = "Reply with the single word ok."

NONCE = "e3d4"
TASK = "E3"


class ProbeError(RuntimeError):
    """Raised when the router call itself fails (network / auth / HTTP)."""


def load_key(path=None):
    """Read the unified bearer key from the Hermes .env file."""
    path = path or DEFAULT_KEY_FILE
    if not os.path.isfile(path):
        raise ProbeError("key file not found: %s" % path)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith(KEY_ENV + "="):
                value = line.split("=", 1)[1].strip()
                return value.strip('"').strip("'")
    raise ProbeError("no %s in %s" % (KEY_ENV, path))


def _post_chat_completion(option, key, base=DEFAULT_BASE, timeout=60):
    """POST one 16-token chat completion; return (model_id, latency_s)."""
    body = {
        "model": option,
        "messages": [{"role": "user", "content": PROBE_PROMPT}],
        "max_tokens": PROBE_TOKENS,
    }
    request = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        raise ProbeError("HTTP %s: %s" % (exc.code, detail)) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProbeError("network error: %s" % exc) from exc
    latency = time.time() - started
    model = payload.get("model")
    if not model:
        raise ProbeError("response has no 'model' field")
    return model, latency


def probe(option, *, key=None, base=DEFAULT_BASE, timeout=60, _post=None):
    """Probe one option. Returns (served, latency_s, error) where exactly one
    of served/error is non-None.

    served     - model id actually serving the request (response 'model')
    latency_s  - round-trip seconds (None on failure)
    error      - human-readable error string (None on success)
    """
    if key is None:
        try:
            key = load_key()
        except ProbeError as exc:
            return None, None, str(exc)
    poster = _post or _post_chat_completion
    try:
        served, latency = poster(option, key, base, timeout)
        return served, latency, None
    except ProbeError as exc:
        return None, None, str(exc)
    except Exception as exc:  # contain any unexpected caller error
        return None, None, "%s: %s" % (type(exc).__name__, exc)


def _report(results, base):
    failed = [r["option"] for r in results if r["error"] is not None]
    served_models = {
        r["option"]: r["served"] for r in results if r["served"] is not None
    }
    served_set = set(served_models.values())
    by_backend = {}
    for r in results:
        if r["served"] is not None:
            by_backend.setdefault(r["served"], []).append(r["option"])
    shared = [
        {"backend": backend, "options": sorted(opts)}
        for backend, opts in sorted(by_backend.items())
        if len(opts) > 1
    ]
    if failed:
        verdict = "partial"
    elif len(served_set) == len(results):
        verdict = "distinct"
    else:
        verdict = "collapsed"
    return {
        "nonce": NONCE,
        "task": TASK,
        "probe": "served_model_probe__e3d4",
        "router": base,
        "probed_at": datetime.now(timezone.utc).isoformat(),
        "options": results,
        "served_models": served_models,
        "failed": failed,
        "shared_backends": shared,
        "verdict": verdict,
    }, verdict


def probe_batch(options, *, key=None, base=DEFAULT_BASE, timeout=60, _post=None):
    """Probe every option. Returns (report, verdict) — see _report."""
    results = []
    for option in options:
        served, latency, error = probe(
            option, key=key, base=base, timeout=timeout, _post=_post)
        results.append({
            "option": option,
            "served": served,
            "latency_s": latency,
            "error": error,
        })
    return _report(results, base)


def main(argv=None):
    import sys as _sys
    args = list(argv) if argv is not None else _sys.argv[1:]
    options = args or ["auto", "auto:reliable", "auto:more",
                       "claude-haiku-5.5"]
    report, verdict = probe_batch(options)
    out = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "docs",
        "served_model_probe__%s.json" % NONCE)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print("VERDICT: %s" % verdict)
    print("%-24s %-24s %12s  %s"
          % ("option", "served", "latency_s", "error"))
    for r in report["options"]:
        lat = r["latency_s"] if r["latency_s"] is not None else 0.0
        print("%-24s %-24s %12.3f  %s"
              % (r["option"], str(r["served"]), lat, r["error"] or ""))
    return 0 if verdict == "distinct" else 1


if __name__ == "__main__":
    raise SystemExit(main())
