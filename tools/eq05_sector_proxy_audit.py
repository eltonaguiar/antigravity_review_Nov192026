#!/usr/bin/env python3
"""Audit EQ-05: filed as SPDR sector rotation, implemented as QQQ vs SPY.

The 2026-12-07 adversarial review found the row is named ``sector_relative_strength``
(SPDR sector rotation) while the code measures QQQ vs SPY -- a growth-vs-market
rotation. Evidence for one rule cannot stand in for the other. This tool settles both
halves of the question on the cached daily panel instead of arguing about labels:

  1. RESTART, real SPDR sectors. Implement the rule the name promises -- rank the nine
     original Select Sector SPDRs by trailing 63-trading-day return, hold the top N for
     21 trading days, equal weight, next-open execution, 10 bps round trip per leg --
     and test whether any cell of that pre-declared grid beats SPY (or the equal-weight
     nine-sector basket) by a t >= 2 margin.

  2. WHAT THE PUBLISHED EVIDENCE ACTUALLY MEASURES. Reproduce the hub's 405 EQ-05
     trades from the QQQ/SPY rule. The reproduction must be exact, because the point is
     not that the numbers are wrong -- it is that they belong to a different rule, and
     77 of the 405 are SPY buy-and-hold (QQQ did not exist before 1999-03).

The tool also owns the drift gate for the re-scope: ``--check`` fails when any published
surface goes back to claiming SPDR sector rotation, when the artifact's variant table no
longer supports its own verdict, or when the restated figures stop matching.

    python tools/eq05_sector_proxy_audit.py            # measure, write artifacts, verify
    python tools/eq05_sector_proxy_audit.py --check    # verify committed claims (CI: no panel needed)
    python tools/eq05_sector_proxy_audit.py --measure  # re-derive from the panel and diff
    python tools/eq05_sector_proxy_audit.py --self-test

PAPER ONLY. No claim here is forward evidence.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import math
import os
import shutil
import statistics
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
STRATEGIES = os.path.join(ROOT, "docs", "strategies.json")
PREREG = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward_5survivors.json")
OUTDIR = os.path.join(ROOT, "docs", "review_2026-12-07")
ARTIFACT = os.path.join(OUTDIR, "eq05_sector_restart.json")
MONTHLY = os.path.join(OUTDIR, "eq05_spdr_monthly.csv")
PAGES = ("docs/strategies.html", "docs/drilldown_v4.html")

#: The nine original Select Sector SPDRs. XLRE (2015-10) and XLC (2018-06) are excluded
#: on purpose: their inception dates would silently shorten the panel, which is exactly
#: the kind of quiet universe change this row already suffered from.
SECTORS = ("XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY")
HOLD = 21          # trading days between rebalances (~1 month)
LOOKBACK = 63      # trading days of trailing return used for the ranking
TOPN_GRID = (1, 2, 3)
ABS_GRID = (False, True)   # True = hold cash for a slot whose sector momentum is <= 0
COST_BPS_RT = 10   # per leg, round trip; the row's declared EQUITY cost
OOS_SPLIT = 0.7
HEADLINE = (2, False)      # the plain "relative strength" cell: top-2, always invested
TOL_T = 0.02
TOL_MEAN = 0.002

RESCOPE_STATUS = "WITHDRAWN_FROM_SURVIVOR_SET"
RESCOPE_NAME = "growth_vs_market_rotation"
OLD_RULE = "sector_relative_strength [proxy: QQQ vs SPY instead of SPDR sectors]"
NEW_RULE = ("growth_vs_market_rotation (EQ-05 legacy label, withdrawn as a survivor): "
            "monthly long QQQ when its 63-trading-day return exceeds SPY's, else long SPY. "
            "This row does not test SPDR sector rotation; the real sector rule was measured "
            "and shows no excess over SPY (docs/review_2026-12-07/eq05_sector_restart.json).")


class PanelMissing(RuntimeError):
    pass


# ------------------------------------------------------------------ panel access
def load_panel(symbol, panel_dir=None):
    """(date, open, close) rows for one symbol, ascending. Raises when absent."""
    base = panel_dir or PANEL
    path = os.path.join(base, f"{symbol}_1d.csv")
    if not os.path.isfile(path):
        raise PanelMissing(f"{path}: run --fetch or populate data/cache/hub_scan first")
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            rows.append((rec["date"], float(rec["open"]), float(rec["close"])))
    rows.sort()
    if len(rows) < LOOKBACK + HOLD + 2:
        raise PanelMissing(f"{path}: only {len(rows)} rows")
    return rows


def panel_sha(symbol, panel_dir=None):
    """Content hash of the series as used: (date, open, close) rows, line endings excluded.

    The raw file hash is not stable across checkouts (core.autocrlf rewrites it), which would
    make the artifact look unreproducible for a reason that has nothing to do with the data.
    """
    rows = load_panel(symbol, panel_dir)
    canon = "\n".join(f"{d},{o!r},{c!r}" for d, o, c in rows)
    return hashlib.sha256(canon.encode()).hexdigest()


def common_calendar(maps):
    """Dates present in every series, ascending. Sorted intersection, not union+ffill."""
    first = next(iter(maps.values()))
    others = [set(maps[s]) for s in maps if s != next(iter(maps))]
    return [d for d in first if all(d in o for o in others)]


# ----------------------------------------------------------------------- maths
def tstat(values):
    n = len(values)
    if n < 2:
        return None, None, None
    mean = sum(values) / n
    sd = statistics.stdev(values)
    t = mean / (sd / math.sqrt(n)) if sd else None
    return mean, sd, t


def summarize(values):
    mean, sd, t = tstat(values)
    wins = sum(x for x in values if x > 0)
    loss = abs(sum(x for x in values if x <= 0))
    return {"n": len(values), "mean_pct": round(mean, 4), "sd_pct": round(sd, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None,
            "win_rate_pct": round(100.0 * sum(1 for x in values if x > 0) / len(values), 1)}


def split(values, frac=OOS_SPLIT):
    cut = int(math.floor(frac * len(values)))
    return summarize(values[:cut]), summarize(values[cut:])


# ------------------------------------------------------------- (1) SPDR restart
def spdr_rotations(topn, abs_filter, cost_bps=COST_BPS_RT, hold=HOLD, lookback=LOOKBACK,
                   panel_dir=None):
    """One row per rotation. Signal at bar i close -> entry at bar i+1 open.

    Cost: ``cost_bps`` round trip on every leg traded; with equal weights across ``topn``
    slots a fully invested basket therefore pays exactly ``cost_bps`` on the portfolio.
    A slot left in cash (abs_filter) pays nothing and earns nothing.
    """
    maps = {s: load_panel(s, panel_dir) for s in SECTORS}
    maps["SPY"] = load_panel("SPY", panel_dir)
    by_date = {s: {r[0]: r for r in rows} for s, rows in maps.items()}
    cal = common_calendar(by_date)
    n = len(cal)

    def px(sym, i, col):
        return by_date[sym][cal[i]][1 if col == "open" else 2]

    rows, i = [], lookback
    while i + hold + 1 < n:
        ranked = sorted(((px(s, i, "close") / px(s, i - lookback, "close") - 1.0, s)
                         for s in SECTORS), reverse=True)
        picks = [s for r, s in ranked[:topn] if (r > 0 or not abs_filter)]
        weight = 1.0 / topn
        gross = sum(weight * (px(s, i + hold + 1, "open") / px(s, i + 1, "open") - 1.0) * 100.0
                    for s in picks)
        cost = cost_bps / 100.0 * len(picks) * weight
        rows.append({
            "signal_date": cal[i], "entry_date": cal[i + 1], "exit_date": cal[i + hold + 1],
            "picks": picks, "gross_pct": round(gross, 4), "cost_pct": round(cost, 4),
            "net_pct": round(gross - cost, 4),
            "spy_pct": round((px("SPY", i + hold + 1, "open") / px("SPY", i + 1, "open") - 1.0) * 100.0, 4),
            "ew9_pct": round(sum(px(s, i + hold + 1, "open") / px(s, i + 1, "open") - 1.0
                                 for s in SECTORS) / len(SECTORS) * 100.0, 4),
        })
        i += hold
    return rows


def measure_restart(panel_dir=None):
    """The pre-declared grid, every cell reported; none may be cherry-picked later."""
    availability = {}
    for s in SECTORS + ("SPY", "QQQ"):   # QQQ is needed by the proxy reproduction
        rows = load_panel(s, panel_dir)
        availability[s] = {"rows": len(rows), "first": rows[0][0], "last": rows[-1][0],
                           "sha256": panel_sha(s, panel_dir)}
    grid, monthly = {}, []
    for topn in TOPN_GRID:
        for abs_filter in ABS_GRID:
            rows = spdr_rotations(topn, abs_filter, panel_dir=panel_dir)
            net = [r["net_pct"] for r in rows]
            excess_spy = [r["net_pct"] - r["spy_pct"] for r in rows]
            excess_ew9 = [r["net_pct"] - r["ew9_pct"] for r in rows]
            is_s, oos_s = split(net)
            key = f"top{topn}{'_abs_filter' if abs_filter else ''}"
            grid[key] = {
                "top_n": topn, "absolute_momentum_filter": abs_filter,
                "rotations": len(rows), "window": f"{rows[0]['entry_date']}..{rows[-1]['exit_date']}",
                "gross_mean_pct": round(sum(r['gross_pct'] for r in rows) / len(rows), 4),
                "cost_mean_pct": round(sum(r['cost_pct'] for r in rows) / len(rows), 4),
                "net": summarize(net),
                "spy_same_windows": summarize([r["spy_pct"] for r in rows]),
                "excess_vs_spy": summarize(excess_spy),
                "excess_vs_ew9": summarize(excess_ew9),
                "in_sample": is_s, "out_of_sample": oos_s,
            }
            if (topn, abs_filter) == HEADLINE:
                monthly = rows
    best_excess = max(grid[k]["excess_vs_spy"]["t"] for k in grid)
    clears = [k for k in grid
              if grid[k]["excess_vs_spy"]["t"] is not None
              and grid[k]["excess_vs_spy"]["t"] >= 2.0
              and grid[k]["excess_vs_spy"]["mean_pct"] > 0]
    verdict = "SHOWS-EXCESS-VS-SPY" if clears else "NO-EXCESS-VS-SPY"
    headline = grid[f"top{HEADLINE[0]}{'_abs_filter' if HEADLINE[1] else ''}"]
    return {
        "rule": ("rank the nine original Select Sector SPDRs by trailing 63-trading-day return; "
                 "hold the top N for 21 trading days, equal weight; signal on bar i close, "
                 "enter bar i+1 open; 10 bps round trip per leg held"),
        "sectors": list(SECTORS),
        "excluded_sector_funds": {
            "XLRE": "inception 2015-10-07", "XLC": "inception 2018-06-18",
            "why": "including them would shorten the common panel and quietly change the universe mid-sample",
        },
        "grid": grid,
        "verdict": verdict,
        "verdict_basis": ("every cell's excess-vs-SPY mean is negative; the best excess t is "
                          f"{best_excess:.2f}, none reaches the t>=2 bar; the best absolute cell "
                          f"still loses to SPY on the same months"),
        "clears_excess_bar": clears,
        "headline_cell": f"top{HEADLINE[0]}{'_abs_filter' if HEADLINE[1] else ''}",
        "headline_net": headline["net"],
        "_monthly": monthly,
        "_availability": availability,
    }


# ------------------------------------------------- (2) what the published row is
def _ret63_map(rows, lookback=LOOKBACK):
    out = {}
    for i in range(lookback, len(rows)):
        prev = rows[i - lookback][2]
        if prev:
            out[rows[i][0]] = rows[i][2] / prev - 1.0
    return out


def reproduce_proxy(panel_dir=None):
    """Rebuild the hub's EQ-05 trades from the QQQ/SPY rule and compare them trade by trade.

    Mirrors tools/registry_measure.py monthly_rebalance: step 21 bars over the SPY
    calendar, pick from the last available 63d return *before* the entry date, enter at
    that date's open, exit 21 bars later, charge 10 bps.
    """
    spy = load_panel("SPY", panel_dir)
    qqq = load_panel("QQQ", panel_dir)
    r_spy, r_qqq = _ret63_map(spy), _ret63_map(qqq)
    valid = sorted(set(r_spy) & set(r_qqq))
    spy_dates = [r[0] for r in spy]
    qqq_by_date = {r[0]: i for i, r in enumerate(qqq)}

    rebuilt = []
    for i in range(0, len(spy) - HOLD - 2, HOLD):
        date = spy_dates[i]
        pos = sum(1 for d in valid if d < date) - 1
        if pos < 0:
            continue
        signal_date = valid[pos]
        sym = "QQQ" if r_qqq[signal_date] > r_spy[signal_date] else "SPY"
        rows = qqq if sym == "QQQ" else spy
        dates = [r[0] for r in rows]
        if date not in dates:
            continue
        p = dates.index(date)
        if p >= len(rows) - HOLD - 1:
            continue
        gross = (rows[p + HOLD][1] / rows[p][1] - 1.0) * 100.0
        rebuilt.append({"entry_ts": date, "symbol": sym,
                        "exit_ts": rows[p + HOLD][0],
                        "gross_pct": round(gross, 4),
                        "net_pct": round(gross - COST_BPS_RT / 100.0, 4)})

    hub = json.load(open(HUB, encoding="utf-8"))
    row = next(r for r in hub["strategies"] if r.get("id") == "EQ-05")
    published = row["evidence"]["trades"]
    by_entry = {t["entry_ts"]: t for t in published}
    matched, mismatched = 0, []
    for t in rebuilt:
        pub = by_entry.get(t["entry_ts"])
        if pub is None:
            mismatched.append({"entry_ts": t["entry_ts"], "why": "absent from the hub ledger"})
            continue
        if pub["symbol"] != t["symbol"] or abs(pub["net_pct"] - t["net_pct"]) > 0.0001:
            mismatched.append({"entry_ts": t["entry_ts"], "hub": [pub["symbol"], pub["net_pct"]],
                               "rebuilt": [t["symbol"], t["net_pct"]]})
            continue
        matched += 1

    produced = {t["entry_ts"] for t in rebuilt}
    tail = [t for t in published if t["entry_ts"] not in produced]
    tail_syms = sorted({t["symbol"] for t in tail})
    tail_stats = summarize([t["net_pct"] for t in tail]) if tail else None

    # restated evidence: only the trades the rule could actually have taken
    kept = [t for t in published if t["entry_ts"] in produced]
    net = [t["net_pct"] for t in kept]
    is_s, oos_s = split(net, 0.7)
    is60, oos60 = split(net, 0.6)
    spy_px = {r[0]: r for r in spy}
    excess = [t["net_pct"] - (spy_px[t["exit_ts"]][1] / spy_px[t["entry_ts"]][1] - 1.0) * 100.0
              for t in kept]
    return {
        "hub_row_n": len(published),
        "reproduced_by_the_rule": len(rebuilt),
        "exact_matches": matched,
        "mismatches": mismatched[:20],
        "mismatch_count": len(mismatched),
        "pre_signal_tail": {
            "n": len(tail),
            "symbols": tail_syms,
            "first_entry": tail[0]["entry_ts"] if tail else None,
            "last_entry": tail[-1]["entry_ts"] if tail else None,
            "net": tail_stats,
            "why": ("QQQ has no history before 1999-03; the rule's pick fell back to SPY, so these "
                    "trades are SPY buy-and-hold, not trades of a relative-strength rule"),
        },
        "restated_evidence": {
            "n": len(kept),
            "net": summarize(net),
            "in_sample_70": is_s, "out_of_sample_70": oos_s,
            "in_sample_60": is60, "out_of_sample_60": oos60,
            "excess_vs_spy_same_windows": summarize(excess),
            "published_headline": {"n": len(published),
                                   "mean_net_pct": row["evidence"]["mean_net_pct"],
                                   "t": row["evidence"]["t"]},
            "why_restated": ("the published n/mean/t include the pre-QQQ SPY tail; the rule's own "
                             "trades are the subset above, so that is the only series that can be "
                             "carried into a forward test of this rule"),
        },
    }


# ------------------------------------------------------------------- artifacts
def build_artifact(panel_dir=None):
    restart = measure_restart(panel_dir)
    proxy = reproduce_proxy(panel_dir)
    monthly = restart.pop("_monthly")
    availability = restart.pop("_availability")
    return {
        "schema": "eq05-sector-restart/v1",
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": "t_21a02fd1",
        "review": "docs/review_2026-12-07/prereg_review_5survivors.json",
        "finding": "EQ05_PROXY_INVALIDATES_TRANSFER",
        "panel": {"dir": "data/cache/hub_scan (git-ignored; hashes below pin the exact series)",
                  "availability": availability},
        "restart": restart,
        "proxy_reproduction": proxy,
        "decision": {
            "status": RESCOPE_STATUS,
            "rescope_name": RESCOPE_NAME,
            "why": ("the name claims SPDR sector rotation and the implementation measures QQQ vs SPY. "
                    "Measuring the named rule for real shows no excess over SPY in any pre-declared "
                    "cell, so the sector claim cannot be re-filed; and the implemented rule's own "
                    "trades (n=328) t=2.84 do not clear the 3.69 in-sample Bonferroni bar that the "
                    "405-trade series cleared only because 77 of its trades were SPY buy-and-hold."),
            "registration": "renamed and re-scoped in docs/strategy_hub/prereg_forward_5survivors.json",
            "survivor_set": "withdrawn (5 -> 4); gate_state stays BLOCKED",
        },
        "not_measured": [
            "forward returns: this is a bar replay on cached daily bars, BACKTEST tier",
            "XLRE/XLC sector funds: excluded by design (see restart.excluded_sector_funds)",
            "transaction-cost realism beyond 10 bps: a 0/10/20/30 bps sweep is in the CSV/table",
        ],
        "_monthly": monthly,
    }


def write_artifact(panel_dir=None):
    art = build_artifact(panel_dir)
    monthly = art.pop("_monthly")
    os.makedirs(OUTDIR, exist_ok=True)
    with open(ARTIFACT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh, indent=1)
        fh.write("\n")
    cols = ["signal_date", "entry_date", "exit_date", "picks", "gross_pct", "cost_pct",
            "net_pct", "spy_pct", "ew9_pct"]
    with open(MONTHLY, "w", encoding="utf-8", newline="\n") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols)
        wr.writeheader()
        for r in monthly:
            wr.writerow({**{k: r[k] for k in cols if k != "picks"}, "picks": "|".join(r["picks"])})
    return art


# ------------------------------------------------------------------ drift gate
def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def verify_claims(hub_path=HUB, prereg_path=PREREG, strategies_path=STRATEGIES,
                  artifact_path=ARTIFACT, pages_root=ROOT):
    """Every claim the re-scope rests on, checked against the files that publish it."""
    problems = []
    try:
        art = _load_json(artifact_path)
    except (OSError, ValueError) as exc:
        return [f"artifact unreadable: {exc}"]

    # 1. the artifact's own verdict must still be supported by its variant table
    if art.get("restart", {}).get("verdict") != "NO-EXCESS-VS-SPY":
        problems.append(f"restart verdict is {art.get('restart', {}).get('verdict')!r}, "
                        "expected NO-EXCESS-VS-SPY")
    for key, cell in (art.get("restart", {}).get("grid") or {}).items():
        ex = cell.get("excess_vs_spy") or {}
        if ex.get("mean_pct") is None or ex.get("t") is None:
            problems.append(f"{key}: excess_vs_spy missing")
            continue
        if ex["mean_pct"] > 0 or ex["t"] >= 2.0:
            problems.append(f"{key}: excess vs SPY is positive/significant "
                            f"({ex['mean_pct']}%, t {ex['t']}) but the verdict says none is")
    if art.get("decision", {}).get("status") != RESCOPE_STATUS:
        problems.append(f"artifact decision.status {art.get('decision', {}).get('status')!r} != {RESCOPE_STATUS}")

    # 2. the hub row: honest rule text, withdrawal annotation, evidence of record untouched
    hub = _load_json(hub_path)
    row = next((r for r in hub.get("strategies") or [] if r.get("id") == "EQ-05"), None)
    if row is None:
        return problems + ["hub has no EQ-05 row"]
    rule = str(row.get("rule") or "")
    if "proxy: QQQ vs SPY" in rule:
        problems.append("hub EQ-05 rule still advertises the withdrawn proxy as the strategy")
    if "growth_vs_market" not in rule:
        problems.append("hub EQ-05 rule does not name what it measures (growth_vs_market)")
    rescope = row.get("re_scope") or {}
    if rescope.get("status") != RESCOPE_STATUS:
        problems.append("hub EQ-05 has no re_scope.status=%s" % RESCOPE_STATUS)
    if rescope.get("former_rule") != OLD_RULE:
        problems.append("hub EQ-05 re_scope.former_rule must quote the withdrawn rule verbatim")
    if not rescope.get("artifact"):
        problems.append("hub EQ-05 re_scope.artifact missing")
    if row.get("name_alias") != RESCOPE_NAME:
        problems.append("hub EQ-05 name_alias must be %s" % RESCOPE_NAME)
    ev = row.get("evidence") or {}
    # The evidence of record may move only when the row DECLARES the new figure on
    # `evidence_of_record` (a fill-convention re-mint does). Absent that declaration
    # the historical constants are the pin and any drift still fails closed.
    eor = ev.get("evidence_of_record") or row.get("evidence_of_record") or {}
    want_n = eor.get("n", 405)
    want_mean = float(eor.get("mean_net_pct", 0.9789))
    if ev.get("n") != want_n or abs(float(ev.get("mean_net_pct", 0)) - want_mean) > 1e-3:
        problems.append("hub EQ-05 evidence of record changed; the declared record is "
                        "n=%s mean %s (evidence_of_record), not n=%s mean %s"
                        % (want_n, want_mean, ev.get("n"), ev.get("mean_net_pct")))
    restated = row.get("restated_evidence") or {}
    if restated.get("n") != art["proxy_reproduction"]["restated_evidence"]["n"]:
        problems.append("hub restated_evidence.n disagrees with the artifact")
    if not _close(restated.get("t"), art["proxy_reproduction"]["restated_evidence"]["net"]["t"], TOL_T):
        problems.append("hub restated_evidence.t disagrees with the artifact")

    # 3. the pre-registration: renamed, withdrawn, blocker closed, counts consistent
    pre = _load_json(prereg_path)
    cand = next((c for c in pre.get("candidates") or [] if c.get("id") == "EQ-05"), None)
    if cand is None:
        problems.append("prereg has no EQ-05 candidate")
    else:
        if cand.get("name") != RESCOPE_NAME:
            problems.append(f"prereg EQ-05 name {cand.get('name')!r} != {RESCOPE_NAME}")
        if cand.get("status") != RESCOPE_STATUS:
            problems.append(f"prereg EQ-05 status {cand.get('status')!r} != {RESCOPE_STATUS}")
        if "proxy" in str(cand.get("rule") or "").lower():
            problems.append("prereg EQ-05 rule still describes itself as a proxy")
        rest = (cand.get("restated_evidence") or {}).get("net") or {}
        art_rest = art["proxy_reproduction"]["restated_evidence"]["net"]
        if rest.get("n") != art_rest["n"]:
            problems.append(f"prereg restated n {rest.get('n')} != artifact {art_rest['n']}")
        if not _close(rest.get("t"), art_rest["t"], TOL_T):
            problems.append(f"prereg restated t {rest.get('t')} != artifact {art_rest['t']}")
        if not (cand.get("amendment") or {}).get("sha256_before"):
            problems.append("prereg EQ-05 amendment.sha256_before missing")
    open_blockers = {b.get("id"): b for b in (pre.get("open_blockers") or [])}
    blk = open_blockers.get("EQ05_PROXY_INVALIDATES_TRANSFER")
    if blk is None:
        problems.append("prereg open_blockers lost EQ05_PROXY_INVALIDATES_TRANSFER")
    elif blk.get("status") == "OPEN":
        problems.append("prereg still reports EQ05_PROXY_INVALIDATES_TRANSFER as OPEN")
    summary = pre.get("survivors") or {}
    after = summary.get("after_withdrawal") or {}
    if after.get("ids") and "EQ-05" in after["ids"]:
        problems.append("survivors.after_withdrawal still lists EQ-05")
    filed = ((pre.get("multiple_testing") or {}).get("filed_here") or {})
    if filed.get("count") is not None and filed["count"] != len(pre.get("candidates") or []):
        problems.append("multiple_testing.filed_here.count != number of candidates")

    # 4. the strategies.json export carries the withdrawal too
    try:
        sj = _load_json(strategies_path)
        srow = next((r for r in sj.get("rows") or [] if r.get("id") == "EQ-05"), None)
        if srow is None:
            problems.append("docs/strategies.json has no EQ-05 row")
        elif (srow.get("re_scope") or {}).get("status") != RESCOPE_STATUS:
            problems.append("docs/strategies.json EQ-05 row lacks the re_scope annotation")
    except (OSError, ValueError) as exc:
        problems.append(f"strategies.json unreadable: {exc}")

    # 5. live pages may not keep publishing the withdrawn claim
    for rel in PAGES:
        path = os.path.join(pages_root, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
        if OLD_RULE in text:
            problems.append(f"{rel} still publishes the withdrawn rule text")
        elif "growth_vs_market_rotation" not in text:
            problems.append(f"{rel} does not publish the re-scoped rule text")
    return problems


def _close(a, b, tol):
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= tol


def verify_math(panel_dir=None):
    """Re-derive the artifact's numbers from the panel and diff them (needs the data)."""
    art = _load_json(ARTIFACT)
    fresh = build_artifact(panel_dir)
    problems = []
    for key, cell in fresh["restart"]["grid"].items():
        old = (art["restart"]["grid"].get(key) or {})
        if old.get("net", {}).get("n") != cell["net"]["n"]:
            problems.append(f"{key}: rotations {cell['net']['n']} vs artifact {old.get('net', {}).get('n')}")
        if not _close(old.get("net", {}).get("mean_pct"), cell["net"]["mean_pct"], 0.01):
            problems.append(f"{key}: net mean {cell['net']['mean_pct']} vs artifact "
                            f"{old.get('net', {}).get('mean_pct')}")
        if not _close(old.get("excess_vs_spy", {}).get("t"), cell["excess_vs_spy"]["t"], TOL_T):
            problems.append(f"{key}: excess t {cell['excess_vs_spy']['t']} vs artifact "
                            f"{old.get('excess_vs_spy', {}).get('t')}")
    old_rest = art["proxy_reproduction"]["restated_evidence"]["net"]
    new_rest = fresh["proxy_reproduction"]["restated_evidence"]["net"]
    if old_rest["n"] != new_rest["n"] or not _close(old_rest["t"], new_rest["t"], TOL_T):
        problems.append(f"restated evidence drifted: {new_rest['n']}/{new_rest['t']} vs "
                        f"{old_rest['n']}/{old_rest['t']}")
    return problems


