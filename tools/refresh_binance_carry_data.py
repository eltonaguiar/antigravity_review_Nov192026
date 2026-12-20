#!/usr/bin/env python3
"""Refresh the in-repo Binance inputs used by the slot-5 crypto funding-carry marks.

The forward ledger (tools/risk_product_ledger.py --slot crypto_funding_carry) reads:
  data/binance_funding/{SYM}.csv          (fundingTime,fundingRate,markPrice)
  data/binance_klines/{SYM}_spot.csv      (openTime,close)
  data/binance_klines/{SYM}_perp.csv      (openTime,close)

Those files are point-in-time snapshots; nothing else in the repo advances them. This script
appends only rows newer than the last stored timestamp (idempotent, sorted, de-duplicated) from
the public Binance market-data endpoints, so the monthly mark on the 15th sees settled daily
bars and funding events up to the previous UTC day.

Host note (2026-12-20): GitHub-hosted runners are in the US, where Binance answers
fapi.binance.com and api.binance.com with HTTP 451 (geo-blocked), so the scheduled monthly
workflow failed before it could append a single mark (verified on run 50569886405). The
www.binance.com edge serves the same /fapi/v1 and /api/v3 public market-data paths (verified
from a runner on run 50570164503), so that is the default base for both clients; override
with BINANCE_FAPI_BASE / BINANCE_SAPI_BASE if the edge ever moves.

Usage:
    python tools/refresh_binance_carry_data.py            # append new rows in place
    python tools/refresh_binance_carry_data.py --dry-run  # fetch + report, write nothing
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT"]
FAPI = os.environ.get("BINANCE_FAPI_BASE", "https://www.binance.com").rstrip("/")
SAPI = os.environ.get("BINANCE_SAPI_BASE", "https://www.binance.com").rstrip("/")
DAY_MS = 86_400_000


def _get(url, params):
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(url + "?" + qs, headers={"User-Agent": "risk-product-marks/1.0"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:  # noqa: PERF203
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("GET %s?%s failed: %s" % (url, qs, last))


def _read_rows(path, key):
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write_rows(path, rows, fields, key):
    rows = sorted({int(r[key]): r for r in rows}.values(), key=lambda r: int(r[key]))
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    os.replace(tmp, path)
    return len(rows)


def refresh_funding(sym, dry_run, now_ms):
    path = os.path.join(ROOT, "data", "binance_funding", sym + ".csv")
    fields = ["fundingTime", "fundingRate", "markPrice"]
    old = _read_rows(path, "fundingTime")
    have = {int(r["fundingTime"]) for r in old}
    start = (max(have) + 1) if have else 0
    new = []
    while True:
        batch = _get(FAPI + "/fapi/v1/fundingRate",
                     {"symbol": sym, "startTime": start, "limit": 1000})
        if not batch:
            break
        for b in batch:
            t = int(b["fundingTime"])
            if t > now_ms:
                continue
            if t not in have:
                new.append({"fundingTime": str(t), "fundingRate": str(b["fundingRate"]), "markPrice": ""})
                have.add(t)
        if len(batch) < 1000:
            break
        start = int(batch[-1]["fundingTime"]) + 1
        if start > now_ms or len(new) > 20000:
            break
    if new and not dry_run:
        _write_rows(path, old + new, fields, "fundingTime")
    return len(new)


def refresh_klines(sym, side, dry_run, now_ms):
    base, prefix = (FAPI, "/fapi/v1/klines") if side == "perp" else (SAPI, "/api/v3/klines")
    path = os.path.join(ROOT, "data", "binance_klines", "%s_%s.csv" % (sym, side))
    fields = ["openTime", "close"]
    old = _read_rows(path, "openTime")
    have = {int(r["openTime"]) for r in old}
    start = (max(have) + DAY_MS) if have else 0
    new = []
    while True:
        batch = _get(base + prefix, {"symbol": sym, "interval": "1d", "startTime": start, "limit": 1000})
        if not batch:
            break
        for k in batch:
            ot, close, ct = int(k[0]), k[4], int(k[6])
            if ct > now_ms:          # unsettled bar (today's UTC candle is still open)
                continue
            if ot not in have:
                new.append({"openTime": str(ot), "close": str(close)})
                have.add(ot)
        if len(batch) < 1000:
            break
        start = int(batch[-1][0]) + DAY_MS
        if start > now_ms or len(new) > 20000:
            break
    if new and not dry_run:
        _write_rows(path, old + new, fields, "openTime")
    return len(new)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    a = ap.parse_args(argv)
    syms = [s.strip().upper() for s in a.symbols.split(",") if s.strip()]
    now_ms = int(time.time() * 1000)
    added = {"funding": 0, "spot": 0, "perp": 0}
    for sym in syms:
        try:
            n = refresh_funding(sym, a.dry_run, now_ms)
            added["funding"] += n
            print("%-8s funding +%d" % (sym, n))
            for side in ("spot", "perp"):
                n = refresh_klines(sym, side, a.dry_run, now_ms)
                added[side] += n
                print("%-8s %-5s +%d" % (sym, side, n))
        except Exception as e:  # surface and fail the job; never leave a half-truth "no new mark"
            print("ERROR %s: %s" % (sym, e), file=sys.stderr)
            return 1
    print(json.dumps({"dry_run": bool(a.dry_run), "symbols": syms, "added": added}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
