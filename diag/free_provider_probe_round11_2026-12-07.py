"""Round 11: live, keyless probe of remaining card-free candidates + fleet-duplicate check.

Read-only. No credential is used or printed: every request is an unauthenticated
GET <base>/models, which tells us whether the host is up and what it advertises,
NOT whether an account is entitled to it. That distinction is the SambaNova
lesson from round 10b, so the output labels each row accordingly.
"""
import json
import pathlib
import sqlite3
import urllib.error
import urllib.request

DB = r"C:\Users\zerou\AppData\Roaming\FreeLLMAPI\freeapi.db"
OUT = pathlib.Path("diag/free_provider_probe_round11_2026-12-07.json")

CANDIDATES = [
    ("CrowLLM", "https://crowllm.com/v1"),
    ("Sarvam AI", "https://api.sarvam.ai/v1"),
    ("HPC-AI", "https://api.hpc-ai.com/inference/v1"),
    ("Tencent TokenHub", "https://tokenhub.tencentmaas.com/v1"),
    ("Scaleway", "https://api.scaleway.ai/v1"),
    ("Dahl (control)", "https://inference.dahl.global/v1"),
    ("Gonka via custom/108 (control)", "https://proxy.gonkabroker.com/v1"),
]


def probe(base: str) -> dict:
    url = base.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "free-provider-probe/1"})
    rec = {"url": url}
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read(400_000)
            rec["status"] = r.status
    except urllib.error.HTTPError as e:
        body = e.read(2_000)
        rec["status"] = e.code
        rec["error_body"] = body.decode("utf-8", "replace")[:300]
        return rec
    except Exception as e:  # noqa: BLE001 - a probe records failures, it does not crash
        rec["status"] = "ERR"
        rec["error_body"] = f"{type(e).__name__}: {e}"[:300]
        return rec
    try:
        data = json.loads(body)
        ids = [m.get("id") for m in (data.get("data") or data.get("models") or []) if isinstance(m, dict)]
        rec["model_count"] = len(ids)
        rec["sample"] = [i for i in ids if i][:8]
    except Exception:
        rec["model_count"] = None
        rec["sample"] = []
        rec["note"] = "non-JSON body"
    return rec


def fleet_hosts() -> list[str]:
    con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    rows = con.execute(
        "select id, base_url from api_keys where base_url is not null and base_url <> ''"
    ).fetchall()
    con.close()
    return [f"key {i} {u}" for i, u in rows]


def main() -> int:
    result = {
        "schema": "free-provider-probe-round11/v1",
        "method": "unauthenticated GET <base>/models; proves liveness + listing only, not entitlement",
        "candidates": {},
    }
    for name, base in CANDIDATES:
        result["candidates"][name] = probe(base)
        c = result["candidates"][name]
        print("%-34s %-28s %s models=%s" % (name, str(c["status"])[:4], base, c.get("model_count")))
    hosts = fleet_hosts()
    result["fleet_base_urls"] = len(hosts)
    # duplicate check on host, not platform name: custom keys hide the vendor
    import re

    def host(u: str) -> str:
        m = re.match(r"https?://([^/]+)", u or "")
        return (m.group(1).lower() if m else "")

    held = {host(h.split(" ", 2)[2]) for h in hosts if len(h.split(" ", 2)) > 2}
    for name, base in CANDIDATES:
        h = host(base)
        result["candidates"][name]["fleet_host_present"] = h in held
        result["candidates"][name]["host"] = h
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote", OUT)
    for name, c in result["candidates"].items():
        print("  fleet_host_present", name, c.get("fleet_host_present"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
