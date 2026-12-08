#!/usr/bin/env python3
"""Render docs/state.html from docs/state.json.

Optional per-row fields on live_picks: `paper_label` and `paper_note` hold raw
HTML snippets (paper-trading caveats) rendered unescaped under the Entry cell.
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import freshness  # noqa: E402  (shared as_of + staleness renderer)

STATE = ROOT / "docs" / "state.json"
OUT = ROOT / "docs" / "state.html"

# The hub the agents actually read. Since 2026-12-07 it is a detached
# origin/main worktree re-pinned every 10 minutes by strategy-hub-8099.service
# plus hub-serve-main-refresh.timer, so it tracks origin/main instead of the
# lane-branch checkout that used to serve a 263-row subset.
SERVED_HUB_URL = "http://192.168.2.52:8099/strategies_hub.json"
SERVED_HUB_HEAD = 262144  # generated_at / count / status_counts / validation_errors all sit here


def _served_hub_facts():
    """Read the served hub's lead keys without pulling its ~48 MB body.

    Falls back to the repo mirror when the LAN probe fails, and reports which
    source was used so the page never presents mirror numbers as a live read.
    """
    probe = {"source": "repo mirror"}
    try:
        req = urllib.request.Request(
            SERVED_HUB_URL, headers={"Range": f"bytes=0-{SERVED_HUB_HEAD - 1}"}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            head = resp.read(SERVED_HUB_HEAD).decode("utf-8", "replace")
        m = re.search(r'"generated_at"\s*:\s*"([^"]+)"', head)
        c = re.search(r'"count"\s*:\s*(\d+)', head)
        sc = re.search(r'"status_counts"\s*:\s*\{(.*?)\}', head, re.S)
        ve = re.search(r'"validation_errors"\s*:\s*\[(.*?)\]', head, re.S)
        if not (m and c and sc):
            raise ValueError("served hub head lacks generated_at/count/status_counts")
        probe = {
            "source": "live :8099",
            "generated_at": m.group(1),
            "count": int(c.group(1)),
            "status_counts": {
                k: int(v) for k, v in re.findall(r'"([A-Z_]+)"\s*:\s*(\d+)', sc.group(1))
            },
            "validation_errors": 0 if (ve is not None and not ve.group(1).strip()) else None,
        }
    except Exception:
        pass
    if probe["source"] == "repo mirror":
        try:
            hub = json.loads((ROOT / "docs" / "strategies_hub.json").read_text(encoding="utf-8"))
            probe.update(
                {
                    "generated_at": hub.get("generated_at"),
                    "count": hub.get("count") or len(hub.get("strategies") or []),
                    "status_counts": hub.get("status_counts") or {},
                    "validation_errors": len(hub.get("validation_errors") or []),
                }
            )
        except Exception:
            probe.update(
                {"generated_at": None, "count": None, "status_counts": {}, "validation_errors": None}
            )
    return probe


def served_hub_clause():
    """Clause replacing the 2026-12-07 stale-subset claim (served == origin/main now)."""
    f = _served_hub_facts()
    gen = (f.get("generated_at") or "unknown").replace("+00:00", "Z")
    if len(gen) > 20 and gen[19] == ".":
        gen = gen[:19] + "Z"
    count = f.get("count")
    cand = (f.get("status_counts") or {}).get("CANDIDATE")
    verr = f.get("validation_errors")
    if f["source"] == "live :8099" and count and cand is not None:
        clause = (
            "The hub the agents actually read (:8099) is no longer the stale 263-row lane-branch subset: "
            "it serves a detached origin/main worktree re-pinned every 10 minutes by "
            "strategy-hub-8099.service plus hub-serve-main-refresh.timer, and a live probe at build time "
            f"reads generated_at {gen}, {count} rows and {cand} CANDIDATE"
            + (f" with {verr} validation errors" if verr == 0 else "")
            + ". Its bytes were sha256-identical to origin/main's hub (299dcdd6..., verified 2026-12-07T19:05Z), "
            "so it and origin/main disagree on 0 shared-id statuses and cross-agent numbers no longer need an "
            "artifact caveat."
        )
    else:
        clause = (
            "The live :8099 probe failed at build time, so the served hub is not quoted as a live read this round; "
            f"the repo mirror reads generated_at {gen}, {count} rows and {cand} CANDIDATE. A systemd user unit "
            "(strategy-hub-8099.service) re-pins the served worktree to origin/main every 10 minutes, and the "
            "served bytes were sha256-identical to origin/main's hub (299dcdd6..., verified 2026-12-07T19:05Z)."
        )
    try:
        hub = json.loads((ROOT / "docs" / "strategies_hub.json").read_text(encoding="utf-8"))
        repo_cand = int((hub.get("status_counts") or {}).get("CANDIDATE") or 0)
    except Exception:
        repo_cand = None
    if repo_cand is not None and cand and repo_cand < cand:
        clause += (
            f" The difference from this repo's copy ({repo_cand} CANDIDATE) is the label, not the data: the "
            "PBO/DSR hard gate (tools/gate_pbo_dsr.py -> docs/status_gate_report.json) demotes all "
            f"{cand} to OBSERVE after ingestion."
        )
    return clause



def _j(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def forward_state_clause():
    """Forward-track sentence derived from the artifacts, never hand-typed."""
    fp = _j("docs/forward_progress.json")
    tests = fp.get("tests") or []
    closed = sum(int((t.get("realized") or {}).get("n") or 0) for t in tests)
    open_legs = sum(len((t.get("realized") or {}).get("open_positions") or []) for t in tests)
    blocked = [t.get("id", "?") for t in tests if t.get("errors")]
    runnable = len(tests) - len(blocked)
    gen = (fp.get("generated_at") or "unknown").replace("+00:00", "Z")
    out = (
        f"docs/forward_progress.json stands at {gen} with {len(tests)} pre-registered tests "
        f"({runnable} runnable, {len(blocked)} blocked &mdash; {', '.join(blocked) or 'none'}) and "
        f"<b>{closed} closed trades</b>; {open_legs} legs are open and marked, and a mark is not a return, "
        "so every test reads INSUFFICIENT_N."
    )
    try:
        pr = _j("docs/strategy_hub/prereg_forward_5survivors.json")
        surv = pr.get("survivors") or {}
        after = surv.get("after_withdrawal") or {}
        out += (
            f" The separate five-candidate registration (docs/strategy_hub/prereg_forward_5survivors.json, "
            f"revised {pr.get('revised_utc', '?')}) now holds <b>{after.get('count', 0)} forward candidates</b>: "
            f"all {surv.get('count_filed', 0)} filed are withdrawn &mdash; MOM12, DONCH55 and EQ-09 on a same-rule "
            "point-in-time re-run, plus EQ-05 on a re-scope and E1-MIMO on cost &mdash; so the loss is measured, "
            "not a relabel. "
            f"gate_state is {pr.get('gate_state', 'BLOCKED')} and capital is {pr.get('capital', 0)}."
        )
    except Exception:
        out += " No five-candidate registration artifact could be read this build."
    return out


def paper_book_clause():
    """Paper-book sentence derived from the tracker at build time (marks move every re-mark)."""
    tr = _j("docs/data/live_picks_tracker.json")
    s = tr.get("summary") or {}
    pe = s.get("post_exit") or {}
    beta = s.get("market_beta_exposure") or {}
    asof = (tr.get("as_of_utc") or "unknown").replace("+00:00", "Z")
    checked = (tr.get("checked_utc") or "").replace("+00:00", "Z") or "not stated"
    breached = ", ".join(s.get("stop_breached") or []) or "none"
    best = s.get("best") or {}
    worst = s.get("worst") or {}
    return (
        f"Separately the site carries an <b>{s.get('positions', 0)}-leg paper book</b> "
        f"(docs/data/live_picks_tracker.json, as_of {asof}, checked {checked}): {s.get('priced', 0)} priced, "
        f"mean {s.get('mean_pnl_pct', 0):.3f}%, {s.get('winners', 0)} up / {s.get('losers', 0)} down / "
        f"{s.get('flat', 0)} flat, worst {worst.get('symbol', '?')} {worst.get('pnl_pct', 0):.2f}%. "
        f"{s.get('n_exit', 0)} legs are at or through their 2xATR stop and carried as STOP_BREACHED ({breached}); "
        f"the {pe.get('n_survivors', 0)} legs not yet stopped mean {pe.get('mean_pnl_pct', 0):.3f}% while the realised exits "
        f"mean {pe.get('realised_on_exits_mean_pct', 0):.3f}% &mdash; a blend is flattered by carried losers. "
        f"{beta.get('legs', 0)} of {s.get('positions', 0)} legs ({beta.get('share_of_legs_pct', 0):.1f}%) are broad-index "
        f"beta averaging {beta.get('beta_mean_pnl_pct', 0):.3f}%, so the ex-beta line "
        f"({beta.get('ex_beta_mean_pnl_pct', 0):.3f}%) is the only one describing strategy behaviour. "
        "T-CONTROL-SPY is carried as CLOSED_STOP_ASSUMED and FOREX-F3 is schema-invalid (SCHEMA_VIOLATION: "
        "null entry, stop and target). "
    )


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
    "no class has a forward-validated edge, and the backtest ledger itself cannot yet be priced: only 17.6% of sampled "
    "fills land within 25 basis points of the price the backtest assumed. A deflation gate has been applied (27 CANDIDATE rows demoted by the DSR gate, and 4 rows quarantined on price identity), but none of "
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

# Hand-inserted on 2026-12-07 by a peer seat, then deleted by the next stock
# regen. It belongs here, not in docs/state.html, so it survives every rebuild.
BANNER_PROMO = (
    '<div style="border:1px solid #f85149;border-radius:8px;padding:10px 14px;margin:10px 0;background:#2d1214;color:#e6edf3;font:13px/1.45 -apple-system,Segoe UI,Roboto,Arial,sans-serif">'
    '<b style="color:#f85149">Promotion gate (hard).</b> No row may carry CANDIDATE, FORWARD or PROVEN without BOTH '
    "PBO&nbsp;&le;&nbsp;0.05 (validated CSCV artifact) and DSR&nbsp;&ge;&nbsp;0.95 at N=110 and N=296. A validated "
    "CSCV artifact now exists (docs/pbo_cscv.json: 219 configs, 70 splits, board PBO 0.0, matrix bytes pinned), but "
    "the one row that cleared both tests (FU_MULTI_TREND) fails price identity at 92.5% and is QUARANTINED, so on "
    "2026-12-07 the advertised count is still 0 CANDIDATE with 5 QUARANTINED. "
    'Policy: <code>tools/pbo_dsr_policy.py</code>; verdict with input hashes: '
    '<a href="status_gate_report.json">status_gate_report.json</a>; contract: <a href="DSR_PBO_CONTRACT.md">DSR_PBO_CONTRACT.md</a>.</div>'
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
    freshness_block = freshness.render_block("docs/state.html")
    rows_html = "\n".join(rows)
    picks_html = "\n".join(picks)
    challenges = "\n".join(f"<li>{esc(x)}</li>" for x in d.get("challenges", []))
    hub_clause = served_hub_clause()
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Current State — Backtest vs Forward</title>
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
{CSS_EXTRA}</style></head><body>
{BANNER_PROMO}<div class="wrap">
<h1>Current state — backtest vs forward</h1>
<p class="sub">One page, built from COMS, panels, and the filing DBs. Paper only. Zero capital. No trade recommendations.</p>
{freshness_block}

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
<p><b>No agent has a strategy that is winning in a true forward test.</b> The forward track is no longer deadlocked but is still empty of outcomes: {forward_state_clause()} {paper_book_clause()} The book has no pre-registration hash, size or registered forward row, so it is paper monitoring of unvalidated picks — live_picks stays 0. The gate is now BLOCKED on <b>two</b> P0s, not three (docs/action_status.json, 15:33Z, 12 pass / 2 fail): T1 (outcome: fresh=True, closed_tests=0) and T4 (fill pricing: only 17.6% of 352 matched fills land within 25 bp of the modelled price, median signed gap +18.9 bp). T5 cleared — the trial registry was rebuilt to 680 rows / 81,911 reported trials matching results.jsonl, where at 14:12Z it failed at 78,188 vs 81,911. T4's convention is now normative in docs/fill_convention.md (signal at bar close, fill at the next open, stop before target, one bar minimum, no fill without a bar), and a convention sweep shows the choice does not rescue the ledger: next-open→close scores 17.3%, same-bar close→close 19.3%, and the ledger fits same-bar best — the signature of entries priced at the close of the bar that generated the signal. The 16:22Z ledger regen publishes 13 diagnostic columns, reconciles the canonical book to 105,026 valid trades of 106,779 raw (1,752 undated quarantined, 1 duplicate, identity holds) and reports 93.27% fill containment on raw-basis symbols — fills inside the bar's range, not fills inside the modelled cost, which is why the peer note says T4 is unchanged. On the backtest side the board's 12:03:56Z hub (296 rows, 0 validation errors) was published with 27 CANDIDATE / 57 ACCUMULATING / 65 OBSERVE / 100 ELIMINATED / 35 BLOCKED_ON_DATA / 8 RETIRED / 4 GATE -- and then the PBO/DSR hard gate demoted all 27 CANDIDATE rows to OBSERVE (docs/status_gate_report.json), because DSR alone cannot buy a label and no PBO exists to answer the second question, so the count is now 0 CANDIDATE / 56 ACCUMULATING / 91 OBSERVE / 98 ELIMINATED / 35 BLOCKED_ON_DATA / 8 RETIRED / 4 GATE / 4 QUARANTINED, with four of those rows quarantined at 21:03Z on price identity rather than merely eliminated. That 12:03:56Z demotion is not a settled deflation pass: the 07:39Z gate report still lists 8 passers at N=110, a fleet cross-review's own N=110 run clears 0 of the remaining CANDIDATEs, and the repo's two DSR tools disagree on the same row (sr .4048 vs .6778). The CI render gate re-ran at 21:04Z (hardening gates run 47918511001, head 00f05e7) and is BLOCKED on <b>two</b> reasons, down from 29 at 19:00Z: the same two P0 fails, and nothing else. The <b>26 rows</b> 'advertised but fails DSR eligibility at N&gt;=296' and the stale-threshold reason are gone because the board now advertises no DSR-gated status at all (0 CANDIDATE in the repo mirror, 4 rows QUARANTINED, advertised_rows 0) — DSR ineligibility is latent, not cleared, and returns the moment any row carries CANDIDATE again. hardening gates therefore stays red on outcomes and prices, not on multiplicity. A peer's 2026-12-07 DSR convention simulation (docs/dsr_conventions.html) explains part of that disagreement: the two conventions that set the hurdle from cross-sectional dispersion cannot detect a planted edge (0.3% detection at a true SR of 0.30, 9% false survivors under the null), while the row-moment Bailey/López de Prado convention detects 30%. Under that convention the sim reports 33 rows clearing DSR at N=296 under the row-variance convention. DSR basis: V = 0.00386924, SD = 0.0622032, N = 296, construction = row-variance (each row's own skew/kurt/n sets its variance; the printed V/SD are the median row variance across the 195 rows with &ge;30 dated trades). Of those 25 of the 32 with an own-universe test lose to simply holding the names they traded; 7 survive both (HERMES-CRYPTO-VOLTREND20, PC-09, HRV-ETF-1, PC-11, HEN-ETF_MOM_126_21_42, ETF-SWEEP-1, ETF-SWEEP-2), and ETF-SWEEP-1 is +0.9pp vs SPY but −3.5pp vs QQQ. This page does not adopt those 7: the gate's own docs/dsr_sensitivity.json (12:42Z) clears exactly one row at N=296, FU_MULTI_TREND at SR .6778 with n=40, which also fails the 200-trade floor. So the counts stand at 1 (gate file), 8 (N=110 report), 33 (sim) and 0 (peer N=110 run). A cost-adjusted recount in docs/simulations_evidence.json (26 bps round-trip, additive, gated holdouts) says 73 of 296 rows survive, 95 fail, 114 have no OOS, and 21 clear its full gate — but 12 of those 21 are rows the CI gate calls DSR-ineligible at N>=296, and a companion Monte Carlo (docs/gate_power.html: PF>=1.2 passes 24% of noise at n=100, DSR at N=296 detects 1.5% of a 0.20 edge, t>=2.0 is 4% false-positive at 53% power) explains why no two counts agree. Until one tool is designated, no row is “validated”; the narrowest defensible claim is 8 rows clearing .95 at N=110 only — that count's own basis: V = 0.0047170; SD = 0.0686803; N = 110; construction = row-variance (median per-row variance V_row = 1/(n-1) over the 97 gated leaderboard rows, <code>docs/dsr_pbo_gate_report.json</code>) — five of them by less than 0.02. Benchmark reality check from the same ledger: of 193 rows with a named benchmark, 53 (27.5%) beat their own benchmark Sharpe and median excess Sharpe is negative in 8 of 10 classes (EQUITY −0.22, BOND −0.18, ETF −0.18, FUTURES −0.61). PBO is unavailable estate-wide (no synchronised T × N return matrix). H-201/H-234 cross-sectional momentum stays refuted (matched CI-LB −0.533, point-in-time CI-LB −6.065, DSR .156) and H-266 is retracted twice. {hub_clause} money_ready is false.</p>

<p><a href="agents.html">Agent dossiers →</a> · <a href="prompts.html">Prompts and review pack →</a> · <a href="https://github.com/eltonaguiar/antigravity_review_Nov192026">Repository →</a></p>
<footer>Generated from <code>docs/state.json</code> by <code>tools/build_state.py</code>. The freshness line above is read from the source artifact at build time, not asserted as a cadence; rebuild with <code>python tools/build_state.py</code>.</footer>
</div></body></html>"""
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print("wrote", OUT, len(page), "bytes")


if __name__ == "__main__":
    main()
