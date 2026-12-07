#!/usr/bin/env python3
"""Render docs/state.html from docs/state.json.

Optional per-row fields on live_picks: `paper_label` and `paper_note` hold raw
HTML snippets (paper-trading caveats) rendered unescaped under the Entry cell.
"""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "docs" / "state.json"
OUT = ROOT / "docs" / "state.html"

CSS_EXTRA = """
/* ELI5 box */
.eli5{background:rgba(185,140,255,.10);border:1px solid rgba(185,140,255,.35);border-radius:10px;padding:12px 16px;margin:16px 0;font-size:.95rem;line-height:1.5}

/* Evidence banner */
.evidence-banner{display:flex;align-items:center;gap:10px;padding:10px 14px;margin:12px 0;border-radius:10px;font-weight:600;font-size:.9rem}
.evidence-banner.backtest{background:rgba(248,81,73,.12);border:1px solid rgba(248,81,73,.35);color:#ff9c9c}
.evidence-banner.paper{background:rgba(240,180,41,.12);border:1px solid rgba(240,180,41,.35);color:#f0b429}
.evidence-banner .badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:.68rem;font-weight:700;letter-spacing:.05em;background:rgba(240,180,41,.2);color:#f0b429}
.evidence-banner.backtest .badge{background:rgba(248,81,73,.2);color:#ff9c9c}

/* Paper entry label */
.paper-label{font-size:.75rem;color:#f0b429;background:rgba(240,180,41,.08);border:1px solid rgba(240,180,41,.2);border-radius:6px;padding:4px 8px;display:inline-block;margin-top:4px}
.paper-note{font-size:.8rem;color:var(--dim);margin-top:8px;padding:8px 12px;background:rgba(240,180,41,.08);border:1px solid rgba(240,180,41,.2);border-radius:6px}
"""

ELI5 = (
    '<div class="eli5"><b>ELI5:</b> This is the dashboard for the whole "estate" — five AI agents '
    "(Antigravity, Kilo, Zoo, Copilot, Buffy) that each try to find trading edges. For each asset class "
    "(Stocks, Crypto, FX, Bonds, ETFs, Futures, Commodities, Mutual Funds), we show: the best backtest "
    "candidate, what forward tests say, and whether any agent has a live pick. <b>Spoiler:</b> right now "
    "no class has a forward-validated edge. A deflation gate has been applied (43 rows demoted to OBSERVE), but none of "
    "the survivors has a forward record, so every class still reads \"NO EDGE\" or \"VEHICLE ONLY\" — the only things we'd actually hold are "
    "boring "
    'index funds and T-bills. The "Live picks" table at the bottom shows paper-trading experiments the '
    "agents are running, not real trades.</div>"
)

BANNER_BACKTEST = (
    '<div class="evidence-banner backtest"><span class="badge">BACKTEST-ONLY</span> This page aggregates '
    'backtest results and forward-test status from agent panels. The "Live picks" section below contains '
    "<b>paper-trading entries only</b> — no live capital authorized. See paper-trading banner in that section.</div>"
)

BANNER_PAPER = (
    '<div class="evidence-banner paper"><span class="badge">PAPER-TRADING</span> The table below shows '
    "paper-trading experiments from agent panels — <b>no live capital authorized</b>. All entries are "
    "simulated or paper-tracked; entry timestamps and exit criteria are noted where available in source data.</div>"
)


def esc(v):
    return html.escape(str(v if v is not None else ""), quote=False)


def main():
    d = json.loads(STATE.read_text(encoding="utf-8"))
    s = d.get("summary", {})
    rows = []
    vclass = {"NO EDGE": "no", "VEHICLE ONLY": "veh", "BENCHMARK": "veh"}
    for c in d.get("classes", []):
        ver = c.get("verdict") or ""
        cls = vclass.get(ver, "cand" if "CANDIDATE" in ver else "")
        vtd = f'<td class="{cls}">{esc(ver)}</td>' if cls else f"<td>{esc(ver)}</td>"
        rows.append(
            "<tr>"
            f"<td><b>{esc(c.get('class'))}</b></td>"
            f"<td>{esc(c.get('best'))}</td>"
            f'<td class="wrap">{esc(c.get("backtest"))}</td>'
            f'<td class="wrap">{esc(c.get("forward"))}</td>'
            f"<td>{esc(c.get('live_pick'))}</td>"
            f'<td class="wrap">{esc(c.get("performance"))}</td>'
            f"{vtd}"
            "</tr>"
        )
    picks = []
    for p in d.get("live_picks", []):
        entry = esc(p.get("entry"))
        if p.get("paper_label"):
            entry += '<div class="paper-label">' + p["paper_label"] + "</div>"
        if p.get("paper_note"):
            entry += '<div class="paper-note">' + p["paper_note"] + "</div>"
        picks.append(
            "<tr>"
            f"<td><b>{esc(p.get('agent'))}</b></td>"
            f"<td>{esc(p.get('class'))}</td>"
            f"<td>{esc(p.get('pick'))}</td>"
            f"<td>{esc(p.get('status'))}</td>"
            f"<td>{entry}</td>"
            f"<td>{esc(p.get('performance'))}</td>"
            f"<td>{esc(p.get('benchmark'))}</td>"
            f'<td class="wrap">{esc(p.get("note"))}</td>'
            "</tr>"
        )
    rows_html = "\n".join(rows)
    picks_html = "\n".join(picks)
    challenges = "\n".join(f"<li>{esc(x)}</li>" for x in d.get("challenges", []))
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
{CSS_EXTRA}</style></head><body><div class="wrap">
<h1>Current state — backtest vs forward</h1>
<p class="sub">One page, refreshed every 2 hours from COMS, panels, and the filing DBs. Paper only. Zero capital. No trade recommendations.</p>

