"""Ask a FreeLLMAPI-served model to independently classify the 15 dead-key errors.

Purpose: the disable decision is a judgement call, so get a second reader that has not seen
my labels. The worker only sees platform + raw provider error; it does not see the database
or my classification.

  python diag/worker_verify_dead_classification.py [--json out.json]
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

PROMPT = """You are auditing whether API keys should be disabled. For each item below, you see a
platform name and the exact provider error string. Classify each as exactly one of:

  TERMINAL   - needs a human payment/plan change or the credential is gone; no timer will fix it
  RESETTABLE - a rate limit or quota period that comes back on its own
  UNCLEAR    - the text does not decide it

Rules: judge only from the error string. Do not infer from the platform. If the text mentions a
reset time, a daily/monthly limit, or a check-in, it is RESETTABLE. If it says payment required,
insufficient balance/credit, no active plan, or the user is not found, it is TERMINAL.

Return ONLY a JSON array, one object per item, no prose and no code fences:
[{"key_id": 121, "verdict": "TERMINAL", "reason": "<=12 words"}]

Items:
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="auto")
    ap.add_argument("--json", default=str(HERE / "worker_dead_verdicts_2026-12-07.json"))
    a = ap.parse_args()

    cls = json.load(open(HERE / "dead_key_classification_2026-12-07.json", encoding="utf-8"))
    dead = cls["dead_keys"]
    items = "\n".join("- key_id %d | platform %s | error: %s"
                      % (d["key_id"], d["platform"], d["error"]) for d in dead)

    con = sqlite3.connect("file:" + DB.replace(os.sep, "/") + "?mode=ro", uri=True)
    key = con.execute("select value from settings where key='unified_api_key'").fetchone()[0]
    con.close()

    body = json.dumps({
        "model": a.model,
        "messages": [{"role": "user", "content": PROMPT + items}],
        "max_tokens": 1200, "temperature": 0,
    }).encode()
    req = urllib.request.Request(BASE + "/v1/chat/completions", data=body,
                                 headers={"Authorization": "Bearer " + key,
                                          "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.load(r)
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        served = data.get("model")
        http = 200
    except urllib.error.HTTPError as e:
        text, served, http = e.read().decode("utf-8", "replace")[:500], None, e.code
    except Exception as e:
        text, served, http = repr(e)[:300], None, None

    print("http=%s served=%s wall=%.1fs" % (http, served, time.time() - t0))
    print("raw head:", text[:200].replace("\n", " "))

    verdicts = []
    try:
        start, end = text.index("["), text.rindex("]") + 1
        verdicts = json.loads(text[start:end])
    except Exception as e:
        print("could not parse worker output:", e)

    mine = {d["key_id"]: "TERMINAL" for d in dead}
    agree = sum(1 for v in verdicts if mine.get(v.get("key_id")) == v.get("verdict"))
    print("\nworker items: %d | agree with my TERMINAL: %d" % (len(verdicts), agree))
    for v in verdicts:
        flag = "" if mine.get(v.get("key_id")) == v.get("verdict") else "  <-- differs"
        print("  key %-4s %-12s %s%s" % (v.get("key_id"), v.get("verdict"), v.get("reason", "")[:70], flag))

    json.dump(dict(at=time.strftime("%Y-%m-%dT%H:%M:%S"), model=a.model, served=served,
                   http=http, raw=text, verdicts=verdicts), open(a.json, "w", encoding="utf-8"), indent=1)
    print("json ->", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
