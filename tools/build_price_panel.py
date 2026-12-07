#!/usr/bin/env python3
"""Build the local OHLC price panels the ledger reconciliation reads.

Two panels, same symbol universe, two price bases:

  --panel adj   yfinance auto_adjust=True   (dividend/split ADJUSTED closes)
  --panel raw   yfinance auto_adjust=False, actions=False  (UNADJUSTED, as traded)

Why two: the review ledger mixes engines that stamp adjusted prices with engines that
stamp the raw price of the day (bonds/ETFs held across distributions). Judging a raw
stamp against an adjusted bar manufactures a violation, and judging an adjusted stamp
against a raw bar does the same in reverse. tools/ledger_reconcile.py picks the panel
whose closes reproduce the engine's own stamped prices and reports which panel it used.

The panel is local and not committed; the manifest (per-file sha256 + fetch params) is
what a review pins when quoting a number.

    python tools/build_price_panel.py --panel raw --out ../diag/edge/data_raw
    python tools/build_price_panel.py --panel raw --out DIR --symbols SPY TLT BTC-USD

Exit 0 on success, 1 if any requested symbol failed every attempt (the manifest still
records which ones, so a partial panel is legible rather than silent).
"""
from __future__ import annotations

import argparse, csv, hashlib, json, os, sys, time

DEFAULT_START = "2003-01-01"

ALIASES = {
    "BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD", "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD", "LTCUSDT": "LTC-USD", "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD",
    "ETH": "ETH-USD", "BTC": "BTC-USD", "SOL": "SOL-USD", "TRX": "TRX-USD",
}


def stem(sym: str) -> str:
    return str(sym).replace("=X", "_X").replace("=F", "_F")


def yf_symbol(stem_name: str) -> str:
    if stem_name.startswith("IDX_"):
        return "^" + stem_name[4:]
    if stem_name.endswith("_X"):
        return stem_name[:-2] + "=X"
    if stem_name.endswith("_F"):
        return stem_name[:-2] + "=F"
    return stem_name


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_one(ticker: str, start: str, adjust: bool):
    import yfinance as yf
    kw = dict(start=start, auto_adjust=adjust, progress=False, threads=False)
    if not adjust:
        kw["actions"] = False
    df = yf.download(ticker, **kw)
    if df is None or len(df) == 0:
        return None
    if hasattr(df.columns, "levels"):
        df.columns = df.columns.droplevel(1)
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    return df if len(df) else None


def write_csv(df, path: str) -> int:
    rows = 0
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh)
        w.writerow(["Date", "Open", "High", "Low", "Close", "Volume"])
        for idx, r in df.iterrows():
            d = idx.strftime("%Y-%m-%d")
            vol = r.get("Volume")
            try:
                vol = int(vol) if vol == vol else 0
            except (TypeError, ValueError):
                vol = 0
            w.writerow([d, round(float(r["Open"]), 6), round(float(r["High"]), 6),
                        round(float(r["Low"]), 6), round(float(r["Close"]), 6), vol])
            rows += 1
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", choices=("adj", "raw"), required=True)
    ap.add_argument("--out", required=True, help="output directory (created)")
    ap.add_argument("--symbols", nargs="*", default=None,
                    help="ledger symbols; default = every CSV already in --ref")
    ap.add_argument("--ref", default=None,
                    help="reference panel dir whose file stems define the universe")
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--retries", type=int, default=2)
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    adjust = args.panel == "adj"

    syms = args.symbols
    if not syms:
        ref = args.ref
        if ref is None:
            other = "data_raw" if not adjust else "data"
            ref = os.path.join(os.path.dirname(os.path.abspath(args.out)), other)
            if os.path.abspath(ref) == os.path.abspath(args.out):
                ref = None
        if ref and os.path.isdir(ref):
            syms = [os.path.splitext(f)[0] for f in sorted(os.listdir(ref)) if f.endswith(".csv")]
        if not syms:
            print("ERROR: no --symbols and no reference panel", file=sys.stderr)
            return 2

    manifest = {"panel": args.panel, "adjust": adjust, "start": args.start,
                "source": "yfinance", "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "files": {}, "failed": []}
    for sym in syms:
        st = stem(ALIASES.get(sym, sym))
        base = ALIASES.get(sym, st)
        tick = yf_symbol(base if sym in ALIASES else st)
        target = os.path.join(args.out, st + ".csv")
        rows = None
        err = ""
        for attempt in range(1 + args.retries):
            try:
                df = fetch_one(tick, args.start, adjust)
                if df is not None and len(df):
                    rows = write_csv(df, target)
                    break
                err = "empty frame"
            except Exception as e:
                err = "%s: %s" % (type(e).__name__, e)
            time.sleep(1.5 * (attempt + 1))
        if rows is None:
            manifest["failed"].append({"symbol": sym, "ticker": tick, "error": err[:200]})
            print("FAIL %-12s (%s) %s" % (sym, tick, err[:120]))
            continue
        with open(target, encoding="utf-8") as fh:
            lines = fh.readlines()
        manifest["files"][st] = {"sha256": sha256(target), "rows": rows,
                                 "first": lines[1][:10] if len(lines) > 1 else None,
                                 "last": lines[-1][:10] if len(lines) > 1 else None}
        print("ok   %-12s (%s) rows=%d" % (sym, tick, rows))

    man_path = os.path.join(args.out, "manifest.json")
    with open(man_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=1, sort_keys=True)
    joined = hashlib.sha256("".join("%s:%s" % (k, v["sha256"]) for k, v in sorted(manifest["files"].items())).encode()).hexdigest()
    print("\npanel=%s files=%d failed=%d" % (args.panel, len(manifest["files"]), len(manifest["failed"])))
    print("manifest=%s sha256=%s panel_hash=%s" % (man_path, sha256(man_path)[:16], joined[:16]))
    return 0 if not manifest["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
