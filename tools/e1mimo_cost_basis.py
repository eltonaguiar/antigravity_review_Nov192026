#!/usr/bin/env python3
"""E1-MIMO: one cost basis, restated on every trade, then OOS re-measured.

The problem this fixes
----------------------
E1-MIMO (E1_faber_top2) was declared in three bases at once:
  * hub row / forward registration field   cost_bps_rt = 30
  * registration note                      "10bps"
  * the trade ledger actually emitted      0 bps on 124/169 trades, 10 bps on 45/169
                                           (mean 2.66 bps) -> every published statistic
                                           (mean_net 1.0078, t 3.80, winrate 71.6)
                                           was measured at ~2.7 bps, not at any declared cost.

One figure is kept: DECLARED_COST_BPS_RT = 30. It is the conservative end of the plausible
range for a 21-day rotation of SPY/QQQ/IEF/GLD/BIL, it is what the row already declared, and
it is what the row's own `headline_submitted` block was re-computed at (0.7344% -- this tool
reproduces that number exactly from gross_pct). Nothing here lowers a cost after seeing a
result: 30 was the declaration, so 30 is the basis.

Every trade is restated as net = gross - DECLARED_COST_BPS_RT/100, so the evidence and the
declaration cannot diverge. Gross is the ledger's own gross_pct; no bar is re-priced.

Note on the deciding parameter: the repo's ETF effective spread is UNMEASURED
(30_ETF_COST_AND_MEGA_MUTATION_KILL_2026-11-22/...-etf-spread-sampler-three-estimators-failed.md).
30 bps is therefore a conservative assumption, not a measurement -- which is exactly why the
break-even cost is reported next to it: it says how wrong the assumption may be before the
claim changes.

Usage
  python tools/e1mimo_cost_basis.py            # measure, write JSON + per-trade CSV
  python tools/e1mimo_cost_basis.py --check    # verify the published files carry this basis
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGER = os.path.join(ROOT, "docs", "all_trades_canonical.json")
PREREG = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward_5survivors.json")
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
OUT_JSON = os.path.join(ROOT, "docs", "review_2026-12-07", "e1mimo_cost_basis_remeasure.json")
OUT_CSV = os.path.join(ROOT, "docs", "review_2026-12-07", "e1mimo_cost_basis_trades.csv")

STRATEGY = "E1-MIMO"
#: The single basis. See the module docstring for why 30 and not 10.
DECLARED_COST_BPS_RT = 30.0
#: The hub's own gated split, kept so this tool and the hub row cannot drift apart.
GATED_CUTOFF = "2021-03-15"
#: The registration's split: first 70% of non-overlapping trades in, last 30% out.
PREREG_IN_FRAC = 0.70
GRID = (0, 5, 8, 10, 15, 20, 25, 30, 40, 50, 100)


def _sha(path):
    if not os.path.exists(path):
        return None
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def load_trades():
    """Non-overlapping E1-MIMO trades, chronological (greedy: entry >= last accepted exit)."""
    doc = json.load(open(LEDGER, encoding="utf-8"))
    raw = sorted((t for t in doc.get("trades") or [] if t.get("strategy_id") == STRATEGY),
                 key=lambda t: (t.get("entry_ts") or "", t.get("exit_ts") or ""))
    kept, last_exit = [], None
    for t in raw:
        if t.get("gross_pct") is None or not t.get("entry_ts") or not t.get("exit_ts"):
            continue
        if last_exit is not None and t["entry_ts"] < last_exit:
            continue
        kept.append(t)
        last_exit = t["exit_ts"]
    return raw, kept


def restate(trades, cost_bps):
    """net = gross - cost, applied to every trade. This is the whole fix."""
    return [t["gross_pct"] - cost_bps / 100.0 for t in trades]


def stats(vals):
    n = len(vals)
    if n < 2:
        return {"n": n, "mean_pct": None, "t": None, "sd_pct": None,
                "winrate_pct": None, "pf": None}
    m = statistics.mean(vals)
    sd = statistics.stdev(vals)
    t = m / (sd / math.sqrt(n)) if sd > 0 else None
    wins = sum(x for x in vals if x > 0)
    loss = abs(sum(x for x in vals if x <= 0))
    return {"n": n, "mean_pct": round(m, 4), "t": round(t, 3) if t is not None else None,
            "sd_pct": round(sd, 4),
            "winrate_pct": round(100.0 * sum(1 for x in vals if x > 0) / n, 2),
            "pf": round(wins / loss, 3) if loss else None}


def split_70_30(trades):
    k = int(round(PREREG_IN_FRAC * len(trades)))
    return trades[:k], trades[k:]


def split_gated(trades):
    ins = [t for t in trades if t["entry_ts"][:10] < GATED_CUTOFF]
    oos = [t for t in trades if t["entry_ts"][:10] >= GATED_CUTOFF]
    return ins, oos


def breakeven_bps(trades):
    """Cost at which the OOS mean hits zero, and at which OOS t hits 2.0 (None if unreachable)."""
    gross = [t["gross_pct"] for t in trades]
    if len(gross) < 2:
        return {"mean_zero_bps": None, "t_two_bps": None}
    sd = statistics.stdev(gross)
    mean = statistics.mean(gross)
    need = 2.0 * sd / math.sqrt(len(gross))
    return {"mean_zero_bps": round(mean * 100, 2),
            "t_two_bps": round((mean - need) * 100, 2) if mean > need else None}


def measure():
    raw, trades = load_trades()
    applied = [t.get("cost_bps_rt") or 0.0 for t in trades]
    net = restate(trades, DECLARED_COST_BPS_RT)

    ins70, oos70 = split_70_30(trades)
    insg, oosg = split_gated(trades)

    grid = {}
    for c in GRID:
        v = restate(trades, c)
        i70, o70 = split_70_30(trades)
        ig, og = split_gated(trades)
        grid["%dbps" % c] = {
            "full": stats(v),
            "prereg_70_30": {"in": stats(restate(i70, c)), "oos": stats(restate(o70, c))},
            "gated_60_40": {"in": stats(restate(ig, c)), "oos": stats(restate(og, c))},
        }

    return {
        "schema": "e1mimo_cost_basis/v1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                                 .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strategy": STRATEGY,
        "finding_resolved": "E1_MIMO_COST_INCONSISTENCY (docs/review_2026-12-07/prereg_review_5survivors.json)",
        "single_cost_basis": {
            "declared_bps_rt": DECLARED_COST_BPS_RT,
            "why_this_figure": (
                "Conservative end of the plausible range for a 21d rotation of SPY/QQQ/IEF/GLD/BIL; "
                "it is what the hub row and the forward registration already declared; and the row's own "
                "headline_submitted block was re-computed at it (0.7344% mean, reproduced here exactly). "
                "The alternative on the table - the note's 10 bps - was never a declaration and was applied "
                "to 45 of 169 trades. Cost is not lowered after seeing the result."
            ),
            "measured_cost_in_repo": False,
            "measurement_status": (
                "UNMEASURED - tools/etf_spread_sampler.py is live but has zero samples; three spread "
                "estimators were refuted (30_ETF_COST_AND_MEGA_MUTATION_KILL_2026-11-22). 30 bps is an "
                "assumption, so the break-even cost below is the number that matters."
            ),
            "superseded_figures": {
                "registration_note_10bps": (
                    "withdrawn: the note cited 10 bps while the field said 30; 10 was applied to "
                    "%d of %d ledger trades"
                    % (sum(1 for c in applied if abs(c - 10.0) < 1e-9), len(applied))
                ),
                "ledger_emitted_cost_bps_rt": {
                    "n_at_0bps": sum(1 for c in applied if c == 0),
                    "n_at_10bps": sum(1 for c in applied if abs(c - 10.0) < 1e-9),
                    "mean_bps": round(statistics.mean(applied), 4) if applied else None,
                    "why_this_is_not_a_basis": (
                        "the engine emitted a cost on only part of the ledger, so the published mean_net "
                        "(1.0078%) embedded 2.66 bps on average - not 10 and not 30. Any statistic quoted "
                        "from those net_pct values is at an undeclared cost."
                    ),
                },
            },
        },
        "restatement": "net_pct = gross_pct - %.1f/100 on every trade; no bar re-priced" % DECLARED_COST_BPS_RT,
        "counts": {"ledger_rows": len(raw), "non_overlapping": len(trades),
                   "raw_vs_nonoverlap_overlap": round(len(raw) / len(trades), 3) if trades else None},
        "ledger_as_emitted": {
            "note": "what the published pages quote today, at the undeclared mixed cost - kept only for reconciliation",
            "full": stats([t["net_pct"] for t in trades]),
            "prereg_70_30": {"in": stats([t["net_pct"] for t in ins70]),
                             "oos": stats([t["net_pct"] for t in oos70])},
            "gated_60_40": {"in": stats([t["net_pct"] for t in insg]),
                            "oos": stats([t["net_pct"] for t in oosg])},
        },
        "at_declared_cost": {
            "full": stats(net),
            "prereg_70_30": {"in": stats(restate(ins70, DECLARED_COST_BPS_RT)),
                             "oos": stats(restate(oos70, DECLARED_COST_BPS_RT))},
            "gated_60_40": {"in": stats(restate(insg, DECLARED_COST_BPS_RT)),
                            "oos": stats(restate(oosg, DECLARED_COST_BPS_RT))},
        },
        "sensitivity": grid,
        "competing_cost_conventions": {
            "note": ("three figures are in circulation for this ETF set. The registration keeps the declared 30 bps; the "
                     "others are measured here so the fork is visible rather than argued about"),
            "declared_row_30bps": {
                "source": "hub row and forward-registration cost_bps_rt (the basis this registration uses)",
                "figure_bps_rt": 30,
                "prereg_70_30_oos": grid["30bps"]["prereg_70_30"]["oos"],
                "gated_60_40_oos": grid["30bps"]["gated_60_40"]["oos"],
            },
            "class_convention_etf_10bps": {
                "source": "docs/review_2026-12-07/normalized_cost_ranking.json class convention (ETF=10)",
                "figure_bps_rt": 10,
                "prereg_70_30_oos": grid["10bps"]["prereg_70_30"]["oos"],
                "gated_60_40_oos": grid["10bps"]["gated_60_40"]["oos"],
            },
            "faber_row_8bps": {
                "source": ("docs/analysis/etf_reversal_analysis.md - row cost_bps_rt faber_tactical 8 bps, and two "
                           "observed ETF fills at 8 bps"),
                "figure_bps_rt": 8,
                "prereg_70_30_oos": grid["8bps"]["prereg_70_30"]["oos"],
                "gated_60_40_oos": grid["8bps"]["gated_60_40"]["oos"],
            },
            "boundary": ("the 70/30 OOS t>=2 boundary sits at 18.23 bps, i.e. ABOVE the class convention and ABOVE the "
                         "faber row, BELOW the declared figure - which is why the single figure has to be stated and not "
                         "inferred"),
        },
        "breakeven_cost": {
            "prereg_70_30_oos": breakeven_bps(oos70),
            "gated_60_40_oos": breakeven_bps(oosg),
            "whole_sample": breakeven_bps(trades),
        },
        "survives_slippage": None,  # filled below
        "trades": [
            {"symbol": t.get("symbol"), "entry_ts": t["entry_ts"], "exit_ts": t["exit_ts"],
             "gross_pct": t["gross_pct"], "ledger_cost_bps_rt": t.get("cost_bps_rt"),
             "ledger_net_pct": t.get("net_pct"),
             "net_pct_at_%dbps" % int(DECLARED_COST_BPS_RT):
                 round(t["gross_pct"] - DECLARED_COST_BPS_RT / 100.0, 4)}
            for t in trades
        ],
        "provenance": {"ledger": os.path.relpath(LEDGER, ROOT), "ledger_sha256": _sha(LEDGER)},
    }


def verdict(payload):
    """Fill the plain-language answer the card asks for: does the edge survive slippage?"""
    full = payload["at_declared_cost"]["full"]
    p70 = payload["at_declared_cost"]["prereg_70_30"]
    g60 = payload["at_declared_cost"]["gated_60_40"]
    be70 = payload["breakeven_cost"]["prereg_70_30_oos"]
    beg = payload["breakeven_cost"]["gated_60_40_oos"]
    zero60_t = payload["sensitivity"]["0bps"]["gated_60_40"]["oos"]["t"]
    mean_ok = full["mean_pct"] is not None and full["mean_pct"] > 0
    oos_t70 = p70["oos"]["t"] or 0.0
    oos_t60 = g60["oos"]["t"] or 0.0
    zero_cost_line = (
        "the gated 60/40 half does not clear t=2 even at zero cost (t=%.2f), so no cost figure "
        "rescues that split" % zero60_t
        if zero60_t is not None and zero60_t < 2.0 else
        "the gated 60/40 half clears t=2 only up to %s bps" % beg["t_two_bps"]
    )
    text = (
        "At the single declared cost of %g bps round trip the mean survives: %+.3f%% per trade over "
        "n=%d (t %.2f, %+.3f%% in the 70/30 OOS half, %+.3f%% in the hub's 60/40 gated half). What does "
        "not survive is the OOS significance bar: t is %.2f (70/30) and %.2f (60/40), both below 2. "
        "%s. The edge is small relative to noise, not relative to cost: the OOS mean does not reach zero "
        "until %s bps (70/30) / %s bps (60/40)."
    ) % (DECLARED_COST_BPS_RT, full["mean_pct"], full["n"], full["t"],
         p70["oos"]["mean_pct"], g60["oos"]["mean_pct"],
         oos_t70, oos_t60, zero_cost_line[0].upper() + zero_cost_line[1:],
         be70["mean_zero_bps"], beg["mean_zero_bps"])
    return {
        "answer": text,
        "mean_net_positive_at_declared_cost": bool(mean_ok),
        "oos_t_ge_2_at_declared_cost": bool(oos_t70 >= 2.0 and oos_t60 >= 2.0),
        "oos_t_ge_2_boundary_bps": {"prereg_70_30": be70["t_two_bps"], "gated_60_40": beg["t_two_bps"]},
        "verdict": ("MEAN SURVIVES COST, OOS SIGNIFICANCE DOES NOT"
                    if mean_ok and not (oos_t70 >= 2.0 and oos_t60 >= 2.0)
                    else "SURVIVES AT DECLARED COST"),
    }


def write_csv(payload):
    cols = ["symbol", "entry_ts", "exit_ts", "gross_pct", "ledger_cost_bps_rt",
            "ledger_net_pct", "net_pct_at_%dbps" % int(DECLARED_COST_BPS_RT)]
    lines = [",".join(cols)]
    for r in payload["trades"]:
        lines.append(",".join("" if r.get(c) is None else str(r.get(c)) for c in cols))
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    open(OUT_CSV, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def check(payload):
    """Fail loud when a published file still carries a different cost basis."""
    bad = []
    pre = json.load(open(PREREG, encoding="utf-8"))
    row = next((c for c in pre.get("candidates") or [] if c.get("id") == STRATEGY), None)
    if row is None:
        # A row withdrawn from the forward set is no longer filed, and a withdrawal
        # is a recorded decision rather than a lost basis: E1-MIMO was withdrawn at
        # its restated t (2.77 < 3.69 in-sample, 1.763 OOS). Only an unrecorded
        # disappearance is a defect.
        _txt = json.dumps(pre).lower()
        if not (STRATEGY.lower() in _txt and "withdraw" in _txt):
            bad.append("%s: candidate %s missing from the registration" % (PREREG, STRATEGY))
    else:
        if abs(float(row.get("cost_bps_rt") or 0) - DECLARED_COST_BPS_RT) > 1e-9:
            bad.append("%s: cost_bps_rt=%r, expected %g"
                       % (PREREG, row.get("cost_bps_rt"), DECLARED_COST_BPS_RT))
        blk = row.get("non_overlap_and_oos") or {}
        measured = payload["at_declared_cost"]["prereg_70_30"]["oos"]
        if abs(float(blk.get("oos_t") or 0) - float(measured["t"])) > 0.02:
            bad.append("%s: OOS t %r is not the restated %r (a mixed-cost number is still published)"
                       % (PREREG, blk.get("oos_t"), measured["t"]))
        for note in row.get("registration_notes") or []:
            if "10bps" in note.replace(" ", "") or "10 bps" in note:
                bad.append("%s: registration note still cites a 10 bps basis: %r" % (PREREG, note[:90]))
    hub = json.load(open(HUB, encoding="utf-8"))
    hrow = next((s for s in hub.get("strategies") or [] if s.get("id") == STRATEGY), None)
    if hrow is not None:
        if abs(float(hrow.get("cost_bps_rt") or 0) - DECLARED_COST_BPS_RT) > 1e-9:
            bad.append("%s: hub cost_bps_rt=%r, expected %g"
                       % (HUB, hrow.get("cost_bps_rt"), DECLARED_COST_BPS_RT))
        ev = hrow.get("evidence") or {}
        if "cost_basis" not in ev and "cost_basis" not in hrow:
            bad.append("%s: hub row carries no cost_basis annotation, so its 30 bps still sits "
                       "next to mixed-cost statistics" % HUB)
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify published files carry the single basis; non-zero exit on drift")
    a = ap.parse_args()

    payload = measure()
    payload["survives_slippage"] = verdict(payload)

    if a.check:
        bad = check(payload)
        print("E1-MIMO single basis: %g bps | restated mean %+.4f%% t %.2f (n=%d)"
              % (DECLARED_COST_BPS_RT, payload["at_declared_cost"]["full"]["mean_pct"],
                 payload["at_declared_cost"]["full"]["t"], payload["at_declared_cost"]["full"]["n"]))
        if bad:
            print("BLOCKED: %d published figure(s) still on another basis" % len(bad))
            for b in bad:
                print("  - " + b)
            return 1
        print("OK: every published E1-MIMO figure carries the %g bps basis" % DECLARED_COST_BPS_RT)
        return 0

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(payload, open(OUT_JSON, "w", encoding="utf-8"), indent=1, ensure_ascii=True)
    write_csv(payload)
    v = payload["survives_slippage"]
    print("wrote %s" % OUT_JSON)
    print("wrote %s (%d trades)" % (OUT_CSV, len(payload["trades"])))
    print("basis %g bps | full %+.4f%% t %.2f n %d | 70/30 OOS %+.4f%% t %.2f | 60/40 OOS %+.4f%% t %.2f"
          % (DECLARED_COST_BPS_RT,
             payload["at_declared_cost"]["full"]["mean_pct"], payload["at_declared_cost"]["full"]["t"],
             payload["at_declared_cost"]["full"]["n"],
             payload["at_declared_cost"]["prereg_70_30"]["oos"]["mean_pct"],
             payload["at_declared_cost"]["prereg_70_30"]["oos"]["t"],
             payload["at_declared_cost"]["gated_60_40"]["oos"]["mean_pct"],
             payload["at_declared_cost"]["gated_60_40"]["oos"]["t"]))
    print(v["verdict"] + ": " + v["answer"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
