#!/usr/bin/env python3
"""Render the derived statuses as a page: what the hub advertises, what the evidence supports.

The page holds no opinion of its own. Every count, the basis the DSR is judged on, and the
demotion reasons come from docs/status_derivation.json; the banner is rendered here from the same
file. Two hand-typed claims used to live in this template and both went false: "None survives the
derivation" (printed above a KPI reading 1) and a literal {CANON} banner placeholder that no
generator substituted, so the live page shipped the text "{CANON}" at the top.
"""
from __future__ import annotations
import collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(DOCS, "status_derived.html")

def cause(r):
    """Short, derivable cause label for a demoted row."""
    if r.get("promotion_gate_pass") and r.get("n_nonoverlap") is None:
        return "promotion gate passed; no non-overlap measurement, so the 200-trade floor cannot be met"
    if r.get("promotion_gate_pass") and not r.get("sample_floor_ok"):
        return "promotion gate passed; sample below the 200-trade non-overlap floor"
    if r.get("promotion_gate_pass") and r.get("sample_floor_ok"):
        return "gate and floor passed; no forward evidence names the row"
    if (r.get("dsr_best") or 0) < 0.5:
        return "best DSR below 0.50 on the gate basis"
    return "promotion gate failed (DSR/PBO)" 

def main():
    d = json.load(open(os.path.join(DOCS, "status_derivation.json"), encoding="utf-8"))
    rows = d["rows"]; summ = d["summary"]
    basis = (d.get("inputs") or {}).get("dsr_basis") or "undeclared"
    matrix = collections.Counter((r["label_current"], r["label_derived"]) for r in rows)
    live = {"CANDIDATE", "PROVEN", "FORWARD"}
    order = {"PROVEN": 0, "FORWARD": 1, "CANDIDATE": 2, "ACCUMULATING": 3, "OBSERVE": 4,
             "INSUFFICIENT_EVIDENCE": 5, "ELIMINATED": 6, "BLOCKED_ON_DATA": 7, "GATE": 8,
             "RETIRED": 9, "QUARANTINED": 10}
    rows.sort(key=lambda r: (order.get(r["label_derived"], 9), -(r.get("n_nonoverlap") or 0)))

    def badge(label):
        colour = {"PROVEN": "#3fb950", "FORWARD": "#58a6ff", "CANDIDATE": "#58a6ff",
                  "ACCUMULATING": "#d29922", "OBSERVE": "#8b949e",
                  "INSUFFICIENT_EVIDENCE": "#bf8700", "ELIMINATED": "#f85149",
                  "BLOCKED_ON_DATA": "#8b949e", "GATE": "#a371f7", "RETIRED": "#6e7681",
                  "QUARANTINED": "#ff7b72"}.get(label, "#8b949e")
        return '<span class="b" style="border-color:%s;color:%s">%s</span>' % (colour, colour, label)

    trs = []
    for r in rows:
        mis = r["label_current"] in live and r["label_derived"] not in live
        trs.append("<tr%s><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            ' class="mis"' if mis else "", html_escape(str(r["id"])),
            badge(r["label_current"]), badge(r["label_derived"]),
            "" if r.get("dsr_best") is None else "%.3f" % r["dsr_best"],
            "" if r.get("n_nonoverlap") is None else r["n_nonoverlap"],
            "" if r.get("survivorship_pct") is None else "%.2f%%" % r["survivorship_pct"],
            html_escape(str(r.get("reason") or ""))))

    mx = "\n".join("<tr><td>%s</td><td>%s</td><td>%d</td></tr>" % (a, b, c)
                   for (a, b), c in sorted(matrix.items(), key=lambda kv: -kv[1]))

    adv = [r for r in rows if r["label_current"] in live]
    demoted = [r for r in adv if r["label_derived"] not in live]
    causes = collections.Counter(cause(r) for r in demoted)
    surv = summ["surviving_derivation"]
    survives_sentence = ("None of them survives the derivation" if surv == 0 else
                         ("1 of them survives the derivation (%s)" % ", ".join(summ.get("surviving_ids") or [])
                          if surv == 1 else
                          "%d of them survive the derivation (%s)" % (surv, ", ".join(summ.get("surviving_ids") or []))))
    cause_lines = "; ".join("%d %s" % (n, c) for c, n in causes.most_common())
    banner = ('<div id="snapshot-banner" style="margin:0 0 14px;padding:10px 14px;border:1px solid #d29922;'
              'border-radius:8px;background:#2d2410;color:#e6edf3;font:13px/1.45 -apple-system,Segoe UI,Roboto,Arial,sans-serif">'
              '<b>Derived-status view.</b> Counts read from <code>docs/status_derivation.json</code> '
              '(generated %s). DSR judged on the declared gate basis <code>%s</code>, the same table '
              '<code>tools/pbo_dsr_policy.py</code> reads. %d advertised, %d %s, %d demoted.</div>'
              % (d.get("generated_at"), html_escape(basis), summ["advertised_live"], surv,
                 "survives" if surv == 1 else "survive", summ["demoted"]))

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Derived strategy status</title>
<style>
:root{{--bg:#0d1117;--card:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--acc:#58a6ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.55 -apple-system,"Segoe UI",Roboto,sans-serif}}
header{{padding:16px 22px;border-bottom:1px solid var(--bd);background:var(--card)}}
h1{{font-size:18px;margin:0 0 4px}}.sub{{color:var(--mut);font-size:12px}}
main{{padding:18px 22px 44px;max-width:1280px}}
h2{{font-size:15px;margin:26px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--bd)}}
.kpis{{display:flex;gap:12px;flex-wrap:wrap;margin-top:12px}}
.kpi{{background:var(--card);border:1px solid var(--bd);border-radius:8px;padding:10px 14px;min-width:150px}}
.kpi b{{display:block;font-size:20px}}.kpi span{{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.04em}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--bd);vertical-align:top}}
th{{color:var(--mut);font-weight:600;position:sticky;top:0;background:var(--bg)}}
tr.mis td{{background:rgba(248,81,73,.07)}}
.b{{border:1px solid;border-radius:20px;padding:1px 8px;font-size:11px;white-space:nowrap}}
.warn{{border-left:3px solid #d29922;background:rgba(210,153,34,.08);padding:10px 14px;margin:14px 0;border-radius:4px}}
</style></head><body>
{banner}
<header><h1>Derived strategy status</h1>
<div class="sub">generated {d['generated_at']} from docs/status_derivation.json — PAPER ONLY, no capital authorised</div></header>
<main>
<div class="warn"><b>The hub advertises {summ['advertised_live']} strategies as CANDIDATE/PROVEN. {html_escape(survives_sentence)}.</b>
Every count and reason here is computed from the derivation JSON, not typed into this template. Demoted rows, by cause:
{html_escape(cause_lines or "none")}. Rows highlighted in red are labels the evidence does not support.</div>
<div class="kpis">
<div class="kpi"><b>{summ['advertised_live']}</b><span>advertised live</span></div>
<div class="kpi"><b>{summ['surviving_derivation']}</b><span>survive derivation</span></div>
<div class="kpi"><b>{summ['demoted']}</b><span>demoted</span></div>
<div class="kpi"><b>{len(rows)}</b><span>strategies</span></div>
</div>
<h2>Where the labels go</h2>
<table><tr><th>current label</th><th>derived label</th><th>rows</th></tr>{mx}</table>
<h2>Every strategy</h2>
<table><tr><th>id</th><th>current</th><th>derived</th><th>best DSR ({html_escape(basis)})</th><th>n non-overlap</th><th>survivorship</th><th>reason</th></tr>
{''.join(trs)}</table>
<h2>Rules</h2>
<pre>{html_escape(json.dumps(d['rules'], indent=1))}</pre>
</main></body></html>
"""
    open(OUT, "w", encoding="utf-8", newline="\n").write(page)
    print("wrote", OUT, os.path.getsize(OUT), "bytes | rows", len(rows))
    return 0

def html_escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

if __name__ == "__main__":
    sys.exit(main())
