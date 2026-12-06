#!/usr/bin/env python3
"""Build docs/strategies_quality.html : per-strategy data-quality scorecard.

Reads whichever sibling quality JSON exists:
  docs/strategies_quality.json      (worker __a)
  docs/strategies_quality__d.json   (worker __d)
If neither exists, writes an inline-notice page and exits 0 (loud failure).

Usage: python tools/build_quality_html.py
"""
from __future__ import annotations

import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

CANDIDATES = (
    ("strategies_quality.json", "__a"),
    ("strategies_quality__d.json", "__d"),
)
OUT = os.path.join(DOCS, "strategies_quality.html")

PAPER_LINE = "PAPER ONLY - quality tier is a data-quality label, not an edge"

TIER_COLORS = {"A": "#3fb950", "B": "#d29922", "C": "#f85149"}

CSS = """
  :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e;
          --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; --warn:#d29922; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }
  .wrap { max-width:1180px; margin:0 auto; padding:18px 18px 44px; }
  h1 { font-size:19px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:12px; margin-bottom:14px; line-height:1.6; }
  .banner { border:1px solid #6e2b2b; background:#2d1518; color:#ffb4ab; border-radius:8px;
            padding:10px 14px; font-size:13px; margin-bottom:16px; line-height:1.5; }
  .banner b { color:#ffd7d2; }
  .banner.warn { border:1px solid #7d5a16; background:#2e2410; color:#e3b341; }
  .score { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin-bottom:16px; }
  .kpi { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:12px 14px; }
  .kpi .v { font-size:24px; font-weight:600; }
  .kpi .l { font-size:12px; margin-top:2px; color:var(--muted); }
  section { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-bottom:14px; }
  h2 { font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 10px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { text-align:left; padding:7px 8px; border-bottom:1px solid #21262d; vertical-align:top; }
  th { color:var(--muted); font-size:10.5px; text-transform:uppercase; letter-spacing:.05em; font-weight:500; }
  td.id { font-weight:600; color:var(--accent); white-space:nowrap; }
  td.num { font-variant-numeric:tabular-nums; }
  .v { display:inline-block; padding:1px 7px; border-radius:999px; font-size:10.5px; font-weight:600;
       border:1px solid currentColor; white-space:nowrap; }
  a { color:var(--accent); }
  footer { color:var(--muted); font-size:11px; }
"""


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def tier_order(tiers):
    # preserve the order the source declares; fall back to A<B<C
    keys = list(tiers.keys()) if isinstance(tiers, dict) and tiers else []
    if not keys:
        keys = ["A", "B", "C"]
    return {k: i for i, k in enumerate(keys)}


def render(rows, tier_idx, tier_counts, source_rel, suffix, generated_at, missing=None):
    def tier_badge(t):
        c = TIER_COLORS.get(t, "#8b949e")
        return f'<span class="v" style="color:{c}">{html.escape(str(t))}</span>'

    kpis = [("Total strategies", len(rows), "#e6edf3")]
    for t in sorted(tier_counts, key=lambda x: tier_idx.get(x, 999)):
        kpis.append((f"Tier {t}", tier_counts[t], TIER_COLORS.get(t, "#8b949e")))
    kpi_html = "".join(
        f'<div class="kpi"><div class="v" style="color:{c}">{n}</div>'
        f'<div class="l">{html.escape(lbl)}</div></div>'
        for lbl, n, c in kpis
    )

    if missing:
        banner = (f'<div class="banner warn"><b>MISSING SOURCE:</b> '
                  f'neither {html.escape(missing[0])} nor {html.escape(missing[1])} exists in docs/. '
                  f'Quality page cannot be rendered.</div>')
        body_rows = ""
    else:
        banner = f'<div class="banner"><b>{html.escape(PAPER_LINE)}</b></div>'
        trs = []
        for r in rows:
            t = r.get("quality_tier", "")
            trs.append(
                "<tr>"
                f'<td class="id">{html.escape(str(r.get("strategy_id", "")))}</td>'
                f"<td>{tier_badge(t)}</td>"
                f'<td class="num">{int(r.get("n_trades", 0))}</td>'
                f'<td class="num">{int(r.get("n_nonoverlap", 0))}</td>'
                f'<td class="num">{float(r.get("survivorship_pct", 0.0)):.1f}%</td>'
                "</tr>"
            )
        body_rows = "\n".join(trs)

    src_line = f"Source: {html.escape(source_rel)} (suffix {html.escape(suffix)})"
    if generated_at:
        src_line += f" · generated_at {html.escape(str(generated_at))}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Strategy data-quality scorecard</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <h1>Strategy data-quality scorecard</h1>
  <div class="sub">Data-quality label per strategy: n_trades, n_nonoverlap, survivorship_pct, quality_tier.
  Sorted by tier, then n_nonoverlap (descending).</div>
  {banner}
  <div class="score">{kpi_html}</div>
  <section>
    <h2>Strategies</h2>
    <table>
      <thead><tr>
        <th>Strategy</th><th>Tier</th><th>n_trades</th><th>n_nonoverlap</th><th>survivorship_pct</th>
      </tr></thead>
      <tbody>
{body_rows}
      </tbody>
    </table>
  </section>
  <footer>{src_line}</footer>
</div>
</body>
</html>
"""


def main():
    source_path = None
    suffix = "none"
    for fn, sfx in CANDIDATES:
        p = os.path.join(DOCS, fn)
        if os.path.exists(p):
            source_path = p
            suffix = sfx
            break

    if source_path is None:
        rows, tier_idx, tier_counts, generated_at = [], {}, {}, None
        missing = [fn for fn, _ in CANDIDATES]
        source_rel = "NONE"
        source_disp = "NONE"
        print("MISSING SOURCE: neither strategies_quality.json nor strategies_quality__d.json exists in docs/")
        print("rows=0 source=NONE")
    else:
        data = load_json(source_path)
        rows = data.get("rows", []) or []
        generated_at = data.get("generated_at")
        missing = None
        source_rel = os.path.relpath(source_path, ROOT).replace("\\", "/")
        source_disp = source_rel
        tier_idx = tier_order(data.get("tiers"))
        rows = sorted(rows, key=lambda r: (tier_idx.get(r.get("quality_tier"), 999),
                                           -int(r.get("n_nonoverlap", 0)),
                                           str(r.get("strategy_id", ""))))
        tier_counts = {}
        for r in rows:
            t = r.get("quality_tier", "?")
            tier_counts[t] = tier_counts.get(t, 0) + 1
        print(f"rows={len(rows)} source={source_rel}")
        print(f"tier_counts={tier_counts} generated_at={generated_at}")

    page = render(rows, tier_idx, tier_counts, source_disp, suffix, generated_at, missing)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print(f"wrote {OUT} ({len(page)} bytes)")


if __name__ == "__main__":
    main()
