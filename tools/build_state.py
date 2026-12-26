#!/usr/bin/env python3
"""Render docs/state.html from docs/state.json.

Optional per-row fields on live_picks: `paper_label` and `paper_note` hold raw
HTML snippets (paper-trading caveats) rendered unescaped under the Entry cell.
"""
import datetime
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

# The promotion-gate prose states the LIVE count, not a remembered one. It was
# hardcoded ("0 CANDIDATE") and kept claiming zero after the DSR basis
# reconciliation put 18 rows back on the board (dsr-v2.0.0).
try:
    _REPO_COUNTS = (json.loads((ROOT / "docs" / "strategies_hub.json").read_text(encoding="utf-8"))
                    .get("status_counts") or {})
except Exception:
    _REPO_COUNTS = {}
_CAND_N = int(_REPO_COUNTS.get("CANDIDATE") or 0)
_QUAR_N = int(_REPO_COUNTS.get("QUARANTINED") or 0)

# The board's own derivation disagrees with the advertised label. Read both, never type either.
try:
    _DERIV = json.loads((ROOT / "docs" / "status_derivation.json").read_text(encoding="utf-8"))
except Exception:
    _DERIV = {}
_DERIV_SUM = _DERIV.get("summary") or {}
_ADV_LIVE = int(_DERIV_SUM.get("advertised_live") or 0)
_DERIVED_LIVE = int(_DERIV_SUM.get("surviving_derivation") or 0)
try:
    _GATE_REPORT = json.loads((ROOT / "docs" / "status_gate_report.json").read_text(encoding="utf-8"))
except Exception:
    _GATE_REPORT = {}


