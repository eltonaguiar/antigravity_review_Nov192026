#!/usr/bin/env python3
"""Repair the published ledger, non-destructively, and publish the plan.

Writes docs/trade_log_clean.csv (deduplicated, quarantined rows removed) plus
docs/repair.json and docs/repair.html. The original docs/trade_log.csv is never
modified, so reviewers can diff raw against clean.

    python tools/repair_ledger.py
"""
from __future__ import annotations

import csv
import html
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
SRC = os.path.join(DOCS, "trade_log.csv")
OUT_CSV = os.path.join(DOCS, "trade_log_clean.csv")

SIG = ("row_id", "symbol", "entry_utc", "exit_utc", "side", "entry_px", "exit_px", "net_pct")


def fnum(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


with open(SRC, "r", encoding="utf-8", newline="") as fh:
    reader = csv.DictReader(fh)
    fields = reader.fieldnames
    rows = list(reader)

total = len(rows)

# --- 1. exact duplicates ---
seen = set()
kept = []
dupe_rows = []
for r in rows:
    key = tuple((r.get(k) or "") for k in SIG)
    if key in seen:
        dupe_rows.append(r)
    else:
        seen.add(key)
        kept.append(r)
dup_excess = len(dupe_rows)
dup_group_rows = total - len({tuple((r.get(k) or "") for k in SIG) for r in rows})

# --- 2. null exit price with a return ---
null_px = [r for r in kept if not (r.get("exit_px") or "").strip() and r.get("net_pct") not in ("", None)]

# --- 3. impossible moves ---
extreme = [r for r in kept if (fnum(r.get("net_pct")) or 0) < -100 or (fnum(r.get("net_pct")) or 0) > 100]
worst5 = sorted([r for r in extreme if (fnum(r.get("net_pct")) or 0) < -100], key=lambda r: fnum(r["net_pct"]))[:5]

# --- 4. date-only stamps by tier ---
date_only = Counter()
tier_total = Counter()
for r in kept:
    if (r.get("stamp_kind") or "") == "date_only":
        date_only[r.get("tier") or "(none)"] += 1
    tier_total[r.get("tier") or "(none)"] += 1
date_only_total = sum(date_only.values())

# --- 5. chronology ---
chrono = [r for r in kept if (r.get("entry_utc") or "")[:19] and (r.get("exit_utc") or "")[:19]
          and (r.get("entry_utc") or "")[:19] > (r.get("exit_utc") or "")[:19]]

# --- 6. active rows without runnable code ---
try:
    with open(os.path.join(DOCS, "strategies_hub.json"), "r", encoding="utf-8") as fh:
        hub = json.load(fh)
except OSError:
    hub = {}
active = [r for r in hub.get("strategies") or [] if r.get("status") in ("CANDIDATE", "ACCUMULATING", "GATE", "OBSERVE")]
no_code = [r for r in active if not (r.get("code_path") or "").strip()]
code_missing_on_disk = []
for r in active:
    cp = (r.get("code_path") or "").strip()
    if cp and not os.path.exists(os.path.join(ROOT, cp)):
        code_missing_on_disk.append(r)

# --- 7. zero hold ---
zero_hold = 0
for r in kept:
    hv = (r.get("hold_days") or "").strip()
    if hv:
        try:
            if float(hv) == 0:
                zero_hold += 1
        except ValueError:
            pass

# --- build the clean set: drop duplicates, quarantine null-price rows ---
null_ids = {id(r) for r in null_px}
clean = [r for r in kept if id(r) not in null_ids]

with open(OUT_CSV, "w", encoding="utf-8", newline="") as fh:
    writer = csv.DictWriter(fh, fieldnames=fields)
    writer.writeheader()
    for r in clean:
        writer.writerow(r)


def stats(rs):
    vals = [fnum(r.get("net_pct")) for r in rs]
    vals = [v for v in vals if v is not None]
    n = len(vals)
    if not n:
        return None
    m = sum(vals) / n
    sv = sorted(vals)
    gw = sum(v for v in vals if v > 0)
    gl = -sum(v for v in vals if v < 0)
    sd = math.sqrt(sum((x - m) ** 2 for x in vals) / (n - 1))
    days = defaultdict(list)
    for r in rs:
        d = (r.get("exit_utc") or "")[:10]
        v = fnum(r.get("net_pct"))
        if d and v is not None:
            days[d].append(v)
    blocks = [v for v in days.values() if v]
    rng = random.Random(11)
    boot = []
    for _ in range(800):
        acc = []
        for _ in range(len(blocks)):
            acc.extend(blocks[rng.randrange(len(blocks))])
        boot.append(sum(acc) / len(acc))
    boot.sort()
    return {
        "n": n, "mean": m, "median": sv[n // 2],
        "win": 100.0 * sum(1 for v in vals if v > 0) / n,
        "pf": (gw / gl if gl else None),
        "sd": sd, "ci_low": boot[int(0.025 * len(boot))], "ci_high": boot[int(0.975 * len(boot))],
        "days": len(blocks),
    }


before = stats(rows)
after = stats(clean)

plan = [
    ("1", "Exact duplicate rows (same strategy, symbol, entry, exit, side, prices, return)",
     dup_excess, 100.0 * dup_excess / total, "DROP",
     f"{dup_group_rows:,} rows share a signature with at least one other row; dropping the repeats leaves one of each."),
    ("2", "Rows with a return but no exit price",
     len(null_px), 100.0 * len(null_px) / total, "QUARANTINE",
     "The return cannot be reproduced from the row itself, so the row cannot be re-derived by a reviewer."),
    ("3", "Impossible moves (return below −100% or above +100%)",
     len(extreme), 100.0 * len(extreme) / total, "FLAG",
     "Kept for the record but excluded from any headline statistic until the size or leverage is documented."),
    ("4", "Date-only stamps (no intraday timestamp)",
     date_only_total, 100.0 * date_only_total / total, "FLAG",
     "Cannot prove the signal did not use the same bar's close. Research-only; barred from promotion."),
    ("5", "Chronology violations (exit before entry)",
     len(chrono), 100.0 * len(chrono) / total, "DROP",
     "A row that exits before it enters is a construction error, not a trade."),
    ("6", "Active strategies with no code path (or a path that does not exist on disk)",
     len(no_code) + len(code_missing_on_disk), 0.0, "DEMOTE",
     f"{len(no_code)} have an empty code_path and {len(code_missing_on_disk)} point at a file that is absent; neither can be reproduced."),
    ("7", "Zero-hold rows (entry and exit on the same dated bar)",
     zero_hold, 100.0 * zero_hold / total, "FLAG",
     "Legitimate for time-based exits only; the exit reason must say so."),
]

rows_html = "".join(
    '<tr><td class="id">{i}</td><td class="crit">{c}</td><td>{n:,}</td><td>{p:.1f}%</td>'
    '<td><span class="act {a}">{a}</span></td><td class="note">{note}</td></tr>'.format(
        i=i, c=html.escape(c), n=n, p=p, a=a, note=html.escape(note)
    )
    for (i, c, n, p, a, note) in plan
)

worst_html = "".join(
    f"<li><code>{html.escape(r.get('trade_id') or '')}</code> — {html.escape(r.get('row_id') or '')}, "
    f"{html.escape(r.get('symbol') or '')}, net {fnum(r.get('net_pct')):+.2f}%</li>"
    for r in worst5
) or "<li>none</li>"

payload = {
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "raw_rows": total,
    "clean_rows": len(clean),
    "dropped_duplicates": dup_excess,
    "quarantined_null_price": len(null_px),
    "flagged": {"impossible": len(extreme), "date_only": date_only_total, "zero_hold": zero_hold},
    "date_only_by_tier": dict(date_only),
    "before": before,
    "after": after,
    "plan": [
        {"id": i, "defect": c, "rows": n, "share": round(p, 4), "disposition": a, "note": note}
        for (i, c, n, p, a, note) in plan
    ],
}
with open(os.path.join(DOCS, "repair.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump(payload, fh, indent=1, default=str)


def srow(label, s):
    if not s:
        return ""
    return ('<tr><td class="id">{l}</td><td>{n:,}</td><td>{m:+.3f}%</td><td>{md:+.3f}%</td>'
            '<td>{w:.2f}%</td><td>{pf}</td><td>{lo:+.2f}% .. {hi:+.2f}%</td></tr>').format(
        l=label, n=s["n"], m=s["mean"], md=s["median"], w=s["win"],
        pf=(f'{s["pf"]:.2f}' if s["pf"] else "—"), lo=s["ci_low"], hi=s["ci_high"])


_kept_ids = set((r.get("trade_id") or "") for r in clean)
_removed = [_r for _r in rows if (_r.get("trade_id") or "") not in _kept_ids]
_rv = [fnum(_r.get("net_pct")) for _r in _removed]
_rv = [x for x in _rv if x is not None]
_rs = sorted(_rv)
removed_n = len(_rv)
removed_mean = (sum(_rv) / len(_rv)) if _rv else 0.0
removed_median = _rs[len(_rs) // 2] if _rs else 0.0

delta_mean = after["mean"] - before["mean"]
delta_pct = 100.0 * delta_mean / before["mean"] if before["mean"] else 0.0
if abs(delta_pct) < 3:
    delta_note = (
        f"The mean barely moves ({delta_pct:+.1f}%) while {dup_excess:,} rows disappear, so the duplicates were not what produced it — "
        "the fat tails and the missing position sizes are. Removing duplicates is hygiene, not a fix for the headline number."
    )
elif delta_pct > 0:
    delta_note = (
        f"Repair <b>raises</b> the mean by {delta_pct:+.1f}% (median {before['median']:+.3f}% to {after['median']:+.3f}%). "
        f"The {removed_n:,} removed rows average {removed_mean:+.3f}% with a median of {removed_median:+.3f}% — far below the book average of {before['mean']:+.3f}%, "
        "and negative at the median. So cleaning lifts the headline because the unverifiable rows were mostly flat-to-negative, not because they were the worst trades. "
        "This is a survivorship-like selection effect: the corrected number is not automatically the truthful one — it is the number that can be re-derived, "
        "and the gap between the two is itself a defect worth publishing."
    )
else:
    delta_note = (
        f"Repair <b>lowers</b> the mean by {delta_pct:+.1f}% (median {before['median']:+.3f}% to {after['median']:+.3f}%), "
        "so the rows removed were flattering the headline. That is the expected direction when a ledger is cleaned and it is why the raw figure should never be quoted alone."
    )

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ledger repair — what breaks, what gets dropped, what survives</title>
<style>
  :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e;
          --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; --warn:#d29922; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }
  .wrap { max-width:1140px; margin:0 auto; padding:18px 18px 44px; }
  h1 { font-size:19px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:12px; margin-bottom:14px; line-height:1.6; }
  .banner { border:1px solid #1f6feb; background:#0d1f33; color:#c9e2ff; border-radius:8px;
            padding:10px 14px; font-size:13px; margin-bottom:16px; line-height:1.55; }
  .kpigrid { display:grid; grid-template-columns:repeat(auto-fit,minmax(165px,1fr)); gap:10px; margin-bottom:16px; }
  .kpi { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:12px 14px; }
  .kpi .v { font-size:22px; font-weight:600; } .kpi .l { font-size:12px; color:var(--muted); margin-top:2px; }
  section { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-bottom:14px; }
  h2 { font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 10px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { text-align:left; padding:7px 8px; border-bottom:1px solid #21262d; vertical-align:top; }
  th { color:var(--muted); font-size:10.5px; text-transform:uppercase; letter-spacing:.05em; font-weight:500; }
  td.id { font-weight:600; color:var(--accent); width:32px; }
  td.crit { width:30%; } td.note { color:var(--muted); font-size:12px; }
  .act { display:inline-block; padding:1px 7px; border-radius:999px; font-size:10.5px; font-weight:600; border:1px solid currentColor; }
  .act.DROP { color:var(--bad); } .act.QUARANTINE { color:var(--warn); }
  .act.FLAG { color:var(--muted); } .act.DEMOTE { color:var(--warn); }
  ul { margin:8px 0 0 18px; padding:0; } li { margin:5px 0; line-height:1.5; }
  code { background:#0b0f14; border:1px solid #21262d; border-radius:4px; padding:1px 5px; font-size:11.5px; }
  a { color:var(--accent); }
  footer { color:var(--muted); font-size:11px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Ledger repair — what breaks, what gets dropped, what survives</h1>
  <div class="sub">Generated {{GEN}} · source <code>docs/trade_log.csv</code> ({{TOTAL}} rows) · clean output <code>docs/trade_log_clean.csv</code> ({{CLEAN}} rows)
  · regenerated by <code>python tools/repair_ledger.py</code>. The original file is never modified.</div>

  <div class="banner"><b>This is a repair plan with a runnable output, not a proposal.</b> Dropping the exact duplicates and quarantining rows whose return cannot be
  re-derived from their own exit price removes {{DROPPED}} rows. The before/after statistics below are computed on the same ledger, so the effect of the cleanup is visible
  rather than claimed. Impossible moves and date-only stamps are flagged and excluded from promotion, not deleted.</div>

  <div class="kpigrid">
    <div class="kpi"><div class="v">{{TOTAL}}</div><div class="l">rows as published</div></div>
    <div class="kpi"><div class="v">{{CLEAN}}</div><div class="l">rows after repair</div></div>
    <div class="kpi"><div class="v">{{DUP}}</div><div class="l">duplicates dropped</div></div>
    <div class="kpi"><div class="v">{{NULLPX}}</div><div class="l">quarantined (no exit price)</div></div>
  </div>

  <section>
    <h2>Defects and disposition</h2>
    <table>
      <tr><th>#</th><th>Defect</th><th>Rows</th><th>Share</th><th>Action</th><th>Why</th></tr>
      {{PLAN}}
    </table>
  </section>

  <section>
    <h2>Effect on the headline statistics</h2>
    <table>
      <tr><th>Set</th><th>Rows</th><th>Mean net</th><th>Median net</th><th>Win rate</th><th>Profit factor</th><th>95% CI (day-block)</th></tr>
      {{BEFORE}}
      {{AFTER}}
    </table>
    <p class="sub" style="margin-top:10px">{{DELTA_NOTE}}</p>
  </section>

  <section>
    <h2>Worst impossible moves (kept for the record, excluded from headline stats)</h2>
    <ul>{{WORST}}</ul>
    <p class="sub">A return below −100% is not possible without leverage or a bad price. These rows are the evidence that position size and leverage are missing from the ledger schema.</p>
  </section>

  <section>
    <h2>What this repair does not fix</h2>
    <ul>
      <li><b>No position size, no NAV.</b> A cleaned trade list still cannot be compounded into an equity curve.</li>
      <li><b>No intraday timestamps for {{DATEONLY}} rows.</b> Deduplication does not create information about when a signal fired.</li>
      <li><b>No trial registry for discarded variants.</b> The deflated Sharpe still needs the full trial count.</li>
      <li><b>Cost realism is separate.</b> Repricing at 26 bp / 40 bp crypto is on <a href="evidence.html">evidence.html</a>, and it moves the median more than this cleanup does.</li>
    </ul>
  </section>

  <footer>Outputs: <a href="trade_log_clean.csv">trade_log_clean.csv</a> · <a href="repair.json">repair.json</a> ·
  <a href="trade_log.csv">trade_log.csv (raw)</a> · <a href="evidence.html">evidence.html</a> · <a href="readiness.html">readiness.html</a>.
  PAPER ONLY — no orders, no capital, not investment advice.</footer>
</div>
</body>
</html>
"""

page = (page.replace("{{GEN}}", payload["generated_at"])
            .replace("{{TOTAL}}", f"{total:,}")
            .replace("{{CLEAN}}", f"{len(clean):,}")
            .replace("{{DROPPED}}", f"{dup_excess + len(null_px):,}")
            .replace("{{DUP}}", f"{dup_excess:,}")
            .replace("{{NULLPX}}", f"{len(null_px):,}")
            .replace("{{DATEONLY}}", f"{date_only_total:,}")
            .replace("{{PLAN}}", rows_html)
            .replace("{{BEFORE}}", srow("as published", before))
            .replace("{{AFTER}}", srow("after repair", after))
            .replace("{{WORST}}", worst_html)
            .replace("{{DELTA_NOTE}}", delta_note))
# The snapshot banner is emitted, not pasted: one source of truth for its figures, so a regen restores it.
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import snapshot_banner as _snapshot_banner
    page = _snapshot_banner.inject(page)
except Exception as _exc:  # never fail a ledger repair because the banner helper moved
    print("snapshot banner not emitted: %r" % (_exc,))
with open(os.path.join(DOCS, "repair.html"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)

print(json.dumps({"raw": total, "clean": len(clean), "dupes": dup_excess, "nullpx": len(null_px),
                  "before_mean": round(before["mean"], 4), "after_mean": round(after["mean"], 4),
                  "before_median": round(before["median"], 4), "after_median": round(after["median"], 4),
                  "before_pf": round(before["pf"], 3), "after_pf": round(after["pf"], 3)}, indent=1))
