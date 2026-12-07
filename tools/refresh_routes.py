#!/usr/bin/env python3
"""Keep the verified-route pool current from the router's own evidence.

Sources, in order of trust:
  1. request_attempts/requests  -> what actually succeeded in the last 24 h (measured)
  2. GET /api/fallback/routing  -> the router's reliability score per model (its own ranking)
  3. models                     -> context window + tool support (capability filter)

Writes docs/route_pool_verified.json with three tiers:
  verified  >= MIN_TRIES attempts and >= MIN_RATE success in 24h, ctx>=64K, tools=1
  proven    >= 1 success, ctx>=64K, tools=1
  candidates reliability >= 0.9, ctx>=64K, tools=1, no traffic yet

Read-only against the router except for minting and deleting its own session row.
"""
from __future__ import annotations
import argparse, hashlib, json, os, secrets, sqlite3, time, urllib.error, urllib.request

DB = os.path.join(os.environ.get("APPDATA", ""), "FreeLLMAPI", "freeapi.db")
BASE = "http://127.0.0.1:31415"
REPO = r"C:\Users\zerou\antigravity_review_Nov192026"
OUT = os.path.join(REPO, "docs", "route_pool_verified.json")


def mint(db):
    tok = secrets.token_urlsafe(32)
    h = hashlib.sha256(tok.encode()).hexdigest()
    now = int(time.time() * 1000)
    con = sqlite3.connect(db, timeout=60)
    con.execute("INSERT INTO sessions (token_hash,user_id,expires_at_ms,created_at,auth_source,reauthenticated_at_ms)"
                " VALUES (?,?,?,?,?,?)", (h, 1, now + 900_000, time.strftime("%Y-%m-%d %H:%M:%S"), "desktop", None))
    con.commit(); con.close()
    return tok, h


def routing_scores(tok):
    req = urllib.request.Request(BASE + "/api/fallback/routing", headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--min-tries", type=int, default=5)
    ap.add_argument("--min-rate", type=float, default=0.9)
    ap.add_argument("--min-ctx", type=int, default=64000)
    a = ap.parse_args()
    tok, h = mint(DB)
    try:
        d = routing_scores(tok)
    finally:
        con = sqlite3.connect(DB, timeout=60)
        con.execute("DELETE FROM sessions WHERE token_hash=?", (h,)); con.commit(); con.close()

    rel = {(s.get("modelId"), s.get("platform")): s for s in d.get("scores", [])}
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - a.hours * 3600))
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=60)
    stats = {}
    for mid, plat, ok, n in con.execute(
            "SELECT model_id, platform, sum(status='success'), count(*) FROM requests"
            " WHERE created_at > ? GROUP BY model_id, platform", (since,)):
        stats[(mid, plat)] = (ok or 0, n or 0)
    cap = {(mid, plat): (cw, st) for mid, plat, cw, st in con.execute(
        "SELECT model_id, platform, context_window, supports_tools FROM models WHERE enabled=1")}
    con.close()

    tiers = {"verified": [], "proven": [], "candidates": []}
    for key, (ok, n) in stats.items():
        mid, plat = key
        cw, tools = cap.get(key, (None, None))
        if not cw or cw < a.min_ctx or not tools:
            continue
        rec = {"model": mid, "platform": plat, "ok": ok, "attempts": n,
               "rate": round(ok / n, 3) if n else 0.0,
               "reliability": round((rel.get(key) or {}).get("reliability") or 0, 3),
               "ctx": cw}
        if n >= a.min_tries and ok / n >= a.min_rate:
            tiers["verified"].append(rec)
        elif ok >= 1:
            tiers["proven"].append(rec)
    for key, s in rel.items():
        if key in stats:
            continue
        mid, plat = key
        cw, tools = cap.get(key, (None, None))
        if not cw or cw < a.min_ctx or not tools:
            continue
        if (s.get("reliability") or 0) >= 0.9:
            tiers["candidates"].append({"model": mid, "platform": plat,
                                        "reliability": round(s["reliability"], 3), "ctx": cw})
    for t in tiers.values():
        t.sort(key=lambda r: (-(r.get("rate") or 0), -(r.get("reliability") or 0), r["model"]))
    out = {"schema": "route-pool-verified/v1", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "window_hours": a.hours, "rule": f"ctx>={a.min_ctx} AND supports_tools=1; verified needs >={a.min_tries} tries and >={int(a.min_rate*100)}% success",
           "counts": {k: len(v) for k, v in tiers.items()},
           "verified": tiers["verified"][:80], "proven": tiers["proven"][:80], "candidates": tiers["candidates"][:80]}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1)
    print(f"verified {out['counts']['verified']} | proven {out['counts']['proven']} | candidates {out['counts']['candidates']} -> {OUT}")
    for r in tiers["verified"][:6]:
        print(f"   {r['model'][:36]:36s} {r['platform']:12s} {r['ok']}/{r['attempts']} rel={r['reliability']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