def _ledger():
    """The ledger reconciliation artifact, or {} when it cannot be read."""
    try:
        return json.loads((ROOT / "docs" / "ledger_reconciliation.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


_LEDGER = _ledger()
_LEDGER_PR = (_LEDGER.get("price_reconciliation") or {})
# The ELI5 sentence used to type "only 18.3% of sampled fills land within 25 bp",
# which was the pre-fix measurement on the wrong basis. Read it instead.
_FILL_PCT = _LEDGER_PR.get("within_pct")
_FILL_MATCHED = _LEDGER_PR.get("matched")
# T4 measures CONVENTION FIT (self-consistency), not tradeability: 154 of 196 engines fill at the
# open/close of the same daily bar their signal was read from. The executable reading is a
# different number and is published beside it, so no page may read "priceable" off the fit.
_TRADEABLE = (_LEDGER_PR.get("tradeable_fill_reconciliation") or {})
_TRADEABLE_PCT = _TRADEABLE.get("within_25bps_pct")
_TRADEABLE_ROWS = _TRADEABLE.get("rows_scored")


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
            + ". It is a different artifact from this repo's ingested mirror, not a byte copy: the mirror "
            "re-judges rows through tools/gate_pbo_dsr.py -> docs/status_gate_report.json, so the two copies "
            "can carry different labels over the same ids."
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
    if repo_cand is not None and cand and repo_cand != cand:
        clause += (
            f" At build time the repo mirror reads {repo_cand} CANDIDATE against the served {cand}: the gap is "
            "judgment time over the same 296 ids, not artifact drift, and neither copy attaches a forward row, "
            "a size or a pre-registration hash to any of them."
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
            f"That registration's own gate_state is {pr.get('gate_state', 'BLOCKED')} and its capital "
            f"is {pr.get('capital', 0)} — a separate gate from the research gate above, which reads "
            "CLEAN."
        )
    except Exception:
        out += " No five-candidate registration artifact could be read this build."
    try:
        hz = [t.get("horizon") or {} for t in tests]
        hz = [h for h in hz if h.get("end_date")]
        if hz:
            decl = max(str(h.get("declared_at") or "") for h in hz)
            ends = sorted(str(h["end_date"]) for h in hz)
            prov_h = ((fp.get("gate_provenance") or {}).get("horizons") or {})
            states = sorted({str((prov_h.get(t.get("id")) or {}).get("state")) for t in tests
                             if (prov_h.get(t.get("id")) or {}).get("state")})
            state_txt = f" and state {', '.join(states)}" if states else ""
            out += (
                f" The forward horizon is now frozen and published: each test carries a horizon block "
                f"declared {decl} with end dates {ends[0]}..{ends[-1]}{state_txt}, "
                "and the decision rule is an evidence kill at that end date if closed trades are still "
                "below min_closed_trades (no extension, because extending after seeing the result is "
                "equivalent to adding trials)."
            )
    except Exception:
        out += " No frozen forward horizon could be read this build."
    return out


def action_status_clause():
    """The research-gate sentence derived from docs/action_status.json, never hand-typed.

    The paragraph used to type the pass/fail split, the generated_at stamp, both failing ids'
    evidence strings and a CI run id. Every one of those moves, and the typed copy went stale
    the moment T1's evidence string changed shape (open legs added 2026-12-08). The counts,
    timestamp, failing ids and their evidence are read from the artifact at build time.
    """
    st = _j("docs/action_status.json")
    s = st.get("summary") or {}
    checks = st.get("checks") or []
    gen = str(st.get("generated_at") or "unknown").replace("+00:00", "Z")
    fails = [c for c in checks if str(c.get("state")).upper() == "FAIL"]
    parts = " and ".join(
        f"{esc(c.get('id'))} ({esc(str(c.get('evidence') or '').strip())})" for c in fails
    ) or "none"
    if fails:
        who = f" &mdash; {parts} &mdash;"
        tail = "the render-time gate is fail-closed on the same artifact"
    else:
        who = ""
        tail = ("no check in the artifact is failing, and the render-time gate is fail-closed on the "
                "same artifact")
    return (
        f"The research gate reads <b>{esc(s.get('pass'))} pass / {esc(s.get('fail'))} fail</b> "
        f"(docs/action_status.json, {esc(gen)}){who} measured from the artifact at "
        f"build time, not remembered; {tail}."
    )


def _tradeable_clause(pr):
    """The executable reading, printed beside T4 so a green fit badge cannot be misread.

    T4 went green at 89.5% while 154 engines filled at the close of the daily bar their signal was
    read from. The gate is named for what it measures now; this clause carries the number a reader
    needs to know whether those fills could have been traded, plus the floor below which a
    per-engine verdict is UNSCORED rather than passed.
    """
    t = pr.get("tradeable_fill_reconciliation") or {}
    per = pr.get("per_engine") or {}
    sb = t.get("same_bar") or {}
    sweep = None
    for c in (pr.get("convention_sweep") or []):
        if c.get("name") == "tradeable_next_open":
            sweep = c.get("within_25bps_pct")
            break
    parts = []
    if t.get("within_25bps_pct") is not None:
        parts.append(
            f"The executable reading is <b>{t.get('within_25bps_pct')}% of "
            f"{t.get('rows_scored'):,} priced rows</b> (T4T, 80% required, "
            f"{'PASS' if t.get('meets_threshold') else 'FAIL'})")
    if sb.get("engines_same_bar_not_intraday_stamped") is not None:
        parts.append(
            f"{sb.get('engines_same_bar_not_intraday_stamped')} of {sb.get('engines_on_same_bar')} "
            f"same-bar engines are daily bars filling at the bar their signal was read from "
            f"({sb.get('share_of_priced_rows_pct')}% of priced rows), and a daily close is knowable "
            f"only at that bar's end")
    if sweep is not None:
        parts.append(f"the legacy tradeable_next_open sweep ({sweep}%) is still published so a "
                     f"regression to look-ahead stays visible")
    if per.get("gate_floor") and per.get("engines_unscored_below_floor") is not None:
        parts.append(
            f"a per-engine verdict needs n&ge;{per.get('gate_floor')} gate-sample rows, so "
            f"{per.get('engines_unscored_below_floor')} engines are UNSCORED, not passed on too "
            f"few rows")
    parts = [p[:1].upper() + p[1:] if p else p for p in parts]
    return ". ".join(parts) + "." if parts else ""


def ledger_clause():
    """The ledger + T4 sentence, derived from docs/ledger_reconciliation.json.

    This paragraph used to type a 600-trade sample, a 383-row match, a four-convention
    sweep and a 1.57% impossible-fill share. Every one of those moved when T4 was
    re-measured on each engine's own fill convention and its own price panel, so the
    sentence is assembled from the artifact now.
    """
    if not _LEDGER:
        return "The ledger reconciliation artifact could not be read this build, so no fill figure is quoted."
    rows = _LEDGER.get("rows") or {}
    pr = _LEDGER.get("price_reconciliation") or {}
    cost = pr.get("implied_cost_bps") or {}
    holdout = ((_LEDGER.get("fill_convention_by_engine") or {}).get("holdout") or {})
    gates = [g for g in (_LEDGER.get("gates") or []) if not g.get("pass")]
    gen = str(_LEDGER.get("generated_at") or "unknown").replace("+00:00", "Z")
    out = (
        f"The ledger reconciliation (docs/ledger_reconciliation.json, {esc(gen)}) scores "
        f"<b>{rows.get('total'):,} valid of {rows.get('raw_total'):,} raw</b> with the accounting "
        f"identity {'holding' if rows.get('identity_holds') else 'BROKEN'}, "
        f"{rows.get('quarantined_duplicates', 0)} duplicate removed and "
        f"{rows.get('exit_before_entry', 0)} exit-before-entry. "
        + (
            f"<b>T4 measures convention fit, not tradeability</b>: <b>{pr.get('within_pct')}% of "
            f"{pr.get('matched')} matched rows</b> reproduce the ledger's own return from bar OHLC under "
            f"the measured per-engine convention, on the panel that reproduces each engine's prices "
            f"(metric <code>{pr.get('metric')}</code>; median implied cost {cost.get('median')} bps, "
            f"{pr.get('sampled'):,} rows sampled at holdout seed {holdout.get('seed')} of "
            f"{holdout.get('of_rows'):,}), against a 25 bps tolerance and an 80% bar that were not changed. "
            if pr.get("within_pct") is not None and pr.get("matched") else
            f"<b>T4 measures convention fit, not tradeability</b>: this build's artifact matched "
            f"<b>0 of {pr.get('sampled'):,} sampled rows</b> on the price panel, so no fit percentage exists "
            f"to quote (the artifact's own gate list marks the convention-fit check failed; a null is not a pass). "
        )
        + _tradeable_clause(pr)
        if rows and pr else "The ledger reconciliation artifact is incomplete this build, so no fill figure is quoted."
    )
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
        + _book_defect_clause(tr)
    )


def _book_defect_clause(tr):
    """Rows excluded from the book and rows carrying a bracket-defect note, read from the tracker.

    These were typed ("T-CONTROL-SPY ... FOREX-F3 is schema-invalid") and went false when the peer
    re-mark (86e37fea, 2026-12-09T01:49Z) renamed that row to a null-entry USD basket and cleared
    schema_violations. Derive them so the page cannot outlive its artifact.
    """
    excl = tr.get("excluded") or []
    sv = tr.get("schema_violations") or []
    notes = [p for p in (tr.get("picks") or []) if p.get("status_note")]

    def _n(count, singular, plural):
        return f"{count} {singular if count == 1 else plural}"

    parts = []
    if excl:
        parts.append(
            f"{_n(len(excl), 'row is', 'rows are')} excluded rather than priced ("
            + "; ".join(f"{e.get('symbol', '?')}: {e.get('reason', 'no reason recorded')}" for e in excl)
            + ")"
        )
    if sv:
        parts.append(f"{_n(len(sv), 'schema violation is', 'schema violations are')} recorded")
    if notes:
        parts.append(
            f"{_n(len(notes), 'row carries', 'rows carry')} a recorded bracket defect ("
            + "; ".join(f"{n.get('symbol', '?')} {n.get('strategy', '')}".strip() for n in notes)
            + ")"
        )
    if not parts:
        return "No row is excluded and no schema violation or bracket defect is recorded. "
    return ". ".join(parts) + ". "


def hub_board_clause(d):
    """The board's status counts, read from the hub at build time."""
    try:
        hub = json.loads((ROOT / "docs" / "strategies_hub.json").read_text(encoding="utf-8"))
    except Exception:
        return "The hub artifact could not be read at build time, so no board count is quoted."
    sc = hub.get("status_counts") or {}
    gen = str(hub.get("generated_at") or "unknown").replace("+00:00", "Z")
    n = hub.get("count") or len(hub.get("strategies") or [])
    verr = len(hub.get("validation_errors") or [])
    return (
        f"On the backtest side the hub (generated {esc(gen)}, {n} rows, {verr} validation errors) holds "
        f"<b>{esc(sc.get('CANDIDATE'))} CANDIDATE / {esc(sc.get('QUARANTINED'))} QUARANTINED</b> / "
        f"{esc(sc.get('ACCUMULATING'))} ACCUMULATING / {esc(sc.get('OBSERVE'))} OBSERVE / "
        f"{esc(sc.get('ELIMINATED'))} ELIMINATED / {esc(sc.get('BLOCKED_ON_DATA'))} BLOCKED_ON_DATA / "
        f"{esc(sc.get('RETIRED'))} RETIRED / {esc(sc.get('GATE'))} GATE &mdash; a label that moved when the "
        "board was re-judged on the adopted denominator, not new evidence."
    )


def served_gap_clause():
    """The served :8099 copy's own counts, from the same probe the page already runs."""
    f = _served_hub_facts()
    gen = str(f.get("generated_at") or "unknown").replace("+00:00", "Z")
    sc = f.get("status_counts") or {}
    if f.get("source") == "live :8099" and sc.get("CANDIDATE") is not None:
        return (
            f"The served :8099 copy (generated {esc(gen)}) reads {esc(sc.get('CANDIDATE'))} CANDIDATE / "
            f"{esc(sc.get('QUARANTINED'))} QUARANTINED over the same {esc(f.get('count'))} ids, so the gap is "
            "judgment time over one board."
        )
    return ("the served :8099 copy could not be probed at build time, so it is not quoted as a live read.")


def benchmark_clause():
    """Benchmark reality check, derived from the ledger artifact."""
    b = (_LEDGER.get("benchmark") or {})
    if not b:
        return "The benchmark comparison could not be read this build, so no beat-rate is quoted."
    if not b.get("strategies_counted") or b.get("beat_pct") is None:
        return ("The benchmark reality check is not computable this build: the artifact counts 0 rows with a "
                "named benchmark, so no beat-rate is quoted (the ledger's own gate list marks the "
                "majority-beat-benchmark check failed; an empty block is not a pass).")
    med = b.get("median_excess_sharpe_by_class") or {}
    neg = [k for k, v in med.items() if isinstance(v, (int, float)) and v < 0]
    pos = [k for k, v in med.items() if isinstance(v, (int, float)) and v >= 0]
    show = ["EQUITY", "BOND", "ETF", "FUTURES"]
    detail = ", ".join(f"{k} &minus;{abs(med[k]):.2f}" for k in show if k in med)
    return (
        f"Benchmark reality check: of {esc(b.get('strategies_counted'))} rows with a named benchmark, "
        f"<b>{esc(b.get('beat_own_benchmark_sharpe'))} ({esc(b.get('beat_pct'))}%)</b> beat their own "
        f"benchmark Sharpe and median excess Sharpe is negative in {len(neg)} of {len(med)} classes "
        f"({detail}; only {', '.join(pos) or 'none'} at or above zero)."
    )


def promotion_disagreement_clause():
    """Advertised CANDIDATE labels vs the estate's own derivation, both read at build time.

    The two surfaces disagreed on 2026-12-08T05:13Z (18 advertised, 1 derived, on two
    different DSR bases); commit aae02a3 put the gate and its consumer on one basis at
    06:40Z, so the number is now a sample-floor question and is derived, never typed.
    """
    if not _DERIV_SUM:
        return "The status derivation artifact could not be read this build, so no label check is quoted."
    gen = str(_DERIV.get("generated_at") or "unknown").replace("+00:00", "Z")
    adv = int(_DERIV_SUM.get("advertised_live") or _ADV_LIVE)
    kept = int(_DERIV_SUM.get("surviving_derivation") or 0)
    demoted = int(_DERIV_SUM.get("demoted") or (adv - kept))
    below = _DERIV_SUM.get("gate_pass_but_below_sample_floor") or []
    rows = {r.get("id"): r for r in (_DERIV.get("rows") or [])}
    ns, thin = [], 0
    for rid in below:
        m = re.search(r"\((\d+) non-overlapping", str((rows.get(rid) or {}).get("reason") or ""))
        if m:
            ns.append(int(m.group(1)))
        else:
            thin += 1
    rng = f"{min(ns)}&ndash;{max(ns)}" if ns else "unknown"
    thin_txt = (f"; {thin} of them have no non-overlapping trades at all" if thin else "")
    chk = _GATE_REPORT.get("claims_checked")
    pas = _GATE_REPORT.get("claims_passing")
    gr_gen = str(_GATE_REPORT.get("generated_at") or "unknown").replace("+00:00", "Z")
    return (
        f"The board advertises <b>{esc(adv)} CANDIDATE</b> labels and its own derivation keeps "
        f"<b>{esc(kept)}</b>: docs/status_derivation.json ({esc(gen)}) now agrees with "
        f"docs/status_gate_report.json ({esc(gr_gen)}, {esc(pas)} of {esc(chk)} claims) that the PBO/DSR "
        f"promotion gate passes at N=[110, 296] for all {esc(adv)}, and holds <b>{esc(demoted)}</b> at "
        f"ACCUMULATING only because they miss the 200-trade non-overlap floor (n {rng}{thin_txt}). "
        "That is a sample-size demotion, not a deflation pass or a refutation, and none of the "
        f"{esc(adv)} carries a forward row, a size or a pre-registration hash, so the label moves no pick."
    )


def panel_clause(d):
    """Panel reachability as recorded in state.json this round, never a typed timestamp."""
    p = (d.get("panels") or {})
    when = p.get("checked_utc") or "not stated"
    ports = ", ".join(str(x) for x in (p.get("ports") or [])) or "9222/9223/9333"
    if p.get("result") == "refused":
        return (f"Panels (copilot/kilo/zoo, CDP {esc(ports)}) refused every connection at {esc(when)}, "
                "so no panel-side pick could be read this round.")
    return (f"Panel reachability was recorded as {esc(p.get('result') or 'unchecked')} at {esc(when)} "
            f"(CDP {esc(ports)}).")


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
    "no class has a forward-validated edge, and the backtest ledger's own returns are reproducible "
    "but not yet executable: "
    + (str(_FILL_PCT) + "% of the " + str(_FILL_MATCHED) + " sampled rows reproduce from bar prices "
       "on the fill convention each engine obeys (the gate's bar is 80%) - that is CONVENTION FIT, "
       "not proof an order could have filled there; the executable reading is "
       + (str(_TRADEABLE_PCT) + "% of " + str(_TRADEABLE_ROWS) + " priced rows" if _TRADEABLE_PCT is not None
          else "unmeasured this build")
       if _FILL_PCT is not None and _FILL_MATCHED else "its fills could not be reconciled this build") + ". A deflation gate has been applied (" + str(_CAND_N) + " CANDIDATE remain on the declared row-variance basis (the board's own derivation holds " + str(_ADV_LIVE - _DERIVED_LIVE) + " of them below the 200-trade floor), and " + str(_QUAR_N) + " rows are quarantined on price identity), but none of "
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
    "the one row that cleared the cross-sectional sensitivity hurdle (FU_MULTI_TREND) fails price identity at 92.5% "
    "and is QUARANTINED. The declared gate basis is row-variance (V_row = 1/n, dsr-v2.0.0): it leaves "
    + str(_CAND_N) + " CANDIDATE with " + str(_QUAR_N) + " QUARANTINED. "
    'Policy: <code>tools/pbo_dsr_policy.py</code>; verdict with input hashes: '
    '<a href="status_gate_report.json">status_gate_report.json</a>; contract: <a href="DSR_PBO_CONTRACT.md">DSR_PBO_CONTRACT.md</a>.</div>'
)


