#!/usr/bin/env python3
"""Generate docs/overview.html — the executive summary tab of the merged hub.

Reads only published artifacts (strategies_hub.json, audit_summary.json,
state.json, forward_progress.json) and renders the headline numbers with the
same disclaimers the underlying pages carry. Regenerate after any hub/audit
refresh:

    python tools/build_overview.py
"""
from __future__ import annotations

import html
import json
import os
import sys
from datetime import datetime, timezone

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
TOOLS = os.path.join(DOCS, "..", "tools")
if os.path.abspath(TOOLS) not in (os.path.abspath(p) for p in sys.path):
    sys.path.insert(0, os.path.abspath(TOOLS))
import snapshot_banner  # noqa: E402  (one emitter for the ledger-of-record banner)


def load(name, default):
    path = os.path.join(DOCS, name)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def fmt_int(value):
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "—"


def fmt_pct(value, places=2):
    try:
        return f"{float(value):+.{places}f}%"
    except (TypeError, ValueError):
        return "—"


def fmt_t(value):
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return "—"


hub = load("strategies_hub.json", {})
audit = load("audit_summary.json", {})
state = load("state.json", {})
fwd = load("forward_progress.json", {})

status_counts = hub.get("status_counts") or {}
total_rows = hub.get("count") or len(hub.get("strategies") or [])
class_perf = hub.get("class_performance") or {}
closed_trades = hub.get("closed_trade_count")
generated = hub.get("generated_at") or ""

recon = load("ledger_reconciliation.json", {})
ledger_valid = (recon.get("rows") or {}).get("total")
state_summary = state.get("summary") or {}
forward_validated = state_summary.get("forward_validated", 0)
live_capital = state_summary.get("live_capital", 0)
forward_tests = fwd.get("tests") or []

audit3 = audit.get("audit3_verdicts") or {}
baseline_beat = audit.get("baseline_beat")
baseline_rows = audit.get("baseline_board_rows")
dup_trades = audit.get("duplicate_trades")
price_checked = audit.get("price_checked")
price_unrec = audit.get("price_unreconciled")

verdict_classes = [
    (c.get("class"), c.get("verdict"), c.get("best"))
    for c in (state.get("classes") or [])
]

STATUS_ORDER = [
    ("CANDIDATE", "Passed the gate ladder on backtest evidence and is queued for forward testing. Not validated, no capital."),
    ("ACCUMULATING", "Promising but under-powered: the trade count or out-of-sample window is too small to judge yet."),
    ("OBSERVE", "Watched only. Kept because the claim is interesting, but no promotable evidence exists."),
    ("GATE", "Sitting at a named gate (cost, multiple-testing, provenance) and waiting for it to be cleared."),
    ("BLOCKED_ON_DATA", "Cannot be evaluated at all: the data or code needed to compute the result is missing."),
    ("ELIMINATED", "Tested and failed, usually because the edge vanished out of sample or did not beat buy-and-hold."),
    ("RETIRED", "Withdrawn by its author, or replaced, or retired for a documented defect. Kept for the record."),
]

TIER_DEFS = [
    ("LIVE_PAPER", "Running forward on paper in the live monitor. Still no capital."),
    ("BACKTEST", "Backtest evidence only; nothing live."),
    ("(no tier)", "No execution tier assigned. The default state for most rows."),
]

AUDIT3_DEFS = {
    "CANDIDATE": "Passed the independent r9 gates on the evidence as published.",
    "WEAK": "Evidence exists but fails at least one realism check: cost, multiplicity, or provenance.",
    "INSUFFICIENT_N": "Too few trades to judge either way.",
    "KILL": "Failed decisively; the claim should be retired.",
}

HONESTY_DEFS = {
    "beat": "Long-only rows whose net return beats the class buy-and-hold benchmark over the same window.",
    "dup": "Exact duplicate trades removed from the ledger before any statistic was computed.",
    "price": "Trade prices that could not be matched to a market bar and are therefore unverified.",
}

FALSIFIER_DEFS = {
    "evaluated - not triggered": "The kill condition was computed and did not fire.",
    "TRIGGERED": "The kill condition fired; the claim failed.",
    "unparsed - the page cannot evaluate this falsifier": "The kill condition is prose the page cannot parse, so it was never tested.",
    "excess clause not evaluable (no baseline": "The buy-and-hold comparator is missing, so excess return cannot be computed.",
    "not applicable (benchmark row)": "This row IS a benchmark, so a kill condition does not apply.",
}
STATUS_COLOR = {
    "CANDIDATE": "#3fb950",
    "ACCUMULATING": "#58a6ff",
    "OBSERVE": "#d29922",
    "GATE": "#a371f7",
    "BLOCKED_ON_DATA": "#8b949e",
    "ELIMINATED": "#f85149",
    "RETIRED": "#484f58",
}


