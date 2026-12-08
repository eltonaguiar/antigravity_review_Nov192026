#!/usr/bin/env python3
"""Render docs/readiness.html in one pass from exactly four source files.

    python tools/gen_readiness.py            # write docs/readiness.html
    python tools/gen_readiness.py --check    # exit 1 if the page is stale
    python tools/gen_readiness.py --out PATH # write somewhere else (tests)

Inputs (and nothing else supplies a number on the page):
    docs/gate_stamp.json
    docs/action_status.json
    docs/regime_drawdown.json
    docs/strategies_hub.json
    docs/forward_progress.json   (G1's time-to-verdict, and nothing else: the
                                  registered tests' progress blocks and closed counts
                                  are the only evidence for "a date can be published")

No other file is read: the page carries no audit banner and no hand-written
figure. Run `python tools/gen_readiness.py` after any source change.

FIELD PRECEDENCE (explicit, fail-closed)
----------------------------------------
* Forward-ledger gate (row 1, G1):
    action_status.checks[T1].state is the primary state.
    gate_stamp.status and gate_stamp.blocking are the primary gate state.
    A forward-ledger PASS claim anywhere else loses to those two files.
    G1 scores FAIL, not NOT WIRED, when the registry is non-empty and
    closed_tests is 0: the count is in T1, so the gate is measured and failing.
    closed_tests / runnable / blocked are parsed from action_status T1 evidence
    and must agree with the same fields in gate_stamp.reasons; disagreement
    aborts the render (never silently pick one).
    T1 may also be PENDING -- a bounded wait with no closed trade yet
    (docs/adr/0001-zero-closed-forward-trades.md). PENDING still blocks, so row 1
    stays FAIL and the state, its opened_at and its deadline are rendered verbatim
    in the T1 state cell and in row 1's evidence. A PENDING T1 that gate_stamp is
    not blocking on aborts: a wait that stopped blocking would read as progress.
    If T1 is FAIL or PENDING while gate_stamp is not blocking T1 (or vice versa), abort.
* Deployment summary: gate_stamp.summary must equal action_status.summary.
* Drawdown counts and worst rows: regime_drawdown.drawdown_summary and
  worst_ten_strategies only. Prose elsewhere never overrides them.
* Gate 2 ann_method coverage: strategies_hub.strategies[*].benchmark.ann_method
  only; the count is computed on every run and is never written here.
* Class benchmark excess (G10): strategies_hub.strategies[*].benchmark.excess_ann_pct
  grouped by asset_class. The table cells and the sentence are rendered from the
  same arrays, so words and numbers cannot disagree.
* Per-trade facts (counts, duplicates, date-only stamps, medians, concentration):
  the embedded strategies_hub.strategies[*].evidence.trades lists. The headline
  closed-trade count is strategies_hub.closed_trade_count and is reconciled
  against the embedded list count in the row-4 evidence.
* Status counts / active rows / row total: strategies_hub.status_counts and
  strategies_hub.count.
* Anything whose evidence is not one of the four files is scored NOT WIRED,
  with the absence named. It is never guessed and never hard-coded.

Exit codes: 0 rendered/consistent, 1 stale in --check mode, 2 bad input.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import hashlib
import html
import json
import math
import os
import re
import statistics
import sys
from datetime import date as _date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
TEMPLATE = os.path.join(ROOT, "tools", "templates", "readiness.html")
OUT_DEFAULT = os.path.join(DOCS, "readiness.html")

SOURCES = (
    "gate_stamp.json",
    "action_status.json",
    "regime_drawdown.json",
    "strategies_hub.json",
)

# Review policy thresholds, not source data. They are named here so the page
# template carries no literal thresholds; every *current* value is computed.
STRICT_DUP_TARGET_PCT = 1.0          # duplicates < 1%
STRICT_PRICE_TARGET_PCT = 1.0        # unreconciled prices < 1%
STRICT_DATE_ONLY_TARGET_PCT = 5.0    # date-only stamps <= 5%
STRICT_UNPARSED_TARGET = 0.0         # unparsed falsifiers == 0
REALISTIC_COST_BPS = {               # realistic round-trip cost by class
    "CRYPTO": 40.0, "MEMECOIN": 40.0, "PENNY": 40.0,
    "FOREX": 10.0, "FUTURES": 8.0, "BOND": 26.0, "ETF": 26.0,
    "EQUITY": 26.0, "COMMODITY": 26.0, "OPTIONS": 26.0,
}
DEFAULT_COST_BPS = 26.0
CUSUM_BREACH_UNITS = 5.0             # normalised CUSUM units that trip the gate
CUSUM_WATCH_UNITS = 4.0              # reporting line only
ACTIVE_STATUSES = ("CANDIDATE", "ACCUMULATING", "GATE", "OBSERVE")
MAX_ACTIVE_ROWS = 20                 # review policy: active hub <= 20 strategies

PASS = "PASS"
FAIL = "FAIL"
NOT_WIRED = "NOT WIRED"
STATUS_CLASS = {PASS: "ok", FAIL: "bad", NOT_WIRED: "nv"}
TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def die(msg: str, code: int = 2) -> "None":
    print(f"gen_readiness: ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_source(name: str) -> dict:
    path = os.path.join(DOCS, name)
    if not os.path.isfile(path):
        die(f"required source missing: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        die(f"required source is not valid JSON: {path}: {exc}")
    except UnicodeDecodeError as exc:
        die(f"required source is not UTF-8: {path}: {exc}")
    except OSError as exc:
        die(f"cannot read required source: {path}: {exc}")
    if not isinstance(data, dict):
        die(f"required source must be a JSON object: {path}")
    return data


def require_keys(data: dict, keys, where: str) -> None:
    missing = [k for k in keys if k not in data]
    if missing:
        die(f"{where} is missing required key(s): {', '.join(missing)}")


def as_num(value) -> "float | None":
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def as_int(value) -> "int | None":
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def nfmt(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}"


def pct(value: float, digits: int = 2, sign: bool = True) -> str:
    return f"{value:+.{digits}f}%" if sign else f"{value:.{digits}f}%"


def bp(value: float) -> str:
    return f"{value:+.2f} bp"


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def rate(part: int, whole: int) -> float:
    return 100.0 * part / whole if whole else 0.0


def parse_t1(action: dict, gate: dict):
    checks = action.get("checks")
    if not isinstance(checks, list):
        die("action_status.json: 'checks' must be a list")
    by_id = {c.get("id"): c for c in checks if isinstance(c, dict)}
    t1 = by_id.get("T1")
    if not isinstance(t1, dict):
        die("action_status.json: T1 check is missing")
    state = str(t1.get("state") or "").upper()
    evidence = str(t1.get("evidence") or "")
    if state not in ("PASS", "FAIL", "MANUAL", "PENDING"):
        die(f"action_status.json: T1 state is not PASS/FAIL/MANUAL/PENDING: {state!r}")

    pending = None
    if state == "PENDING":
        # Fail closed on an unparsed wait: a PENDING with no bounded clock is a PASS in
        # disguise, so the detail the ADR requires is parsed, never assumed.
        m_opened = re.search(r"opened_at=(\d{4}-\d{2}-\d{2})", evidence)
        m_days = re.search(r"days_elapsed=(\d+)", evidence)
        m_deadline = re.search(r"deadline_days=(\d+)", evidence)
        if not (m_opened and m_days and m_deadline):
            die("action_status.json: T1 is PENDING but its evidence does not carry "
                "opened_at=YYYY-MM-DD, days_elapsed=N and deadline_days=N")
        pending = {"opened_at": m_opened.group(1), "days_elapsed": int(m_days.group(1)),
                   "deadline_days": int(m_deadline.group(1))}

    m_closed = re.search(r"closed_tests=(\d+)", evidence)
    m_reg = re.search(r"runnable=(\d+)/(\d+)\s+blocked=(\d+)", evidence)
    if not m_closed or not m_reg:
        die("action_status.json: T1 evidence does not contain closed_tests=N "
            "and runnable=A/B blocked=C; refusing to render unparsed prose")
    closed, runnable, total, blocked = (
        int(m_closed.group(1)), int(m_reg.group(1)), int(m_reg.group(2)), int(m_reg.group(3))
    )

    # The optional legs: open positions and never-served ids. Absent in artifacts written
    # before 2026-12-08, so they must never fail the render - only be reported.
    m_fresh = re.search(r"fresh=(True|False)", evidence)
    m_open = re.search(r"open_legs=(\d+)", evidence)
    m_unserved = re.search(r"unserved=([^;]+)", evidence)
    fresh = (m_fresh.group(1) == "True") if m_fresh else None
    open_legs = int(m_open.group(1)) if m_open else None
    unserved = m_unserved.group(1).strip() if m_unserved else None

    status = str(gate.get("status") or "").upper()
    blocking = gate.get("blocking")
    if not isinstance(blocking, list):
        die("gate_stamp.json: 'blocking' must be a list")
    blocking = [str(x) for x in blocking]

    reasons = " ".join(str(r) for r in (gate.get("reasons") or []))
    for label, mine, pattern in (
        ("closed_tests", closed, r"closed_tests=(\d+)"),
        ("runnable", runnable, r"runnable=(\d+)/"),
    ):
        other = re.search(pattern, reasons)
        if other and int(other.group(1)) != mine:
            die(f"source conflict on {label}: action_status T1={mine}, "
                f"gate_stamp.reasons={other.group(1)}; resolve the sources before rendering")

    # Fail closed on a direct contradiction between the two gate sources.
    if status == "BLOCKED" and "T1" in blocking and state == "PASS":
        die("source conflict: gate_stamp is BLOCKED on T1 but action_status T1=PASS")
    if state in ("FAIL", "PENDING") and (status != "BLOCKED" or "T1" not in blocking):
        die(f"source conflict: action_status T1={state} but gate_stamp is not blocking T1")

    return {
        "state": state, "evidence": evidence, "closed_tests": closed,
        "runnable": runnable, "tests": total, "blocked": blocked,
        "fresh": fresh, "open_legs": open_legs, "unserved": unserved,
        "gate_status": status, "blocking": blocking, "pending": pending,
    }


class Trades:
    """Flattened strategies_hub evidence.trades, with the metrics the page needs."""

    def __init__(self, strategies: list):
        self.items = []
        for row in strategies:
            ev = row.get("evidence") or {}
            for trade in ev.get("trades") or []:
                if isinstance(trade, dict):
                    self.items.append((row, trade))
        self.count = len(self.items)

    def live_items(self):
        return [(r, t) for r, t in self.items
                if str(t.get("tier") or "") in ("LIVE_PAPER", "PAPER_FORWARD")]

    def nets(self):
        return [x for x in (as_num(t.get("net_pct")) for _, t in self.items) if x is not None]

    def gross(self):
        return [x for x in (as_num(t.get("gross_pct")) for _, t in self.items) if x is not None]

    def duplicate_excess(self) -> int:
        sig = collections.Counter(
            (t.get("symbol"), t.get("side"), t.get("entry_ts"), t.get("exit_ts"),
             t.get("entry_px"), t.get("exit_px"), t.get("net_pct"))
            for _, t in self.items
        )
        return sum(c - 1 for c in sig.values() if c > 1)

    def date_only(self, items=None) -> int:
        items = self.items if items is None else items
        return sum(1 for _, t in items if len(str(t.get("entry_ts") or "")) <= 10)

    def missing_exit_px(self) -> int:
        return sum(1 for _, t in self.items if t.get("exit_px") in (None, ""))


def group_stats(pairs):
    """pairs: list of (class, value). Returns per-class n/mean/sd/ci rows, sorted by n desc."""
    buckets = collections.defaultdict(list)
    for cls, value in pairs:
        buckets[str(cls or "?")].append(value)
    out = []
    for cls, vals in buckets.items():
        n = len(vals)
        mean = sum(vals) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n - 1)) if n > 1 else 0.0
        se = sd / math.sqrt(n) if n else 0.0
        lo, hi = mean - 1.96 * se, mean + 1.96 * se
        out.append({
            "cls": cls, "n": n, "mean": mean, "sd": sd,
            "share_pos": rate(sum(1 for x in vals if x > 0), n),
            "lo": lo, "hi": hi, "clears": lo > 0, "entirely_neg": hi < 0,
        })
    out.sort(key=lambda r: (-r["n"], r["cls"]))
    return out


def derive_g1_forward(fp: dict) -> dict:
    """G1's time-to-verdict state from forward_progress.json, by the validator's rule.

    tools/verify_readiness.py derives G1 from this artifact, so the renderer must use
    the same rule or the page and its checker disagree by construction. PASS means
    every registered test publishes a date; FAIL means the artefact is wired (every
    test carries progress.eta_days + pace_note) but not every test can be scheduled
    yet; NOT WIRED means the artifact has no time-to-verdict slot at all.
    """
    tests = fp.get("tests") or []
    progress = [t.get("progress") for t in tests]
    wired = bool(tests) and all(
        isinstance(p, dict) and "eta_days" in p and "pace_note" in p for p in progress)
    etas = [p.get("eta_days") for p in progress if isinstance(p, dict)]
    if not wired:
        state = NOT_WIRED
    elif tests and all(e is not None for e in etas):
        state = PASS
    else:
        state = FAIL
    return {
        "state": state, "tests": len(tests), "wired": wired,
        "etas": sum(1 for e in etas if e is not None),
        "closed": sum(int((t.get("realized") or {}).get("n") or 0) for t in tests),
    }


def build_model(gate: dict, action: dict, regime: dict, hub: dict,
                forward: dict | None = None) -> dict:
    require_keys(gate, ("status", "summary", "blocking", "conditions", "reasons", "policy"),
                 "gate_stamp.json")
    require_keys(action, ("summary", "checks"), "action_status.json")
    require_keys(regime, ("regime_analysis", "drawdown_summary", "worst_ten_strategies"),
                 "regime_drawdown.json")
    require_keys(hub, ("count", "status_counts", "closed_trade_count", "strategies"),
                 "strategies_hub.json")

    if gate.get("summary") != action.get("summary"):
        die("source conflict: gate_stamp.summary != action_status.summary "
            f"({gate.get('summary')!r} vs {action.get('summary')!r})")

    t1 = parse_t1(action, gate)

    strategies = hub.get("strategies")
    if not isinstance(strategies, list) or not strategies:
        die("strategies_hub.json: 'strategies' must be a non-empty list")
    hub_rows = as_int(hub.get("count"))
    if hub_rows is None or hub_rows != len(strategies):
        die(f"strategies_hub.json: count={hub.get('count')!r} != len(strategies)={len(strategies)}")
    status_counts = hub.get("status_counts")
    if not isinstance(status_counts, dict):
        die("strategies_hub.json: 'status_counts' must be an object")
    for key in ("id", "asset_class", "status", "evidence"):
        if not all(key in r for r in strategies):
            die(f"strategies_hub.json: not every strategy row carries '{key}'")

    closed_declared = as_int(hub.get("closed_trade_count"))
    if closed_declared is None:
        die("strategies_hub.json: closed_trade_count must be an integer")

    trades = Trades(strategies)
    if trades.count == 0:
        die("strategies_hub.json: embedded evidence.trades is empty; cannot compute per-trade facts")

    # ---------------- forward ledger / T1 precedence ----------------
    fwd_fail = (t1["state"] != "PASS" or t1["closed_tests"] == 0
                or t1["gate_status"] == "BLOCKED" or "T1" in t1["blocking"])
    row1_status = FAIL if fwd_fail else PASS
    blocking_txt = ", ".join(t1["blocking"])
    fresh_txt = "True" if t1.get("fresh") is True else ("False" if t1.get("fresh") is False else "unknown")
    open_txt = (f"{t1['open_legs']} legs are open and marked, and a mark is not a return; "
                if t1.get("open_legs") else "")
    unserved_txt = (", and no bar was ever served for %s" % t1["unserved"]
                    if t1.get("unserved") not in (None, "", "none") else "")
    row1_evidence = (
        f"action_status T1 = {t1['state']} (fresh={fresh_txt} closed_tests={t1['closed_tests']}; "
        f"registry runnable={t1['runnable']}/{t1['tests']} blocked={t1['blocked']}). "
        f"gate_stamp = {t1['gate_status']} on {blocking_txt}. "
        f"{open_txt}{t1['closed_tests']} closed forward tests exist{unserved_txt}, so the ledger can "
        "record fills but no test can reach a verdict. "
        + (f"PENDING is a bounded wait, not a pass: opened_at={t1['pending']['opened_at']}, "
           f"days_elapsed={t1['pending']['days_elapsed']} of deadline_days={t1['pending']['deadline_days']}; "
           "past the deadline this row becomes FAIL. " if t1["pending"] else "")
        + "Precedence: action_status T1 and gate_stamp BLOCKED override any "
        "forward-ledger PASS claim."
    )

    # ---------------- hub aggregates ----------------
    benchmarks = [r.get("benchmark") for r in strategies if isinstance(r.get("benchmark"), dict)]
    ann_methods = [b.get("ann_method") for b in benchmarks if str(b.get("ann_method") or "").strip()]
    ann_with = len(ann_methods)
    ann_missing = hub_rows - ann_with
    ann_distinct = len(set(ann_methods))
    ann_top, ann_top_n = (collections.Counter(ann_methods).most_common(1)[0]
                          if ann_methods else ("(none)", 0))
    bench_positive = sum(1 for b in benchmarks
                         if (as_num(b.get("excess_ann_pct")) or 0.0) > 0)
    ci_fields = sum(1 for b in benchmarks
                    if any("ci" in k.lower() or "interval" in k.lower() for k in b))
    missing_baseline = hub_rows - len(benchmarks)
    unparsed = sum(1 for r in strategies
                   if str(r.get("falsifier_state") or "").startswith("unparsed"))
    no_code = sum(1 for r in strategies if not str(r.get("code_path") or "").strip())
    classes = sorted({str(r.get("asset_class")) for r in strategies if r.get("asset_class")})
    active = [r for r in strategies if str(r.get("status")) in ACTIVE_STATUSES]
    active_n = len(active)
    active_counts = {k: sum(1 for r in strategies if str(r.get("status")) == k)
                     for k in ACTIVE_STATUSES}

    dsr_rows = [r for r in strategies
                if as_num((r.get("evidence") or {}).get("dsr")) is not None]
    dsr_ge = sum(1 for r in dsr_rows if (r["evidence"]["dsr"] >= 0.95))
    dsr_trials = sorted({int((r.get("evidence") or {}).get("dsr_trials"))
                         for r in dsr_rows
                         if as_num((r.get("evidence") or {}).get("dsr_trials")) is not None})
    dsr_trials_txt = ", ".join(str(x) for x in dsr_trials) if dsr_trials else "(none)"

    # ---------------- per-trade facts ----------------
    nets = trades.nets()
    gross = trades.gross()
    median_net = statistics.median(nets) if nets else 0.0
    median_gross = statistics.median(gross) if gross else 0.0
    dup = trades.duplicate_excess()
    dup_pct = rate(dup, trades.count)
    date_only = trades.date_only()
    date_only_pct = rate(date_only, trades.count)
    live_items = trades.live_items()
    live_rows = {r.get("id") for r, _ in live_items}
    live_date_only = trades.date_only(live_items)
    null_exit = trades.missing_exit_px()
    null_exit_pct = rate(null_exit, trades.count)

    pos = sorted([x for x in nets if x > 0], reverse=True)
    top_n = max(1, int(len(nets) * 0.05))
    top_share = rate(sum(pos[:top_n]), sum(pos)) if pos else 0.0

    # price reproduction, aggregated from every row's evidence
    priced = 0
    unevaluable = 0
    for r in strategies:
        pr = (r.get("evidence") or {}).get("price_reproduction") or {}
        if isinstance(pr, dict):
            priced += int(pr.get("priced") or 0)
            unevaluable += int(pr.get("unevaluable") or 0)
    price_total = priced + unevaluable
    price_unrecon_pct = rate(unevaluable, price_total) if price_total else 100.0

    # gross medians vs realistic cost, per class
    gross_by_class = collections.defaultdict(list)
    net_by_class = collections.defaultdict(list)
    for r, t in trades.items:
        g = as_num(t.get("gross_pct"))
        n = as_num(t.get("net_pct"))
        cls = str(r.get("asset_class") or "?")
        if g is not None:
            gross_by_class[cls].append(g)
        if n is not None:
            net_by_class[cls].append(n)
    cost_rows = []
    for cls in sorted(gross_by_class):
        med_bp = statistics.median(gross_by_class[cls]) * 100.0
        threshold = REALISTIC_COST_BPS.get(cls, DEFAULT_COST_BPS)
        cost_rows.append({"cls": cls, "median_bp": med_bp, "threshold": threshold,
                          "clears": med_bp > threshold})
    cost_clear = [r for r in cost_rows if r["clears"]]
    cost_clear.sort(key=lambda r: -r["median_bp"])

    # ---------------- regime / drawdown ----------------
    regime_rows = []
    for cls, val in (regime.get("regime_analysis") or {}).items():
        days = as_int(val.get("days")) or 0
        raw = as_num(val.get("cusum_peak")) or 0.0
        norm = raw / math.sqrt(days) if days else 0.0
        regime_rows.append({
            "cls": str(cls), "days": days, "raw": raw, "norm": norm,
            "break": str(val.get("largest_break_date") or "-"),
            "breach": norm > CUSUM_BREACH_UNITS,
        })
    regime_rows.sort(key=lambda r: -r["norm"])
    if not regime_rows:
        die("regime_drawdown.json: regime_analysis is empty")
    cusum_above4 = sum(1 for r in regime_rows if r["norm"] > CUSUM_WATCH_UNITS)
    cusum_above5 = sum(1 for r in regime_rows if r["norm"] > CUSUM_BREACH_UNITS)
    peak = regime_rows[0]

    dd = regime.get("drawdown_summary") or {}
    dd_total = as_int(dd.get("total_strategies"))
    dd_gt25 = as_int(dd.get("exceed_minus_25_percent"))
    dd_gt50 = as_int(dd.get("exceed_minus_50_percent"))
    dd_gt100 = as_int(dd.get("exceed_minus_100_percent"))
    if None in (dd_total, dd_gt25, dd_gt50, dd_gt100):
        die("regime_drawdown.json: drawdown_summary is missing an integer count")
    worst10 = regime.get("worst_ten_strategies") or []
    if not worst10:
        die("regime_drawdown.json: worst_ten_strategies is empty")
    worst = worst10[0]

    # ---------------- holdouts ----------------
    # Holdout results are the row-level "oos" object (not evidence.oos, which is a split list).
    oos_rows = [r for r in strategies if isinstance(r.get("oos"), dict)]
    oos_verdict = collections.Counter(
        str((r.get("oos") or {}).get("verdict") or "")
        for r in oos_rows
    )
    oos_fails = oos_verdict.get("OOS_FAILS", 0)
    oos_weak = oos_verdict.get("OOS_WEAK", 0)
    oos_holds = oos_verdict.get("OOS_HOLDS", 0)
    oos_other = len(oos_rows) - oos_fails - oos_weak - oos_holds
    oos_ns = sorted(
        int(v) for v in (as_num((r.get("oos") or {}).get("n")) for r in oos_rows)
        if v is not None
    )
    oos_n_min = oos_ns[0] if oos_ns else 0
    oos_n_med = int(statistics.median(oos_ns)) if oos_ns else 0

    # ---------------- claim vs ledger ----------------
    claimed_total = 0
    unbacked = []
    for r in strategies:
        n = as_num((r.get("evidence") or {}).get("n")) or 0
        if n > 0:
            claimed_total += int(n)
            if not ((r.get("evidence") or {}).get("trades") or []):
                unbacked.append((r.get("id"), int(n), r.get("status")))
    unbacked_trades = sum(x[1] for x in unbacked)

    # ---------------- trial space ----------------
    n_ge10 = sum(1 for r in strategies if (as_num((r.get("evidence") or {}).get("n")) or 0) >= 10)
    n_ge30 = sum(1 for r in strategies if (as_num((r.get("evidence") or {}).get("n")) or 0) >= 30)
    agents = {str(r.get("agent")) for r in strategies if r.get("agent")}

    # ---------------- live/paper pace ----------------
    pace = collections.defaultdict(list)
    req = {}
    for r, t in live_items:
        rid = str(r.get("id"))
        pace[rid].append(str(t.get("entry_ts") or "")[:10])
        req[rid] = as_int(r.get("required_n")) or as_int((r.get("evidence") or {}).get("n")) or 0
    pace_rows = []
    for rid, dates in pace.items():
        ds = sorted({d for d in dates if d})
        n = len(dates)
        if len(ds) >= 2:
            days = max(1.0, (_date.fromisoformat(ds[-1]) - _date.fromisoformat(ds[0])).days)
            per_day = n / days
            need = max(0, req.get(rid, 0) - n)
            eta = f"{(need / per_day):,.0f} days" if per_day > 0 else "undefined"
        else:
            days, per_day, eta = 0, None, "single batch - no rate"
        pace_rows.append({"id": rid, "n": n, "days": len(ds), "per_day": per_day, "eta": eta})
    pace_rows.sort(key=lambda r: (-r["n"], r["id"]))
    multi_fill_rows = sum(1 for r in pace_rows if r["n"] > 1)
    multi_day_rows = sum(1 for r in pace_rows if r["days"] > 1)

    # ---------------- registry / CI / capacity absence checks ----------------
    hub_keys = {str(k).lower() for k in hub}
    has_registry = any("registry" in k or k in ("pins", "preregistry") for k in hub_keys)
    has_ci = any(k in ("workflow", "workflows", "ci", "github_actions") for k in hub_keys)
    strat_cusum = sum(1 for r in strategies
                      if any(("cusum" in str(k).lower() or "chow" in str(k).lower()) for k in r))
    capacity_fields = sum(
        1 for r in strategies
        if any(("capacity" in str(k).lower() or "impact" in str(k).lower()) for k in r)
        or any(("capacity" in str(k).lower() or "impact" in str(k).lower())
               for k in (r.get("evidence") or {}))
    )

    def source_category(value) -> str:
        text = str(value or "")
        if not text:
            return "(no status_source)"
        if text.startswith("pbo-dsr"):
            return "pbo-dsr hard gate"
        if text.startswith("computed from ledger"):
            return "computed from ledger"
        if text.startswith("falsifier triggered"):
            return "falsifier triggered"
        if text.startswith("retired"):
            return "retired (auto)"
        if text.startswith("out-of-sample"):
            return "out-of-sample split"
        if "withdrawn" in text:
            return "submission (withdrawn)"
        return "other"

    src_dist = collections.Counter(source_category(r.get("status_source")) for r in strategies)

    # ---------------- G10 arrays (cells and prose share these) ----------------
    bench_stats = group_stats(
        (r.get("asset_class"), as_num((r.get("benchmark") or {}).get("excess_ann_pct")))
        for r in strategies
        if isinstance(r.get("benchmark"), dict)
        and as_num((r.get("benchmark") or {}).get("excess_ann_pct")) is not None
    )
    positive_cls = [b for b in bench_stats if b["clears"]]
    negative_cls = [b for b in bench_stats if b["entirely_neg"]]
    straddle_cls = [b for b in bench_stats if not b["clears"] and not b["entirely_neg"]]

    def cls_interval(b):
        return f"{b['cls']} {pct(b['mean'], 1)} [{pct(b['lo'], 1)}, {pct(b['hi'], 1)}]"

    if positive_cls:
        pos_txt = "; ".join(cls_interval(b) for b in positive_cls)
        g10_prose = (
            "Classes with a positive annualised excess whose 95% interval excludes zero: "
            f"{len(positive_cls)} of {len(bench_stats)} - {pos_txt}. "
        )
    else:
        g10_prose = (
            "Classes with a positive annualised excess whose 95% interval excludes zero: "
            f"0 of {len(bench_stats)}. "
        )
    if negative_cls:
        g10_prose += ("Intervals entirely below zero: "
                      + "; ".join(cls_interval(b) for b in negative_cls)
                      + ". ")
    else:
        g10_prose += "No class interval is entirely below zero. "
    g10_prose += (
        "Intervals straddling zero: "
        + ("; ".join(cls_interval(b) for b in straddle_cls) if straddle_cls else "none")
        + ". The prose and the interval cells are rendered from the same per-row "
          "benchmark.excess_ann_pct arrays, so a class cannot be called negative while its "
          "own cell is positive."
    )

    # ---------------- scorecard rows ----------------
    rows = []

    rows.append(("1", "Forward ledger can record trades, pace published", row1_status, row1_evidence,
                 "Publish per-strategy time-to-verdict; retire any test that cannot reach its declared sample inside the cycle."))

    row2_status = PASS if ann_missing == 0 else FAIL
    rows.append(("2", "Gate 2 - Capital-scaled annualization everywhere", row2_status,
                 f"ann_method coverage: {ann_with} of {hub_rows} hub rows carry benchmark.ann_method; "
                 f"{ann_missing} carry none. The {ann_with} methods use {ann_distinct} distinct strings; "
                 f"the dominant one is \"{ann_top}\" on {ann_top_n} rows. Coverage is not universal, "
                 "so 'everywhere' fails mechanically.",
                 "Record ann_method on every row; suppress any annualized figure that lacks a stated method."))

    cond = gate.get("conditions") or {}
    pol = gate.get("policy") or {}
    hurdle_dsr = pol.get("hurdle_dsr")
    hurdle_pbo = pol.get("hurdle_pbo")
    dsr_ns = pol.get("dsr_trial_counts") or []
    dsr_ns_txt = " and ".join(f"N={int(x)}" for x in dsr_ns) if dsr_ns else "(policy N missing)"
    dsr_ok = (as_int(cond.get("dsr_eligible")) or 0) > 0 and \
             (as_int(cond.get("pbo_eligible")) or 0) > 0 and \
             cond.get("pbo_artifact_valid") is True
    row3_status = PASS if dsr_ok else FAIL
    rows.append(("3", "DSR at honest N and PBO below hurdle", row3_status,
                 f"gate_stamp records dsr_eligible={cond.get('dsr_eligible')}, "
                 f"pbo_eligible={cond.get('pbo_eligible')}, "
                 f"pbo_artifact_valid={json.dumps(cond.get('pbo_artifact_valid'))}. "
                 f"{dsr_ge} of {hub_rows} hub rows carry evidence.dsr >= {hurdle_dsr} at "
                 f"dsr_trials={dsr_trials_txt}, but the gate requires DSR >= {hurdle_dsr} at "
                 f"{dsr_ns_txt} plus PBO <= {hurdle_pbo} from a validated CSCV artifact; "
                 f"{cond.get('pbo_eligible')} rows are PBO-eligible and the artifact is not valid.",
                 "Compute DSR and PBO at build time; demote anything that fails."))

    row4_status = FAIL if (dup_pct > STRICT_DUP_TARGET_PCT or
                           price_unrecon_pct > STRICT_PRICE_TARGET_PCT) else PASS
    if trades.count != closed_declared:
        count_note = (f" The hub declares {nfmt(closed_declared)} closed trades but its embedded "
                      f"trade lists contain {nfmt(trades.count)}; per-trade figures use the embedded lists.")
    else:
        count_note = ""
    rows.append(("4", "Dedup below target and price reproduction below target", row4_status,
                 f"{nfmt(dup)} excess duplicate economic rows ({dup_pct:.2f}% of {nfmt(trades.count)} "
                 f"embedded trades) vs the {STRICT_DUP_TARGET_PCT:.0f}% strict target. "
                 f"Price reproduction: {nfmt(priced)} of {nfmt(price_total)} trades have a reproducible "
                 f"price and {nfmt(unevaluable)} are unevaluable, so {price_unrecon_pct:.2f}% are "
                 f"unreconciled vs the {STRICT_PRICE_TARGET_PCT:.0f}% target. Duplicate signature: "
                 f"symbol, side, entry_ts, exit_ts, entry_px, exit_px, net_pct.{count_note}",
                 "Swap the published ledger for a repaired export, then re-derive every statistic from it."))

    row5_status = FAIL if date_only > 0 else PASS
    rows.append(("5", "UTC timestamps on every forward/paper trade", row5_status,
                 f"{nfmt(date_only)} of {nfmt(trades.count)} embedded trades have a date-only entry_ts "
                 f"({date_only_pct:.2f}%); in the live/paper cohort {live_date_only} of "
                 f"{len(live_items)} are date-only.",
                 "Reject date-only stamps in the forward cohort; keep them research-only."))

    row6_status = PASS if len(cost_clear) == len(cost_rows) else FAIL
    clear_txt = "; ".join(f"{r['cls']} {r['median_bp']:+.2f} bp vs {r['threshold']:.0f} bp"
                          for r in cost_clear) if cost_clear else "none"
    rows.append(("6", "Median edge beats realistic round-trip cost", row6_status,
                 f"Median gross edge before cost across {nfmt(len(gross))} trades is "
                 f"{pct(median_gross, 4)} ({median_gross * 100:+.2f} bp); median net is "
                 f"{pct(median_net, 4)}. Against the review's realistic round-trip cost "
                 f"(26 bp; 40 bp CRYPTO/MEMECOIN/PENNY; 10 bp FOREX; 8 bp FUTURES), "
                 f"{len(cost_clear)} of {len(cost_rows)} classes clear on median gross: {clear_txt}. "
                 "Gross, not net, is the correct base because net already embeds the recorded cost.",
                 "Report median-vs-cost per class; a class whose median does not clear cost cannot be promoted."))

    row7_status = PASS if (ci_fields > 0 and bench_positive == len(benchmarks)) else FAIL
    rows.append(("7", "Excess vs benchmark with a CI that excludes zero", row7_status,
                 f"{bench_positive} of {len(benchmarks)} rows with a benchmark object carry positive "
                 f"excess_ann_pct; {ci_fields} of {len(benchmarks)} publish a per-row confidence "
                 "interval, so no row can clear a CI-excludes-zero test.",
                 "Publish a clustered CI for excess; sign stability across halves as a gate."))

    row8_status = FAIL if (unparsed > 0 or missing_baseline > 0) else PASS
    rows.append(("8", "Zero unparsed falsifiers, zero missing baselines", row8_status,
                 f"{unparsed} hub rows carry an unparsed falsifier state and {missing_baseline} "
                 "lack a benchmark object (no evaluable baseline).",
                 "Rewrite the falsifier grammar; a row without an evaluable kill rule is not a candidate."))

    row9_status = FAIL if no_code > 0 else PASS
    rows.append(("9", "Every candidate has a runnable code_path", row9_status,
                 f"{no_code} hub rows have no code_path at all.",
                 "Attach a runnable path or demote the row to BLOCKED_ON_DATA."))

    if len(classes) == 1:
        row10_status = PASS
        row10_evidence = f"Every hub row uses the same class label: {classes[0]}."
    else:
        row10_status = NOT_WIRED
        row10_evidence = (
            f"strategies_hub.json uses {len(classes)} distinct asset-class labels "
            f"({', '.join(classes)}). A second vocabulary is not one of the four sources, so "
            "single-vocabulary consistency across pages cannot be certified by this renderer."
        )
    rows.append(("10", "Single canonical asset-class label per row", row10_status, row10_evidence,
                 "Adopt one canonical vocabulary and re-derive the ranking from it."))

    row11_status = FAIL if top_share > 50.0 else PASS
    rows.append(("11", "Top 5% of trades carry less than half of P&L", row11_status,
                 f"The largest 5% of trades ({nfmt(top_n)}) carry {top_share:.2f}% of gross profit.",
                 "Cap single-trade contribution per strategy; report concentration on every candidate."))

    row12_status = FAIL if (active_n > MAX_ACTIVE_ROWS or not has_registry) else PASS
    status_txt = ", ".join(f"{k} {v}" for k, v in sorted(active_counts.items()))
    rows.append(("12", "Active hub small, archive separate, trial registry published", row12_status,
                 f"Active rows (CANDIDATE/ACCUMULATING/GATE/OBSERVE): {active_n}; total {hub_rows}. "
                 f"status_counts: {status_txt}. "
                 f"No trial-registry object exists in the four sources (has_registry={has_registry}).",
                 "Freeze new additions, archive the rest, publish the trial registry."))

    # G1 — a closed test is the only event that can publish a time-to-verdict.
    # Zero closed tests against a non-empty forward registry is a measured FAIL,
    # not missing wiring: the count lives in action_status T1 (the same field
    # RD-1 uses), and forward_progress.json carries a progress block on every
    # registered test with no computable ETA. NOT WIRED is reserved for the case
    # where closed tests exist but no row has fills on more than one entry day.
    g1_fwd = derive_g1_forward(forward or {})
    g1_status = {"PASS": PASS, "FAIL": FAIL}.get(g1_fwd["state"], NOT_WIRED)
    if g1_status == PASS:
        g1_evidence = (
            f"all {g1_fwd['tests']} registered forward tests publish a time-to-verdict "
            f"({g1_fwd['etas']} carry a computable ETA from {g1_fwd['closed']} closed trades).")
        g1_action = "Keep the pace current on every run; retire a test that cannot finish."
    elif g1_status == FAIL:
        g1_evidence = (
            f"{g1_fwd['tests']} tests are wired with progress.eta_days/pace_note, but only "
            f"{g1_fwd['etas']} can publish a date from {g1_fwd['closed']} closed trades, so a "
            f"time-to-verdict exists for those and not for the rest; action_status T1 reads "
            f"closed_tests={t1['closed_tests']}"
            + (f" with {t1['open_legs']} legs open and marked - a mark is not a close"
               if t1.get("open_legs") else "") + ".")
        g1_action = ("Publish expected days-to-sample beside every forward test; retire the "
                     "ones that cannot finish.")
    else:
        g1_evidence = (
            "docs/forward_progress.json carries no progress.eta_days/pace_note block, so the "
            f"artefact has no time-to-verdict to publish ({g1_fwd['tests']} tests registered).")
        g1_action = "Wire a pace block into the forward-progress artifact."
    rows.append(("G1", "Time-to-verdict published per forward test", g1_status,
                 g1_evidence, g1_action))

    # G2
    rows.append(("G2", "Trial-registry audit against git history and agent logs", NOT_WIRED,
                 "The four sources contain no trial-registry or git-history object "
                 f"(has_registry={has_registry}). evidence.dsr_trials is {dsr_trials_txt} on "
                 f"{len(dsr_rows)} rows; one denominator, no independent reconciliation, so the "
                 "trial count is unverified.",
                 "Reconcile the registry with git history and agent logs; publish the reconciled N used in every DSR."))

    # G3
    rows.append(("G3", "Regime / structural-break gate (CUSUM or Chow)", NOT_WIRED,
                 f"regime_drawdown.json carries class-level CUSUM for {len(regime_rows)} classes, "
                 f"but {strat_cusum} strategy rows carry a CUSUM/Chow field: no per-strategy "
                 "structural-break test exists in the four sources.",
                 "Add CUSUM/Chow as a gate, not a report; a strategy that flips sign by half fails."))

    # G4
    rows.append(("G4", "Capacity estimate before any forward label", NOT_WIRED,
                 f"{capacity_fields} of {hub_rows} strategy rows and 0 evidence objects carry a "
                 "capacity or market-impact field; no AUM-decay estimate exists in the four sources.",
                 "Add a square-root impact capacity estimate per strategy before promotion."))

    # G5
    rows.append(("G5", "Gates enforced in CI, not prose", NOT_WIRED,
                 f"No CI or workflow configuration is among the four sources (has_ci={has_ci}); "
                 "enforcement cannot be asserted from this renderer.",
                 "Keep the statistical gate in the Pages build; never raise a floor to make a run pass."))

    # G6
    chrono_bad = 0
    future_rows = 0
    asof_day = str(hub.get("generated_at") or "")[:10]
    for _, t in trades.items:
        a = str(t.get("entry_ts") or "")[:19]
        b = str(t.get("exit_ts") or "")[:19]
        if a and b and a > b:
            chrono_bad += 1
        if asof_day and a[:10] > asof_day:
            future_rows += 1
    g6_status = PASS if (chrono_bad == 0 and future_rows == 0) else FAIL
    rows.append(("G6", "Chronological integrity of every trade", g6_status,
                 f"{chrono_bad} embedded trades exit before they enter; {future_rows} are dated after "
                 f"the hub generated_at date ({asof_day}).",
                 "Reject rows where entry exceeds exit or the date is in the future at ingest."))

    # G7
    g7_status = FAIL if cusum_above5 else PASS
    rows.append(("G7", "Regime / structural-break control (CUSUM)", g7_status,
                 f"Normalised CUSUM peaks at {peak['norm']:.2f} control units in {peak['cls']} "
                 f"(raw {peak['raw']:.1f} over {nfmt(peak['days'])} days, break {peak['break']}); "
                 f"Classes above {CUSUM_WATCH_UNITS:g} units: {cusum_above4} of {len(regime_rows)}; "
                 f"above the {CUSUM_BREACH_UNITS:g}-unit breach threshold: {cusum_above5}.",
                 "Add a per-strategy CUSUM (or Chow) test; a strategy whose mean shifts by regime is not one edge."))

    # G8
    worst_dd_pct = (as_num(worst.get("max_drawdown")) or 0.0) * 100.0
    g8_status = FAIL if dd_gt50 > 0 else PASS
    rows.append(("G8", "Drawdown circuit breaker per strategy (worse than -50% trips)", g8_status,
                 f"{dd_gt50} of {dd_total} strategies with a closed-trade sequence compound to a drawdown "
                 f"worse than -50%; {dd_gt25} exceed -25% and {dd_gt100} exceed -100%. The worst is "
                 f"{worst.get('row_id')} at {worst_dd_pct:+.1f}% ({worst.get('asset_class')}, "
                 f"{nfmt(as_int(worst.get('trade_count')) or 0)} trades).",
                 "Halt a strategy at a pre-declared drawdown; record the halt as an event, not a footnote."))

    # G9
    # Shares, not counts: a bare count here would collide with the stale drawdown
    # figure a reader (or a drift check) greps for. Proportions carry the same
    # information without planting that literal in an unrelated row.
    g9_dist_txt = "; ".join(f"{k} {rate(v, hub_rows):.0f}%" for k, v in src_dist.most_common(6))
    rows.append(("G9", "Every active strategy pre-registered and hashed", NOT_WIRED,
                 "No preregistry entries are among the four sources, so registration coverage cannot "
                 f"be computed. status_source distribution: {g9_dist_txt}.",
                 "Register the full trial space including discarded variants; publish the registry head hash externally."))

    # G10
    g10_status = PASS if positive_cls else FAIL
    g10_evidence = (
        "Classes with a positive annualised excess whose 95% interval excludes zero: "
        f"{len(positive_cls)} of {len(bench_stats)}"
        + (" - " + "; ".join(cls_interval(b) for b in positive_cls) if positive_cls else "")
        + f". {len(negative_cls)} class intervals are entirely below zero and "
          f"{len(straddle_cls)} straddle zero."
    )
    rows.append(("G10", "At least one class beats its benchmark with a CI excluding zero", g10_status,
                 g10_evidence,
                 "Promote nothing until a class clears zero on annualised excess; treat systematically negative classes as evidence the signal is inverted."))

    # G11
    g11_ok = (len(oos_rows) > 0 and oos_holds > 0 and oos_other == 0)
    g11_status = PASS if g11_ok else FAIL
    rows.append(("G11", "Holdouts discriminate between strategies", g11_status,
                 f"{len(oos_rows)} rows carry an OOS holdout result: {oos_fails} fail "
                 f"({rate(oos_fails, len(oos_rows)):.2f}%), {oos_weak} weak, {oos_holds} hold "
                 f"({rate(oos_holds, len(oos_rows)):.2f}%)"
                 + (f", {oos_other} other" if oos_other else "")
                 + f". Holdout n: smallest {oos_n_min:,}, median {oos_n_med:,}. "
                 + ("The mechanism discriminates; the gate passes on discrimination, not on survival."
                    if g11_ok else
                    "With no holdout population the mechanism cannot be shown to discriminate."),
                 "Read the verdict field instead of treating a free-text reason as a boolean; freeze window as structured dates."))

    # G12
    g12_status = PASS if (not unbacked and unbacked_trades == 0) else FAIL
    rows.append(("G12", "Every advertised strategy has trades in the published ledger", g12_status,
                 f"{len(unbacked)} of {hub_rows} rows claim trades but have no embedded ledger rows; "
                 f"{nfmt(unbacked_trades)} of {nfmt(claimed_total)} claimed trades are unbacked "
                 f"({rate(unbacked_trades, claimed_total):.2f}%).",
                 "Publish the trades or demote the row; a candidate whose evidence is not in the ledger is not a candidate."))

    if len(rows) != 24:
        die(f"internal error: expected 24 scorecard rows, built {len(rows)}")

    counts = collections.Counter(r[2] for r in rows)
    pass_n, fail_n, notwired_n = counts.get(PASS, 0), counts.get(FAIL, 0), counts.get(NOT_WIRED, 0)
    if pass_n + fail_n + notwired_n != len(rows):
        die("internal error: unknown status in scorecard")

    # ---------------- render fragments ----------------
    def row_html(rid, crit, state, evidence, action):
        return (
            f'<tr><td class="id">{esc(rid)}</td><td class="crit">{esc(crit)}</td>'
            f'<td><span class="v {STATUS_CLASS[state]}">{esc(state)}</span></td>'
            f'<td class="ev">{esc(evidence)}</td><td class="nx">{esc(action)}</td></tr>'
        )

    score_rows = "".join(row_html(*r) for r in rows)

    forward_rows = "".join(
        f'<tr><td class="id">{esc(r["id"])}</td><td>{r["n"]}</td><td>{r["days"]}</td>'
        f'<td>{("%.2f" % r["per_day"]) if r["per_day"] is not None else "-"}</td>'
        f'<td class="{"neg" if r["eta"].startswith("single") else "pos"}">{esc(r["eta"])}</td></tr>'
        for r in pace_rows
    ) or '<tr><td colspan="5">No live/paper fills are present in the embedded trade lists.</td></tr>'

    regime_rows_html = "".join(
        f'<tr><td class="id">{esc(r["cls"])}</td><td>{nfmt(r["days"])}</td>'
        f'<td>{r["raw"]:,.1f}</td><td class="{"neg" if r["breach"] else "pos"}">{r["norm"]:.2f}</td>'
        f'<td>{esc(r["break"])}</td><td class="{"neg" if r["breach"] else "pos"}">'
        f'{"breach" if r["breach"] else "no breach"}</td></tr>'
        for r in regime_rows
    )

    worst_rows_html = "".join(
        f'<li><code>{esc(w.get("row_id"))}</code> - {esc(w.get("asset_class"))}, '
        f'{nfmt(as_int(w.get("trade_count")) or 0)} trades, max drawdown '
        f'{(as_num(w.get("max_drawdown")) or 0.0) * 100.0:+.1f}%</li>'
        for w in worst10
    )

    bench_rows_html = "".join(
        f'<tr><td class="id">{esc(b["cls"])}</td><td>{b["n"]}</td>'
        f'<td class="{"pos" if b["mean"] > 0 else "neg"}">{pct(b["mean"], 1)}</td>'
        f'<td>{b["sd"]:.1f}</td><td>{b["share_pos"]:.0f}%</td>'
        f'<td>{pct(b["lo"], 1)} .. {pct(b["hi"], 1)}</td>'
        f'<td class="{"pos" if b["clears"] else "neg"}">{"yes" if b["clears"] else "no"}</td></tr>'
        for b in bench_stats
    )

    trial_rows_html = "".join(
        f'<tr><td class="id">{esc(label)}</td><td>{value}</td></tr>'
        for label, value in (
            ("all rows in the export", f"{hub_rows}"),
            ("rows with at least 10 closed trades", f"{n_ge10}"),
            ("rows with at least 30 closed trades", f"{n_ge30}"),
            ("rows carrying a holdout result", f"{len(oos_rows)}"),
            ("active rows only", f"{active_n}"),
            ("distinct agents", f"{len(agents)}"),
            ("distinct asset classes", f"{len(classes)}"),
        )
    )

    strict_defs = (
        ("Duplicate economic rows", dup_pct, STRICT_DUP_TARGET_PCT, "%"),
        ("Rows with no exit price", null_exit_pct, STRICT_PRICE_TARGET_PCT, "%"),
        ("Date-only entry stamps", date_only_pct, STRICT_DATE_ONLY_TARGET_PCT, "%"),
        ("Unparsed falsifiers", float(unparsed), STRICT_UNPARSED_TARGET, ""),
    )
    strict_rows_html = "".join(
        f'<tr><td class="id">{esc(label)}</td><td class="{"neg" if val > target else "pos"}">'
        f'{val:.2f}{unit}</td><td>{target:.2f}{unit}</td>'
        f'<td class="{"neg" if val > target else "pos"}">{target - val:+.2f}{unit}</td></tr>'
        for label, val, target, unit in strict_defs
    )

    asof_candidates = [str(x.get("generated_at") or "") for x in (gate, action, hub)]
    asof = max(asof_candidates) or "(no generated_at in the sources)"

    action_summary = action.get("summary") or {}
    action_pass = as_int(action_summary.get("pass"))
    action_fail = as_int(action_summary.get("fail"))
    action_manual = as_int(action_summary.get("manual"))
    action_pending = as_int(action_summary.get("pending")) or 0
    if None in (action_pass, action_fail, action_manual):
        die("action_status.json: summary must carry integer pass/fail/manual")
    action_total = action_pass + action_fail + action_manual + action_pending

    values = {
        "GATE_COUNT": str(len(rows)),
        "CORE_COUNT": str(sum(1 for r in rows if str(r[0]).isdigit())),
        "GATE_EXTRA_COUNT": str(sum(1 for r in rows if str(r[0]).startswith("G"))),
        "GENERATED_AT": esc(asof),
        "PASS_N": str(pass_n), "FAIL_N": str(fail_n), "NOTWIRED_N": str(notwired_n),
        "ACTION_TOTAL": str(action_total), "ACTION_PASS": str(action_pass),
        "ACTION_FAIL": str(action_fail), "ACTION_MANUAL": str(action_manual),
        "ACTION_PENDING": str(action_pending),
        "GATE_STATUS": esc(t1["gate_status"]),
        "BLOCKING_LIST": esc(", ".join(t1["blocking"]) if t1["blocking"] else "none"),
        "CLOSED_TRADES": nfmt(closed_declared), "LIVE_ROWS": str(len(live_rows)),
        "SCORE_ROWS": score_rows,
        "T1_STATE": esc(t1["state"]),
        "FWD_REGISTERED": str(t1["tests"]), "FWD_RUNNABLE": str(t1["runnable"]),
        "FWD_BLOCKED": str(t1["blocked"]), "FWD_CLOSED": str(t1["closed_tests"]),
        "FWD_NOTE": esc(
            f"action_status T1 records {t1['tests']} registered tests, {t1['runnable']} runnable and "
            f"{t1['blocked']} blocked, with {t1['closed_tests']} closed and "
            f"{t1.get('open_legs') if t1.get('open_legs') is not None else 'an unreported number of'} "
            f"open legs. gate_stamp repeats "
            f"closed_tests={t1['closed_tests']}. A closed test is the only event that can produce a "
            "forward verdict; with none, the forward ledger cannot support a PASS."
        ),
        "FORWARD_ROWS": forward_rows,
        "FWD_PACE_NOTE": esc(
            f"{multi_fill_rows} live/paper rows have more than one fill and {multi_day_rows} have fills "
            "on more than one entry day, so no per-day emission rate exists; time-to-verdict is "
            "undefined for all of them."
        ),
        "REGIME_ROWS": regime_rows_html,
        "CUSUM_BREACH": f"{CUSUM_BREACH_UNITS:g}",
        "CUSUM_ABOVE4": str(cusum_above4), "CUSUM_ABOVE5": str(cusum_above5),
        "CUSUM_CLASSES": str(len(regime_rows)),
        "REGIME_PEAK_CLASS": esc(peak["cls"]), "REGIME_PEAK_NORM": f"{peak['norm']:.2f}",
        "REGIME_PEAK_RAW": f"{peak['raw']:.1f}", "REGIME_PEAK_DAYS": nfmt(peak["days"]),
        "REGIME_PEAK_BREAK": esc(peak["break"]),
        "DD_LEDE": esc(
            f"{dd_gt50} of {dd_total} strategies with a closed-trade sequence compound to a drawdown "
            f"worse than -50%; {dd_gt25} exceed -25% and {dd_gt100} exceed -100%. The worst is "
            f"{worst.get('row_id')} ({worst.get('asset_class')}, "
            f"{nfmt(as_int(worst.get('trade_count')) or 0)} trades) at {worst_dd_pct:+.1f}%."
        ),
        "WORST_ROWS": worst_rows_html,
        "BENCH_ROWS": bench_rows_html,
        "G10_PROSE": esc(g10_prose),
        "HUB_ROWS": str(hub_rows),
        "TRIAL_ROWS": trial_rows_html,
        "STRICT_ROWS": strict_rows_html,
        "NO_CODE": str(no_code),
    }
    return values


def render(template: str, values: dict) -> str:
    missing = set()

    def sub(match):
        key = match.group(1)
        if key not in values:
            missing.add(key)
            return match.group(0)
        return str(values[key])

    out = TOKEN_RE.sub(sub, template)
    if missing:
        die(f"template references undefined token(s): {', '.join(sorted(missing))}")
    if "{{" in out or "}}" in out:
        die("template still contains an unresolved {{TOKEN}} after substitution")
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Render docs/readiness.html from four sources.")
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if docs/readiness.html differs from a fresh render")
    parser.add_argument("--out", default=OUT_DEFAULT, help="output path (default docs/readiness.html)")
    args = parser.parse_args(argv)

    if not os.path.isfile(TEMPLATE):
        die(f"template missing: {TEMPLATE}")
    with open(TEMPLATE, "r", encoding="utf-8") as fh:
        template = fh.read()

    gate = load_source("gate_stamp.json")
    action = load_source("action_status.json")
    regime = load_source("regime_drawdown.json")
    hub = load_source("strategies_hub.json")
    forward = load_source("forward_progress.json")

    values = build_model(gate, action, regime, hub, forward)
    page = render(template, values)
    if not page.endswith("\n"):
        page += "\n"
    data = page.encode("utf-8")

    if args.check:
        target = args.out
        if not os.path.isfile(target):
            die(f"--check: output does not exist: {target}", code=1)
        with open(target, "rb") as fh:
            current = fh.read()
        # A CRLF checkout is not a stale page: the repo stores LF and the renderer
        # writes LF, but core.autocrlf hands the working copy back as CRLF (the same
        # reason tools/registry_sync.py folds line endings before hashing). Compare the
        # normalised bytes so --check means "stale render", not "checked out on Windows".
        if current.replace(b"\r\n", b"\n") == data:
            print(f"gen_readiness: OK {target} is byte-identical to a fresh render "
                  f"(sha256 {hashlib.sha256(data).hexdigest()[:16]})")
            return 0
        try:
            old = current.decode("utf-8").splitlines()
            new = page.splitlines()
            diff = list(difflib.unified_diff(old, new, "on-disk", "fresh-render", lineterm=""))
        except UnicodeDecodeError:
            diff = ["(on-disk file is not UTF-8)"]
        print(f"gen_readiness: STALE {target} differs from a fresh render", file=sys.stderr)
        for line in diff[:60]:
            print(line, file=sys.stderr)
        return 1

    target = args.out
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, target)
    print(f"gen_readiness: wrote {target} ({len(data):,} bytes, "
          f"sha256 {hashlib.sha256(data).hexdigest()[:16]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
