#!/usr/bin/env python3
"""Four-hourly WhatsApp reminder: the free providers worth signing up for.

Prints nothing (so nothing is sent) when:
  - the operator has acknowledged (docs/signup_pending.json acknowledged=true), or
  - the latest scan has no signup candidates.
Reads docs/provider_scan_latest.json produced by scan_providers.py.
"""
from __future__ import annotations
import json, os, sys, time

REPO = r"C:\Users\zerou\antigravity_review_Nov192026\docs"
SCAN = os.path.join(REPO, "provider_scan_latest.json")
STATE = os.path.join(REPO, "signup_pending.json")

def main():
    if not os.path.exists(SCAN):
        return 0
    state = {}
    if os.path.exists(STATE):
        try:
            state = json.load(open(STATE, encoding="utf-8"))
        except Exception:
            state = {}
    if state.get("acknowledged"):
        return 0
    d = json.load(open(SCAN, encoding="utf-8"))
    signups = [r for r in d.get("signup_needed", []) if not r.get("already_held") and not r.get("cn_only")]
    merged = {}
    mp = os.path.join(REPO, "signup_check_merged.json")
    if os.path.exists(mp):
        try:
            for p_ in json.load(open(mp, encoding="utf-8")).get("providers", []):
                merged[p_.get("host") or p_["name"].lower()] = p_
        except Exception:
            merged = {}
    by_host = {p_.get("host"): p_ for p_ in merged.values()}

    def verdict_for(host):
        rec = by_host.get(host)
        if rec:
            return rec
        for h, r in by_host.items():
            if h and (host.endswith(h) or h.endswith(host)):
                return r
        return None
    signups = [r for r in signups if (verdict_for(r["host"]) or {}).get("verdict") not in ("skip", "working")]
    signups.sort(key=lambda r: 0 if (verdict_for(r["host"]) or {}).get("verdict") == "signup" else 1)
    proven = [r for r in d.get("candidates", []) if not r.get("already_held")]
    if not signups and not proven:
        return 0
    lines = [f"Free LLM providers worth a signup ({time.strftime('%H:%M')}, scanned {d.get('scanned')} hosts):"]
    for r in signups[:10]:
        api = r.get("api") or {}
        rec = verdict_for(r["host"]) or {}
        tag = "CONFIRMED" if rec.get("verdict") == "signup" else "auth-gated"
        extra = ""
        if rec.get("models_seen"):
            extra = "  models: " + ", ".join(rec["models_seen"][:3])
        if rec.get("reason") and rec.get("verdict") == "signup":
            extra += "  — " + rec["reason"][:70]
        base = (rec or {}).get("base_url") or api.get("base", "?")
        lines.append(f"- {r['host']}  {base}  [{tag}]{extra}")
    if proven:
        lines.append("")
        lines.append("Keyless and actually answering (no signup needed):")
        for r in proven[:5]:
            api = r.get("api") or {}
            lines.append(f"- {r['host']}  {api.get('models')} models  max ctx {api.get('max_ctx')}")
    lines.append("")
    lines.append("Reply 'signed up' (or 'stop provider reminders') and I will stop this 4-hourly nudge.")
    print("\n".join(lines))
    return 0

if __name__ == "__main__":
    sys.exit(main())