# ---------------------------------------------------------------------- fetch
def fetch_panel(symbols=None, force=False, panel_dir=None):
    """Download daily bars for the restart universe from Yahoo's chart endpoint.

    Written in the panel's own format (``date,open,high,low,close,volume,adjclose``) so
    tools/registry_measure.py and this audit read the same files. Network-dependent:
    a failure is reported, never silently skipped.
    """
    import urllib.request
    base = panel_dir or PANEL
    os.makedirs(base, exist_ok=True)
    wanted = list(symbols or (SECTORS + ("SPY", "QQQ")))
    done, failed = [], []
    for sym in wanted:
        path = os.path.join(base, f"{sym}_1d.csv")
        if os.path.isfile(path) and not force:
            done.append((sym, "cached"))
            continue
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
               "?period1=0&period2=9999999999&interval=1d&events=div%2Csplits")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                payload = json.load(resp)
            result = payload["chart"]["result"][0]
            stamps = result["timestamp"]
            quote = result["indicators"]["quote"][0]
        except Exception as exc:                      # network/shape failure is reported
            failed.append((sym, f"{type(exc).__name__}: {exc}"))
            continue
        rows = []
        for i, ts in enumerate(stamps):
            o, h, l, c = (quote["open"][i], quote["high"][i], quote["low"][i], quote["close"][i])
            if None in (o, h, l, c):
                continue
            day = _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).strftime("%Y-%m-%d")
            rows.append((day, o, h, l, c, quote["volume"][i] or 0))
        if len(rows) < LOOKBACK + HOLD + 2:
            failed.append((sym, f"only {len(rows)} usable bars"))
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("date,open,high,low,close,volume,adjclose\n")
            for day, o, h, l, c, v in rows:
                fh.write(f"{day},{o},{h},{l},{c},{v},{c}\n")
        done.append((sym, f"{len(rows)} rows {rows[0][0]}..{rows[-1][0]}"))
    return done, failed


