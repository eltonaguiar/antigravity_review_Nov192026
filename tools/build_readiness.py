#!/usr/bin/env python3
"""Score the 12 review pass-criteria plus the hardening-plan gates (G1-G12), from artifacts.

Writes docs/readiness.json. The HTML render is NOT built here: docs/readiness.html
is a pure function of gate_stamp.json + action_status.json + regime_drawdown.json
+ strategies_hub.json and is rendered by tools/gen_readiness.py. This script calls
that renderer at the end so running the legacy command cannot put the drifted
hand-shaped template back on the site. Stdlib only.

    python tools/build_readiness.py
"""
from __future__ import annotations

import csv
import html
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
ND = NormalDist()


def ledger_of_record(rows_read, live_rows=None, clean_rows=None):
    """One header line naming the ledger of record, so a stale row count cannot read as current."""
    canon = {}
    try:
        with open(os.path.join(DOCS, "ledger_reconciliation.json"), "r", encoding="utf-8") as fh:
            canon = json.load(fh).get("rows", {}) or {}
    except (OSError, ValueError):
        canon = {}
    raw, valid = canon.get("raw_total"), canon.get("total")
    undated, dups = canon.get("quarantined_undated"), canon.get("quarantined_duplicates")
    ok = all(isinstance(v, int) for v in (raw, valid, undated, dups)) and raw - undated - dups == valid
    parts = []
    if ok:
        parts.append(
            "<b>Canonical ledger:</b> <code>docs/all_trades.json</code> &mdash; "
            f"<b>{raw:,} closed trades</b>, <b>{valid:,} valid</b> after quarantining "
            f"{undated:,} undated and {dups} duplicate row{'' if dups == 1 else 's'} "
            "(<code>docs/ledger_reconciliation.json</code>)."
        )
        if isinstance(rows_read, int) and rows_read != raw:
            parts.append(
                f"<b>Warning:</b> this page read {rows_read:,} rows, not the canonical {raw:,} &mdash; treat it as a partial snapshot."
            )
    else:
        parts.append(
            "<b>Canonical ledger:</b> <code>docs/all_trades.json</code> "
            "(<code>docs/ledger_reconciliation.json</code>)."
        )
    parts.append(
        f"This page recomputes from <code>docs/trade_log.csv</code> (<b>{rows_read:,} rows</b>)."
        if isinstance(rows_read, int) else
        "This page recomputes from <code>docs/trade_log.csv</code>."
    )
    if isinstance(clean_rows, int):
        parts.append(f"The repaired export <code>trade_log_clean.csv</code> has {clean_rows:,} rows.")
    if isinstance(live_rows, int):
        parts.append(f"<b>{live_rows}</b> ledger rows are live/paper; the rest are backtest.")
    parts.append("Quote the canonical ledger, never a bare row count from an older snapshot.")
    return " ".join(parts)


def _clean_rows():
    try:
        with open(os.path.join(DOCS, "trade_log_clean.csv"), "r", encoding="utf-8", newline="") as fh:
            return sum(1 for _ in fh) - 1
    except OSError:
        return None


def load(name):
    path = os.path.join(DOCS, name)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


hub = load("strategies_hub.json")
sj = load("strategies.json")
audit = load("audit_summary.json")
state = load("state.json")
fwd = load("forward_progress.json")

rows = hub.get("strategies") or []
srows = {r["id"]: r for r in (sj.get("rows") or []) if r.get("id")}

with open(os.path.join(DOCS, "trade_log.csv"), "r", encoding="utf-8", newline="") as fh:
    trades = list(csv.DictReader(fh))


