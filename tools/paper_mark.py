#!/usr/bin/env python3
"""
Paper trading marker: reads picks file, checks price source for entry/exit signals,
appends events to ledger.jsonl.

Usage:
    python tools/paper_mark.py --once              # one-shot check
    python tools/paper_mark.py --daemon --interval 300  # run every 300s
    python tools/paper_mark.py --init              # seed PENDING events for new picks file
    python tools/paper_mark.py --once --dry-run    # show actions without writing

Price sources (set via env):
    PRICE_SOURCE=yfinance          # daily closes, free
    PRICE_SOURCE=polygon           # minute bars, needs POLYGON_API_KEY
    PRICE_SOURCE=alpaca            # minute bars, needs ALPACA_API_KEY/SECRET
    PRICE_SOURCE=csv               # static replay, needs PRICE_CSV_PATH

Exits 0 on success, 1 on error, 2 on "price source not configured".
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parent.parent
PAPER_DIR = ROOT / "paper_trading"
PICKS_FILE = PAPER_DIR / "picks_2026-12-10.json"
LEDGER_FILE = PAPER_DIR / "ledger.jsonl"

# ---- Price Source Adapters ----

class PriceSource:
    name = "base"
    def __init__(self, config: Dict[str, Any]):
        self.config = config
    def get_latest(self, symbol: str) -> Tuple[Optional[float], Optional[dt.datetime]]:
        """Return (price, timestamp) for most recent bar. Override in subclass."""
        raise NotImplementedError
    def get_history(self, symbol: str, lookback_days: int) -> List[Dict[str, Any]]:
        """Return list of {timestamp, open, high, low, close, volume}. Override."""
        raise NotImplementedError

class YFinanceSource(PriceSource):
    name = "yfinance"
    def __init__(self, config):
        super().__init__(config)
        try:
            import yfinance as yf
            self.yf = yf
        except ImportError:
            raise RuntimeError("yfinance not installed: pip install yfinance")
    def get_latest(self, symbol):
        ticker = self.yf.Ticker(symbol)
        hist = ticker.history(period="1d", interval="1d")
        if hist.empty:
            return None, None
        row = hist.iloc[-1]
        return float(row["Close"]), row.name.to_pydatetime()
    def get_history(self, symbol, lookback_days):
        ticker = self.yf.Ticker(symbol)
        hist = ticker.history(period=f"{lookback_days}d", interval="1d")
        return [
            {"timestamp": idx.to_pydatetime(), "open": float(r["Open"]), "high": float(r["High"]),
             "low": float(r["Low"]), "close": float(r["Close"]), "volume": int(r["Volume"])}
            for idx, r in hist.iterrows()
        ]

class PolygonSource(PriceSource):
    name = "polygon"
    def __init__(self, config):
        super().__init__(config)
        api_key = os.getenv("POLYGON_API_KEY")
        if not api_key:
            raise RuntimeError("POLYGON_API_KEY not set")
        try:
            from polygon import RESTClient
            self.client = RESTClient(api_key)
        except ImportError:
            raise RuntimeError("polygon-api-client not installed: pip install polygon-api-client")
    def get_latest(self, symbol):
        # Get last daily bar
        from polygon.rest.models import Agg
        aggs = list(self.client.get_aggs(symbol, 1, "day", limit=1))
        if not aggs:
            return None, None
        a = aggs[0]
        return float(a.close), dt.datetime.fromtimestamp(a.timestamp/1000, tz=dt.timezone.utc)
    def get_history(self, symbol, lookback_days):
        aggs = list(self.client.get_aggs(symbol, 1, "day", limit=lookback_days))
        return [
            {"timestamp": dt.datetime.fromtimestamp(a.timestamp/1000, tz=dt.timezone.utc),
             "open": float(a.open), "high": float(a.high), "low": float(a.low),
             "close": float(a.close), "volume": int(a.volume)}
            for a in aggs
        ]

class AlpacaSource(PriceSource):
    name = "alpaca"
    def __init__(self, config):
        super().__init__(config)
        api_key = os.getenv("ALPACA_API_KEY")
        api_secret = os.getenv("ALPACA_API_SECRET")
        if not api_key or not api_secret:
            raise RuntimeError("ALPACA_API_KEY/SECRET not set")
        try:
            import alpaca_trade_api as tradeapi
            self.api = tradeapi.REST(api_key, api_secret, base_url="https://paper-api.alpaca.markets")
        except ImportError:
            raise RuntimeError("alpaca-trade-api not installed: pip install alpaca-trade-api")
    def get_latest(self, symbol):
        bars = self.api.get_bars(symbol, "1Day", limit=1).df
        if bars.empty:
            return None, None
        row = bars.iloc[-1]
        return float(row["close"], row.name.to_pydatetime())
    def get_history(self, symbol, lookback_days):
        bars = self.api.get_bars(symbol, "1Day", limit=lookback_days).df
        return [
            {"timestamp": idx.to_pydatetime(), "open": float(r["open"]), "high": float(r["high"]),
             "low": float(r["low"]), "close": float(r["close"]), "volume": int(r["volume"])}
            for idx, r in bars.iterrows()
        ]

class CSVSource(PriceSource):
    name = "csv"
    def __init__(self, config):
        super().__init__(config)
        csv_path = os.getenv("PRICE_CSV_PATH")
        if not csv_path or not Path(csv_path).exists():
            raise RuntimeError("PRICE_CSV_PATH not set or file not found")
        import pandas as pd
        self.df = pd.read_csv(csv_path, parse_dates=["timestamp"])
        self.df = self.df.sort_values("timestamp")
        self.idx = 0
    def get_latest(self, symbol):
        # Filter for symbol if column exists
        df = self.df
        if "symbol" in df.columns:
            df = df[df["symbol"] == symbol]
        if df.empty:
            return None, None
        row = df.iloc[-1]
        return float(row["close"]), row["timestamp"].to_pydatetime()
    def get_history(self, symbol, lookback_days):
        df = self.df
        if "symbol" in df.columns:
            df = df[df["symbol"] == symbol]
        cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=lookback_days)
        df = df[df["timestamp"] >= cutoff]
        return [
            {"timestamp": row["timestamp"].to_pydatetime(), "open": float(row["open"]),
             "high": float(row["high"]), "low": float(row["low"]),
             "close": float(row["close"]), "volume": int(row.get("volume", 0))}
            for _, row in df.iterrows()
        ]

def get_price_source() -> PriceSource:
    source_name = os.getenv("PRICE_SOURCE", "").lower()
    if not source_name:
        print("ERROR: PRICE_SOURCE not set (yfinance|polygon|alpaca|csv)", file=sys.stderr)
        sys.exit(2)
    if source_name == "yfinance":
        return YFinanceSource({})
    elif source_name == "polygon":
        return PolygonSource({})
    elif source_name == "alpaca":
        return AlpacaSource({})
    elif source_name == "csv":
        return CSVSource({})
    else:
        print(f"ERROR: Unknown PRICE_SOURCE={source_name}", file=sys.stderr)
        sys.exit(2)

# ---- Signal Evaluation ----

def evaluate_entry(signal_rule: str, price_source: PriceSource, symbol: str, history: List[Dict]) -> bool:
    """
    Evaluate entry signal. This is a simplified evaluator — real implementation
    would parse the rule string or use the strategy's actual code.
    For now, returns False (no auto-entry) — owner must implement per-strategy logic.
    """
    # TODO: Implement per-strategy signal evaluation
    # Example patterns to support:
    # - "RSI(14) < 25" -> compute RSI on history
    # - "close > BB(20,2) upper" -> compute Bollinger Bands
    # - "close > SMA(50)" -> compute SMA
    # - Calendar rules like "last 5 days of December"
    return False

def evaluate_exit(exit_rule: str, entry_price: float, entry_time: dt.datetime,
                  price_source: PriceSource, symbol: str, history: List[Dict]) -> Tuple[bool, str]:
    """
    Evaluate exit signal. Returns (should_exit, reason).
    """
    # TODO: Implement per-strategy exit evaluation
    # Examples:
    # - "10d hold" -> check if now >= entry_time + 10 trading days
    # - "2x ATR stop" -> compute ATR, check if low <= entry - 2*ATR
    # - "close < BB middle" -> check current close vs BB middle
    # - "regime fail" -> check SPY > 200d SMA
    return False, ""

# ---- Ledger Operations ----

def load_picks() -> Dict[str, Any]:
    with open(PICKS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def load_ledger() -> List[Dict[str, Any]]:
    if not LEDGER_FILE.exists():
        return []
    with open(LEDGER_FILE, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

def write_ledger_event(event: Dict[str, Any], dry_run: bool = False):
    if dry_run:
        print(f"DRY-RUN would write: {json.dumps(event)}")
        return
    with open(LEDGER_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    print(f"Logged {event['event_type']} for {event['pick_id']}")

def get_pick_state(pick_id: str, ledger: List[Dict]) -> str:
    """Determine current state from ledger events."""
    events = [e for e in ledger if e["pick_id"] == pick_id]
    if not events:
        return "PENDING"
    last = events[-1]
    return last["event_type"]

def seed_pending_events(picks_data: Dict, dry_run: bool = False):
    """Initialize PENDING events for all picks in the file."""
    for pick in picks_data.get("picks", []):
        event = {
            "event_id": f"evt-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4]}",
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "pick_id": pick["pick_id"],
            "strategy_id": pick["strategy_id"],
            "event_type": "PENDING",
            "symbol": pick["symbols"][0] if isinstance(pick["symbols"], list) else pick["symbols"],
            "side": "LONG",  # all current picks are LONG
            "fill_price": None,
            "size_usd": pick.get("paper_size_usd", 1000),
            "qty": None,
            "rule_ref": f"entry: {pick.get('entry_basis','')} / exit: {pick.get('tp_sl_or_hold_rule','')}",
            "gate_evidence_snapshot": pick.get("gate_evidence", {}),
            "notes": "Seeded from picks file"
        }
        write_ledger_event(event, dry_run)

def process_picks_once(dry_run: bool = False):
    """One-shot: check all picks for entry/exit."""
    picks_data = load_picks()
    ledger = load_ledger()
    price_source = get_price_source()

    for pick in picks_data.get("picks", []):
        pick_id = pick["pick_id"]
        state = get_pick_state(pick_id, ledger)
        symbols = pick["symbols"] if isinstance(pick["symbols"], list) else [pick["symbols"]]

        if state == "PENDING":
            # Check entry for each symbol (simplified: first symbol only)
            for symbol in symbols:
                history = price_source.get_history(symbol, 100)
                if evaluate_entry(pick.get("direction_rule", ""), price_source, symbol, history):
                    price, ts = price_source.get_latest(symbol)
                    if price:
                        qty = pick.get("paper_size_usd", 1000) / price
                        event = {
                            "event_id": f"evt-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4]}",
                            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                            "pick_id": pick_id,
                            "strategy_id": pick["strategy_id"],
                            "event_type": "OPEN",
                            "symbol": symbol,
                            "side": "LONG",
                            "fill_price": price,
                            "size_usd": pick.get("paper_size_usd", 1000),
                            "qty": qty,
                            "rule_ref": f"entry: {pick.get('entry_basis','')} / exit: {pick.get('tp_sl_or_hold_rule','')}",
                            "gate_evidence_snapshot": pick.get("gate_evidence", {}),
                            "notes": f"Entry signal triggered at {price}"
                        }
                        write_ledger_event(event, dry_run)
                        break  # only enter once per pick

        elif state == "OPEN":
            # Find the OPEN event to get entry details
            open_events = [e for e in ledger if e["pick_id"] == pick_id and e["event_type"] == "OPEN"]
            if not open_events:
                continue
            open_evt = open_events[-1]
            entry_price = open_evt["fill_price"]
            entry_time = dt.datetime.fromisoformat(open_evt["timestamp"].replace("Z", "+00:00"))
            symbol = open_evt["symbol"]

            history = price_source.get_history(symbol, 50)
            should_exit, reason = evaluate_exit(
                pick.get("tp_sl_or_hold_rule", ""), entry_price, entry_time,
                price_source, symbol, history
            )
            if should_exit:
                price, ts = price_source.get_latest(symbol)
                if price:
                    pnl_pct = (price - entry_price) / entry_price * 100
                    event = {
                        "event_id": f"evt-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4]}",
                        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                        "pick_id": pick_id,
                        "strategy_id": pick["strategy_id"],
                        "event_type": "CLOSED",
                        "symbol": symbol,
                        "side": "LONG",
                        "fill_price": price,
                        "size_usd": open_evt["size_usd"],
                        "qty": open_evt["qty"],
                        "rule_ref": f"entry: {pick.get('entry_basis','')} / exit: {pick.get('tp_sl_or_hold_rule','')}",
                        "gate_evidence_snapshot": pick.get("gate_evidence", {}),
                        "notes": f"Exit: {reason} at {price}; P&L={pnl_pct:.2f}%"
                    }
                    write_ledger_event(event, dry_run)

        elif state == "EXPIRED" or state == "REVOKED" or state == "CLOSED":
            continue  # terminal states

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true", help="Run one check cycle and exit")
    ap.add_argument("--daemon", action="store_true", help="Run continuously")
    ap.add_argument("--interval", type=int, default=300, help="Daemon interval in seconds")
    ap.add_argument("--init", action="store_true", help="Seed PENDING events from picks file")
    ap.add_argument("--dry-run", action="store_true", help="Show actions without writing ledger")
    args = ap.parse_args()

    if args.init:
        picks_data = load_picks()
        seed_pending_events(picks_data, args.dry_run)
        return 0

    if args.once:
        process_picks_once(args.dry_run)
        return 0

    if args.daemon:
        print(f"Starting paper_mark daemon (interval={args.interval}s)...")
        try:
            while True:
                process_picks_once(args.dry_run)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("Shutdown requested")
        return 0

    ap.print_help()
    return 1

if __name__ == "__main__":
    sys.exit(main())