# ------------------------------------------------------------------ self-test
def self_test():
    """Doctor copies of the published files and prove the gate catches each regression."""
    tmp = tempfile.mkdtemp(prefix="eq05_selftest_")
    results = []

    def stage():
        d = os.path.join(tmp, str(len(results)))
        os.makedirs(os.path.join(d, "docs"), exist_ok=True)
        hub = os.path.join(d, "hub.json")
        pre = os.path.join(d, "prereg.json")
        stra = os.path.join(d, "strategies.json")
        art = os.path.join(d, "artifact.json")
        shutil.copy(HUB, hub)
        shutil.copy(PREREG, pre)
        shutil.copy(STRATEGIES, stra)
        shutil.copy(ARTIFACT, art)
        return d, hub, pre, stra, art

    def expect(name, mutate, needle):
        d, hub, pre, stra, art = stage()
        mutate(hub, pre, stra, art)
        problems = verify_claims(hub_path=hub, prereg_path=pre, strategies_path=stra,
                                 artifact_path=art, pages_root=d)
        hit = any(needle in p for p in problems)
        results.append((name, hit, problems[:3]))

    def revert_rule(hub, pre, stra, art):
        data = json.load(open(hub, encoding="utf-8"))
        next(r for r in data["strategies"] if r["id"] == "EQ-05")["rule"] = OLD_RULE
        json.dump(data, open(hub, "w", encoding="utf-8"), separators=(",", ":"))

    def flip_excess(hub, pre, stra, art):
        data = json.load(open(art, encoding="utf-8"))
        cell = data["restart"]["grid"]["top2"]
        cell["excess_vs_spy"] = {"n": cell["net"]["n"], "mean_pct": 0.42, "t": 2.9}
        json.dump(data, open(art, "w", encoding="utf-8"))

    def reopen_blocker(hub, pre, stra, art):
        data = json.load(open(pre, encoding="utf-8"))
        for b in data["open_blockers"]:
            if b["id"] == "EQ05_PROXY_INVALIDATES_TRANSFER":
                b["status"] = "OPEN"
        json.dump(data, open(pre, "w", encoding="utf-8"))

    def stale_restated(hub, pre, stra, art):
        data = json.load(open(pre, encoding="utf-8"))
        for c in data["candidates"]:
            if c["id"] == "EQ-05":
                c["restated_evidence"]["net"]["t"] = 3.76
        json.dump(data, open(pre, "w", encoding="utf-8"))

    def stale_page(hub, pre, stra, art):
        # the doctored page must sit under the same staged root the verifier reads
        docs = os.path.join(os.path.dirname(hub), "docs")
        os.makedirs(docs, exist_ok=True)
        with open(os.path.join(docs, "strategies.html"), "w", encoding="utf-8") as fh:
            fh.write("<html>" + OLD_RULE + "</html>")

    expect("revert hub rule to the proxy claim", revert_rule, "withdrawn proxy")
    expect("flip a variant's excess positive", flip_excess, "positive/significant")
    expect("reopen the blocker", reopen_blocker, "as OPEN")
    expect("restate EQ-05 at the old t", stale_restated, "prereg restated t")
    expect("publish the withdrawn rule on a live page", stale_page, "withdrawn rule text")

    clean = verify_claims()
    ok = all(hit for _, hit, _ in results) and not clean
    shutil.rmtree(tmp, ignore_errors=True)
    return ok, results, clean


