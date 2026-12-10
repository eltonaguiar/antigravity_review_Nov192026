#!/usr/bin/env python3
"""Reusable, deterministic backtest runner for the review hub's recorded trades.

Loads ``docs/strategies_hub.json`` (recorded per-strategy stats) and
``docs/all_trades.json`` (trade rows), replays one strategy (or every strategy),
splits it IS/OOS with the repo's own rule, reports the usual performance numbers,
and can diff the result against what the hub published.

OOS RULE (found in the repo, not invented here)
-----------------------------------------------
``tools/cost_basis_restatement.py::gated_holdout`` is the review repo's copy of
``tools/strategy_hub.py::apply_oos_split`` -- the generator's "gated chronological
split" (the ``oos`` block in the hub carries ``source="gated chronological split"``,
``gated=true``). The rule is:

  1. Keep trades that have a numeric ``net_pct`` and an entry date
     (``entry_ts``/``entry_date``/``signal_ts``/``entry_utc``). Fewer than 40 -> no split.
  2. Sort chronologically by entry date.
  3. Try cut fractions 0.60, then 0.50, 0.55, 0.65, 0.70, 0.75, 0.80; for each,
     ``cut = int(n * frac)`` and ``cutoff = entry_date of trade[cut]`` (YYYY-MM-DD).
  4. IS = trades in ``[0:cut]`` whose **exit** date is strictly before ``cutoff``
     (a trade that is still open at the cutoff is dropped from IS -- no look-ahead).
     OOS = trades in ``[cut:]``.
  5. Accept the first fraction where both sides have >= 30 trades.

Every published ``oos`` block stores the resulting ``cutoff`` and ``cut_frac``, so
the split is reproducible per strategy. This runner applies exactly that rule.

Numbers are the hub's definitions (``cost_basis_restatement.stats``): mean and
sample sd of net %, one-sample t = mean/(sd/sqrt(n)), profit factor =
sum(wins)/|sum(losses)|, win rate = share of net > 0. Max drawdown is the peak to
trough of the additive cumulative net curve in entry order.

Usage
-----
    python tools/backtest_runner.py CR-01
    python tools/backtest_runner.py HEN-TAC-EQ-RSI2 --validate
    python tools/backtest_runner.py --all --json > out.json
    python tools/backtest_runner.py --all --validate
    python tools/backtest_runner.py HERMES-EQUITY-RSI-PM14-25 --dsr
    python tools/backtest_runner.py --all --pbo --pbo-reps 500

Stdlib only. ``--dsr`` and ``--pbo`` import the repo's existing implementations
(``tools/dsr_v2.py`` and ``tools/pbo_permutation_null.py``); no math is copied.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DEFAULT_HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
DEFAULT_TRADES = os.path.join(ROOT, "docs", "all_trades.json")

#: The fractions the repo's gated chronological split tries, in order.
CUT_FRACTIONS = (0.6, 0.5, 0.55, 0.65, 0.7, 0.75, 0.8)
MIN_SIDE = 30
MIN_TRADES = 40

#: field -> (recorded key, tolerance). ``n`` is a count, so exact.
#: The ALL t is compared to ``t_iid`` (the trade-level one-sample t this runner
#: computes), NOT to the headline ``t``: the hub's headline t is overlap-adjusted
#: or entry-date clustered (``evidence.t_source``), a different estimator.
ALL_FIELDS = (
    ("n", "n", 0),
    ("mean", "mean_net_pct", 0.01),
    ("t", "t_iid", 0.01),
    ("pf", "pf", 0.01),
    # the hub rounds win rate to 1 decimal, so 0.05 pp is rounding, not drift
    ("win_rate", "winrate_pct", 0.06),
)
OOS_FIELDS = (
    ("n", "n", 0),
    ("mean", "mean_net_pct", 0.01),
    ("t", "t", 0.01),
    ("pf", "pf", 0.01),
    ("win_rate", "win_rate", 0.06),
)
IS_FIELDS = (
    ("n", "is_n", 0),
    ("mean", "is_mean", 0.01),
    ("t", "is_t", 0.01),
)


# ---------------------------------------------------------------------------
# loading / normalising
# ---------------------------------------------------------------------------
def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def entry_key(t):
    for k in ("entry_ts", "entry_date", "signal_ts", "entry_utc"):
        v = t.get(k)
        if v:
            return str(v)
    return None


def exit_key(t):
    for k in ("exit_ts", "exit_date", "exit_utc"):
        v = t.get(k)
        if v:
            return str(v)
    return None


def load_hub(path=DEFAULT_HUB):
    with open(path, encoding="utf-8") as fh:
        hub = json.load(fh)
    rows = hub.get("strategies") if isinstance(hub, dict) else hub
    return [r for r in (rows or []) if isinstance(r, dict)]


def load_trades(path=DEFAULT_TRADES):
    """strategy_id -> list of trade rows (from all_trades.json)."""
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    if isinstance(rows, dict):
        for key in ("trades", "rows", "data"):
            if isinstance(rows.get(key), list):
                rows = rows[key]
                break
    by = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        sid = r.get("strategy_id") or r.get("strategy") or r.get("id")
        if sid:
            by.setdefault(sid, []).append(r)
    return by


def trades_for(strategy, all_trades):
    """all_trades rows for the id, falling back to the hub's evidence ledger."""
    sid = strategy.get("id")
    rows = all_trades.get(sid)
    if rows:
        return rows, "all_trades"
    ev = strategy.get("evidence") or {}
    return list(ev.get("trades") or []), "evidence.trades"


