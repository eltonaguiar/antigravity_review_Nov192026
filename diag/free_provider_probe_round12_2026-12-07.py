"""Round 12: keyless liveness probe of card-free providers not yet in the fleet.

Every request is unauthenticated, so a 401 proves the host is live and demands a
key; it does NOT prove a free allowance exists. A 200 proves the listing is
public, which (SambaNova lesson) says nothing about entitlement either.
"""
import json
import pathlib
import re
import sqlite3
import urllib.error
import urllib.request

DB = r"C:\Users\zerou\AppData\Roaming\FreeLLMAPI\freeapi.db"
OUT = pathlib.Path("diag/free_provider_probe_round12_2026-12-07.json")

CANDS = [
    ("FreeInference (Harvard)", "https://freeinference.org/v1", "email signup, no card, quota unpublished"),
    ("Kado", "https://api.kado.so/v1", "1000 req/day/end user, 60 RPM"),
    ("OpenTyphoon", "https://api.opentyphoon.ai/v1", "200 RPM text, no daily cap published"),
    ("BazaarLink", "https://api.bazaarlink.ai/v1", "60 weighted units/day no credit"),
    ("Synap402 (Linkrra)", "https://synap402.com/v1", "100k tokens/day first 7 days, 50 req/day"),
    ("Agnes AI", "https://apihub.agnes-ai.com/v1", "~30 RPM, email signup"),
    ("Z.AI GLM", "https://api.z.ai/api/paas/v4", "~1000 req/day Flash, ~1 RPS"),
    ("LLM7.io", "https://api.llm7.io/v1", "token quota unpublished"),
    ("SiliconFlow", "https://api.siliconflow.com/v1", "$1 signup credit"),
    ("Felo API", "https://openapi.felo.ai/v1", "20 zero-priced models"),
    ("Qiniu Conatus", "https://openai.qiniu.com/v1", "campaign to 2026-12-31"),
    ("Hanzo AI", "https://api.hanzo.ai/v1", "kimi no longer free, rest unclear"),
    ("Friendli AI", "https://inference.friendli.ai/v1", "GLM no longer free"),
    ("SEA-LION (held)", "https://api.sea-lion.ai/v1", "control: already keyed here"),
    ("OrcaRouter (held)", "https://api.orcarouter.ai/v1", "control: already keyed here"),
    ("Dahl (wired)", "https://inference.dahl.global/v1", "control: wired this round"),
]


def host_of(u):
    m = re.match(r"https?://([^/]+)", u or "")
    return (m.group(1).lower() if m else "")


def fleet():
    con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    keys = con.execute("select id, platform, base_url from api_keys").fetchall()
    con.close()
    return keys


def probe(url):
    req = urllib.request.Request(url.rstrip("/") + "/models",
                                 headers={"Accept": "application/json",
                                          "User-Agent": "free-provider-probe/12"})
    rec = {"url": url.rstrip("/") + "/models"}
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read(300_000)
            rec["status"] = r.status
    except urllib.error.HTTPError as e:
        rec["status"] = e.code
        rec["error_body"] = e.read(600).decode("utf-8", "replace")
        return rec
    except Exception as e:  # noqa: BLE001
        rec["status"] = "ERR"
        rec["error_body"] = f"{type(e).__name__}: {e}"[:200]
        return rec
    try:
        d = json.loads(body)
        ids = [m.get("id") for m in (d.get("data") or d.get("models") or []) if isinstance(m, dict)]
        ids = [i for i in ids if i]
        rec["model_count"] = len(ids)
        rec["sample"] = ids[:6]
    except Exception:
        rec["model_count"] = None
        rec["sample"] = []
    return rec


def main():
    keys = fleet()
    held = {host_of(k[2]) for k in keys if k[2] and k[2].startswith("http")}
    plats = {k[1].lower() for k in keys}
    out = {"schema": "free-provider-probe-round12/v1",
           "method": "unauthenticated GET <base>/models",
           "fleet_hosts": len(held), "candidates": {}}
    for name, base, note in CANDS:
        c = probe(base)
        h = host_of(base)
        c["host"] = h
        c["in_fleet_by_host"] = h in held
        c["note"] = note
        out["candidates"][name] = c
        print("%-24s %-4s models=%-5s fleet=%-5s %s" % (
            name, str(c["status"])[:4], c.get("model_count"), c["in_fleet_by_host"], base))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    new = {k: v for k, v in out["candidates"].items()
           if not v["in_fleet_by_host"] and v["status"] in (200, 401, 403)}
    print("\nNOT IN FLEET + HOST LIVE (%d):" % len(new))
    for k, v in new.items():
        print("  %-24s HTTP %-4s %s | %s" % (k, v["status"], v["host"], v["note"]))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
