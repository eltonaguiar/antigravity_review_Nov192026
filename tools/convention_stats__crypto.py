#!/usr/bin/env python3
"""Per-strategy convention stats for CRYPTO + MEMECOIN slice (next-open fill).

Same measurement as tools/convention_stats__equity_etf.py, restricted to
CRYPTO and MEMECOIN strategies with >=30 canonical trades, with one extra
column: mean_duration_days (exit_ts minus entry_ts, in days, averaged over all
canonical trades, including rows dropped by the one-bar minimum) so same-date
rows can be recognised as intraday holds rather than zero-duration errors.

Fill convention (docs/fill_convention.md, tools/convention_recompute__paid.py):
  entry = open of first bar strictly after entry_ts date
  exit  = open of first bar strictly after exit_ts date   (flip sign for SHORT)
  excluded when either bar is missing OR exit bar is not strictly after the
  entry bar (one-bar minimum; no same-bar entry/exit).

Writes docs/convention_stats__crypto.json only. Stdlib-only.
"""
from __future__ import annotations

import bisect
import csv
import json
import math
import os
import statistics
from collections import defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
TRADES_JSON = os.path.join(DOCS, "all_trades_canonical.json")
STRATEGIES_JSON = os.path.join(DOCS, "strategies.json")
PRICE_DATA = r"C:/Users/zerou/diag/edge/data"
OUT_JSON = os.path.join(DOCS, "convention_stats__crypto.json")

ASSET_CLASSES = ("CRYPTO", "MEMECOIN")
MIN_TRADES = 30

# DSR benchmark constants (same values as docs/dsr_sensitivity.json)
G = 0.5772156649            # Euler-Mascheroni
E = 2.718281828459045       # Euler's number
SD_CS = 0.166585783827532   # cross-sectional sd of per-trade Sharpe
N_TRIALS = 296
DSR_THRESHOLD = 0.95

CRYPTO_MAP = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD"}


def phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def phinv(p):
    """Inverse standard-normal CDF (Acklam approximation)."""
    a = [-39.69683028665376, 220.9460984245205, -275.9285104469687,
         138.3577518672690, -30.66479806614716, 2.506628277459239]
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866,
         66.80131188771972, -13.28068155288572]
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838,
         -2.549732539343734, 4.374664141464968, 2.938163982698783]
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996,
         3.754408661907416]
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) \
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q \
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) \
        / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)


def sr0_benchmark():
    return SD_CS * ((1.0 - G) * phinv(1.0 - 1.0 / N_TRIALS)
                    + G * phinv(1.0 - 1.0 / (N_TRIALS * E)))


def price_filename(sym):
    if sym in CRYPTO_MAP:
        return CRYPTO_MAP[sym] + ".csv"
    return sym.replace("=X", "_X").replace("=F", "_F") + ".csv"

def load_prices(sym):
    path = os.path.join(PRICE_DATA, price_filename(sym))
    if not os.path.exists(path):
        return None
    dates, opens = [], []
    with open(path, encoding="utf-8-sig", errors="ignore") as fh:
        for row in csv.DictReader(fh):
            try:
                dates.append(row["Date"][:10])
                opens.append(float(row["Open"]))
            except (KeyError, TypeError, ValueError):
                continue
    if not dates:
        return None
    pairs = sorted(zip(dates, opens))
    return [p[0] for p in pairs], [p[1] for p in pairs]

def next_open_pct(trade, bars):
    """Return next-open percent return for a trade, or None if excluded."""
    e_d = trade["entry_ts"][:10]
    x_d = trade["exit_ts"][:10]
    dates, opens = bars
    iB = bisect.bisect_right(dates, e_d)
    jB = bisect.bisect_right(dates, x_d)
    if iB >= len(dates) or jB >= len(dates) or jB <= iB:
        return None
    gross_pct = (opens[jB] / opens[iB] - 1.0) * 100.0
    side = str(trade.get("side") or "LONG").upper()
    if side.startswith("SHORT"):
        gross_pct = -gross_pct
    return gross_pct