def _ordered(trades):
    keep = [t for t in trades if isinstance(t, dict) and _num(t.get("net_pct")) and entry_key(t)]
    return sorted(keep, key=entry_key)


# ---------------------------------------------------------------------------
# the repo's OOS rule
# ---------------------------------------------------------------------------
def gated_split(trades, frac=0.6):
    """The gated chronological holdout (see module docstring).

    Returns ``{"cutoff", "cut_frac", "is_trades", "oos_trades", "excluded_is"}``
    or None when the ledger is too small to split.
    """
    tr = _ordered(trades)
    if len(tr) < MIN_TRADES:
        return None
    for f in (frac,) + tuple(x for x in CUT_FRACTIONS if x != frac):
        cut = int(len(tr) * f)
        if cut <= 0 or cut >= len(tr):
            continue
        cutoff = entry_key(tr[cut])[:10]
        ins = [t for t in tr[:cut] if (exit_key(t) or "")[:10] < cutoff]
        oos = tr[cut:]
        if len(oos) >= MIN_SIDE and len(ins) >= MIN_SIDE:
            return {
                "cutoff": cutoff,
                "cut_frac": round(f, 2),
                "is_trades": ins,
                "oos_trades": oos,
                "excluded_is": cut - len(ins),
            }
    return None


# ---------------------------------------------------------------------------
# statistics (the hub's definitions)
# ---------------------------------------------------------------------------
def max_drawdown(vals):
    """Peak-to-trough of the additive cumulative net curve, in the given order."""
    equity = peak = worst = 0.0
    for v in vals:
        equity += v
        if equity > peak:
            peak = equity
        if peak - equity > worst:
            worst = peak - equity
    return worst


def stats(vals):
    vals = [float(v) for v in vals]
    n = len(vals)
    if n == 0:
        return {"n": 0, "mean": None, "median": None, "sd": None, "t": None,
                "win_rate": None, "pf": None, "max_dd": None}
    mean = statistics.mean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if n > 1 and sd > 0 else None
    wins = sum(v for v in vals if v > 0)
    loss = abs(sum(v for v in vals if v <= 0))
    return {
        "n": n,
        "mean": round(mean, 4),
        "median": round(statistics.median(vals), 4),
        "sd": round(sd, 4),
        "t": round(t, 4) if t is not None else None,
        "win_rate": round(100.0 * sum(1 for v in vals if v > 0) / n, 2),
        "pf": round(wins / loss, 4) if loss else None,
        "max_dd": round(max_drawdown(vals), 4),
    }


def per_year(trades):
    groups = {}
    for t in _ordered(trades):
        groups.setdefault(entry_key(t)[:4], []).append(t["net_pct"])
    return {y: stats(v) for y, v in sorted(groups.items())}


