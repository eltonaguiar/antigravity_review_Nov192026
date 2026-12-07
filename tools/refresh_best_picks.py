#!/usr/bin/env python3
"""Re-mark docs/best_picks.json against live prices, without touching the votes.

The file is a HISTORICAL record: on 2026-11-23/24 nineteen agent entries filed 73
picks and this file holds the consensus per class. Nothing can "refresh" a vote,
and re-stamping `generated_utc` to now would turn a two-week-old opinion into a
false freshness claim - the exact bug this pipeline exists to prevent.

So the vote block is frozen and only two things change:
  * `remark`        - the live price of each consensus symbol and its change since
                      the vote date, i.e. what "holding that pick" did. Fresh data,
                      clearly labelled as a re-mark, never as a new vote.
  * `staleness`     - computed from the vote age, replacing the hand-written block
                      that said no builder existed (that sentence is no longer true).

`generated_utc` therefore still reads 2026-11-24T10:42Z. That is deliberate: any
generic reader of this artifact should keep seeing a historical date.

The frozen vote rows are first copied to docs/data/contest_round01_2026-11-23.json
so a later rewrite cannot silently lose them.

Usage:
    python tools/refresh_best_picks.py [--check] [--dry-run]

Exit codes: 0 ok, 2 no symbol could be priced, 4 artifact shape unexpected.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICKS = ROOT / "docs" / "best_picks.json"
FROZEN = ROOT / "docs" / "data" / "contest_round01_2026-11-23.json"

# Vote symbol -> Yahoo symbol. A proxy is flagged in the artifact; it is never
# presented as the vote instrument itself.
SYMBOL_MAP = {
    "AAPL": ("AAPL", False),
    "SPY": ("SPY", False),
    "SGOV": ("SGOV", False),
    "VTSAX": ("VTSAX", False),
    "BTCUSD": ("BTC-USD", False),
    "EURUSD": ("EURUSD=X", False),
    "XAUUSD": ("GC=F", True),  # front-month gold future as the XAU proxy
}


def utcnow() -> str:
    return dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def parse_day(stamp: str) -> dt.date:
    return dt.date.fromisoformat(stamp[:10])


def load() -> dict:
    data = json.loads(PICKS.read_text(encoding="utf-8"))
    if not isinstance(data.get("rows"), list) or not data.get("generated_utc"):
        raise ValueError("best_picks.json: expected 'rows' and 'generated_utc'")
    return data


def freeze_votes(data: dict) -> None:
    """Write the immutable contest record once; never overwrite an existing one."""
    if FROZEN.exists():
        return
    payload = {
        "_doc": "Frozen contest votes. Written once by tools/refresh_best_picks.py from "
                "docs/best_picks.json; this file is the immutable input to that view and "
                "must not be rewritten when prices change.",
        "generated_utc": data["generated_utc"],
        "note": data.get("note"),
        "rows": data["rows"],
    }
    write_atomic(FROZEN, json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
    log("froze contest votes to %s" % FROZEN)


def price_symbols(yf, vote_date: dt.date) -> tuple:
    start = vote_date - dt.timedelta(days=7)
    remarks, failures = {}, {}
    for vote_sym, (yahoo_sym, is_proxy) in SYMBOL_MAP.items():
        try:
            hist = None
            last_err = None
            for attempt in range(3):
                try:
                    hist = yf.Ticker(yahoo_sym).history(
                        start=start.isoformat(), interval="1d", auto_adjust=True)
                    break
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
                    time.sleep(2 * (attempt + 1))
            if hist is None or len(hist) == 0:
                raise RuntimeError("no history (%s)" % (last_err or "empty frame"))
            close = hist["Close"].dropna()
            if len(close) == 0:
                raise RuntimeError("no closes")
            base = close[close.index.date <= vote_date]
            base_px = float(base.iloc[-1]) if len(base) else None
            last_px = float(close.iloc[-1])
            remarks[vote_sym] = {
                "yahoo_symbol": yahoo_sym,
                "proxy": is_proxy,
                "price": round(last_px, 4),
                "quote_date": str(close.index[-1].date()),
                "vote_date_price": round(base_px, 4) if base_px else None,
                "change_pct_since_vote": round((last_px / base_px - 1) * 100, 2) if base_px else None,
                "as_of": utcnow(),
            }
            log("priced %s -> %s %.4f" % (vote_sym, yahoo_sym, last_px))
        except Exception as exc:  # noqa: BLE001
            failures[vote_sym] = str(exc)
            log("WARN could not price %s (%s): %s" % (vote_sym, yahoo_sym, exc))
    return remarks, failures


def staleness_block(data: dict, remark_as_of: str) -> dict:
    vote_day = parse_day(data["generated_utc"])
    today = dt.datetime.now(tz=dt.timezone.utc).date()
    age_days = (today - vote_day).days
    return {
        "vote_as_of": data["generated_utc"],
        "vote_age_days": age_days,
        "status": "HISTORICAL - contest votes, never re-stamped",
        "remark_as_of": remark_as_of,
        "policy": (
            "The votes are a 2026-11-23 contest record and are deliberately frozen. Only the "
            "price re-mark refreshes. Any page showing this file must label it historical and "
            "must not derive a 'fresh' badge from this file's mtime."
        ),
        "refreshed_by": "tools/refresh_best_picks.py",
        "checked_utc": remark_as_of,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Re-mark the historical best-picks contest artifact.")
    ap.add_argument("--check", action="store_true", help="validate only, write nothing")
    ap.add_argument("--dry-run", action="store_true", help="print the new artifact, write nothing")
    args = ap.parse_args(argv)

    try:
        data = load()
    except (OSError, ValueError) as exc:
        log("FAIL %s" % exc)
        return 4

    vote_day = parse_day(data["generated_utc"])
    votes = data["rows"]

    if args.check:
        have = set(data.get("remark", {}))
        missing = [r["consensus_pick"] for r in votes
                   if r["consensus_pick"] in SYMBOL_MAP and r["consensus_pick"] not in have]
        print(json.dumps({"rows": len(votes), "unpriced": missing}))
        return 0 if not missing else 1

    import yfinance as yf

    remarks, failures = price_symbols(yf, vote_day)
    if not remarks:
        log("FAIL no symbol could be priced; artifact untouched")
        return 2

    now = utcnow()
    out = {
        "generated_utc": data["generated_utc"],          # frozen on purpose
        "view_built_utc": now,
        "note": data.get("note"),
        "rows": votes,
        "remark_as_of": now,
        "remark": remarks,
        "remark_failures": failures,
        "staleness": staleness_block(data, now),
        "provenance": {
            "rows": {"source": "docs/data/contest_round01_2026-11-23.json (frozen)", "as_of": data["generated_utc"]},
            "remark": {"source": "yfinance daily closes", "as_of": now},
        },
    }

    if args.dry_run:
        print(json.dumps(out, indent=1, ensure_ascii=False)[:4000])
        return 0

    freeze_votes(data)
    write_atomic(PICKS, json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    log("wrote %s: %d votes frozen, %d re-marked, %d unpriced"
        % (PICKS, len(votes), len(remarks), len(failures)))
    print(json.dumps({
        "ok": True,
        "vote_as_of": out["generated_utc"],
        "remark_as_of": now,
        "priced": len(remarks),
        "unpriced": sorted(failures),
        "max_abs_change_pct": max(abs(v["change_pct_since_vote"] or 0) for v in remarks.values()),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