def parse_instant(value):
    """Parse ledger timestamps (date, 'YYYY-MM-DD HH:MMZ', ISO) to naive UTC."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z") or text.endswith("z"):
        text = text[:-1] + "+00:00"
    if " " in text:
        text = text.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt

def duration_days(trade):
    """exit_ts minus entry_ts in days; None if a timestamp cannot be parsed."""
    entry = parse_instant(trade.get("entry_ts"))
    exit_ = parse_instant(trade.get("exit_ts"))
    if entry is None or exit_ is None:
        return None
    return (exit_ - entry).total_seconds() / 86400.0

def main():
    with open(STRATEGIES_JSON, encoding="utf-8") as fh:
        hub = json.load(fh)
    id2ac = {row["id"]: row.get("asset_class") for row in hub["rows"]}

    with open(TRADES_JSON, encoding="utf-8") as fh:
        trades = json.load(fh)["trades"]

    by_strategy = defaultdict(list)
    for t in trades:
        if id2ac.get(t["strategy_id"]) in ASSET_CLASSES:
            by_strategy[t["strategy_id"]].append(t)

    price_cache = {}
    sr0 = sr0_benchmark()

    reports = {}
    for sid in sorted(by_strategy):
        st = by_strategy[sid]
        n_total = len(st)
        if n_total < MIN_TRADES:
            continue
        recorded, nx = [], []
        durs = [duration_days(t) for t in st]
        for t in st:
            sym = t["symbol"]
            if sym not in price_cache:
                price_cache[sym] = load_prices(sym)
            bars = price_cache[sym]
            if bars is None:
                continue
            g = next_open_pct(t, bars)
            if g is None:
                continue
            try:
                net = float(t["net_pct"])
            except (TypeError, ValueError):
                continue
            recorded.append(net)
            nx.append(g)

        n_matched = len(nx)
        rec = {
            "n_total": n_total,
            "n_matched": n_matched,
            "n_dropped": n_total - n_matched,
            "mean_net_recorded_pct": None,
            "mean_next_open_pct": None,
            "t_next_open": None,
            "sr_next_open": None,
            "dsr_296": None,
            "flips_sign": False,
            "mean_duration_days": None,
        }
        valid_durs = [d for d in durs if d is not None]
        if valid_durs:
            rec["mean_duration_days"] = statistics.mean(valid_durs)
        if n_matched >= 1:
            m_rec = statistics.mean(recorded)
            m_nx = statistics.mean(nx)
            rec["mean_net_recorded_pct"] = m_rec
            rec["mean_next_open_pct"] = m_nx
        if n_matched >= 2:
            sd_nx = statistics.stdev(nx)
            if sd_nx > 0.0:
                sr = m_nx / sd_nx
                rec["sr_next_open"] = sr
                rec["t_next_open"] = sr * math.sqrt(n_matched)
                z = [(v - m_nx) / sd_nx for v in nx]
                skew = sum(v ** 3 for v in z) / n_matched
                kurt = sum(v ** 4 for v in z) / n_matched
                denom = math.sqrt(max(1e-9, 1.0 - skew * sr
                                      + (kurt - 1.0) / 4.0 * sr * sr))
                rec["dsr_296"] = phi((sr - sr0) * math.sqrt(n_matched - 1) / denom)
            rec["flips_sign"] = bool(m_rec > 0.0 and m_nx <= 0.0)
        reports[sid] = rec

    flips = [sid for sid, r in reports.items() if r["flips_sign"]]
    survivors = [sid for sid, r in reports.items()
                 if r["dsr_296"] is not None and r["dsr_296"] >= DSR_THRESHOLD]
    dropped_total = sum(r["n_dropped"] for r in reports.values())
    matched_total = sum(r["n_matched"] for r in reports.values())

    summary = {
        "strategies": len(reports),
        "n_total": sum(r["n_total"] for r in reports.values()),
        "n_matched": matched_total,
        "dropped_total": dropped_total,
        "flips": len(flips),
        "survivors_dsr95": len(survivors),
    }

    out = {
        "strategies": reports,
        "flips": flips,
        "survivors_dsr95": survivors,
        "summary": summary,
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, allow_nan=False)

    print(json.dumps(summary))

if __name__ == "__main__":
    main()
