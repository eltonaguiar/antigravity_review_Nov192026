# Paper Trading Ledger

**Repository:** eltonaguiar/antigravity_review_Nov192026  
**Generated:** 2026-12-10  
**Source Commit:** d88267fd  
**Gate Policy:** PBO ≤ 0.05 AND DSR ≥ 0.95 at N=110 and N=296 (docs/DSR_PBO_CONTRACT.md)

---

## Purpose

This ledger tracks paper-trading positions for strategies that pass the repo's hard promotion gate (CANDIDATE status or above). It is **paper only** — no real orders, no capital at risk. Every pick carries its gate evidence so the provenance of each entry is auditable.

---

## Files

| File | Description |
|------|-------------|
| `picks_2026-12-10.json` | Canonical pick list with gate evidence per strategy |
| `ledger.jsonl` | Append-only trade log (open/close events) — written by `tools/paper_mark.py` |
| `README.md` | This file |

---

## Pick Lifecycle

### States

| State | Meaning | Who Transitions |
|-------|---------|-----------------|
| `PENDING` | Pick registered, awaiting entry signal | `paper_mark.py` (on signal) |
| `OPEN` | Position entered, tracking P&L | `paper_mark.py` (on fill) |
| `CLOSED` | Position exited per rule | `paper_mark.py` (on exit) |
| `EXPIRED` | Entry window passed without fill | `paper_mark.py` (on timeout) |
| `REVOKED` | Strategy demoted by gate (should not happen post-gate) | Owner only |

### Transitions

```
PENDING → OPEN → CLOSED
   ↓           ↘ EXPIRED
   ↘ REVOKED (gate demotion)
```

### Entry Rules

- Each pick defines its own `entry_basis` (e.g., "next open after RSI(14) < 25")
- `paper_mark.py` checks the price source at the defined cadence (daily/hourly)
- On signal match: writes `OPEN` event to `ledger.jsonl` with fill price, timestamp, size
- If no signal within the strategy's defined window: writes `EXPIRED` event

### Exit Rules

- Each pick defines `tp_sl_or_hold_rule` (fixed hold, trailing stop, regime exit, calendar exit)
- `paper_mark.py` evaluates exit condition on each price tick/candle
- On exit trigger: writes `CLOSED` event with exit price, timestamp, realized P&L

---

## Who May Write

| Actor | Permissions |
|-------|-------------|
| `tools/paper_mark.py` (automated) | Append `OPEN`/`CLOSED`/`EXPIRED` events to `ledger.jsonl` |
| Repository owner (human) | `REVOKED` events; edit `picks_*.json` for new pick lists; set sizing policy |
| CI / other agents | Read-only |

**No direct edits to `ledger.jsonl`** — all entries must go through `paper_mark.py` so the log stays append-only and auditable.

---

## Price Source

**Required before live paper trading:** The owner must configure one of:

| Source | How to Configure | Notes |
|--------|------------------|-------|
| `yfinance` (daily) | Set `PRICE_SOURCE=yfinance` in env; `paper_mark.py` fetches daily closes | Free, ~15 min delay, daily granularity only |
| `polygon.io` (minute) | Set `POLYGON_API_KEY` + `PRICE_SOURCE=polygon` | Paid, high granularity, supports intrabar stops |
| `alpaca` (minute) | Set `ALPACA_API_KEY` + `PRICE_SOURCE=alpaca` | Paper trading API, supports intrabar |
| CSV/static file | Set `PRICE_SOURCE=csv` + `PRICE_CSV_PATH` | For backtest replay only |

**Default (until configured):** `paper_mark.py` exits with code 2 and logs "price source not configured". No phantom fills.

---

## Ledger Schema (`ledger.jsonl`)

Each line is a JSON object:

```json
{
  "event_id": "evt-20261210-0001",
  "timestamp": "2026-12-10T14:30:00Z",
  "pick_id": "paper-20261210-001",
  "strategy_id": "HERMES-EQUITY-RSI-PM14-25",
  "event_type": "OPEN|CLOSED|EXPIRED|REVOKED",
  "symbol": "PM",
  "side": "LONG",
  "fill_price": 123.45,
  "size_usd": 1000,
  "qty": 8.1,
  "rule_ref": "entry: next open after RSI(14)<25 / exit: 10d hold",
  "gate_evidence_snapshot": {
    "dsr_at_110": 0.99995,
    "dsr_at_296": 0.99982,
    "pbo_row": 0.0,
    "pbo_board": 0.0
  },
  "notes": ""
}
```

---

## Running the Marker

```bash
# One-shot: check all PENDING picks for entry, all OPEN picks for exit
python tools/paper_mark.py --once

# Daemon: run every 5 minutes (requires price source configured)
python tools/paper_mark.py --daemon --interval 300

# Dry run: show what would happen without writing ledger
python tools/paper_mark.py --once --dry-run
```

---

## Adding a New Pick List

1. Run the gate verification: `python tools/gate_pbo_dsr.py`
2. Generate new `picks_YYYY-MM-DD.json` from passing CANDIDATE strategies
3. Copy to `paper_trading/picks_YYYY-MM-DD.json`
4. Run `python tools/paper_mark.py --init` to seed `ledger.jsonl` with `PENDING` events
5. Commit and push (branch only, never main)

---

## Sizing Policy (Owner Must Define)

Current placeholder: `$1000 notional per pick` (see `paper_size_usd` in picks file).

**Before live paper trading, owner must decide:**

- Fixed notional per pick? (current default)
- Volatility-targeted? (e.g., $X risk per trade at 1 ATR)
- Kelly / half-Kelly based on edge?
- Max concurrent positions per asset class?
- Portfolio-level risk cap?

Update `paper_size_usd` and `paper_size_note` in each pick, or add a `sizing_policy` block to the picks file.

---

## Disclaimer

> **PAPER TRADING ONLY.** No real orders, no capital at risk. All picks carry their gate evidence (DSR≥0.95 at N=110/296, PBO≤0.05). Sizing is placeholder ($1000 notional); owner must define sizing policy and price source before live use. Past gate passage does not guarantee future performance.
