"""Second reader for the four keys that had no enabled model row.

Sends only platform + the raw provider error string to a FreeLLMAPI-served model
and asks it to classify each as TERMINAL / RESETTABLE / UNCLEAR, with no labels
from me. Same instrument as worker_verify_dead_classification.py, new inputs.

  python diag/worker_verify_no_model_keys.py [--model auto] [--json out.json]
"""
import argparse
import json
import os
import pathlib
import sqlite3
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("FREELM_BASE", "http://127.0.0.1:31415")
DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")
HERE = pathlib.Path(__file__).parent

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PROMPT = """You are auditing whether API keys should be disabled. For each item you see a
platform name and the exact provider error strings returned when the key was tried directly
against the provider. Classify each key as exactly one of:

  TERMINAL   - needs a human payment/plan change or the credential is gone; no timer will fix it
  RESETTABLE - a rate limit or quota period that comes back on its own
  UNCLEAR    - the text does not decide it

Rules: judge only from the error strings. Do not infer from the platform name. A daily/monthly
limit, a reset time, or a check-in means RESETTABLE. Payment required, insufficient
balance/credit, no active plan, or "paying customers only" means TERMINAL.

Return ONLY a JSON array, one object per key, no prose and no code fences:
[{"key_id": 26, "verdict": "TERMINAL", "reason": "<=12 words"}]

Items:
"""

ITEMS = [
    (26, "cerebras",
     ["HTTP 402 Payment required to access this resource. Visit your billing tab."]),
    (41, "orcarouter",
     ["HTTP 429 Free model capacity is limited right now. Retry shortly, or add credits for "
      "higher, more stable limits. Recharging will increase your access frequency.",
      "HTTP 400 orcarouter/pod routes on an OrcaPod plan, and this workspace has none; "
      "subscribe to OrcaPod or name a model directly."]),
    (90, "speka",
     ["HTTP 402 Speka models are available to paying customers only. Add balance (from $5, "
      "never expires) or start the Builder plan to start calling models."]),
    (135, "custom",
     ["HTTP 402 {\"code\":\"insufficient_balance\",\"message\":\"Your credits are used up. "
      "Add credits to continue.\"}"]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="auto")
    ap.add_argument("--json", default=str(HERE / "worker_no_model_verdicts_2026-12-07.json"))
    a = ap.parse_args()

    items = "\n".join(
        "- key_id %d | platform %s | errors: %s" % (k, p, " || ".join(errs))
        for k, p, errs in ITEMS)

    con = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True)
    key = con.execute("select value from settings where key='unified_api_key'").fetchone()[0]
    con.close()

    body = json.dumps({
        "model": a.model,
        "messages": [{"role": "user", "content": PROMPT + items}],
        "max_tokens": 600, "temperature": 0,
    }).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                 headers={"Authorization": "Bearer " + key,
                                          "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.load(r)
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        served, http = data.get("model"), r.status
    except urllib.error.HTTPError as e:
        text, served, http = e.read().decode("utf-8", "replace")[:600], None, e.code
    except Exception as e:  # noqa: BLE001
        text, served, http = repr(e)[:300], None, None

    print("http=%s served=%s wall=%.1fs" % (http, served, time.time() - t0))
    print("raw head:", text[:200].replace("\n", " "))

    verdicts = []
    try:
        start, end = text.index("["), text.rindex("]") + 1
        verdicts = json.loads(text[start:end])
    except Exception as e:  # noqa: BLE001
        print("could not parse worker output:", e)

    mine = {26: "TERMINAL", 41: "RESETTABLE", 90: "TERMINAL", 135: "TERMINAL"}
    agree = sum(1 for v in verdicts if mine.get(v.get("key_id")) == v.get("verdict"))
    print("\nworker items: %d | agree: %d" % (len(verdicts), agree))
    for v in verdicts:
        flag = "" if mine.get(v.get("key_id")) == v.get("verdict") else "  <-- differs"
        print("  key %-4s %-10s %s%s" % (v.get("key_id"), v.get("verdict"),
                                         v.get("reason", "")[:70], flag))

    json.dump(dict(at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), model=a.model,
                   served=served, http=http, raw=text, verdicts=verdicts, mine=mine),
              open(a.json, "w", encoding="utf-8"), indent=1)
    print("json ->", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