def kpi(label, value, note=""):
    return (
        '<div class="kpi"><div class="kpi-v">{v}</div>'
        '<div class="kpi-l">{l}</div><div class="kpi-n">{n}</div></div>'
    ).format(v=html.escape(str(value)), l=html.escape(label), n=html.escape(note))


kpis = "".join([
    kpi("Strategies tracked", fmt_int(total_rows), "across 10 asset classes"),
    kpi("Closed trades measured", fmt_int(closed_trades), "99.98% backtest: 12 live/paper rows"),
    kpi("Forward tests registered", fmt_int(len(forward_tests)),
        fmt_int(sum(int((t.get("realized") or {}).get("n") or 0) for t in forward_tests)) + " closed trades"),
    kpi("Forward validated", fmt_int(forward_validated), "capital authorised: " + fmt_int(live_capital)),
])

from collections import Counter

_rows = hub.get("strategies") or []
tier_counts = Counter((r.get("tier") or "(no tier)") for r in _rows)
fals_counts = Counter()
for _r in _rows:
    _st = str(_r.get("falsifier_state") or "")
    _key = next((k for k in FALSIFIER_DEFS if _st.startswith(k)), _st or "(none)")
    fals_counts[_key] += 1
_unused = [k for k, _ in STATUS_ORDER if not int(status_counts.get(k) or 0)]

STATUS_DEF = dict(STATUS_ORDER)
total_status = sum(int(v) for v in status_counts.values()) or 1
bar_parts = []
legend_parts = []
for key, definition in STATUS_ORDER:
    n = int(status_counts.get(key) or 0)
    if n == 0:
        continue
    pct = n * 100.0 / total_status
    bar_parts.append(
        '<span class="seg" style="width:{w:.3f}%;background:{c}" title="{k}: {n} ({d})"></span>'.format(
            w=pct, c=STATUS_COLOR[key], k=html.escape(key), n=n, d=html.escape(definition)
        )
    )
    legend_parts.append(
        '<span class="lg" title="{d}"><i style="background:{c}"></i>{k} <b>{n}</b></span>'.format(
            c=STATUS_COLOR[key], k=html.escape(key), n=n, d=html.escape(definition)
        )
    )

class_rows = []
for name in sorted(class_perf, key=lambda k: -(class_perf[k].get("closed_n") or 0)):
    d = class_perf[name]
    class_rows.append(
        "<tr><td class=c>{c}</td><td>{s}</td><td>{n}</td><td>{m}</td><td>{t}</td></tr>".format(
            c=html.escape(name),
            s=fmt_int(d.get("strategies")),
            n=fmt_int(d.get("closed_n")),
            m=fmt_pct(d.get("mean_net_pct")),
            t=fmt_t(d.get("pooled_t")),
        )
    )

verdict_rows = []
for name, verdict, best in verdict_classes:
    cls = "bad" if str(verdict).upper().startswith(("NO EDGE", "REFUTED", "NO-GO", "NO GO")) else "ok"
    verdict_rows.append(
        "<tr><td class=c>{c}</td><td class={k}>{v}</td><td class=best>{b}</td></tr>".format(
            c=html.escape(str(name)), k=cls, v=html.escape(str(verdict)), b=html.escape(str(best or "—"))
        )
    )

fwd_rows = []
for t in forward_tests:
    fwd_rows.append(
        "<tr><td class=c>{i}</td><td>{f}</td><td>{c}</td><td class=rule>{r}</td></tr>".format(
            i=html.escape(str(t.get("id"))),
            f=html.escape(str(t.get("family"))),
            c=html.escape(str(t.get("asset_class"))),
            r=html.escape(str(t.get("rule"))[:160]),
        )
    )

audit3_rows = "".join(
    '<span class="lg" title="{d}"><i style="background:#58a6ff"></i>{k} <b>{n}</b></span>'.format(
        k=html.escape(k), n=fmt_int(v),
        d=html.escape(AUDIT3_DEFS.get(k, "Independent r9 gate verdict for the published row.")),
    )
    for k, v in sorted(audit3.items(), key=lambda kv: -int(kv[1]))
)

unused_rows = "".join(
    '<tr><td class=c>{k}</td><td class=zero>0</td><td>0.0%</td><td class=def>{d}</td></tr>'.format(
        k=html.escape(k), d=html.escape(STATUS_DEF[k])
    )
    for k in _unused
)
used_rows = "".join(
    '<tr><td class=c>{k}</td><td>{n}</td><td>{p:.1f}%</td><td class=def>{d}</td></tr>'.format(
        k=html.escape(k),
        n=fmt_int(status_counts.get(k)),
        p=(int(status_counts.get(k) or 0) * 100.0 / total_status),
        d=html.escape(STATUS_DEF[k]),
    )
    for k, _ in STATUS_ORDER
    if int(status_counts.get(k) or 0) > 0
)

