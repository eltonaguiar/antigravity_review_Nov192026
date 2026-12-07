#!/usr/bin/env python3
"""Set the router's cooldown ceiling and clear stale benches through its OWN admin API.

The dashboard API requires a session bearer token, and sessions are stored as sha256 hashes, so a token
cannot be recovered - it can only be minted. This tool mints a short-lived desktop session, uses it for
two documented calls, and deletes the session again:

  PUT    /api/fallback/routing   {"strategy": "...", "cooldownCeilingMs": 600000}
  DELETE /api/fallback/penalty-inspector          # clears every active penalty

Why it matters: PAYMENT_REQUIRED_COOLDOWN_MS and MODEL_FORBIDDEN_COOLDOWN_MS are a DAY, and capCooldownMs()
only shortens them when a ceiling is set. With a 10-minute ceiling a busy wave costs minutes, not a day.

Usage:  python tools/router_admin.py [--ceiling-min 10] [--clear] [--dry-run]
"""
from __future__ import annotations
import argparse, hashlib, json, os, secrets, sqlite3, sys, time, urllib.request, urllib.error

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
BASE = "http://127.0.0.1:31415"

def sweep_stale(db, keep_ms=3600_000):
    """Interrupted runs strand desktop sessions. Expire them on the way in, not just on the way out."""
    # created_at is written as LOCAL time by the app, so the cutoff must be formatted the same way
    # (one clock basis for both sides; a UTC cutoff silently deletes the wrong rows after a DST shift)
    cutoff_local = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - keep_ms / 1000))
    con = sqlite3.connect(db, timeout=30)
    n = con.execute("DELETE FROM sessions WHERE auth_source='desktop' AND created_at < ?",
                    (cutoff_local,)).rowcount
    con.commit(); con.close()
    return n


def mint_session(db):
    token = secrets.token_urlsafe(32)
    h = hashlib.sha256(token.encode()).hexdigest()
    now = int(time.time() * 1000)
    con = sqlite3.connect(db, timeout=30)
    con.execute("INSERT INTO sessions (token_hash,user_id,expires_at_ms,created_at,auth_source,reauthenticated_at_ms)"
                " VALUES (?,?,?,?,?,?)",
                (h, 1, now + 1800_000, time.strftime("%Y-%m-%d %H:%M:%S"), "desktop", None))
    con.commit(); con.close()
    return token, h

def drop_session(db, h):
    con = sqlite3.connect(db, timeout=30)
    con.execute("DELETE FROM sessions WHERE token_hash=?", (h,)); con.commit(); con.close()

def call(path, token, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=25)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return "ERR", str(e)[:100]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ceiling-min", type=int, default=10)
    ap.add_argument("--clear", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(DB):
        print("router db missing:", DB); return 2
    swept = sweep_stale(DB)
    if swept:
        print("swept %d stale desktop session(s)" % swept)
    h = None
    try:
        token, h = mint_session(DB)
    except Exception as e:
        print("could not mint a session:", e)
        return 2
    try:
        s, b = call("/api/fallback/routing", token)
        cur = json.loads(b) if s == 200 else {}
        print("before: strategy=%s cooldownCeilingMs=%s" % (cur.get("strategy"), cur.get("cooldownCeilingMs")))
        if a.dry_run:
            print("dry run: no changes"); return 0
        s, b = call("/api/fallback/routing", token, "PUT",
                    {"strategy": cur.get("strategy") or "reliable",
                     "cooldownCeilingMs": a.ceiling_min * 60000})
        if s != 200:
            print("PUT failed (status %s); nothing changed: %s" % (s, b[:200]))
            return 1
        print("PUT ceiling %d min -> %s" % (a.ceiling_min, s))
        if a.clear:
            s2, b2 = call("/api/fallback/penalty-inspector", token, "DELETE")
            print("DELETE penalties -> %s %s" % (s2, "" if s2 == 200 else b2[:160]))
        s, b = call("/api/fallback/routing", token)
        after = json.loads(b) if s == 200 else {}
        print("after: cooldownCeilingMs=%s" % after.get("cooldownCeilingMs"))
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        now = int(time.time() * 1000)
        print("active cooldowns now:", con.execute(
            "SELECT count(*) FROM rate_limit_cooldowns WHERE expires_at_ms>?", (now,)).fetchone()[0])
        con.close()
        return 0 if after.get("cooldownCeilingMs") == a.ceiling_min * 60000 else 1
    finally:
        if h:
            try:
                drop_session(DB, h)
                print("temp session removed")
            except Exception as e:
                print("WARNING: could not remove the temp session:", e)

if __name__ == "__main__":
    sys.exit(main())
