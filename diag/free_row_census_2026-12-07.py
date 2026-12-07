#!/usr/bin/env python3
"""Census the fleet for catalogue rows that look free, and pick one key per platform.

Read-only. Prints, per platform: free row count, enabled count, and the health of
the keys that could read that provider's /models. No credentials are read.
"""
from __future__ import annotations

import json
import os
import sqlite3
from collections import defaultdict

DB = os.path.join(os.environ["APPDATA"], "FreeLLMAPI", "freeapi.db")


def freeish(model_id: str) -> bool:
    low = (model_id or "").lower()
    return low.endswith(":free") or "/free" in low or low.endswith("-free") or "free" in low.split("/")[0]


def main() -> None:
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    print("=== api_keys columns ===")
    print([r[1] for r in conn.execute("pragma table_info(api_keys)")])
    print("=== models columns ===")
    print([r[1] for r in conn.execute("pragma table_info(models)")])
    print("=== tables ===")
    print([r[0] for r in conn.execute("select name from sqlite_master where type='table' order by 1")])

    rows = [dict(r) for r in conn.execute(
        "select id, platform, model_id, key_id, enabled from models order by platform, model_id")]
    per = defaultdict(lambda: {"free": [], "free_enabled": 0, "all": 0})
    for r in rows:
        per[r["platform"]]["all"] += 1
        if freeish(r["model_id"]):
            per[r["platform"]]["free"].append(r)
            if r["enabled"]:
                per[r["platform"]]["free_enabled"] += 1

    keys = [dict(r) for r in conn.execute(
        "select id, platform, status, base_url, last_health_error from api_keys order by platform, id")]
    keys_per = defaultdict(list)
    for k in keys:
        keys_per[k["platform"]].append(k)

    report = []
    for platform in sorted(per):
        entry = {
            "platform": platform,
            "free_rows": len(per[platform]["free"]),
            "free_enabled": per[platform]["free_enabled"],
            "all_rows": per[platform]["all"],
            "keys": [{"id": k["id"], "status": k["status"],
                      "base_url_override": bool(k["base_url"])} for k in keys_per.get(platform, [])],
            "free_ids": [{"id": r["id"], "model_id": r["model_id"], "enabled": r["enabled"]}
                         for r in per[platform]["free"]],
        }
        report.append(entry)

    active = [e for e in report if e["free_rows"] > 0]
    print(f"=== {len(active)} platforms hold free-looking rows (of {len(report)}) ===")
    for e in active:
        statuses = ", ".join(f"{k['id']}:{k['status']}" for k in e["keys"]) or "NO KEY"
        print(f"{e['platform']:14} free={e['free_rows']:3d} on={e['free_enabled']:3d} "
              f"rows={e['all_rows']:4d} keys[{statuses}]")
    with open("diag/free_row_census_2026-12-07.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
    print("wrote diag/free_row_census_2026-12-07.json")


if __name__ == "__main__":
    main()