# ---------------------------------------------------------------------------
# per-strategy summary
# ---------------------------------------------------------------------------
def summarise(strategy, all_trades):
    sid = strategy.get("id")
    trades, source = trades_for(strategy, all_trades)
    ordered = _ordered(trades)
    split = gated_split(ordered)
    out = {
        "strategy": sid,
        "name": strategy.get("name"),
        "asset_class": strategy.get("asset_class"),
        "status": strategy.get("status"),
        "trades_source": source,
        "n_trades": len(ordered),
        "all": stats([t["net_pct"] for t in ordered]),
        "per_year": per_year(ordered),
        "split": None,
        "is": None,
        "oos": None,
    }
    if split:
        out["split"] = {
            "cutoff": split["cutoff"],
            "cut_frac": split["cut_frac"],
            "excluded_is": split["excluded_is"],
        }
        out["is"] = stats([t["net_pct"] for t in split["is_trades"]])
        out["oos"] = stats([t["net_pct"] for t in split["oos_trades"]])
    return out


# ---------------------------------------------------------------------------
# validate: computed vs recorded
# ---------------------------------------------------------------------------
def _compare(block, computed, recorded, fields):
    findings = []
    for ckey, rkey, tol in fields:
        have = recorded.get(rkey) if isinstance(recorded, dict) else None
        got = computed.get(ckey) if isinstance(computed, dict) else None
        if have is None:
            continue
        if got is None:
            findings.append({"block": block, "field": rkey, "recorded": have,
                             "computed": None, "delta": None, "tolerance": tol,
                             "drift": True, "reason": "computed missing"})
            continue
        delta = float(got) - float(have)
        drift = abs(delta) > tol
        findings.append({"block": block, "field": rkey, "recorded": have,
                         "computed": got, "delta": round(delta, 4),
                         "tolerance": tol, "drift": drift})
    return findings


def validate(strategy, summary):
    """Diff a summary against the hub's recorded stats. Returns a list of findings."""
    if summary["all"]["n"] == 0:
        # the row publishes stats but neither all_trades nor its evidence carries
        # a usable ledger -- nothing to reproduce, so not a drift
        return [{"block": "ALL", "field": "n",
                 "recorded": (strategy.get("evidence") or {}).get("n"),
                 "computed": 0, "delta": None, "tolerance": 0, "drift": False,
                 "reason": "no trade ledger -- not evaluable"}]
    findings = []
    findings += _compare("ALL", summary["all"], strategy.get("evidence") or {}, ALL_FIELDS)
    oos = strategy.get("oos")
    if isinstance(oos, dict):
        findings += _compare("IS", summary["is"], oos, IS_FIELDS)
        findings += _compare("OOS", summary["oos"], oos, OOS_FIELDS)
        split = summary.get("split") or {}
        if oos.get("cutoff") is not None and split.get("cutoff") != oos.get("cutoff"):
            findings.append({"block": "SPLIT", "field": "cutoff",
                             "recorded": oos.get("cutoff"),
                             "computed": split.get("cutoff"), "delta": None,
                             "tolerance": 0, "drift": True})
    return findings


# ---------------------------------------------------------------------------
# optional DSR / PBO -- reuse the repo's implementations
# ---------------------------------------------------------------------------
def _tool_import(name):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return __import__(name)


def dsr_block(nets, n_trials):
    mod = _tool_import("dsr_v2")
    res = mod.deflated_sharpe([float(x) for x in nets], int(n_trials))
    return {"n_trials": int(n_trials), "result": res}


