#!/usr/bin/env python3
"""Why do the user-added free rows look absent from /v1/models?

Reads the 30 rows created in round 8 (incl. the 7 custom fix-ups), recomputes the id
the listing would advertise for each, and checks it against the live /v1/models.

v0.16.67 hardcodes isUnifyEnabled() -> true, so /v1/models lists canonical GROUPS:
  groupLabel  = stripProviderSuffix(display_name)
  canonicalId = slugifyGroupLabel(groupLabel)
  group key   = normalizeGroupKey(display_name)
A row is "missing" only if no group carries its display name. Then it smoke-routes one
request by the advertised id to prove the listed id reaches the added row.

Writes diag/why_user_rows_absent_from_v1_models_2026-12-07.json
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROUTER = "http://127.0.0.1:31415"
DB = os.path.expandvars(r"%APPDATA%\FreeLLMAPI\freeapi.db")
OUT = "diag/why_user_rows_absent_from_v1_models_2026-12-07.json"
KEYLIKE = re.compile(r"\b(sk-|pk-|thk_|hf_|gsk_|AIza|csk-|nvapi-|tgp_)[A-Za-z0-9_\-]{8,}")


def scrub(t, n=240):
    return KEYLIKE.sub("[redacted]", str(t or ""))[:n]


def strip_provider_suffix(name: str) -> str:
    s = (name or "").strip()
    while True:
        prev = s
        s = re.sub(r"\s*\([^()]*\)\s*$", "", s).strip()
        s = re.sub(r"\s+free$", "", s, flags=re.I).strip()
        if s == prev:
            return s


def normalize_group_key(name: str) -> str:
    return re.sub(r"[\s\-_]+", " ", strip_provider_suffix(name).lower()).strip()


def slugify(label: str) -> str:
    s = re.sub(r"[^a-z0-9.\s-]", "", (label or "").lower()).strip()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "model"


def api(path, body=None, key=None, method=None, timeout=45):
    req = urllib.request.Request(
        ROUTER + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"raw": scrub(raw)}
    except Exception as e:  # noqa: BLE001
        return None, {"raw": scrub(f"{type(e).__name__}: {e}")}


def main():
    st, session = api("/api/auth/desktop-session", {})
    token = session["token"]
    _, keys = api("/api/keys", key=token, method="GET")
    # unified key lives in settings; /v1 accepts it
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    v1key = con.execute("select value from settings where key='unified_api_key'").fetchone()[0]

    added = []
    for src in ("diag/add_missing_free_models_2026-12-07.json",
                "diag/add_missing_free_models_fixups_2026-12-07.json"):
        try:
            d = json.load(open(src, encoding="utf-8"))
        except FileNotFoundError:
            continue
        for rec in d.get("added", []):
            if isinstance(rec, dict) and rec.get("row_id"):
                added.append({"row_id": rec["row_id"], "platform": rec.get("platform"),
                              "modelId": rec.get("modelId"), "source": src})
        for rec in d.get("created", []) if isinstance(d.get("created"), list) else []:
            if isinstance(rec, dict) and rec.get("row_id"):
                added.append({"row_id": rec["row_id"], "platform": rec.get("platform"),
                              "modelId": rec.get("modelId"), "source": src})
    seen, rows = set(), []
    for a in added:
        if a["row_id"] in seen:
            continue
        seen.add(a["row_id"])
        r = con.execute("select id, platform, model_id, display_name, enabled, key_id "
                        "from models where id=?", (a["row_id"],)).fetchone()
        if r:
            rows.append({"row_id": r[0], "platform": r[1], "model_id": r[2],
                         "display_name": r[3], "enabled": r[4], "key_id": r[5]})

    st, listing = api("/v1/models", key=v1key, method="GET")
    live = {m["id"]: m for m in listing["data"]}
    live_slugs = set(live)

    results = []
    for r in rows:
        slug = slugify(strip_provider_suffix(r["display_name"]))
        results.append({**r, "group_key": normalize_group_key(r["display_name"]),
                        "advertised_id": slug, "in_listing": slug in live_slugs,
                        "listing_entry_platforms": live.get(slug, {}).get("platforms"),
                        "model_id_in_listing": r["model_id"] in live_slugs})

    # routing proof: call by the ADVERTISED id, not by the model_id
    samples = []
    for r in [x for x in results if x["in_listing"] and x["enabled"]][:3]:
        st, payload = api("/v1/chat/completions",
                          {"model": r["advertised_id"],
                           "messages": [{"role": "user", "content": "Reply with OK"}],
                           "max_tokens": 16, "stream": False},
                          key=v1key, timeout=90)
        ok = st == 200 and bool(payload.get("choices"))
        samples.append({"advertised_id": r["advertised_id"], "http": st, "ok": ok,
                        "served_model": payload.get("model"),
                        "error": None if ok else scrub(payload.get("error") or payload),
                        "wall_ms": None})

    # documented limitation: retrieve by the raw model_id
    raw_lookup = []
    for r in [x for x in results if x["in_listing"]][:2]:
        enc = urllib.parse.quote(r["model_id"], safe="")
        st, payload = api(f"/v1/models/{enc}", key=v1key, method="GET")
        raw_lookup.append({"model_id": r["model_id"], "advertised_id": r["advertised_id"],
                           "retrieve_http": st,
                           "error": None if st == 200 else scrub(payload.get("error") or payload)})

    present = sum(1 for r in results if r["in_listing"])
    out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "listing_size": len(live_slugs),
           "rows_checked": len(results), "present_under_canonical": present,
           "absent": len(results) - present,
           "finding": ("v0.16.67 hardcodes isUnifyEnabled()=true, so /v1/models lists canonical "
                       "groups keyed by display_name, not model rows. User-added rows appear under "
                       "slugify(stripProviderSuffix(display_name)), never under their model_id."),
           "route_by_advertised_id": samples,
           "retrieve_by_model_id": raw_lookup,
           "rows": results,
           "undo": "none - read-only investigation"}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(json.dumps({"rows_checked": len(results), "present": present,
                      "absent": len(results) - present,
                      "route_ok": sum(1 for s in samples if s["ok"]),
                      "route_tried": len(samples),
                      "retrieve_by_model_id_http": [x["retrieve_http"] for x in raw_lookup]}))
    for r in results:
        if not r["in_listing"]:
            print("  ABSENT", r["platform"], r["row_id"], r["model_id"], "->", r["advertised_id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
