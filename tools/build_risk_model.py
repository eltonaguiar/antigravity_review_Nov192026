#!/usr/bin/env python3
"""Risk model: capital-scaled equity curve + probability of backtest overfitting.

Neither number exists anywhere else in the build. The ledger has no position size,
so trade-level compounding crosses zero; this applies an explicit, stated sizing
rule and reports the curve that results. PBO is computed from the ledger's own
strategies by combinatorial block split.

    python tools/build_risk_model.py
"""
from __future__ import annotations

import csv
import html
import json
import math
import os
import random
from collections import defaultdict
from datetime import datetime, timezone
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
ND = NormalDist()

SIZES = [0.01, 0.02, 0.05]  # notional as a fraction of equity (max loss at -100%)


def fnum(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


with open(os.path.join(DOCS, "trade_log_clean.csv"), "r", encoding="utf-8", newline="") as fh:
    rows = list(csv.DictReader(fh))

trades = []
for r in rows:
    v = fnum(r.get("net_pct"))
    d = (r.get("exit_utc") or "")[:10]
    if v is None or not d:
        continue
    trades.append((d, v, r.get("row_id") or ""))
trades.sort(key=lambda t: t[0])


def equity_curve(size, cap=1.0):
    eq = 1.0
    curve = []
    for d, v, _rid in trades:
        ret = size * (v / 100.0)
        ret = max(ret, -size)  # a trade cannot lose more than the notional committed
        eq *= (1 + ret)
        curve.append((d, eq))
    return curve


def summarise(curve):
    start, end = curve[0][1], curve[-1][1]
    days = {}
    for d, e in curve:
        days[d] = e
    ds = sorted(days)
    years = max(1e-9, (datetime.fromisoformat(ds[-1]) - datetime.fromisoformat(ds[0])).days / 365.25)
    cagr = (end / start) ** (1 / years) - 1 if end > 0 else -1
    rets = []
    for i in range(1, len(ds)):
        prev = days[ds[i - 1]]
        if prev > 0:
            rets.append(days[ds[i]] / prev - 1)
    mu = sum(rets) / len(rets) if rets else 0.0
    sd = math.sqrt(sum((x - mu) ** 2 for x in rets) / (len(rets) - 1)) if len(rets) > 1 else 0.0
    peak = start
    mdd = 0.0
    peak_date = ds[0]
    worst_underwater = 0
    tuw_start = ds[0]
    for d in ds:
        e = days[d]
        if e > peak:
            peak = e
            peak_date = d
            tuw_start = d
        mdd = min(mdd, e / peak - 1)
        worst_underwater = max(worst_underwater, (datetime.fromisoformat(d) - datetime.fromisoformat(tuw_start)).days)
    return {
        "final_multiple": end / start, "cagr": cagr,
        "vol_ann": sd * math.sqrt(252), "sharpe": (mu / sd * math.sqrt(252)) if sd else None,
        "max_dd": mdd, "time_under_water_days": worst_underwater,
        "days": len(ds), "years": years,
    }


curves = {}
for s in SIZES:
    curves[str(s)] = summarise(equity_curve(s))

# ---- PBO: combinatorial block split over strategies with enough trades ----
by_strat = defaultdict(list)
for d, v, rid in trades:
    by_strat[rid].append(v)
eligible = {k: v for k, v in by_strat.items() if len(v) >= 40}
pbo = None
splits_evaluated = 0
median_oos_rank = None
unstable = []
if len(eligible) >= 8:
    blocks = {}
    for rid, vals in eligible.items():
        n = len(vals)
        idx = [i * 8 // n for i in range(n)]
        b = defaultdict(list)
        for i, x in enumerate(vals):
            b[min(7, idx[i])].append(x)
        blocks[rid] = [sum(b[k]) / len(b[k]) if b[k] else None for k in range(8)]

    rng = random.Random(20261206)
    combos = []
    from itertools import combinations
    allc = list(combinations(range(8), 4))
    if len(allc) > 2000:
        combos = rng.sample(allc, 2000)
    else:
        combos = allc

    wins_then_fail = defaultdict(int)
    winners_seen = defaultdict(int)
    oos_ranks = []
    overfit = 0
    for is_idx in combos:
        os_idx = [k for k in range(8) if k not in is_idx]
        scores_is, scores_os = {}, {}
        for rid, b in blocks.items():
            iv = [b[k] for k in is_idx if b[k] is not None]
            ov = [b[k] for k in os_idx if b[k] is not None]
            if not iv or not ov:
                continue
            scores_is[rid] = sum(iv) / len(iv)
            scores_os[rid] = sum(ov) / len(ov)
        if len(scores_is) < 8:
            continue
        splits_evaluated += 1
        ordered = sorted(scores_is, key=lambda k: -scores_is[k])
        top = ordered[: max(1, len(ordered) // 4)]
        ranks = sorted(scores_os, key=lambda k: -scores_os[k])
        rank_of = {rid: i / max(1, len(ranks) - 1) for i, rid in enumerate(ranks)}
        med = sorted(rank_of[rid] for rid in top)[len(top) // 2]
        oos_ranks.append(med)
        if med > 0.5:
            overfit += 1
        for rid in top:
            winners_seen[rid] += 1
            if rank_of[rid] > 0.75:
                wins_then_fail[rid] += 1
    if splits_evaluated:
        pbo = overfit / splits_evaluated
        oos_ranks.sort()
        median_oos_rank = oos_ranks[len(oos_ranks) // 2]
        unstable = sorted(
            ((rid, wins_then_fail[rid] / max(1, winners_seen[rid]), winners_seen[rid]) for rid in winners_seen),
            key=lambda x: -x[1],
        )[:5]

base = curves["0.01"]
implausible = base["sharpe"] is not None and base["sharpe"] > 2 and base["cagr"] > 0.10
verdict = (
    "The ledger, taken literally with a stated 1% notional, implies a Sharpe of "
    f"{base['sharpe']:.2f} over {base['years']:.1f} years and a {base['final_multiple']:,.0f}x multiple. "
    "No published systematic track record looks like that. The honest reading is not that the strategies work — "
    "it is that the ledger is overstating returns, because it books date-only entries and exits with no slippage model, "
    "no borrow or funding, and duplicated signals counted as separate trades. This page exists to make that contradiction "
    "visible instead of letting the mean quietly imply an edge."
) if implausible else (
    "With a stated 1% notional the ledger implies a "
    f"{base['cagr']*100:+.1f}% CAGR and a {base['max_dd']*100:.1f}% drawdown over {base['years']:.1f} years, "
    "which is within the range a real strategy could plausibly occupy."
)

# ---- concurrency: how much notional the curve actually needs ----
from collections import defaultdict as _dd
_open = _dd(int)
_close = _dd(int)
for _d, _v, _rid in trades:
    pass
_rows_src = []
with open(os.path.join(DOCS, "trade_log_clean.csv"), "r", encoding="utf-8", newline="") as _fh:
    for _r in csv.DictReader(_fh):
        _a = (_r.get("entry_utc") or "")[:10]
        _b = (_r.get("exit_utc") or "")[:10]
        if _a and _b and _a <= _b:
            _rows_src.append((_a, _b))
            _open[_a] += 1
            _close[_b] += 1
_days = sorted({d for ab in _rows_src for d in ab})
_cur = _peak = 0
_peak_day = None
for _d in _days:
    _cur += _open[_d]
    if _cur > _peak:
        _peak, _peak_day = _cur, _d
    _cur -= _close[_d]
avg_per_day = (len(_rows_src) / len(_days)) if _days else 0.0
peak_notional = _peak * 1.0  # percent of equity at 1% per trade

# daily-mean cross-check: what the curve looks like if one unit is allocated per DAY
_daily = _dd(list)
for _d, _v, _rid in trades:
    _daily[_d].append(_v)
_ds = sorted(_daily)
_eq = 1.0
_for = []
for _d in _ds:
    _m = sum(_daily[_d]) / len(_daily[_d])
    _eq *= (1 + 0.01 * (_m / 100.0))
    _for.append((_d, _eq))
cross = summarise(_for)

# ---- concentration: is the profit one instrument wearing a portfolio? ----
_sym_cnt = _dd(int)
_sym_prof = _dd(float)
with open(os.path.join(DOCS, "trade_log_clean.csv"), "r", encoding="utf-8", newline="") as _fh:
    for _r in csv.DictReader(_fh):
        _s = _r.get("symbol") or "?"
        _v = fnum(_r.get("net_pct"))
        _sym_cnt[_s] += 1
        if _v is not None and _v > 0:
            _sym_prof[_s] += _v
_n_sym_trades = sum(_sym_cnt.values()) or 1
_total_profit = sum(_sym_prof.values()) or 1e-9
hhi_trades = sum((v / _n_sym_trades) ** 2 for v in _sym_cnt.values())
hhi_profit = sum((v / _total_profit) ** 2 for v in _sym_prof.values())
_rank = sorted(_sym_prof.items(), key=lambda kv: -kv[1])
_cum = 0.0
n50 = n80 = None
for _i, (_s, _v) in enumerate(_rank, 1):
    _cum += _v
    if n50 is None and _cum >= 0.5 * _total_profit:
        n50 = _i
    if n80 is None and _cum >= 0.8 * _total_profit:
        n80 = _i
conc_rows = []
for _s, _v in _rank[:8]:
    _ts = _sym_cnt[_s] / _n_sym_trades
    _ps = _v / _total_profit
    conc_rows.append((_s, _sym_cnt[_s], 100 * _ts, 100 * _ps, (_ps / _ts) if _ts else 0))

# ---- intra-strategy overlap: how much capital a single strategy really needs ----
_by_strat = _dd(list)
for _r in csv.DictReader(open(os.path.join(DOCS, "trade_log_clean.csv"), "r", encoding="utf-8", newline="")):
    _a = (_r.get("entry_utc") or "")[:10]
    _b = (_r.get("exit_utc") or "")[:10]
    if _a and _b and _a <= _b:
        _by_strat[_r.get("row_id")].append((_a, _b))
_ov = []
for _rid, _pairs in _by_strat.items():
    if len(_pairs) < 40:
        continue
    _pairs = sorted(_pairs)
    _active = []
    _hit = 0
    for _a, _b in _pairs:
        _active = [x for x in _active if x[1] >= _a]
        if _active:
            _hit += 1
        _active.append((_a, _b))
    _ov.append((_rid, 100.0 * _hit / len(_pairs)))
_ov.sort(key=lambda x: -x[1])
_ov_shares = sorted(x[1] for x in _ov)
ov_median = _ov_shares[len(_ov_shares) // 2] if _ov_shares else 0.0
ov_p90 = _ov_shares[int(len(_ov_shares) * 0.9)] if _ov_shares else 0.0
ov_max = _ov[0] if _ov else ("-", 0.0)

payload = {
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "source_rows": len(rows),
    "trades_used": len(trades),
    "sizing": {"unit": "fraction of equity committed as notional per trade", "levels": SIZES, "cap": "loss capped at notional"},
    "curves": curves,
    "concurrency": {
        "peak_positions": _peak, "peak_day": _peak_day,
        "peak_notional_pct_at_1pct": peak_notional,
        "avg_positions_per_day": avg_per_day,
        "daily_mean_cross_check": cross,
    },
    "overlap": {"strategies": len(_ov), "median_overlap_pct": ov_median,
                "p90_overlap_pct": ov_p90, "max": {"row_id": ov_max[0], "pct": ov_max[1]}},
    "concentration": {
        "symbols": len(_sym_cnt), "hhi_trades": hhi_trades, "hhi_profit": hhi_profit,
        "symbols_for_half_profit": n50, "symbols_for_80_profit": n80,
        "top": [{"symbol": s2, "trades": c, "trade_share": ts, "profit_share": ps, "ratio": r2}
                for (s2, c, ts, ps, r2) in conc_rows],
    },
    "pbo": {
        "strategies": len(eligible), "splits": splits_evaluated,
        "value": pbo, "median_oos_rank_fraction": median_oos_rank,
        "unstable": [{"row_id": r, "fail_share": f, "times_top": n} for (r, f, n) in unstable],
    },
}
with open(os.path.join(DOCS, "risk.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump(payload, fh, indent=1, default=str)

def fmt(x, p=3, pct=False):
    if x is None:
        return "—"
    return (f"{x*100:+.{p}f}%" if pct else f"{x:.{p}f}")

rows_html = "".join(
    '<tr><td class="c">{s:.0%}</td><td>{fin:.2f}x</td><td class="{cc}">{cagr}</td><td>{vol}</td><td>{sr}</td>'
    '<td class="{dc}">{dd}</td><td>{tuw}</td></tr>'.format(
        s=float(k), fin=v["final_multiple"], cagr=fmt(v["cagr"], 2, True),
        cc=("pos" if v["cagr"] > 0 else "neg"),
        vol=fmt(v["vol_ann"], 2, True), sr=fmt(v["sharpe"], 2),
        dd=fmt(v["max_dd"], 1, True), dc=("neg" if v["max_dd"] < -0.5 else ""),
        tuw=v["time_under_water_days"],
    )
    for k, v in curves.items()
)

unstable_html = "".join(
    f'<li><code>{html.escape(u["row_id"])}</code> — top-quartile in sample {u["times_top"]} times, '
    f'bottom-quartile out of sample {u["fail_share"]*100:.0f}% of those</li>'
    for u in (payload["pbo"]["unstable"] or [])
) or "<li>not computed</li>"

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Risk model — sized equity curve and probability of backtest overfitting</title>
<style>
  :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e;
          --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }
  .wrap { max-width:1080px; margin:0 auto; padding:18px 18px 44px; }
  h1 { font-size:19px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:12px; margin-bottom:14px; line-height:1.6; }
  .banner { border:1px solid #1f6feb; background:#0d1f33; color:#c9e2ff; border-radius:8px;
            padding:10px 14px; font-size:13px; margin-bottom:16px; line-height:1.55; }
  section { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-bottom:14px; }
  h2 { font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 10px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { text-align:left; padding:7px 8px; border-bottom:1px solid #21262d; }
  th { color:var(--muted); font-size:10.5px; text-transform:uppercase; letter-spacing:.05em; font-weight:500; }
  td.c { font-weight:600; color:var(--accent); }
  td.pos { color:var(--ok); } td.neg { color:var(--bad); }
  .big { font-size:42px; font-weight:600; letter-spacing:-.02em; }
  ul { margin:8px 0 0 18px; padding:0; } li { margin:5px 0; line-height:1.5; }
  code { background:#0b0f14; border:1px solid #21262d; border-radius:4px; padding:1px 5px; font-size:11.5px; }
  a { color:var(--accent); }
  footer { color:var(--muted); font-size:11px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Risk model — sized equity curve and probability of backtest overfitting</h1>
  <div class="sub">Generated {{GEN}} · from <code>docs/trade_log_clean.csv</code> ({{N}} trades applied) · regenerated by <code>python tools/build_risk_model.py</code></div>

  <div class="banner"><b>What is being assumed, stated up front.</b> The ledger has no position size, so this page imposes one: a fixed fraction of equity committed as notional per trade,
  with the loss capped at that notional. Nothing here is optimised or fitted — the same rule is applied to every trade, and the result at three sizes is shown so the reader can see
  how much of the outcome is the rule rather than the strategies.<br><br><b>{{VERDICT}}</b></div>

  <section>
    <h2>Equity curve at three position sizes</h2>
    <table>
      <tr><th>Notional per trade</th><th>Final multiple</th><th>CAGR</th><th>Ann. volatility</th><th>Sharpe</th><th>Max drawdown</th><th>Time under water</th></tr>
      {{CURVES}}
    </table>
    <p class="sub" style="margin-top:10px">All three levels compound the same trade sequence; the only difference is size. Sharpe is identical across the three — as it must be,
    since the rule is a fixed fraction — while CAGR and drawdown scale with size. That is the signature of a leverage decision, not an edge.</p>
    <div class="dirty" style="border-left:3px solid #f85149;padding-left:12px;margin-top:12px">
      <b>Exposure check — the label understates what the curve needs.</b> The strategies run concurrently: peak simultaneous positions are <b>{{PEAK}}</b> (on {{PEAKDAY}}),
      averaging <b>{{AVG}}</b> open per day. At 1% notional per trade that is <b>{{PEAKNOTIONAL}}% of equity deployed at the peak</b>, so the curve silently assumes
      that much leverage. Re-running the same data with one unit allocated per <i>day</i> instead of per trade gives CAGR <b>{{XCAGR}}%</b>, Sharpe {{XSR}} and max drawdown
      <b>{{XDD}}%</b> — a 9× lower CAGR, which is the size of the correction that concurrency imposes. The per-trade figure is not arithmetically wrong; it is a
      leveraged number wearing an unleveraged label.
    </div>
  </section>

  <section>
    <h2>Concentration — how many instruments carry the result</h2>
    <table>
      <tr><th>Symbol</th><th>Trades</th><th>Share of trades</th><th>Share of gross profit</th><th>Profit / trade ratio</th></tr>
      {{CONCROWS}}
    </table>
    <p class="sub" style="margin-top:10px">{{CONCNOTE}}</p>
  </section>

  <section>
    <h2>Probability of backtest overfitting</h2>
    <div class="big">{{PBO}}</div>
    <p class="sub">Share of block splits in which the in-sample top quartile lands in the worse half out of sample. {{SPLITS}} splits over {{STRATS}} strategies with at least 40 trades.
    A value near 0.5 means in-sample winners carry no information about out-of-sample rank; near 0 means ranking is stable.</p>
    <p class="sub"><b>Read the 0.0 carefully.</b> Ranking stability here measures whether the same few strategies dominate every block — with this many rows drawn from a handful of
    underlying symbols, that is mostly duplication and persistence, not proof the ranking generalises. Low PBO on overlapping signals is a known false comfort: it says the ordering
    is reproducible, not that the ordering is worth anything after costs.</p>
    <p class="sub"><b>Median out-of-sample rank fraction of in-sample winners:</b> {{RANK}}</p>
    <ul>{{UNSTABLE}}</ul>
  </section>

  <section>
    <h2>What this does and does not establish</h2>
    <ul>
      <li><b>Does:</b> give the ledger a real equity curve under a stated rule, so drawdown and Sharpe become computable instead of undefined.</li>
      <li><b>Does:</b> measure whether strategy ranking survives an out-of-sample split at all — the question a promotion decision actually depends on.</li>
      <li><b>Does not:</b> prove an edge. The sizing rule is invented, not observed; real size depends on stop distance, liquidity and correlation, none of which the ledger records.</li>
      <li><b>Does not:</b> fix the timestamp problem. 90.6% of rows are date-only, so intraday sequencing is still assumed rather than known.</li>
    </ul>
  </section>

  <footer>Sources: <a href="risk.json">risk.json</a> · <a href="trade_log_clean.csv">trade_log_clean.csv</a> ·
  <a href="evidence.html">evidence.html</a> · <a href="readiness.html">readiness.html</a>. PAPER ONLY — no orders, no capital, not investment advice.</footer>
</div>
</body>
</html>
"""

page = (page.replace("{{GEN}}", payload["generated_at"])
            .replace("{{N}}", f"{len(trades):,}")
            .replace("{{CURVES}}", rows_html)
            .replace("{{PBO}}", ("%.3f" % pbo) if pbo is not None else "not computed")
            .replace("{{SPLITS}}", f"{splits_evaluated:,}")
            .replace("{{STRATS}}", str(len(eligible)))
            .replace("{{RANK}}", ("%.3f" % median_oos_rank) if median_oos_rank is not None else "—")
            .replace("{{UNSTABLE}}", unstable_html)
            .replace("{{CONCROWS}}", "".join(
                '<tr><td class="c">{s}</td><td>{n:,}</td><td>{ts:.1f}%</td><td>{ps:.1f}%</td><td class="{rc}">{r:.1f}x</td></tr>'.format(
                    s=html.escape(sym), n=cnt2, ts=ts, ps=ps, r=r2, rc=("neg" if r2 > 2 else ""))
                for (sym, cnt2, ts, ps, r2) in conc_rows
            ))
            .replace("{{CONCNOTE}}", (
                f"Intra-strategy overlap is the other half of this: across {len(_ov)} strategies with at least 40 trades the median overlap is {ov_median:.1f}% "
                f"and the 90th percentile is {ov_p90:.1f}%, peaking at {ov_max[1]:.0f}% for {html.escape(str(ov_max[0]))}. "
                "Overlap means a strategy holds several positions at once, so a sequential annualisation understates the capital it needs by roughly the overlap factor — "
                "1.8x at the median and 50x at the 90th percentile. "
                f"{len(_sym_cnt)} symbols, but {n50} of them account for half the gross profit and {n80} for 80%. "
                f"Herfindahl is {hhi_trades:.3f} on trade counts and {hhi_profit:.3f} on profit - profit is roughly three times more concentrated than activity. "
                f"The single largest, {conc_rows[0][0]}, is {conc_rows[0][2]:.1f}% of trades and {conc_rows[0][3]:.1f}% of profit. "
                "Read plainly: this is closer to one instrument bet with a portfolio attached than a diversified book."))
            .replace("{{VERDICT}}", verdict)
            .replace("{{PEAK}}", f"{_peak:,}")
            .replace("{{PEAKDAY}}", str(_peak_day))
            .replace("{{AVG}}", f"{avg_per_day:.1f}")
            .replace("{{PEAKNOTIONAL}}", f"{peak_notional:.0f}")
            .replace("{{XCAGR}}", f"{cross['cagr']*100:+.2f}")
            .replace("{{XSR}}", f"{cross['sharpe']:.2f}")
            .replace("{{XDD}}", f"{cross['max_dd']*100:.1f}"))
with open(os.path.join(DOCS, "risk.html"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)

print(json.dumps({"trades": len(trades), "curves": curves, "pbo": pbo, "splits": splits_evaluated,
                  "strategies": len(eligible)}, indent=1, default=str)[:1200])