def pbo_block(all_trades, hub_count, reps, seed, rows_min=30, n_blocks=10):
    try:
        import pandas as pd  # noqa: F401
        mod = _tool_import("pbo_permutation_null")
    except Exception as exc:  # noqa: BLE001 - optional path
        return {"available": False, "reason": "import failed: %s" % exc}
    rows = []
    for sid, trades in all_trades.items():
        for t in trades:
            if t.get("entry_ts") and t.get("exit_ts") and _num(t.get("net_pct")):
                rows.append({"strategy_id": sid, "entry_ts": t["entry_ts"],
                             "exit_ts": t["exit_ts"], "net_pct": float(t["net_pct"])})
    if len({r["strategy_id"] for r in rows}) < 2:
        return {"available": False,
                "reason": "PBO is a cross-strategy harness; select >=2 strategies (use --all)"}
    df = pd.DataFrame(rows)
    for col in ("entry_ts", "exit_ts"):
        df[col] = pd.to_datetime(df[col], errors="coerce", utc=True).dt.tz_localize(None)
    df = df.dropna(subset=["entry_ts", "exit_ts", "net_pct"])
    res = mod.analyse(df, hub_count, rows_min, n_blocks, 0.0, "exit_ts", reps, seed)
    obs = res.get("observed") or {}
    return {"available": True, "pbo": obs.get("pbo"),
            "combinations": obs.get("combinations"),
            "p_per_split": obs.get("p_per_split"), "p_global": obs.get("p_global"),
            "rows_complete": (res.get("universe") or {}).get("rows_complete"),
            "impl": "tools/pbo_permutation_null.py::analyse"}


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
SPLIT_ORDER = ("ALL", "IS", "OOS")


def _fmt(v, width=8):
    if v is None:
        return "-".rjust(width)
    if isinstance(v, float):
        return ("%.2f" % v).rjust(width)
    return str(v).rjust(width)


def render_strategy(summary, findings=None, dsr=None):
    lines = []
    head = "%s  %s" % (summary["strategy"], summary.get("name") or "")
    lines.append("=== " + head.strip())
    if summary["split"]:
        sp = summary["split"]
        lines.append("OOS rule: gated chronological split  cut_frac=%.2f  cutoff=%s  "
                     "(IS drops %d trade(s) still open at cutoff)"
                     % (sp["cut_frac"], sp["cutoff"], sp["excluded_is"]))
    else:
        lines.append("OOS rule: not applied (fewer than %d usable trades or no valid split)"
                     % MIN_TRADES)
    lines.append("%-5s %5s %7s %7s %8s %8s %8s %8s %8s"
                 % ("split", "n", "win%", "PF", "mean%", "median%", "t", "maxDD%", "sd%"))
    blocks = [("ALL", summary["all"]), ("IS", summary["is"]), ("OOS", summary["oos"])]
    for label, st in blocks:
        st = st or {}
        lines.append("%-5s %5s %7s %7s %8s %8s %8s %8s %8s"
                     % (label, _fmt(st.get("n"), 5), _fmt(st.get("win_rate"), 7),
                        _fmt(st.get("pf"), 7), _fmt(st.get("mean"), 8),
                        _fmt(st.get("median"), 8), _fmt(st.get("t"), 8),
                        _fmt(st.get("max_dd"), 8), _fmt(st.get("sd"), 8)))
    if summary.get("per_year"):
        lines.append("per year (ALL):")
        for year, st in summary["per_year"].items():
            lines.append("  %s n=%-4s mean=%8s t=%8s PF=%7s win%%=%6s"
                         % (year, st["n"], _fmt(st["mean"], 8), _fmt(st["t"], 8),
                            _fmt(st["pf"], 7), _fmt(st["win_rate"], 6)))
    if findings is not None:
        drift = [f for f in findings if f["drift"]]
        if not drift:
            lines.append("validate: OK -- every recorded statistic reproduces within tolerance")
        else:
            lines.append("validate: %d DRIFT(s)" % len(drift))
            for f in drift:
                lines.append("  %-5s %-12s recorded=%-10s computed=%-10s delta=%s (tol %s)"
                             % (f["block"], f["field"], f["recorded"], f["computed"],
                                f["delta"], f["tolerance"]))
    if dsr is not None:
        res = dsr.get("result") or {}
        if res:
            lines.append("dsr: %.4f  (sharpe=%.4f sr0=%.4f n=%d trials=%d)"
                         % (res["dsr"], res["sharpe"], res["sr0"], res["n"],
                            res["n_trials"]))
        else:
            lines.append("dsr: not computable (need n >= 2 and trials >= 2)")
    return "\n".join(lines)


