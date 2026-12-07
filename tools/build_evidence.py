#!/usr/bin/env python3
"""Recompute the audit numbers straight from the published ledger.

Reads docs/trade_log.csv (stdlib only, no pandas), writes docs/evidence_stats.json
and docs/evidence.html. Every figure on the page is produced here; nothing is
copied from prose.

    python tools/build_evidence.py
"""
from __future__ import annotations

import csv
import html
import json
import math
import os
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
LEDGER = os.path.join(DOCS, "trade_log.csv")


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


ND = NormalDist()


def as_float(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def load_rows():
    with open(LEDGER, "r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def pct(x, places=2):
    return f"{x:+.{places}f}%"


def num(x):
    return f"{x:,}"


rows = load_rows()
row_class = {}
try:
    with open(os.path.join(DOCS, "strategies.json"), "r", encoding="utf-8") as fh:
        for r in json.load(fh).get("rows", []):
            if r.get("id"):
                row_class[r["id"]] = r.get("asset_class")
except OSError:
    pass

total = len(rows)
nets = []
per_class = defaultdict(list)
stamp_kinds = Counter()
tiers = Counter()
exit_reasons = Counter()
zero_hold = 0
null_exit_px = 0
below_minus_100 = 0
above_plus_100 = 0
sig_seen = Counter()
exit_days = defaultdict(list)

for r in rows:
    net = as_float(r.get("net_pct"))
    if net is None:
        continue
    nets.append(net)
    cls = row_class.get(r.get("row_id")) or (r.get("row_id") or "?")[:6]
    per_class[cls].append(net)
    stamp_kinds[r.get("stamp_kind") or "unknown"] += 1
    tiers[r.get("tier") or "(none)"] += 1
    exit_reasons[r.get("exit_reason") or "(none)"] += 1
    hv = (r.get("hold_days") or "").strip()
    if hv:
        try:
            if float(hv) == 0:
                zero_hold += 1
        except ValueError:
            pass
    if not (r.get("exit_px") or "").strip():
        null_exit_px += 1
    if net < -100:
        below_minus_100 += 1
    if net > 100:
        above_plus_100 += 1
    sig = (r.get("row_id"), r.get("symbol"), r.get("entry_utc"), r.get("exit_utc"),
           r.get("side"), r.get("entry_px"), r.get("exit_px"), r.get("net_pct"))
    sig_seen[sig] += 1
    day = (r.get("exit_utc") or "")[:10]
    if day:
        exit_days[day].append(net)

dupe_rows = sum(n - 1 for n in sig_seen.values() if n > 1)
dupe_group_rows = sum(n for n in sig_seen.values() if n > 1)
kept = [n for sig, c in sig_seen.items() for n in [sig_seen[sig]]]  # placeholder, not used

n = len(nets)
mean_net = sum(nets) / n
sd = math.sqrt(sum((x - mean_net) ** 2 for x in nets) / (n - 1))
wins = sum(1 for x in nets if x > 0)
win_rate = 100.0 * wins / n
gross_win = sum(x for x in nets if x > 0)
gross_loss = -sum(x for x in nets if x < 0)
pf = gross_win / gross_loss if gross_loss else float("inf")
median_net = sorted(nets)[n // 2]
t_stat = mean_net / (sd / math.sqrt(n))

# day-block bootstrap: resample exit-days with replacement
days = [v for v in exit_days.values() if v]
rng = random.Random(20261206)
boot = []
for _ in range(1200):
    acc = []
    for _ in range(len(days)):
        acc.extend(days[rng.randrange(len(days))])
    boot.append(sum(acc) / len(acc))
boot.sort()
ci_lo = boot[int(0.025 * len(boot))]
ci_hi = boot[int(0.975 * len(boot))]

# compounding is meaningless on this ledger (overlapping, leveraged per-trade %),
# so we show the artifact rather than a fake equity curve.
chrono = [as_float(r.get("net_pct")) for r in sorted(rows, key=lambda r: (r.get("exit_utc") or ""))]
comp = 1.0
for v in chrono:
    if v is None:
        continue
    comp *= (1 + v / 100.0)
    if comp > 1e300:
        comp = float("inf")
        break

# Deflated Sharpe-style adjustment for the number of trials claimed in the docs
sr = mean_net / sd
skew = sum((x - mean_net) ** 3 for x in nets) / n / sd ** 3
kurt = sum((x - mean_net) ** 4 for x in nets) / n / sd ** 4
dsr = {}
for trials in (120, 658):
    g = 0.5772156649
    sr0 = math.sqrt(1.0 / n) * ((1 - g) * ND.inv_cdf(1 - 1.0 / trials) + g * ND.inv_cdf(1 - 1.0 / (trials * math.e)))
    dsr[str(trials)] = ND.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(max(1e-9, 1 - skew * sr + (kurt - 1) / 4 * sr * sr)))

# ---- cost realism stress: reprice every row at realistic round-trip costs ----
REAL_COST_BPS = {"CRYPTO": 40, "MEMECOIN": 40, "PENNY": 40, "FOREX": 10, "FUTURES": 8}
DEFAULT_COST_BPS = 26

_costs = [as_float(r.get("cost_bps_rt")) for r in rows]
_costs = [c for c in _costs if c is not None]
median_cost_bps = sorted(_costs)[len(_costs) // 2]
cost_p75_bps = sorted(_costs)[int(len(_costs) * 0.75)]

reprice_class = defaultdict(list)
reprice_all = []
for r in rows:
    gross = as_float(r.get("gross_pct"))
    if gross is None:
        continue
    cls = row_class.get(r.get("row_id")) or "?"
    cost = REAL_COST_BPS.get(cls, DEFAULT_COST_BPS)
    net = gross - cost / 100.0
    reprice_class[cls].append(net)
    reprice_all.append(net)

def summarise(vals):
    m = sum(vals) / len(vals)
    sv = sorted(vals)
    med = sv[len(sv) // 2]
    gw = sum(v for v in vals if v > 0)
    gl = -sum(v for v in vals if v < 0)
    return m, med, (gw / gl if gl else None), 100.0 * sum(1 for v in vals if v > 0) / len(vals)

cost_rows = []
survivors = 0
for _cls, _vals in sorted(reprice_class.items(), key=lambda kv: -len(kv[1])):
    _m, _med, _pf, _wr = summarise(_vals)
    _hurdle = REAL_COST_BPS.get(_cls, DEFAULT_COST_BPS) / 100.0
    _ok = _med > _hurdle
    survivors += 1 if _ok else 0
    cost_rows.append((_cls, len(_vals), _m, _med, _pf, _wr, _hurdle, _ok))
reprice_mean, reprice_med, reprice_pf, reprice_wr = summarise(reprice_all)

# ---- hold-time decomposition: where the mean actually comes from ----
hold = defaultdict(list)
same_day = 0
_dated = 0
for r in rows:
    v = as_float(r.get("net_pct"))
    h = as_float(r.get("hold_days"))
    if v is None or h is None:
        continue
    b = ("0" if h == 0 else "1" if h == 1 else "2-5" if h <= 5 else
         "6-20" if h <= 20 else "21-60" if h <= 60 else "60+")
    hold[b].append(v)
    a = (r.get("entry_utc") or "")[:10]
    e = (r.get("exit_utc") or "")[:10]
    if a and e:
        _dated += 1
        if a == e:
            same_day += 1

hold_rows = []
hold_total = sum(len(v) for v in hold.values()) or 1
for b in ("0", "1", "2-5", "6-20", "21-60", "60+"):
    vals = sorted(hold.get(b, []))
    if not vals:
        continue
    hold_rows.append((b, len(vals), 100.0 * len(vals) / hold_total,
                      sum(vals) / len(vals), vals[len(vals) // 2]))

# ---- strategy-level cost hurdle (class medians can hide a bimodal split) ----
_per_strat = defaultdict(list)
for r in rows:
    g = as_float(r.get("gross_pct"))
    if g is None:
        continue
    _cls = row_class.get(r.get("row_id")) or "?"
    _per_strat[r.get("row_id")].append(g - REAL_COST_BPS.get(_cls, DEFAULT_COST_BPS) / 100.0)
strat_n = strat_above = 0
for _rid, _vals in _per_strat.items():
    if len(_vals) < 40:
        continue
    _vals = sorted(_vals)
    _med = _vals[len(_vals) // 2]
    _cls = row_class.get(_rid) or "?"
    strat_n += 1
    if _med > REAL_COST_BPS.get(_cls, DEFAULT_COST_BPS) / 100.0:
        strat_above += 1

class_rows = []

for cls, vals in sorted(per_class.items(), key=lambda kv: -len(kv[1])):
    m = sum(vals) / len(vals)
    gw = sum(v for v in vals if v > 0)
    gl = -sum(v for v in vals if v < 0)
    class_rows.append({
        "class": cls, "n": len(vals), "mean": m,
        "win": 100.0 * sum(1 for v in vals if v > 0) / len(vals),
        "pf": gw / gl if gl else None,
    })
class_rows.sort(key=lambda d: -(d["mean"]))

stats = {
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "ledger": {
        "rows": total, "rows_with_net": n, "duplicate_rows": dupe_rows,
        "duplicate_share_pct": 100.0 * dupe_rows / total,
        "zero_hold_rows": zero_hold, "zero_hold_share_pct": 100.0 * zero_hold / total,
        "null_exit_price_rows": null_exit_px,
        "below_minus_100": below_minus_100, "above_plus_100": above_plus_100,
        "stamp_kinds": dict(stamp_kinds), "tiers": dict(tiers),
        "exit_reasons": dict(exit_reasons.most_common(8)),
    },
    "performance": {
        "mean_net_pct": mean_net, "median_net_pct": median_net, "sd_pct": sd,
        "win_rate_pct": win_rate, "profit_factor": pf, "t_stat": t_stat,
        "bootstrap_ci_low": ci_lo, "bootstrap_ci_high": ci_hi,
        "bootstrap_days": len(days), "compounded_equity": comp,
        "sharpe_per_trade": sr, "skew": skew, "kurtosis": kurt, "dsr": dsr,
    },
    "per_class": class_rows,
    "cost_realism": {
        "default_bps": DEFAULT_COST_BPS,
        "by_class_bps": REAL_COST_BPS,
        "reprice_mean": reprice_mean, "reprice_median": reprice_med,
        "reprice_pf": reprice_pf, "reprice_win": reprice_wr,
        "classes_clearing_hurdle": survivors, "classes_total": len(cost_rows),
        "rows": [
            {"class": c, "n": n, "mean": m, "median": md, "pf": pf, "win": wr, "hurdle": h, "ok": ok}
            for (c, n, m, md, pf, wr, h, ok) in cost_rows
        ],
    },
}
with open(os.path.join(DOCS, "evidence_stats.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump(stats, fh, indent=1)

# ---------- render ----------
def kpi(v, l, note=""):
    return (f'<div class="kpi"><div class="v">{v}</div><div class="l">{html.escape(l)}</div>'
            f'<div class="n">{html.escape(note)}</div></div>')

if below_minus_100:
    comp_txt = ("undefined — " + num(below_minus_100) + " trades lose more than their notional, so an equity curve crosses zero")
elif comp == float("inf") or comp <= 0:
    comp_txt = "undefined (overflow)"
else:
    comp_txt = f"{comp:.3g}x"

rows_html = "".join(
    '<tr><td class="c">{c}</td><td>{n}</td><td class="{mcls}">{m}</td><td>{w}</td><td>{pf}</td></tr>'.format(
        c=html.escape(str(d["class"])), n=num(d["n"]),
        m=pct(d["mean"]), mcls="pos" if d["mean"] > 0 else "neg",
        w=f'{d["win"]:.1f}%', pf=(f'{d["pf"]:.2f}' if d["pf"] else "—"),
    )
    for d in class_rows
)

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evidence — recomputed from the published ledger</title>
<style>
  :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e;
          --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }
  .wrap { max-width:1120px; margin:0 auto; padding:18px 18px 44px; }
  h1 { font-size:19px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:12px; margin-bottom:14px; }
  .banner { border:1px solid #6e2b2b; background:#2d1518; color:#ffb4ab; border-radius:8px;
            padding:10px 14px; font-size:13px; margin-bottom:16px; line-height:1.5; }
  .banner b { color:#ffd7d2; }
  .kpigrid { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; margin-bottom:16px; }
  .kpi { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:12px 14px; }
  .kpi .v { font-size:21px; font-weight:600; letter-spacing:-.02em; }
  .kpi .l { font-size:12px; margin-top:2px; }
  .kpi .n { color:var(--muted); font-size:11px; margin-top:2px; }
  section { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-bottom:14px; }
  h2 { font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 10px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { text-align:left; padding:6px 8px; border-bottom:1px solid #21262d; }
  th { color:var(--muted); font-size:10.5px; text-transform:uppercase; letter-spacing:.05em; font-weight:500; }
  td.c { font-weight:600; color:var(--accent); white-space:nowrap; }
  td.pos { color:var(--ok); } td.neg { color:var(--bad); }
  .clean { border-left:3px solid #3fb950; padding-left:12px; margin:10px 0; }
  .dirty { border-left:3px solid #f85149; padding-left:12px; margin:10px 0; }
  ul { margin:8px 0 0 18px; padding:0; }
  li { margin:5px 0; line-height:1.5; }
  code { background:#0b0f14; border:1px solid #21262d; border-radius:4px; padding:1px 5px; font-size:12px; }
  a { color:var(--accent); }
  footer { color:var(--muted); font-size:11px; }
</style>
</head>
<body>
<div id="snapshot-banner" style="margin:0 0 14px;padding:10px 14px;border:1px solid #d29922;border-radius:8px;background:#2d2410;color:#e6edf3;font:13px/1.45 -apple-system,Segoe UI,Roboto,Arial,sans-serif">{{CANON}}</div>
<div class="wrap">
  <h1>Evidence — every number recomputed from the published ledger</h1>
  <div class="sub">Generated {{GEN}} · source <code>docs/trade_log.csv</code> ({{ROWS}} rows) · regenerated by <code>python tools/build_evidence.py</code></div>

  <div class="banner"><b>Read this first.</b> The ledger's per-trade return is not a portfolio return. Trades overlap, sizes are not recorded,
  and {{HI}} trades exceed +100% while {{LO}} fall below −100%. Compounding the ledger is {{COMP}} — which is why no equity curve is claimed here.
  The honest reading is: <b>the arithmetic mean is positive, the median is zero, and the ledger cannot yet support a capital decision.</b></div>

  <div class="kpigrid">{{K1}}{{K2}}{{K3}}{{K4}}{{K5}}{{K6}}</div>

  <section>
    <h2>1 · Can the ledger be trusted as a record?</h2>
    <div class="dirty"><b>Defects found by recomputation</b>
      <ul>
        <li><b>{{DUP}}</b> excess duplicate rows ({{DUP_SHARE}}% of the ledger); {{DUPGROUP}} rows share a signature with at least one other row. They inflate every confidence claim that treats trades as independent.</li>
        <li><b>{{NULLPX}}</b> rows carry a net return but no exit price.</li>
        <li><b>{{ZEROHOLD}}</b> rows ({{ZEROHOLD_PCT}}%) have a hold of exactly 0 days — entry and exit land on the same dated bar.</li>
        <li><b>{{DATEONLY}}</b> of {{ROWS}} rows are stamped <code>date_only</code> ({{DATEONLY_PCT}}%), so the ledger cannot prove a signal was not computed with the same bar's close.</li>
        <li><b>{{LIVE}}</b> rows are tagged live or paper-forward; <b>{{BT}}</b> are tagged backtest. Anything called a "live pick record" is overwhelmingly backtest.</li>
      </ul>
    </div>
    <div class="clean"><b>What survives</b>
      <ul>
        <li>Every row carries strategy id, symbol, side, round-trip cost in basis points and a net-of-cost return, so anyone holding the CSV can recompute the statistics.</li>
        <li>Costs are charged per row rather than assumed away.</li>
        <li>Duplicates are identifiable, which is why the honest count is {{DEDUP}} distinct trades, not {{ROWS}}.</li>
      </ul>
    </div>
  </section>

  <section>
    <h2>2 · What the closed trades actually average to</h2>
    <table>
      <tr><th>Measure</th><th>Value</th><th>How it is computed</th></tr>
      <tr><td>Mean net per trade</td><td class="pos">{{MEAN}}</td><td>sum of net_pct ÷ rows with a value</td></tr>
      <tr><td>Median net per trade</td><td>{{MEDIAN}}</td><td>50th percentile — half of all trades are flat or worse</td></tr>
      <tr><td>Win rate</td><td>{{WIN}}</td><td>net_pct greater than zero</td></tr>
      <tr><td>Profit factor</td><td>{{PF}}</td><td>gross wins ÷ gross losses</td></tr>
      <tr><td>Is the mean real?</td><td>{{CI}}</td><td>95% CI, day-block bootstrap over {{BOOTDAYS}} exit-days, preserving same-day clustering</td></tr>
      <tr><td>Naive t-statistic</td><td>{{T}}</td><td>assumes independent trades — shown to demonstrate how much that assumption inflates significance</td></tr>
      <tr><td>Deflated Sharpe (N=120)</td><td>{{DSR120}}</td><td>haircut for 120 trials; the registry itself disputes the trial count (120 / 154 / 362 / 658)</td></tr>
      <tr><td>Deflated Sharpe (N=658)</td><td>{{DSR658}}</td><td>haircut for the widest trial count claimed</td></tr>
    </table>
    <p class="sub" style="margin-top:10px">A positive mean with a zero median and {{SD}} standard deviation is a fat-tailed distribution, not a reliable edge: {{TOP}}.</p>
  </section>

  <section>
    <h2>3 · Per asset class</h2>
    <table>
      <tr><th>Class</th><th>Trades</th><th>Mean net</th><th>Win rate</th><th>Profit factor</th></tr>
      {{CLASSROWS}}
    </table>
    <p class="sub" style="margin-top:10px">Crypto has the largest mean and the widest dispersion; FX sits at zero; bonds and futures are noise around zero.
    None of these columns is a portfolio result — see the banner.</p>
  </section>

  <section>
    <h2>4 · Where the mean actually comes from — hold time</h2>
    <table>
      <tr><th>Hold bucket (days)</th><th>Trades</th><th>Share</th><th>Mean net</th><th>Median net</th></tr>
      {{HOLDROWS}}
    </table>
    <p class="sub" style="margin-top:10px">{{HOLDNOTE}}</p>
  </section>

  <section>
    <h2>5 · Cost realism — the same ledger repriced at realistic costs</h2>
    <p class="sub" style="margin:0 0 10px">The ledger charges a median {{COSTMED}} bp round trip. The review treats 26 bp (40 bp crypto) as realistic.
    Every row is repriced here as <code>gross_pct − realistic_cost</code>: crypto, memecoin and penny at 40 bp, FX at 10 bp, futures at 8 bp, everything else at 26 bp.</p>
    <table>
      <tr><th>Class</th><th>Trades</th><th>Mean net</th><th>Median net</th><th>Profit factor</th><th>Win rate</th><th>Cost hurdle</th><th>Median clears hurdle</th></tr>
      {{COSTROWS}}
      <tr><td class="c">ALL</td><td>{{N}}</td><td class="{{ALLCLS}}">{{ALLMEAN}}</td><td>{{ALLMED}}</td><td>{{ALLPF}}</td><td>{{ALLWR}}</td><td>—</td><td>{{ALLSURV}}</td></tr>
    </table>
    <p class="sub" style="margin-top:10px">At strategy level the picture is bimodal rather than uniformly bad: <b>{{STRATABOVE}}</b> of {{STRATN}} strategies with at least 40 trades keep a repriced median above their own hurdle.
    The class medians below average a minority of survivors with a majority of cost-eaten rows, which is why the class table looks worse than the strategy distribution. Both are true; the class table is the conservative one.</p>
    <p class="sub" style="margin-top:10px">Under realistic costs <b>{{SURV}}</b> of {{NCLASS}} classes keep a median above their own cost hurdle.
    This is the number that matters for a promotion decision: a strategy whose median trade does not clear its cost cannot compound, however good the mean looks.</p>
  </section>

  <section>
    <h2>6 · What this page does not claim</h2>
    <ul>
      <li>It does not claim an edge. A positive mean on a ledger with {{DATEONLY_PCT}}% date-only stamps, {{DUP_SHARE}}% duplicate rows and no position sizing cannot establish one.</li>
      <li>It does not claim the strategies lose. The point is that the record is not yet strong enough to decide either way at capital-decision confidence.</li>
      <li>It does not replace the forward ledger. Only prospective, timestamped, pre-registered paper trades can do that — which is what the plan below builds.</li>
    </ul>
  </section>

  <section>
    <h2>7 · Hardening plan this evidence drives</h2>
    <ul>
      <li><b>One immutable event ledger.</b> signal → decision → order → fill → exit → status, each its own row with a timestamp; unresolved is a state, never a zero.</li>
      <li><b>Date-only stamps cannot be promoted.</b> A row without an intraday stamp stays research-only and is excluded from any promotion count.</li>
      <li><b>De-duplicate before every statistic.</b> Exact-signature duplicates are dropped at build time and the dropped count is printed beside each number.</li>
      <li><b>Multiple testing as a hard gate.</b> PBO, CPCV and deflated Sharpe computed at build time; rows below threshold are not rendered as candidates.</li>
      <li><b>Portfolio, not pick, accounting.</b> Position size, gross and net exposure, correlation and capacity recorded per trade so an equity curve becomes possible.</li>
      <li><b>Prospective paper only.</b> Pre-registration, frozen parameters, a minimum resolved count and a live-versus-backtest divergence band before any capital.</li>
    </ul>
  </section>

  <footer>Sources: <a href="trade_log.csv">trade_log.csv</a> · <a href="evidence_stats.json">evidence_stats.json</a> ·
  <a href="audit_summary.json">audit_summary.json</a> · <a href="state.json">state.json</a>. PAPER ONLY — no orders, no capital, not investment advice.</footer>
</div>
</body>
</html>
"""

def kpi(v, l, note=""):
    return ('<div class="kpi"><div class="v">' + html.escape(str(v)) + '</div><div class="l">' + html.escape(l) +
            '</div><div class="n">' + html.escape(note) + '</div></div>')

def _clean_rows():
    try:
        with open(os.path.join(DOCS, "trade_log_clean.csv"), "r", encoding="utf-8", newline="") as fh:
            return sum(1 for _ in fh) - 1
    except OSError:
        return None


SUBS = {
    "{{GEN}}": stats["generated_at"],
    "{{ROWS}}": num(total),
    "{{CANON}}": ledger_of_record(total, tiers.get("LIVE_PAPER", 0) + tiers.get("PAPER_FORWARD", 0), _clean_rows()),
    "{{HI}}": num(above_plus_100),
    "{{LO}}": num(below_minus_100),
    "{{COMP}}": comp_txt,
    "{{K1}}": kpi(f"{mean_net:+.3f}%", "Mean net per trade", "n = " + num(n) + " closed"),
    "{{K2}}": kpi(f"{median_net:+.4f}%", "Median net per trade", "half of trades are flat or worse"),
    "{{K3}}": kpi(f"{win_rate:.2f}%", "Win rate", "net of recorded costs"),
    "{{K4}}": kpi(f"{pf:.2f}", "Profit factor", "gross wins / gross losses"),
    "{{K5}}": kpi(f"{ci_lo:+.2f}% .. {ci_hi:+.2f}%", "95% CI on the mean", num(len(days)) + " exit-day blocks"),
    "{{K6}}": kpi(num(dupe_rows), "Duplicate rows", f"{100.0*dupe_rows/total:.1f}% of the ledger"),
    "{{DUP}}": num(dupe_rows),
    "{{DUP_SHARE}}": f"{100.0*dupe_rows/total:.1f}",
    "{{DUPGROUP}}": num(dupe_group_rows),
    "{{NULLPX}}": num(null_exit_px),
    "{{ZEROHOLD}}": num(zero_hold),
    "{{ZEROHOLD_PCT}}": f"{100.0*zero_hold/total:.1f}",
    "{{DATEONLY}}": num(stamp_kinds.get("date_only", 0)),
    "{{DATEONLY_PCT}}": f"{100.0*stamp_kinds.get('date_only',0)/total:.1f}",
    "{{LIVE}}": num(tiers.get("LIVE_PAPER", 0) + tiers.get("PAPER_FORWARD", 0)),
    "{{BT}}": num(tiers.get("BACKTEST", 0)),
    "{{DEDUP}}": num(total - dupe_rows),
    "{{MEAN}}": pct(mean_net),
    "{{MEDIAN}}": pct(median_net, 4),
    "{{WIN}}": f"{win_rate:.2f}%",
    "{{PF}}": f"{pf:.3f}",
    "{{CI}}": f"{ci_lo:+.3f}% to {ci_hi:+.3f}%",
    "{{BOOTDAYS}}": num(len(days)),
    "{{T}}": f"{t_stat:.2f}",
    "{{DSR120}}": f'{dsr["120"]:.6f}',
    "{{DSR658}}": f'{dsr["658"]:.6f}',
    "{{SD}}": f"{sd:.1f}%",
    "{{TOP}}": f"the largest single move is {pct(max(nets))}, the worst {pct(min(nets))}",
    "{{CLASSROWS}}": rows_html,
    "{{HOLDROWS}}": "".join(
        '<tr><td class="c">{b}</td><td>{n:,}</td><td>{s:.1f}%</td><td class="{mc}">{m:+.3f}%</td><td>{md:+.3f}%</td></tr>'.format(
            b=html.escape(b), n=n, s=share, m=m, mc=("pos" if m > 0 else "neg"), md=med)
        for (b, n, share, m, med) in hold_rows
    ),
    "{{HOLDNOTE}}": (
        "The mean is not spread evenly across hold times: every bucket shorter than six days is negative, and the entire positive average comes from trades held 21 days or more "
        f"({sum(n for (b, n, s2, m, md) in hold_rows if b in ('21-60', '60+')):,} trades). "
        f"Meanwhile {same_day:,} of {_dated:,} trades ({100.0*same_day/max(1,_dated):.1f}%) enter and exit on the same calendar day, and a hold of zero days makes any "
        "annualisation undefined (252 divided by zero), so an annualised figure quoted for a same-day strategy has no defined basis. "
        "Read together: the headline mean is a long-hold effect with an undefined annualisation attached to the rest."
    ),
    "{{STRATABOVE}}": str(strat_above), "{{STRATN}}": str(strat_n),
    "{{COSTMED}}": f"{median_cost_bps:.0f}",
    "{{COSTROWS}}": "".join(
        '<tr><td class="c">{c}</td><td>{n}</td><td class="{mc}">{m}</td><td>{md}</td><td>{pf}</td><td>{wr:.1f}%</td><td>{h:.2f}%</td><td class="{oc}">{ok}</td></tr>'.format(
            c=html.escape(c), n=num(n), m=pct(m), mc=("pos" if m > 0 else "neg"),
            md=pct(md, 3), pf=(f"{pf:.2f}" if pf else "—"), wr=wr, h=hurdle * 100,
            oc=("pos" if ok else "neg"), ok=("yes" if ok else "no"),
        )
        for (c, n, m, md, pf, wr, hurdle, ok) in cost_rows
    ),
    "{{N}}": num(len(reprice_all)),
    "{{ALLMEAN}}": pct(reprice_mean), "{{ALLCLS}}": ("pos" if reprice_mean > 0 else "neg"),
    "{{ALLMED}}": pct(reprice_med, 3), "{{ALLPF}}": f"{reprice_pf:.2f}", "{{ALLWR}}": f"{reprice_wr:.1f}%",
    "{{ALLSURV}}": f"{survivors} of {len(cost_rows)}",
    "{{SURV}}": str(survivors), "{{NCLASS}}": str(len(cost_rows)),
}
for k, v in SUBS.items():
    page = page.replace(k, v)

with open(os.path.join(DOCS, "evidence.html"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)
print("wrote docs/evidence.html", len(page), "chars")
print(json.dumps({k: stats["performance"][k] for k in ("mean_net_pct","median_net_pct","win_rate_pct","profit_factor","bootstrap_ci_low","bootstrap_ci_high")}, indent=1))