<!-- ELI5 Explainer -->
{ELI5}

<!-- Evidence-type banner -->
{BANNER_BACKTEST}

<div class="badges">
<span class="badge"><b>Agents:</b> {esc(s.get('agents'))}</span>
<span class="badge"><b>Backtest candidates:</b> {esc(s.get('backtest_candidates'))}</span>
<span class="badge"><b>Forward validated (paper-monitored only):</b> {esc(s.get('forward_validated'))}</span>
<span class="badge"><b>Live capital:</b> ${esc(s.get('live_capital'))}</span>
<span class="badge"><b>Live picks:</b> {esc(s.get('live_picks'))}</span>
<span class="badge"><b>Updated:</b> {esc(d.get('generated_at'))}</span>
</div>

<h2>Per asset class</h2>
<table><thead><tr><th>Class</th><th>Best backtest candidate</th><th class="wrap">Backtest summary</th><th class="wrap">Forward status</th><th>Live pick</th><th>Perf</th><th>Verdict</th></tr></thead><tbody>
{rows_html}
</tbody></table>

<h2>Live picks and paper clocks</h2>

<!-- Evidence banner for paper trading section -->
{BANNER_PAPER}

<table><thead><tr><th>Agent</th><th>Class</th><th>Pick</th><th>Status</th><th>Entry</th><th>Performance</th><th>Benchmark</th><th>Note</th></tr></thead><tbody>
{picks_html}
</tbody></table>

<h2>What counts as a live pick</h2>
<ul>
{challenges}
</ul>

<h2>Current answer</h2>
<p><b>No agent has a strategy that is winning in a true forward test.</b> The forward track moved off its deadlock at 14:09Z — tools/prereg_forward_audit.py now audits the registry mirror this repo carries, 7 of 8 runner-schema tests are runnable (1 blocked), and docs/forward_progress.json regenerated for the first time since 2026-12-06 — but it holds 0 closed trades: 13 FX legs are open and marked, and a mark is not a return. The gate is BLOCKED on three P0s (docs/action_status.json, 14:12Z, 11 pass / 3 fail): T1 (0 closed tests), T4 (fill convention now documented, but only 17.6% of 352 priced fills land inside the modelled cost, median 18.9 bp) and a new T5 (the trial registry reports 78,188 trials while results.jsonl sums to 81,911). docs/gate_stamp.json still prints the previous 12 pass / 2 fail at 13:20Z and is older than the T5 read; the CI render gate regenerates it at 14:33Z as BLOCKED (28 reasons) but does not commit it. On the backtest side the board's 12:03:56Z regen moved 43 rows to OBSERVE (31 CANDIDATE, 12 ACCUMULATING) on a “does not survive the 237 variants” note, leaving 27 CANDIDATE / 57 ACCUMULATING / 65 OBSERVE / 100 ELIMINATED / 35 BLOCKED_ON_DATA / 8 RETIRED / 4 GATE. That demotion is not a settled deflation pass: the 07:39Z gate report still lists 8 passers at N=110 (HEN-TAC-EQ-MOM12 .9957, DONCH55 .9927, RSI2 .9892, KYT-01/02/03, HEN-TAC-CRY-BBBREAK — the same 246 trades as KYT-03 — and RANGEBRK .9606), a fleet cross-review finds none of the remaining CANDIDATEs clearing .95 in its own N=110 run, and the repo's two DSR tools disagree on the same row (sr .4048 vs .6778). The repo's own render-time gate is stricter still: tools/gate_render.py --stamp (CI run 47843266682, 14:33Z) prints BLOCKED with 29 rows 'advertised but fails DSR eligibility at N>=296' — including every KYT and HEN-TAC row the N=110 report calls a passer — which is why the hardening-gates workflow stays red. Until one tool is designated, no row is “validated”; the narrowest defensible claim is 8 rows clearing .95 at N=110 only, five of them by less than 0.02. PBO is unavailable estate-wide (no synchronised T × N return matrix). H-201/H-234 cross-sectional momentum stays refuted (matched CI-LB −0.533, point-in-time CI-LB −6.065, DSR .156) and H-266 is retracted twice. The hub the agents actually read (:8099, 14:15Z) is a 263-row / 85,048-trade subset of the repo's 296 / 106,779, disagrees on 69 shared statuses and still advertises 36 repo-demoted rows as CANDIDATE (5 of them ELIMINATED), so every cross-agent number needs its artifact named. money_ready is false.</p>

<p><a href="agents.html">Agent dossiers →</a> · <a href="prompts.html">Prompts and review pack →</a> · <a href="https://github.com/eltonaguiar/antigravity_review_Nov192026">Repository →</a></p>
<footer>Generated from <code>docs/state.json</code> by <code>tools/build_state.py</code>. The 2-hour job updates the JSON, rebuilds this page, commits, and verifies the Pages deployment.</footer>
</div></body></html>"""
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print("wrote", OUT, len(page), "bytes")


if __name__ == "__main__":
    main()