def render_compact(summaries):
    lines = ["%-28s %5s %7s %7s %8s %6s %8s %8s %7s"
             % ("strategy", "n", "mean%", "t", "PF", "oos_n", "oos_mean", "oos_t", "oos_PF")]
    for s in summaries:
        a = s["all"]
        o = s["oos"] or {}
        lines.append("%-28s %5s %7s %7s %8s %6s %8s %8s %7s"
                     % (s["strategy"][:28], _fmt(a.get("n"), 5), _fmt(a.get("mean"), 7),
                        _fmt(a.get("t"), 7), _fmt(a.get("pf"), 8),
                        _fmt(o.get("n"), 6), _fmt(o.get("mean"), 8),
                        _fmt(o.get("t"), 8), _fmt(o.get("pf"), 7)))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _select(hub, all_trades, strategy_id, run_all):
    if run_all:
        return hub
    for s in hub:
        if s.get("id") == strategy_id:
            return [s]
    # allow an id that only exists in the trade ledger
    if strategy_id in all_trades:
        return [{"id": strategy_id, "name": None, "asset_class": None, "status": None}]
    raise SystemExit("unknown strategy id %r (not in the hub or all_trades)" % strategy_id)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("strategy", nargs="?", help="strategy id, e.g. CR-01")
    ap.add_argument("--all", action="store_true", help="run every strategy in the hub")
    ap.add_argument("--hub", default=DEFAULT_HUB, help="strategies_hub.json path")
    ap.add_argument("--trades", default=DEFAULT_TRADES, help="all_trades.json path")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--validate", action="store_true",
                    help="diff computed stats against the hub's recorded stats")
    ap.add_argument("--dsr", action="store_true",
                    help="deflated Sharpe via tools/dsr_v2.py (no math copied)")
    ap.add_argument("--pbo", action="store_true",
                    help="PBO via tools/pbo_permutation_null.py (cross-strategy; use --all)")
    ap.add_argument("--pbo-reps", type=int, default=500, help="PBO permutations (default 500)")
    ap.add_argument("--seed", type=int, default=20261207, help="PBO permutation seed")
    ap.add_argument("--trials", type=int, default=None,
                    help="trial count for --dsr (default: the row's dsr_trials, else hub size)")
    args = ap.parse_args(argv)

    if not args.all and not args.strategy:
        ap.error("give a strategy id or --all")

    hub = load_hub(args.hub)
    all_trades = load_trades(args.trades)
    selected = _select(hub, all_trades, args.strategy, args.all)

    summaries = []
    findings_by = {}
    dsr_by = {}
    for s in selected:
        summary = summarise(s, all_trades)
        summaries.append(summary)
        if args.validate:
            findings_by[s["id"]] = validate(s, summary)
        if args.dsr:
            ev = s.get("evidence") or {}
            trials = args.trials or ev.get("dsr_trials") or len(hub)
            trades, _src = trades_for(s, all_trades)
            nets = [t["net_pct"] for t in _ordered(trades)]
            dsr_by[s["id"]] = dsr_block(nets, trials)

    pbo = None
    if args.pbo:
        pbo = pbo_block(all_trades, len(hub), args.pbo_reps, args.seed)

    if args.json:
        payload = {"strategies": summaries}
        if args.validate:
            payload["validation"] = findings_by
        if args.dsr:
            payload["dsr"] = dsr_by
        if pbo is not None:
            payload["pbo"] = pbo
        print(json.dumps(payload, indent=1, default=str))
        return 0

    if args.all and not (args.validate or args.dsr):
        print(render_compact(summaries))
    else:
        chunks = []
        for s in summaries:
            chunks.append(render_strategy(
                s, findings_by.get(s["strategy"]) if args.validate else None,
                dsr_by.get(s["strategy"]) if args.dsr else None))
        print("\n\n".join(chunks))

    if args.validate and args.all:
        drifted = [sid for sid, fs in findings_by.items() if any(f["drift"] for f in fs)]
        print("\nvalidate summary: %d/%d strategies drifted"
              % (len(drifted), len(findings_by)))
    if pbo is not None:
        if pbo.get("available"):
            print("\nPBO: %.4f  combinations=%s  p_per_split=%s  rows_complete=%s  (%s)"
                  % (pbo["pbo"], pbo["combinations"], pbo["p_per_split"],
                     pbo["rows_complete"], pbo["impl"]))
        else:
            print("\nPBO: not run -- %s" % pbo["reason"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
