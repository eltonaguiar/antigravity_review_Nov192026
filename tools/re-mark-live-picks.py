#!/usr/bin/env python3
"""
re-mark-live-picks.py — refresh yfinance daily closes on docs/data/live_picks_tracker.json

Fixes the 27h+ ownership gap where nothing updated the tracker's marks
(as_of_utc / checked_utc / marks_source stayed at 2026-12-07/08).

Logic (schema live-picks-tracker/v2):
  - For every priced pick with a fetchable ticker, pull the latest non-NaN
    yfinance daily close and update mark_px / mark_date / pnl_pct.
  - Action rule (matches live_picks_book): EXIT iff daily close <= stop_px,
    HOLD otherwise; stop_px held fixed at entry (2xATR14) per schema v2.
  - Status set to STOP_BREACHED when close <= stop_px.
  - Synthetic baskets with no ticker (e.g. USD basket) are kept as-is and
    logged under not_refreshed.
  - Finally stamp marks_source / marks_coverage / refreshed_utc / as_of_utc and
    write the tracker atomically. as_of_utc is the timestamp of the marks now in
    the file: it is what the derived view publishes as source_as_of and what
    tools/check_picks_guard.py measures staleness against. Exit 0 on success;
    nonzero on failure.

Usage:
  python re-mark-live-picks.py [--path docs/data/live_picks_tracker.json]
"""
import argparse
import datetime
import json
import os
import sys
import time

import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PATH = os.path.join(ROOT, "docs", "data", "live_picks_tracker.json")
NOW = datetime.datetime.now(datetime.timezone.utc)

# Symbols that are synthetic and have no listed ticker (never fetchable).
SYNTHETIC = {"USD basket (EUR GBP AUD NZD JPY CHF CAD SEK NOK)"}

# "Forward quotes not available" guard: treat all-NaN as "no new mark".
def latest_close(ticker: str, max_days: int = 5) -> tuple[float, str] | None:
    try:
        t = yf.Ticker(ticker)
        h = t.history(period=f"{max_days}d", auto_adjust=False)
    except Exception:
        return None
    if h is None or h.empty or "Close" not in h.columns:
        return None
    closes = h["Close"].dropna()
    if closes.empty:
        return None
    last = closes.iloc[-1]
    last_date = closes.index[-1].date().isoformat()
    return float(last), last_date


def remark(pick: dict) -> dict:
    """Return (updated_pick, new_mark_date or None)."""
    sym = pick.get("symbol", "")
    if sym in SYNTHETIC:
        return pick, None
    ticker = sym.replace("=", "-").split("-")[0] if sym else None
    res = latest_close(ticker) if ticker else None
    if not res:
        return pick, None
    close, close_date = res
    entry = pick.get("entry_px")
    stop = pick.get("stop_px") or pick.get("stop")
    # pnl vs entry
    pnl = None
    if isinstance(entry, (int, float)) and entry:
        pnl = round((close - entry) / entry * 100, 3)
    pick["mark_px"] = close
    pick["mark_date"] = close_date
    pick["pnl_pct"] = pnl
    pick["pnl_basis"] = "mark_to_market"
    pick["mark_source"] = "yfinance daily close (re-mark script)"
    # action rule: EXIT iff daily close <= stop_px
    breached = isinstance(stop, (int, float)) and close <= stop
    pick["stop_breached"] = bool(breached)
    pick["status"] = "STOP_BREACHED" if breached else "ACTIVE"
    pick["action"] = "EXIT" if breached else "HOLD"
    pick["action_basis"] = f"close {close_date}"
    pick["breach_kind"] = "close below stop" if breached else None
    pick["stop_breach_reason"] = (
        f"mark {close} below stop {stop}" if breached and isinstance(stop, (int, float)) else None
    )
    return pick, close_date


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--path", default=DEFAULT_PATH)
    args = ap.parse_args()

    path = args.path
    if not os.path.exists(path):
        print(f"tracker not found: {path}", file=sys.stderr)
        return 2

    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)

    picks = data.get("picks", [])
    updated_symbols = []
    not_refreshed = []
    marked_dates = set()

    for p in picks:
        sym = p.get("symbol", "")
        if sym in SYNTHETIC:
            not_refreshed.append({
                "symbol": sym,
                "mark_date": p.get("mark_date"),
                "why": "synthetic basket; no listed ticker",
            })
            continue
        new_pick, close_date = remark(p)
        if close_date:
            updated_symbols.append(sym)
            marked_dates.add(close_date)

    data["picks"] = picks
    if marked_dates:
        # Stamp the moment these closes were written; a derived view built afterwards
        # must carry a `generated` at or after this, never before it.
        data["as_of_utc"] = NOW.isoformat(timespec="seconds")
    data["checked_utc"] = NOW.isoformat(timespec="seconds")
    data["marks_source"] = "yfinance daily closes, recomputed %s" % NOW.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    data["marks_coverage"] = {
        "refreshed_utc": NOW.isoformat(timespec="seconds"),
        "refreshed_symbols": updated_symbols,
        "refreshed_rows": len(updated_symbols),
        "kept_from_morning_scan": [],
        "not_refreshed": not_refreshed,
        "mark_dates_seen": sorted(marked_dates),
    }

    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)

    print(f"re-marked {len(updated_symbols)} symbols in {path}")
    print(f"  marks_source: {data['marks_source']}")
    print(f"  mark dates: {sorted(marked_dates)}")
    print(f"  as_of_utc: {data['as_of_utc']}")
    print(f"  not refreshed: {len(not_refreshed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