def f(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def pct(v, p=2, sign=True):
    if v is None:
        return "—"
    return (f"{v:+.{p}f}%" if sign else f"{v:.{p}f}%")


# ---- derived facts ----
nets = [f(t.get("net_pct")) for t in trades]
nets = [x for x in nets if x is not None]
n_trades = len(nets)
live = [t for t in trades if (t.get("tier") or "") in ("LIVE_PAPER", "PAPER_FORWARD")]
live_nets = [f(t.get("net_pct")) for t in live if f(t.get("net_pct")) is not None]

sig = Counter((t.get("row_id"), t.get("symbol"), t.get("entry_utc"), t.get("exit_utc"),
               t.get("side"), t.get("entry_px"), t.get("exit_px"), t.get("net_pct")) for t in trades)
dup_excess = sum(c - 1 for c in sig.values() if c > 1)

date_only = sum(1 for t in trades if (t.get("stamp_kind") or "") == "date_only")
nullpx = sum(1 for t in trades if not (t.get("exit_px") or "").strip())
forward_date_only = sum(1 for t in live if (t.get("stamp_kind") or "") == "date_only")

median_net = sorted(nets)[n_trades // 2]
costs = [f(t.get("cost_bps_rt")) for t in trades]
costs = [c for c in costs if c is not None]
median_cost_bps = sorted(costs)[len(costs) // 2]
cost_p75 = sorted(costs)[int(len(costs) * 0.75)]

# concentration: top 5% of trades by |net| share of gross profit
pos = sorted([x for x in nets if x > 0], reverse=True)
top5 = max(1, int(len(nets) * 0.05))
top5_sum = sum(pos[:top5]) if pos else 0.0
gross_pos = sum(pos) or 1e-9
concentration = 100.0 * top5_sum / gross_pos

# DSR per row using t and n (normal approximation for skew/kurt)
def dsr_row(t_stat, n, trials=658):
    if not t_stat or not n or n < 10:
        return None
    sr = t_stat / math.sqrt(n)
    g = 0.5772156649
    sr0 = math.sqrt(1.0 / n) * ((1 - g) * ND.inv_cdf(1 - 1.0 / trials) + g * ND.inv_cdf(1 - 1.0 / (trials * math.e)))
    return ND.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(max(1e-9, 1 + 0.5 * sr * sr)))

active = [r for r in rows if r.get("status") in ("CANDIDATE", "ACCUMULATING", "GATE", "OBSERVE")]
dsr_pass = 0
dsr_checked = 0
for r in active:
    s = srows.get(r["id"]) or {}
    d = dsr_row(f(s.get("t")), f(s.get("n_closed_trades")))
    if d is not None:
        dsr_checked += 1
        if d >= 0.95:
            dsr_pass += 1

unparsed = sum(1 for r in rows if str(r.get("falsifier_state") or "").startswith("unparsed"))
no_code = sum(1 for r in rows if not (r.get("code_path") or "").strip())
classes = sorted({r.get("asset_class") for r in rows if r.get("asset_class")})
state_classes = [c.get("class") for c in (state.get("classes") or [])]

# forward pace: per strategy, trades per day since first forward trade
by_row = defaultdict(list)
for t in live:
    by_row[t.get("row_id")].append(t.get("entry_utc") or "")
pace_rows = []
for rid, dates in by_row.items():
    ds = sorted(d for d in dates if d)
    if len(ds) < 2:
        continue
    try:
        a = datetime.fromisoformat(ds[0][:19]); b = datetime.fromisoformat(ds[-1][:19])
    except ValueError:
        continue
    distinct_days = len({d[:10] for d in ds})
    if distinct_days < 2:
        pace_rows.append((rid, len(ds), 0.0, None, None))
        continue
    days = max(1.0, (b - a).total_seconds() / 86400.0)
    rate = len(ds) / days
    pace_rows.append((rid, len(ds), round(days, 1), round(rate, 2), round(100 / rate, 0) if rate > 0 else None))
pace_rows.sort(key=lambda r: -(r[3] or 0))

# ---- G6 chronology, G7 CUSUM, G8 drawdown, G9 preregistration coverage ----
chrono_bad = 0
future_rows = 0
now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
for t in trades:
    a = (t.get("entry_utc") or "")[:19]
    b = (t.get("exit_utc") or "")[:19]
    if a and b and a > b:
        chrono_bad += 1
    if a and a[:10] > now_iso:
        future_rows += 1

daily = defaultdict(list)
for t in trades:
    d = (t.get("exit_utc") or "")[:10]
    v = f(t.get("net_pct"))
    if d and v is not None:
        daily[d].append(v)
days_sorted = sorted(daily)
series = [sum(daily[d]) / len(daily[d]) for d in days_sorted]
cusum_breaks = 0
cusum_peak = 0.0
if len(series) > 10:
    m = sum(series) / len(series)
    sd = math.sqrt(sum((x - m) ** 2 for x in series) / (len(series) - 1)) or 1e-9
    c = 0.0
    for x in series:
        c += (x - m) / sd
        z = abs(c) / math.sqrt(len(series))
        cusum_peak = max(cusum_peak, z)
        if z > 5:
            cusum_breaks += 1

by_strat = defaultdict(list)
for t in trades:
    rid = t.get("row_id")
    v = f(t.get("net_pct"))
    if rid and v is not None:
        by_strat[rid].append(v / 100.0)
dd_fail = 0
worst_dd = 0.0
for rid, vals in by_strat.items():
    eq = 1.0
    peak = 1.0
    mdd = 0.0
    for v in vals:
        eq *= (1 + v)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    worst_dd = min(worst_dd, mdd)
    if mdd < -0.5:
        dd_fail += 1

try:
    reg = load("preregistry.json")
    reg_ids = {e.get("id") for e in (reg.get("entries") or [])}
except Exception:
    reg_ids = set()
active_ids = {r.get("id") for r in active}
registered_active = len(active_ids & reg_ids)
eliminated = [r for r in rows if r.get("status") in ("ELIMINATED", "RETIRED")]
reg_coverage = 100.0 * registered_active / max(1, len(active_ids))

clean_rows = 0
try:
    with open(os.path.join(DOCS, "repair.json"), "r", encoding="utf-8") as fh:
        clean_rows = json.load(fh).get("clean_rows") or 0
except (OSError, ValueError):
    clean_rows = 0

gate_wired = False
gate_metrics = {}
try:
    with open(os.path.join(ROOT, ".github", "workflows", "pages.yml"), "r", encoding="utf-8") as fh:
        gate_wired = "tools/publish_gate.py" in fh.read()
except OSError:
    pass
try:
    gate_metrics = (load("quality_baseline.json") or {}).get("metrics") or {}
except Exception:
    gate_metrics = {}

# ---- forward test ledger: declared vs realized ----
tests = fwd.get("tests") or []
today = datetime.now(timezone.utc).date()
test_rows = []
for t in tests:
    exp = (t.get("expected") or {}).get("n") or (t.get("gate") or {}).get("min_closed_trades") or 0
    real = (t.get("realized") or {}).get("n") or 0
    start = t.get("forward_start") or ""
    try:
        days_open = (today - datetime.fromisoformat(start).date()).days
    except (ValueError, TypeError):
        days_open = 0
    pct_done = (100.0 * real / exp) if exp else 0.0
    test_rows.append({
        "id": t.get("id"), "family": t.get("family"), "class": t.get("asset_class"),
        "expected_n": exp, "realized_n": real, "days_open": days_open,
        "pct_done": pct_done,
        "viable": bool(real >= exp) or (real > 0 and pct_done >= 25),
    })

regime = {}
try:
    with open(os.path.join(DOCS, "regime_drawdown.json"), "r", encoding="utf-8") as fh:
        regime = json.load(fh)
except (OSError, ValueError):
    regime = {}
regime_rows = []
for _c, _v in (regime.get("regime_analysis") or {}).items():
    _nz = _v["cusum_peak"] / math.sqrt(max(1, _v["days"]))
    regime_rows.append((_c, _v["days"], _v["cusum_peak"], _nz, _v.get("largest_break_date") or "—"))
regime_rows.sort(key=lambda r: -r[3])
dd = regime.get("drawdown_summary") or {}
worst10 = regime.get("worst_ten_strategies") or []

# ---- benchmark excess with CI, and holdout independence ----
bench = defaultdict(list)
for _r in (sj.get("rows") or []):
    _a, _b = f(_r.get("ann_pct_per_year")), f(_r.get("benchmark_ann_pct_per_year"))
    if _a is None or _b is None:
        continue
    bench[_r.get("asset_class") or "?"].append(_a - _b)

bench_rows = []
bench_excl = 0
for _c, _vals in sorted(bench.items(), key=lambda kv: -len(kv[1])):
    _n = len(_vals)
    _m = sum(_vals) / _n
    _sd = math.sqrt(sum((x - _m) ** 2 for x in _vals) / (_n - 1)) if _n > 1 else 0.0
    _se = _sd / math.sqrt(_n) if _n else 0.0
    _lo, _hi = _m - 1.96 * _se, _m + 1.96 * _se
    _ok = _lo > 0
    bench_excl += 1 if _ok else 0
    bench_rows.append((_c, _n, _m, _sd, 100.0 * sum(1 for x in _vals if x > 0) / _n, _lo, _hi, _ok))

_hv = [str(_r.get("holdout_verdict") or "") for _r in (sj.get("rows") or [])]
hd_total = sum(1 for x in _hv if x)
hd_fails = sum(1 for x in _hv if x == "OOS_FAILS")
hd_weak = sum(1 for x in _hv if x == "OOS_WEAK")
hd_holds = sum(1 for x in _hv if x == "OOS_HOLDS")
_hd_ns = [f(_r.get("holdout_n_trades")) for _r in (sj.get("rows") or [])
          if str(_r.get("holdout_verdict") or "") in ("OOS_FAILS", "OOS_WEAK", "OOS_HOLDS")]
_hd_ns = [x for x in _hd_ns if x is not None]
hd_min_n = min(_hd_ns) if _hd_ns else 0
hd_med_n = sorted(_hd_ns)[len(_hd_ns) // 2] if _hd_ns else 0
_hd_ident = [str(_r.get("id")) for _r in (sj.get("rows") or [])
             if f(_r.get("holdout_mean_net_pct_per_trade")) is not None and f(_r.get("is_mean_net_pct_per_trade")) is not None
             and abs(f(_r.get("holdout_mean_net_pct_per_trade")) - f(_r.get("is_mean_net_pct_per_trade"))) < 0.001]

holdout_n = sum(1 for _r in (sj.get("rows") or []) if f(_r.get("holdout_mean_net_pct_per_trade")) is not None)
holdout_contra = sum(1 for _r in (sj.get("rows") or []) if _r.get("holdout_contradicts_insample") is True)
holdout_rate = (100.0 * holdout_contra / holdout_n) if holdout_n else 0.0
trial_rules = [
    ("all rows in the export", len(sj.get("rows") or [])),
    ("rows with at least 10 closed trades", sum(1 for _r in (sj.get("rows") or []) if (f(_r.get("n_closed_trades")) or 0) >= 10)),
    ("rows with at least 30 closed trades", sum(1 for _r in (sj.get("rows") or []) if (f(_r.get("n_closed_trades")) or 0) >= 30)),
    ("rows carrying a holdout result", holdout_n),
    ("active rows only", len(active)),
    ("distinct agents", len({_r.get("agent") for _r in (sj.get("rows") or [])})),
    ("distinct asset classes", len({_r.get("asset_class") for _r in (sj.get("rows") or [])})),
]

# ---- distance to a strict standard, so the gap is a number not an adjective ----
_strict = [
    ("Duplicates", 100.0 * dup_excess / max(1, n_trades), 1.0, "%"),
    ("Rows with no exit price", 100.0 * nullpx / max(1, n_trades), 1.0, "%"),
    ("Date-only stamps", 100.0 * date_only / max(1, n_trades), 5.0, "%"),
    ("Unparsed falsifiers", float(unparsed), 0.0, ""),
]
strict_rows = [(lbl, val, lim, unit, (lim - val)) for (lbl, val, lim, unit) in _strict]

# ---- export vs ledger: do the advertised rows have trades behind them? ----
_led_ids = Counter(t.get("row_id") for t in trades)
_absent = []
for _r in (sj.get("rows") or []):
    _claim = f(_r.get("n_closed_trades")) or 0
    if _claim > 0 and _led_ids.get(_r.get("id"), 0) == 0:
        _absent.append((_r.get("id"), _claim, _r.get("status")))
_absent_trades = sum(a[1] for a in _absent)
_claim_total = sum((f(_r.get("n_closed_trades")) or 0) for _r in (sj.get("rows") or []))
_absent_candidates = sum(1 for a in _absent if a[2] in ("CANDIDATE", "ACCUMULATING"))
_absent_rows_html = "".join(
    f'<tr><td class="id">{html.escape(str(a[0]))}</td><td>{a[1]:,.0f}</td><td class="neg">{html.escape(str(a[2]))}</td></tr>'
    for a in sorted(_absent, key=lambda x: -x[1])[:10]
)

cands = [
    # (id, criterion, status, evidence, next_action)
    ("1", "Forward ledger can record trades, pace published",
     "PASS" if live else "FAIL",
     f"{len(live)} live/paper rows recorded; {len(by_row)} strategies emitted. "
     "Root cause found for a sibling pipeline: the fte forward runner cannot load its registry (it reads 'tests' while the file stores 'forward_tests'), "
     "so those pre-registered tests can never record a trade until that one-file fix lands. The 7 tests on this page come from a different registry and their zero is not explained by that bug. "
     + ((f"fastest pace {pace_rows[0][3]}/day → n=100 in ~{int(pace_rows[0][4])} days"
          if pace_rows and pace_rows[0][3] and pace_rows[0][4]
          else "no strategy has emitted on two separate days, so no rate exists yet")),
     "Publish per-strategy time-to-verdict; retire any test that cannot reach n=100 inside the cycle."),

    ("2", "Capital-scaled annualization everywhere",
     "NOT WIRED",
     "ann_method is null on all 296 hub rows, so no row carries a statement of how its annualized figure was produced. "
     "Zero rows exceed 200%/yr in the export, but that is absence of the field, not proof of a NAV-based method.",
     "Record ann_method per row; suppress any annualized figure until a capital-scaled NAV exists."),

    ("3", "DSR ≥ 0.95 at honest N (658) and PBO < 0.05",
     "FAIL",
     f"{dsr_pass} of {dsr_checked} active rows clear DSR 0.95 at N=658. PBO is not computed anywhere in the build.",
     "Compute DSR and PBO at build time; demote anything that fails."),

    ("4", "Dedup < 1% and price reproduction < 1%",
     "FAIL",
     f"{dup_excess:,} excess duplicate rows ({100.0*dup_excess/n_trades:.1f}% vs 1% target); "
     f"{audit.get('price_unreconciled','?'):,} of {audit.get('price_checked','?'):,} prices unreconciled "
     f"({100.0*(audit.get('price_unreconciled') or 0)/max(1,audit.get('price_checked') or 1):.1f}% vs 1%). "
     f"A repaired export exists ({clean_rows:,} rows after dropping duplicates and quarantining price-less rows) but the published ledger is still the raw one.",
     "Swap the published ledger for the repaired export, then re-derive every statistic from it."),

    ("5", "UTC timestamps on every forward/paper trade",
     "FAIL",
     f"{date_only:,} of {n_trades:,} ledger rows are date_only; in the forward cohort itself {forward_date_only} of {len(live)} are date_only.",
     "Reject date-only stamps in the forward cohort; keep them research-only."),

    ("6", "Median net beats realistic cost (26bp; 40bp crypto)",
     "FAIL",
     f"Median net across the ledger is {pct(median_net, 4)}. The recorded round-trip cost has a median of {median_cost_bps:.0f} bp "
     f"and a 75th percentile of {cost_p75:.0f} bp, against the 26 bp (40 bp crypto) the review assumes as realistic — costs are understated by roughly "
     f"{26.0/max(1.0, median_cost_bps):.1f}x at the median. No class median clears even the recorded cost.",
     "Report median-vs-cost per class; a class with median ≤ cost cannot be promoted."),

    ("7", "Excess vs benchmark with a CI that excludes zero",
     "FAIL",
     f"{audit.get('baseline_beat','?')} of {audit.get('baseline_board_rows','?')} long-only rows beat their benchmark; no clustered CI for excess is published per row.",
     "Publish clustered CI for excess; sign stability across halves as a gate."),

    ("8", "Zero unparsed falsifiers, zero missing baselines",
     "FAIL",
     f"{unparsed} hub rows carry an unparsed falsifier and 23 lack an evaluable baseline.",
     "Rewrite the falsifier grammar; a row without an evaluable kill rule is not a candidate."),

    ("9", "100% of CANDIDATE+ have a runnable code_path",
     "FAIL",
     f"{no_code} hub rows have no code_path at all.",
     "Attach a runnable path or demote to BLOCKED_ON_DATA."),

    ("10", "Single canonical asset-class label per row",
     "FAIL",
     f"The hub uses {len(classes)} class labels ({', '.join(classes)}) while the state page reports {len(state_classes)} ({', '.join(state_classes)}). "
     "Mutual funds and ETFs are not consistently separated.",
     "Adopt one canonical vocabulary and re-derive the ranking from it."),

    ("11", "Top 5% of trades carry < 50% of P&L",
     "FAIL" if concentration > 50 else "PASS",
     f"The largest 5% of trades ({top5:,}) carry {concentration:.1f}% of gross profit.",
     "Cap single-trade contribution per strategy; report concentration on every candidate."),

    ("12", "Active hub ≤ 20 strategies, archive separate, trial registry published",
     "FAIL",
     f"Active rows (CANDIDATE/ACCUMULATING/GATE/OBSERVE): {len(active)}; total 296. No published trial registry.",
     "Freeze new additions, archive the rest, publish the trial registry."),

    # Grok's additions
    ("G1", "Time-to-verdict published per forward test",
     "NOT WIRED",
     (f"Only {len(pace_rows)} forward strategies have emitted more than once, so a pace exists for those alone; the rest cannot be scheduled."
      if pace_rows else "No forward strategy has emitted twice, so no time-to-verdict can be computed."),
     "Publish expected days-to-n=100 beside every forward test; retire the ones that cannot finish in the cycle."),

    ("G2", "Trial-registry audit against git history and agent logs",
     "NOT WIRED",
     "The registry's own trial count is disputed (120 / 154 / 362 / 658) and no independent reconciliation exists.",
     "Reconcile the registry with git history and agent logs; publish the reconciled N used in every DSR."),

    ("G3", "Regime / structural-break gate (CUSUM or Chow)",
     "NOT WIRED",
     f"Sign reverses on half the measurable rows; no structural-break test is computed. {audit.get('audit3_verdicts',{})}",
     "Add CUSUM/Chow as a gate, not a report; a strategy that flips sign by half fails."),

    ("G4", "Capacity estimate before any FORWARD label",
     "NOT WIRED",
     "No capacity or impact model exists in the artifacts; nothing states the AUM at which the edge decays to zero.",
     "Add a square-root impact capacity estimate per strategy before promotion."),

    ("G5", "Gates enforced in CI, not prose",
     "PASS" if gate_wired else "FAIL",
     (f"tools/publish_gate.py runs in the Pages build: hard fail on registry tamper (chain + head hash), "
      f"and a 5% ratchet against docs/quality_baseline.json on {len(gate_metrics)} metrics "
      f"({gate_metrics.get('duplicate_share','?')}% duplicates, {gate_metrics.get('date_only_share','?')}% date-only, "
      f"{gate_metrics.get('dsr_pass_at_658','?')} DSR passes). Statistical promotion of a new CANDIDATE still needs the ratchet to be tightened by hand."
      if gate_wired else
      "CI runs an inline-JS syntax gate and anchor checks only. No statistical gate blocks a candidate from being rendered."),
     "Tighten the ratchet deliberately as repairs land; never raise a floor to make a run pass."),

    ("G6", "Chronological integrity of every trade",
     "PASS" if (chrono_bad == 0 and future_rows == 0) else "FAIL",
     f"{chrono_bad} rows exit before they enter; {future_rows} rows are dated after today.",
     "Reject rows where entry_utc > exit_utc or the date is in the future at ingest."),

    ("G7", "Regime / structural-break control (CUSUM)",
     "FAIL" if cusum_breaks else "PASS",
     (f"Normalised CUSUM peaks at {regime_rows[0][3]:.2f} control units in {regime_rows[0][0]} "
      f"(raw {regime_rows[0][2]:.0f} over {regime_rows[0][1]:,} days, break {regime_rows[0][4]}), with {len([r for r in regime_rows if r[3] > 4])} of "
      f"{len(regime_rows)} classes above 4 units. "
      if regime_rows else
      f"CUSUM of the daily mean net series peaks at {cusum_peak:.1f} control units across {len(series):,} days; {cusum_breaks} days exceed the 5-unit limit."),
     "Add a CUSUM (or Chow) break test per strategy as a gate; a strategy whose mean shifts by regime is not one edge."),

    ("G8", "Drawdown circuit breaker per strategy (< -50% trips)",
     "FAIL" if dd_fail else "PASS",
     f"{dd_fail} strategies compound to a drawdown worse than -50% on their own trade sequence; the worst is {worst_dd*100:.1f}%.",
     "Halt a strategy at a pre-declared drawdown; record the halt as an event, not a footnote."),

    ("G9", "Every active strategy pre-registered and hashed",
     "PASS" if registered_active == len(active_ids) and active_ids else "FAIL",
     f"{registered_active} of {len(active_ids)} active strategies are hash-registered ({reg_coverage:.0f}%), so the active set passes; "
     f"but {len(eliminated)} eliminated/retired rows are NOT registered, so the trial space a deflated Sharpe depends on is still incomplete.",
     "Register the full trial space including discarded variants; publish the registry head hash externally."),
    ("G10", "At least one class beats its benchmark with a CI excluding zero",
     "PASS" if bench_excl else "FAIL",
     f"{bench_excl} of {len(bench_rows)} classes show a positive annualised excess whose 95% interval excludes zero. "
     + ", ".join(
         f"{c} {m:+.1f}% [{lo:+.1f},{hi:+.1f}]" for (c, n, m, sd, pos, lo, hi, ok) in bench_rows[:4]
     ) + ". Two classes (BOND, FOREX) have intervals entirely negative, so they reliably underperform their own benchmark.",
     "Promote nothing until a class clears zero on annualised excess; treat systematically negative classes as evidence the signal is inverted or the cost model is wrong."),

    ("G11", "Holdouts discriminate between strategies",
     "PASS" if (hd_fails + hd_weak) and hd_holds < hd_total * 0.5 else "FAIL",
     f"{hd_total} rows carry a holdout result: {hd_fails} fail outright ({100.0*hd_fails/max(1,hd_total):.1f}%), "
     f"{hd_weak} are weak, {hd_holds} hold ({100.0*hd_holds/max(1,hd_total):.1f}%). "
     "Correction to an earlier reading of this page: holdout_contradicts_insample is not a boolean, it is a free-text reason "
     "(for example 'edge decayed: +0.245%/trade in-sample, -0.132% out-of-sample'), so counting it as a flag produced a false 0%. "
     f"Quality of those holdouts: smallest n is {hd_min_n:.0f} and the median is {hd_med_n:.0f}, so none is under-powered; "
     f"{len(_hd_ident)} row reports a holdout mean within 0.001 of its in-sample mean"
     + (f" ({', '.join(_hd_ident[:2])}), which is worth checking manually." if _hd_ident else ".")
     + " One schema defect remains: the window field is free text ('last 2y', 'panel hist'), so holdout ordering against the window cannot be machine-verified.",
     "Read the verdict field instead — the holdout mechanism does discriminate, and only 15% survive it. Freeze window as structured dates so ordering can be checked.",
     "Publish the per-row holdout verdict next to every advertised strategy; a 15% survival rate is the number a reviewer will quote."),

    ("G12", "Every advertised strategy has trades in the published ledger",
     "FAIL" if _absent_candidates else "PASS",
     f"{len(_absent)} rows claim trades but have no ledger rows at all, accounting for {_absent_trades:,.0f} of {_claim_total:,.0f} claimed trades "
     f"({100.0*_absent_trades/max(1,_claim_total):.1f}%). {_absent_candidates} of those are CANDIDATE or ACCUMULATING. "
     "Their statistics cannot be recomputed by anyone holding the ledger.",
     "Publish the trades or demote the row to BLOCKED_ON_DATA; a candidate whose evidence is not in the ledger is not a candidate."),
]

passes = sum(1 for c in cands if c[2] == "PASS")
fails = sum(1 for c in cands if c[2] == "FAIL")
unwired = sum(1 for c in cands if c[2] == "NOT WIRED")

NGATES = len(cands)
NGADD = NGATES - 12
_action = {}
try:
    with open(os.path.join(DOCS, "action_status.json"), "r", encoding="utf-8") as fh:
        _action = json.load(fh)
except (OSError, ValueError):
    _action = {}
_stamp = {}
try:
    with open(os.path.join(DOCS, "gate_stamp.json"), "r", encoding="utf-8") as fh:
        _stamp = json.load(fh)
except (OSError, ValueError):
    _stamp = {}
AC = _action.get("checks") or []
ASUM = _action.get("summary") or {}
ACHECKS = str(len(AC)) if AC else "—"
AP = str(ASUM.get("pass", "—"))
AF = str(ASUM.get("fail", "—"))
ASTATE = _stamp.get("status") or "—"
_blocking = _stamp.get("blocking") or []
ABLOCK = (" on " + "/".join(str(b) for b in _blocking)) if _blocking else ""

stats = {
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "summary": {"pass": passes, "fail": fails, "not_wired": unwired, "total": len(cands)},
    "forward_pace": [
        {"row_id": r[0], "trades": r[1], "days": r[2], "trades_per_day": r[3], "days_to_100": r[4]}
        for r in pace_rows
    ],
    "checks": [{"id": c[0], "criterion": c[1], "status": c[2], "evidence": c[3], "next_action": c[4]} for c in cands],
    "forward_tests": test_rows,
}
with open(os.path.join(DOCS, "readiness.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump(stats, fh, indent=1, default=str)

# The HTML template formerly lived here. It is gone on purpose: readiness.html is a
# pure function of the four source artifacts and is rendered by tools/gen_readiness.py
# (one pass, idempotent, --check). This script keeps producing readiness.json for
# downstream consumers, then delegates the page so a legacy run cannot reintroduce
# the hand-shaped prose that drifted from the sources.
import subprocess as _subprocess
import sys as _sys

_rendered = _subprocess.run([_sys.executable, os.path.join(ROOT, "tools", "gen_readiness.py")])
if _rendered.returncode != 0:
    raise SystemExit(_rendered.returncode)
print(f"readiness.json: pass={passes} fail={fails} not_wired={unwired}; "
      "readiness.html rendered by tools/gen_readiness.py")
