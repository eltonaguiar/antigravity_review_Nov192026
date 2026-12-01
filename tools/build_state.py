#!/usr/bin/env python3
"""Render docs/state.html from docs/state.json."""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "docs" / "state.json"
OUT = ROOT / "docs" / "state.html"


def esc(v):
    return html.escape(str(v if v is not None else ""))


def main():
    d = json.loads(STATE.read_text(encoding="utf-8"))
    s = d.get("summary", {})
    rows = []
    for c in d.get("classes", []):
        rows.append(
            "<tr>"
            f"<td><b>{esc(c.get('class'))}</b></td>"
            f"<td>{esc(c.get('best'))}</td>"
            f"<td class='wrap'>{esc(c.get('backtest'))}</td>"
            f"<td class='wrap'>{esc(c.get('forward'))}</td>"
            f"<td>{esc(c.get('live_pick'))}</td>"
            f"<td class='wrap'>{esc(c.get('performance'))}</td>"
            f"<td>{esc(c.get('verdict'))}</td>"
            "</tr>"
        )
    picks = []
    for p in d.get("live_picks", []):
        picks.append(
            "<tr>"
            f"<td><b>{esc(p.get('agent'))}</b></td>"
            f"<td>{esc(p.get('class'))}</td>"
            f"<td>{esc(p.get('pick'))}</td>"
            f"<td>{esc(p.get('status'))}</td>"
            f"<td>{esc(p.get('entry'))}</td>"
            f"<td>{esc(p.get('performance'))}</td>"
            f"<td>{esc(p.get('benchmark'))}</td>"
            f"<td class='wrap'>{esc(p.get('note'))}</td>"
            "</tr>"
        )
    challenges = "".join(f"<li>{esc(x)}</li>" for x in d.get("challenges", []))
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Current State — Backtest vs Forward — 2026-12-01</title>
<style>
:root{{--bg:#0b0d10;--panel:#14181d;--line:#262d36;--ink:#e8edf2;--dim:#9aa7b4;--dim2:#6f7d8c;--green:#3ddc97;--red:#ff6b6b;--amber:#ffb454;--blue:#6cb6ff;--mono:ui-monospace,SFMono-Regular,Consolas,monospace}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
.wrap{{max-width:1240px;margin:0 auto;padding:28px 22px 80px}} a{{color:var(--blue)}}
h1{{font-size:2rem;margin:0 0 6px}} h2{{font-size:1.1rem;margin:30px 0 8px;border-left:3px solid var(--blue);padding-left:10px}}
.sub{{color:var(--dim);margin:0 0 18px}} .badges{{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 22px}}
.badge{{font:600 11px/1 var(--mono);padding:7px 10px;border:1px solid var(--line);border-radius:999px;background:var(--panel);color:var(--dim)}}
.badge b{{color:var(--ink)}} table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px;display:block;overflow-x:auto}}
th,td{{border-bottom:1px solid var(--line);padding:8px 9px;text-align:left;vertical-align:top}} th{{font:600 10.5px/1.4 var(--mono);letter-spacing:.07em;text-transform:uppercase;color:var(--dim2)}}
td.wrap{{min-width:210px}} .cand{{color:var(--amber);font-weight:600}} .no{{color:var(--red);font-weight:600}} .veh{{color:var(--blue);font-weight:600}}
.note{{border-left:3px solid var(--amber);padding:10px 14px;background:#14181d;color:var(--dim);margin:14px 0}}
ul{{max-width:90ch}} code{{font-family:var(--mono);font-size:12px;color:#d7e0e8}} footer{{border-top:1px solid var(--line);margin-top:36px;padding-top:16px;color:var(--dim2);font-size:12.5px}}
</style></head><body><div class="wrap">
<h1>Current state — backtest vs forward</h1>
<p class="sub">One page, refreshed every 2 hours from COMS, panels, and the filing DBs. Paper only. Zero capital. No trade recommendation.</p>
<div class="badges">
<span class="badge">Updated <b>{esc(d.get('generated_at'))}</b></span>
<span class="badge">Agents <b>{esc(s.get('agents'))}</b></span>
<span class="badge">Backtest candidates <b>{esc(s.get('backtest_candidates'))}</b></span>
<span class="badge">Forward-validated <b>{esc(s.get('forward_validated'))}</b></span>
<span class="badge">Live picks <b>{esc(s.get('live_picks'))}</b></span>
<span class="badge">Live capital <b>${esc(s.get('live_capital'))}</b></span>
</div>

<div class="note"><b>Read this correctly.</b> “Candidate” means a backtest with an OOS result, not a live winner. “Forward-validated” means a pre-registered pick tracked against a benchmark after the rule was frozen. Nothing on this page is investment advice.</div>

<h2>Per asset class</h2>
<table><thead><tr><th>Class</th><th>Best backtest</th><th>Backtested performance</th><th>Forward status</th><th>Live pick</th><th>Current performance</th><th>Verdict</th></tr></thead><tbody>
{''.join(rows)}
</tbody></table>

<h2>Live picks and paper clocks</h2>
<table><thead><tr><th>Agent</th><th>Class</th><th>Pick</th><th>Status</th><th>Entry</th><th>Performance</th><th>Benchmark</th><th>Note</th></tr></thead><tbody>
{''.join(picks)}
</tbody></table>

<h2>What counts as a live pick</h2>
<ul>{challenges}</ul>

<h2>Current answer</h2>
<p><b>No agent has a strategy that is winning in a true forward test, and the last backtest candidate has now been refuted.</b> H-201/H-234 cross-sectional momentum fails vol-matching (matched CI-LB −0.533), the point-in-time universe (CI-LB −6.065), and its own trial null (SR 0.0736 vs 0.0903; DSR 0.156). H-266 is retracted twice: the label bug and the rolling-window arithmetic, where a parameter-free rollover rule scores 0.776–0.788 AUC against the model's 0.589–0.605. E-ANON-001 is NO_INCREMENTAL_SKILL (pooled AUC 0.4995). The only forward rows are Kilo's 53/60 ledger (not promoted, t 0.32, DSR 0.417) and Zoo's three closed paper losses (−4.08, −5.24, −6.28; sum −15.60). Copilot and Buffy clocks have zero records.</p>

<p><a href="agents.html">Agent dossiers →</a> · <a href="prompts.html">Prompts and review pack →</a> · <a href="https://github.com/eltonaguiar/antigravity_review_Nov192026">Repository →</a></p>
<footer>Generated from <code>docs/state.json</code> by <code>tools/build_state.py</code>. The 2-hour job updates the JSON, rebuilds this page, commits, and verifies the Pages deployment.</footer>
</div></body></html>"""
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print("wrote", OUT, len(page), "bytes")


if __name__ == "__main__":
    main()