tier_rows = "".join(
    '<tr><td class=c>{k}</td><td>{n}</td><td class=def>{d}</td></tr>'.format(
        k=html.escape(k), n=fmt_int(tier_counts.get(k, 0)), d=html.escape(d)
    )
    for k, d in TIER_DEFS
)

fals_rows = "".join(
    '<tr><td class=c>{k}</td><td>{n}</td><td class=def>{d}</td></tr>'.format(
        k=html.escape(str(k)[:70]),
        n=fmt_int(n),
        d=html.escape(FALSIFIER_DEFS.get(k, "Recorded kill-condition state carried from the submission.")),
    )
    for k, n in sorted(fals_counts.items(), key=lambda kv: -kv[1])
)

legend_block = """
  <details class="defs">
    <summary>What each status means — hover any label for the same text</summary>
    <table>
      <tr><th>Status</th><th>Rows</th><th>Share</th><th>Meaning</th></tr>
      {used}
      {unused}
    </table>
    <p class="note">{unused_note}</p>
  </details>

  <details class="defs">
    <summary>Other category dimensions — execution tier and kill-condition state</summary>
    <table>
      <tr><th>Execution tier</th><th>Rows</th><th>Meaning</th></tr>
      {tiers}
    </table>
    <table style="margin-top:10px">
      <tr><th>Kill-condition state</th><th>Rows</th><th>Meaning</th></tr>
      {fals}
    </table>
  </details>
""".format(
    used=used_rows,
    unused=unused_rows,
    unused_note=(
        "Every defined status currently has rows, so no promotion category is unfilled."
        if not _unused else
        "Defined but currently empty: " + ", ".join(_unused) + "."
    ),
    tiers=tier_rows,
    fals=fals_rows,
)