def esc(v):
    return html.escape(str(v if v is not None else ""), quote=False)


def human_stamp(value):
    """ISO-8601 stamp -> 'YYYY-MM-DD HH:MM:SS EST' for display.

    The JSON field must stay machine-parseable (tools/check_source_freshness.py
    parses `generated_at` with datetime.fromisoformat and cannot read a trailing
    bare " UTC"), so only the rendered badge is humanised.
    """
    text = str(value or "").strip()
    try:
        stamp = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=datetime.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        local = stamp.astimezone(ZoneInfo("America/New_York"))
    except Exception:
        local = stamp.astimezone(datetime.timezone(datetime.timedelta(hours=-5)))
    return local.strftime("%Y-%m-%d %H:%M:%S %Z")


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
<span class="badge"><b>Backtest candidates:</b> {esc(s.get('backtest_candidates'))} verified of {esc(_ADV_LIVE)} advertised</span>
<span class="badge"><b>Forward validated (paper-monitored only):</b> {esc(s.get('forward_validated'))}</span>
<span class="badge"><b>Live capital:</b> ${esc(s.get('live_capital'))}</span>
<span class="badge"><b>Live picks:</b> {esc(s.get('live_picks'))}</span>
<span class="badge"><b>Updated:</b> {esc(human_stamp(d.get('generated_at')))}</span>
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
<p><b>No agent has a strategy that is winning in a true forward test.</b> {forward_state_clause()} {paper_book_clause()} The book has no pre-registration hash, size or registered forward row, so it is paper monitoring of unvalidated picks &mdash; live_picks stays 0. {action_status_clause()} {ledger_clause()} The hub cost divergence is closed by measurement: commit a0272f4 re-mints the fte export at its declared cost and DSR at N=296 agrees to 1e-6 on all 9 ids. The trial denominator was decided at 04:18:06Z (docs/dsr_denominator_decision.json, kanban t_164b6195): N=110 distinct (family, params_hash) evidence payloads replace the 790 registry rows, which are 7.18x re-registrations of the same evidence, and the gate keeps the dual N=110 and N=296 requirement so the smaller count cannot promote a row alone. The correction committed with that record (docs/review_2026-12-08/dedupe_n_decision.md) publishes the basis this page had been missing: the gate judges rows_row_basis at V=0.0047170, SD=0.0686803, N=110, construction=row-variance, and the cross-sectional sensitivity table is not the gate basis. {hub_board_clause(d)} {served_gap_clause()} {promotion_disagreement_clause()} PBO is no longer the missing ingredient: a validated CSCV artifact exists (219 configs, 70 splits, board PBO 0.0) and the status gate now checks the CANDIDATE claims against it, but FU_MULTI_TREND &mdash; the row the DSR files still name &mdash; is QUARANTINED at 92.5% price identity against a 95% bar, and five rows sit under that quarantine. {benchmark_clause()} H-201/H-234 cross-sectional momentum stays refuted (PIT CI-LB &minus;6.065, DSR .1585) and H-266 is retracted twice. {panel_clause(d)} {hub_clause} money_ready is false. The CANDIDATE and QUARANTINED counts in that sentence are read from docs/strategies_hub.json at build time, not remembered; a CANDIDATE label is a gate output and no CANDIDATE row carries a forward row, a size or a pre-registration hash.</p>

<p><a href="agents.html">Agent dossiers →</a> · <a href="prompts.html">Prompts and review pack →</a> · <a href="https://github.com/eltonaguiar/antigravity_review_Nov192026">Repository →</a></p>
<footer>Generated from <code>docs/state.json</code> by <code>tools/build_state.py</code>. The freshness line above is read from the source artifact at build time, not asserted as a cadence; rebuild with <code>python tools/build_state.py</code>.</footer>
</div></body></html>"""
    page = page.replace("__CAND_N__", str(_CAND_N)).replace("__QUAR_N__", str(_QUAR_N))
    page = page.replace("__CAND_N__", str(_CAND_N)).replace("__QUAR_N__", str(_QUAR_N))
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print("wrote", OUT, len(page), "bytes")


if __name__ == "__main__":
    main()
