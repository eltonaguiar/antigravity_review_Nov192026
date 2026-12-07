"""Classify keys from probe results: dead credential / unpaid / rate-limited / not-the-key's-fault.

Default is a dry run. --apply disables only the keys classified dead-no-payment or
dead-credential, through the router's own PATCH /api/keys/:id, and writes the prior
enabled state to a JSON so the change can be undone.

Why the router already knows: isPaymentRequiredError() classifies these as source="credit".
The decision here is not detection — it is whether to keep retrying a key that needs a
human to pay. Leaving it enabled preserves automatic recovery if the account is funded.
"""
import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("FREELM_BASE", "http://127.0.0.1:31415")
HERE = pathlib.Path(__file__).parent
RESULT_FILES = [HERE / "reprobe_stale_zero_keys_result.json",
                HERE / "reprobe_remaining_zero_keys_result.json"]

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def admin_token():
    req = urllib.request.Request(BASE + "/api/auth/desktop-session", data=b"{}",
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["token"]


def classify(rec):
    err = str(rec.get("error") or rec.get("reason") or "")
    low = err.lower()
    if rec["outcome"] == "served":
        return "served"
    if rec["outcome"] == "blocked_by_router":
        return "router-paused"
    if rec["outcome"] == "no_enabled_model":
        return "no-model"
    if "401" in err:
        return "dead-credential"
    if "402" in err:
        if "check-in" in low:
            return "recoverable-checkin"
        if "resets at" in low or "this period" in low:
            return "recoverable-period"
        return "dead-no-payment"
    if "429" in err:
        return "recoverable-rate"
    if "400" in err:
        return "model-error"
    if "503" in err:
        return "provider-503"
    if "aborted" in low or "timed out" in low:
        return "timeout"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="disable the dead keys for real")
    ap.add_argument("--json", default=str(HERE / "dead_key_classification_2026-12-07.json"))
    a = ap.parse_args()

    recs = []
    for f in RESULT_FILES:
        if f.exists():
            recs += json.load(open(f, encoding="utf-8"))["results"]
    seen, uniq = set(), []
    for r in recs:
        k = (r["platform"], r["key_id"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)

    groups = {}
    for r in uniq:
        groups.setdefault(classify(r), []).append(r)

    dead = groups.get("dead-no-payment", []) + groups.get("dead-credential", [])
    print("classified %d keys from probe results" % len(uniq))
    for name in sorted(groups):
        print("  %-22s %d" % (name, len(groups[name])))
    print("\nDEAD (%d) — candidates for disable:" % len(dead))
    for r in dead:
        print("  key %-4s %-12s %s" % (r["key_id"], r["platform"], str(r.get("error"))[:78]))
    print("\nKept enabled on purpose: recoverable-rate (%d), recoverable-period/checkin (%d)."
          % (len(groups.get("recoverable-rate", [])),
             len(groups.get("recoverable-period", [])) + len(groups.get("recoverable-checkin", []))))

    payload = dict(
        generated_at=__import__("datetime").datetime.now().isoformat(timespec="seconds"),
        applied=bool(a.apply),
        dead_keys=[dict(key_id=r["key_id"], platform=r["platform"], model=r.get("model"),
                        error=str(r.get("error"))[:200]) for r in dead],
        groups={k: [r["key_id"] for r in v] for k, v in groups.items()})

    if a.apply and dead:
        tok = admin_token()
        prior = []
        for r in dead:
            kid = r["key_id"]
            body = json.dumps({"enabled": False}).encode()
            req = urllib.request.Request("%s/api/keys/%d" % (BASE, kid), data=body, method="PATCH",
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": "Bearer " + tok})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    ok = resp.status == 200
                    print("  disabled key %-4s -> %s" % (kid, resp.status))
                    prior.append(dict(key_id=kid, platform=r["platform"], enabled_was=True, ok=ok))
            except urllib.error.HTTPError as e:
                print("  FAILED key %-4s -> %s %s" % (kid, e.code, e.read()[:120]))
                prior.append(dict(key_id=kid, platform=r["platform"], enabled_was=True, ok=False))
        payload["undo"] = prior
        print("\nundo: PATCH each key_id with {\"enabled\": true}")

    json.dump(payload, open(a.json, "w", encoding="utf-8"), indent=1)
    print("json ->", a.json)
    if not a.apply:
        print("dry run; re-run with --apply to disable the dead keys")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