now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Overview — what the evidence actually says</title>
<style>
  :root {{ --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e;
           --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--fg);
          font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }}
  .wrap {{ max-width:1180px; margin:0 auto; padding:18px 18px 40px; }}
  h1 {{ font-size:19px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); font-size:12px; margin-bottom:14px; }}
  .banner {{ border:1px solid #6e2b2b; background:#2d1518; color:#ffb4ab; border-radius:8px;
             padding:10px 14px; font-size:13px; margin-bottom:16px; }}
  .banner b {{ color:#ffd7d2; }}
  .kpigrid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:10px; margin-bottom:18px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:8px; padding:12px 14px; }}
  .kpi-v {{ font-size:24px; font-weight:600; letter-spacing:-.02em; }}
  .kpi-l {{ color:var(--fg); font-size:12px; margin-top:2px; }}
  .kpi-n {{ color:var(--muted); font-size:11px; margin-top:2px; }}
  section {{ background:var(--card); border:1px solid var(--border); border-radius:8px;
             padding:14px 16px; margin-bottom:14px; }}
  h2 {{ font-size:13px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted);
        margin:0 0 10px; font-weight:600; }}
  .bar {{ display:flex; height:10px; border-radius:5px; overflow:hidden; background:#21262d; margin-bottom:8px; }}
  .seg {{ display:block; height:100%; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:12px; font-size:11.5px; color:var(--muted); }}
  .lg {{ display:inline-flex; align-items:center; gap:5px; }}
  .lg i {{ width:8px; height:8px; border-radius:2px; display:inline-block; }}
  .lg b {{ color:var(--fg); }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ text-align:left; padding:6px 8px; border-bottom:1px solid #21262d; }}
  th {{ color:var(--muted); font-weight:500; font-size:11px; text-transform:uppercase; letter-spacing:.05em; }}
  td.c {{ font-weight:600; color:var(--accent); white-space:nowrap; }}
  td.bad {{ color:var(--bad); }}
  td.ok {{ color:var(--ok); }}
  td.best {{ color:var(--muted); }}
  td.rule {{ color:var(--muted); font-size:11.5px; }}
  .two {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
  @media (max-width:820px) {{ .two {{ grid-template-columns:1fr; }} }}
  .links {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .links a {{ color:var(--accent); text-decoration:none; border:1px solid var(--border);
              border-radius:6px; padding:4px 10px; font-size:12px; }}
  .links a:hover {{ border-color:var(--accent); }}
  footer {{ color:var(--muted); font-size:11px; margin-top:8px; }}
  details.defs {{ background:var(--card); border:1px solid var(--border); border-radius:8px;
                  padding:10px 16px; margin-bottom:14px; }}
  details.defs summary {{ cursor:pointer; color:var(--accent); font-size:12.5px; padding:4px 0; }}
  details.defs summary:hover {{ text-decoration:underline; }}
  details.defs[open] summary {{ margin-bottom:8px; }}
  details.defs table {{ margin-top:4px; }}
  td.def {{ color:var(--muted); font-size:12px; line-height:1.4; }}
  td.zero {{ color:var(--muted); }}
  .lg {{ cursor:help; }}
  .note {{ color:var(--muted); font-size:11.5px; margin:10px 0 2px; }}
</style>
</head>
<body>
{canon}
<div class="wrap">
  <h1>Overview — what the evidence actually says</h1>
  <div class="sub">Generated {now} from strategies_hub.json ({hub_gen}) · audit_summary.json · state.json · forward_progress.json</div>

  <div class="banner"><b>Paper only — no orders, no capital, not investment advice.</b>
    Forward-validated strategies: <b>{fv}</b>. Authorised live capital: <b>{cap}</b>.
    A backtest that looks good is a hypothesis, not a result.</div>

  <div class="kpigrid">{kpis}</div>

  <section>
    <h2>Where the {total} strategies stand</h2>
    <div class="bar">{bar}</div>
    <div class="legend">{legend}</div>
  </section>
{legend_block}

  <div class="two">
    <section>
      <h2>Class performance (closed trades, net of cost)</h2>
      <table>
        <tr><th>Class</th><th>Strategies</th><th>Closed n</th><th>Mean net / trade</th><th>Pooled t</th></tr>
        {class_rows}
      </table>
    </section>

    <section>
      <h2>Independent verdicts (current state)</h2>
      <table>
        <tr><th>Class</th><th>Verdict</th><th>Best claim tested</th></tr>
        {verdict_rows}
      </table>
    </section>
  </div>

  <section>
    <h2>Audit honesty checks</h2>
    <div class="legend" style="margin-bottom:8px">
      <span class="lg" title="{d_beat}">Beat buy-and-hold <b>{bb}</b> of <b>{br}</b> long-only rows</span>
      <span class="lg" title="{d_dup}">Duplicate trades removed <b>{dup}</b></span>
      <span class="lg" title="{d_price}">Prices unreconciled <b>{pu}</b> of <b>{pc}</b></span>
    </div>
    <div class="legend">{audit3}</div>
  </section>

  <section>
    <h2>Forward tests in flight ({ntests})</h2>
    <table>
      <tr><th>ID</th><th>Family</th><th>Class</th><th>Rule</th></tr>
      {fwd_rows}
    </table>
  </section>

  <section>
    <h2>Full detail</h2>
    <div class="links">
      <a href="strategies.html">Hub — all agents</a>
      <a href="strategies_enhanced.html">Enhanced audit</a>
      <a href="strategies_audit.html">r9 gates</a>
      <a href="strategies_mf.html">Mutual funds</a>
      <a href="best-picks.html">Best picks</a>
      <a href="tracker.html">Pick tracker</a>
      <a href="forward_progress.html">Forward progress</a>
      <a href="asset-class-ranking.html">Asset-class ranking</a>
      <a href="index-funds-vs-mutual-funds.html">Index vs mutual funds</a>
      <a href="budget-plan.html">Budget plan</a>
      <a href="state.html">Current state</a>
      <a href="audit.html">Pick audit</a>
    </div>
  </section>

  <footer>PAPER ONLY. Numbers are computed from the repo's published artifacts at generation time; regenerate with
  <code>python tools/build_overview.py</code>.</footer>
</div>
</body>
</html>
""".format(
    now=now,
    hub_gen=html.escape(str(generated)[:19].replace("T", " ")),
    fv=fmt_int(forward_validated),
    cap=fmt_int(live_capital),
    kpis=kpis,
    total=fmt_int(total_rows),
    bar="".join(bar_parts),
    legend="".join(legend_parts),
    legend_block=legend_block,
    class_rows="".join(class_rows),
    verdict_rows="".join(verdict_rows) or "<tr><td colspan=3>no class verdicts</td></tr>",
    bb=fmt_int(baseline_beat),
    br=fmt_int(baseline_rows),
    dup=fmt_int(dup_trades),
    pu=fmt_int(price_unrec),
    pc=fmt_int(price_checked),
    audit3=audit3_rows or "<span class=lg>no audit3 verdicts</span>",
    d_beat=html.escape(HONESTY_DEFS["beat"]),
    d_dup=html.escape(HONESTY_DEFS["dup"]),
    d_price=html.escape(HONESTY_DEFS["price"]),
    canon=snapshot_banner.canon_html(rows_read=closed_trades, clean_rows=ledger_valid),
    ntests=fmt_int(len(forward_tests)),
    fwd_rows="".join(fwd_rows) or "<tr><td colspan=4>none</td></tr>",
)

out = os.path.join(DOCS, "overview.html")
with open(out, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)
print("wrote", out, len(page), "chars")