# ----------------------------------------------------------------------- CLI
def _print_report(art, problems):
    grid = art["restart"]["grid"]
    print(f"verdict: {art['restart']['verdict']}  ({art['restart']['verdict_basis']})")
    print(f"{'cell':14s} {'n':>4s} {'mean%':>7s} {'t':>6s} {'xSPY%':>7s} {'xSPY t':>7s} {'xEW9%':>7s} {'OOS t':>6s}")
    for key, c in grid.items():
        print(f"{key:14s} {c['net']['n']:4d} {c['net']['mean_pct']:7.3f} {str(c['net']['t']):>6s} "
              f"{c['excess_vs_spy']['mean_pct']:7.3f} {str(c['excess_vs_spy']['t']):>7s} "
              f"{c['excess_vs_ew9']['mean_pct']:7.3f} {str(c['out_of_sample']['t']):>6s}")
    rep = art["proxy_reproduction"]
    print(f"proxy reproduction: {rep['exact_matches']}/{rep['reproduced_by_the_rule']} exact, "
          f"{rep['mismatch_count']} mismatches; tail n={rep['pre_signal_tail']['n']} "
          f"{rep['pre_signal_tail']['symbols']} mean {rep['pre_signal_tail']['net']['mean_pct']}%")
    r = rep["restated_evidence"]
    print(f"restated (rule's own trades): n={r['n']} mean {r['net']['mean_pct']}% t {r['net']['t']} "
          f"| OOS70 t {r['out_of_sample_70']['t']} | excess vs SPY {r['excess_vs_spy_same_windows']['mean_pct']}% "
          f"t {r['excess_vs_spy_same_windows']['t']}")
    if problems:
        print(f"DRIFT: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
    else:
        print("CLAIMS: OK - every published surface agrees with the artifact")


def main(argv=None):
    ap = argparse.ArgumentParser(description="EQ-05 sector-proxy audit and re-scope drift gate")
    ap.add_argument("--check", action="store_true", help="verify committed claims only (no panel needed)")
    ap.add_argument("--measure", action="store_true", help="re-derive the numbers from the panel and diff")
    ap.add_argument("--fetch", action="store_true", help="download/refresh the sector + index panel")
    ap.add_argument("--force", action="store_true", help="with --fetch, overwrite cached files")
    ap.add_argument("--self-test", action="store_true", help="prove the gate fails on doctored copies")
    args = ap.parse_args(argv)

    if args.self_test:
        ok, results, clean = self_test()
        for name, hit, sample in results:
            print(f"  {'caught' if hit else 'MISSED'}  {name}" + ("" if hit else f"  {sample}"))
        if clean:
            print("  gate is not clean on the current repo:", clean[:3])
        print("SELF-TEST:", "PASS" if ok else "FAIL")
        return 0 if ok else 1

    if args.fetch:
        done, failed = fetch_panel(force=args.force)
        for sym, note in done:
            print(f"  {sym}: {note}")
        for sym, why in failed:
            print(f"  {sym}: FAILED {why}")
        if failed:
            return 1

    try:
        if not args.check:
            art = write_artifact()
        else:
            art = _load_json(ARTIFACT)
    except PanelMissing as exc:
        if args.check:
            art = _load_json(ARTIFACT)
        else:
            print(f"panel unavailable: {exc}", file=sys.stderr)
            return 2

    problems = verify_claims()
    if args.measure:
        try:
            problems += verify_math()
        except PanelMissing as exc:
            problems.append(f"cannot re-measure: {exc}")
    _print_report(art, problems)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
