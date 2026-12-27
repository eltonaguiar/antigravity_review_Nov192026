#!/usr/bin/env python3
"""One declared cost per row, applied to every trade, on every published statistic.

The defect this closes
----------------------
A hub row declares ``cost_bps_rt``. Its published statistics (mean net %, t, PF,
win rate, IS/OOS means, the gated holdout, the annualised figure) are recomputed
from per-trade ``net_pct`` values that the row's engine emitted at *its own* cost
assumption. Nothing ties the two together, so a row can declare 25 bps while its
evidence was measured at 8, or declare 10 while the engine charged 20. The card
that produced this tool (t_59dd65e5) listed 20 such rows; measured against the
hub's own embedded ledgers the real set is 27, because the canonical export the
earlier scan read carries gross_pct on fewer rows than the hub does.

The rule (see docs/review_2026-12-07/COST_BASIS_RESTATEMENT.md)
----------------------------------------------------------------
R1  basis = max(declared cost_bps_rt, cost the ledger was actually emitted at).
R2  net_pct = gross_pct - basis/100 on EVERY trade. Never a subset.
R3  measured > declared: the declaration is corrected UP to the measurement and
    the evidence keeps its numbers. Lowering the reported cost back to the
    declaration would make the row look better than the evidence measured it.
R4  declared > measured: the evidence is repriced at the declaration (stricter).
    A declared cost is never lowered to match an applied one.

So the published figure is never better than the measurement, and no declared
cost ever moves down. ``max()`` makes that a one-line invariant.

Evidence per row
----------------
``applied`` is measured as the row's own gross-minus-net residue when every
trade carries gross_pct (uniform to the 4th decimal on all of them). For the 5
rows whose ledger has no gross_pct, it is taken from the row's declared
``code_path`` constant - and that is stamped on the block as
``gross_available: false`` so nobody reads it as a per-trade measurement. For
FU_MULTI_TREND the constant is also cross-checked against the ledger's own
entry/exit prices (40/40 trades resolve to exactly -10.0 bps).
PC_JANUARY_MICROCAP is the one no-gross row whose declaration is above the
measured cost, so its evidence is repriced with the engine's own arithmetic
(net = gross - COST, so gross = net + COST) rather than from a gross column.

Usage
  python tools/cost_basis_restatement.py            # measure, write JSON + MD
  python tools/cost_basis_restatement.py --apply    # republish rows + ledger
  python tools/cost_basis_restatement.py --check    # exit 1 if any row publishes
                                                    # a statistic on a basis its
                                                    # declaration contradicts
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
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
SUMMARY = os.path.join(ROOT, "docs", "strategies.json")
EXPORT = os.path.join(ROOT, "docs", "all_trades.json")
LEDGER = os.path.join(ROOT, "docs", "all_trades_canonical.json")
CANONICALISER = os.path.join(ROOT, "tools", "canonicalize_ledger.py")
OUT_JSON = os.path.join(ROOT, "docs", "review_2026-12-07", "cost_basis_restatement.json")
OUT_MD = os.path.join(ROOT, "docs", "review_2026-12-07", "COST_BASIS_RESTATEMENT.md")
ARTIFACT_REL = "docs/review_2026-12-07/cost_basis_restatement.json"

#: The DSR mint lives in one place. A restatement republishes net_pct, which
#: invalidates the deflated Sharpe minted from the old ledger, so apply() calls
#: the same implementation the hub repair tool uses rather than a second copy.
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from dsr_mint import remint_payload as _remint_dsr_payload  # noqa: E402
import cluster_mint  # noqa: E402  (the single cluster mint)
import hub_freshness as HF  # noqa: E402  (owns the hub's freshness stamp)

#: A basis contradiction is a whole-basis-point-scale difference. Rows whose
#: gross_pct was reconstructed from prices (PC-01_rv5, PC-11_rsi50) sit up to
#: 0.58 bps away from their declared cost per trade and mean 29.42/30.08 bps -
#: that is reconstruction noise, not a different basis. Anything beyond 1 bp is
#: a different cost convention and fails the gate.
IDENTITY_TOL_BPS = 1.0
#: Per-trade identity after the published values are rounded to 4 decimals
#: (1e-4 percent = 0.01 bps), so a restated trade cannot fail on rounding.
EXACT_TOL_PCT = 1.0001e-4
#: Published statistic vs its recomputation from the row's own published trades.
STAT_TOL = 0.005
GRID = (0, 2, 4, 5, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 100)
TARGET_T = 2.0

#: The adjudication table. ``applied`` is the cost the evidence was emitted at;
#: it is re-measured from the row's own trades at run time whenever they carry
#: gross_pct, and this value is asserted against that measurement so a silent
#: re-render cannot move a basis.
DECISIONS = {
    # ---- declared > measured: evidence repriced at the declaration (stricter)
    "E1-MIMO": dict(declared=30, applied=2.66, direction="repriced_stricter",
                    applied_source="hub gross-minus-net (mixed 0/10 bps emission)",
                    evidence="t_ef91fc71: declared 30, ledger carried 0 bps on 124/169 "
                             "trades and 10 on 45 (mean 2.66)"),
    "OP-10": dict(declared=25, applied=8.0, direction="repriced_stricter",
                  applied_source="hub gross-minus-net, uniform on 518/518 trades",
                  evidence="row rule names no cost; 25 is the only declaration"),
    "S1-MIMO": dict(declared=30, applied=20.0, direction="repriced_stricter",
                    applied_source="hub gross-minus-net, uniform on 246/246 trades",
                    evidence="rule says 'costs symmetric'; 30 is the only figure"),
    "HRV-EQU-1": dict(declared=10, applied=5.0, direction="repriced_stricter",
                      applied_source="hub gross-minus-net, uniform on 233/233 trades",
                      evidence="row rule text says '5bps rt' and the engine charged 5; the "
                               "registry declares 10 (EQUITY class default). The declared "
                               "figure is kept because a cost is never lowered, and the 5 bps "
                               "variant is carried in the sensitivity grid"),
    "EQ-06": dict(declared=10, applied=8.0, direction="repriced_stricter",
                  applied_source="hub gross-minus-net, uniform on 248/248 trades",
                  evidence="row rule names no cost; 10 is the only declaration"),
    "EQ-07": dict(declared=10, applied=8.0, direction="repriced_stricter",
                  applied_source="hub gross-minus-net, uniform on 56/56 trades",
                  evidence="row rule names no cost; 10 is the only declaration"),
    "PC_JANUARY_MICROCAP": dict(declared=15, applied=10.0, direction="repriced_stricter",
                                applied_source="code_path backtest_unblock_free.py:9 "
                                               "(COST = 0.0005*2 = 10 bps, #5bps per side), "
                                               "charged at :188",
                                evidence="ledger has no gross_pct; the engine's constant is the "
                                         "only measurement of what was applied, and the declared "
                                         "15 is above it"),
    "HERMES-N01": dict(declared=10, applied=5.0, direction="repriced_stricter",
                       applied_source="hub gross-minus-net, uniform on 841/841 trades",
                       evidence="submission declares 5 and the engine charged 5; the hub row "
                                "was rendered at 10 (EQUITY class default)"),
    "HERMES-N03": dict(declared=12, applied=10.0, direction="repriced_stricter",
                       applied_source="hub gross-minus-net, uniform on 637/637 trades",
                       evidence="submission declares 12, engine charged 10"),
    "HERMES-N05": dict(declared=60, applied=20.0, direction="repriced_stricter",
                       applied_source="hub gross-minus-net, uniform on 125/125 trades",
                       evidence="submission declares 60 (memecoin stress cost), engine charged 20"),
    "HERMES-N06": dict(declared=25, applied=20.0, direction="repriced_stricter",
                       applied_source="hub gross-minus-net, uniform on 194/194 trades",
                       evidence="submission declares 25, engine charged 20"),
    "HERMES-N07": dict(declared=10, applied=5.0, direction="repriced_stricter",
                       applied_source="hub gross-minus-net, uniform on 407/407 trades",
                       evidence="submission declares 10, engine charged 5"),
    "HERMES-CRYPTO-ALT-CROSS-MOM": dict(
        declared=20, applied=2.0, direction="repriced_stricter",
        applied_source="hub gross-minus-net, uniform on 361/361 trades",
        evidence="declared 20; engine charged 2 - the widest under-measurement on the board"),
    "HERMES-CRYPTO-ETHBTC-RATIO-MR": dict(
        declared=20, applied=2.0, direction="repriced_stricter",
        applied_source="hub gross-minus-net, uniform on 75/75 trades",
        evidence="declared 20; engine charged 2"),
    "HEN-Z_FADE_200_09_VIX25": dict(declared=4, applied=3.0, direction="repriced_stricter",
                                    applied_source="hub gross-minus-net, uniform on 144/144 trades",
                                    evidence="declared 4; engine charged 3"),
    # ---- measured > declared: declaration corrected up, evidence unchanged
    "HRV-MEM-1": dict(declared=10, applied=20.0, direction="declaration_corrected_to_measured",
                      applied_source="hub gross-minus-net, uniform on 164/164 trades",
                      evidence="row rule text says '20bps rt' and tools/hrv_ledger_recovery.py:218 "
                               "charges 20; the 10 in the registry is the transcription error"),
    "HRV-OPT-1": dict(declared=10, applied=20.0, direction="declaration_corrected_to_measured",
                      applied_source="hub gross-minus-net, uniform on 136/136 trades",
                      evidence="row rule text says '20bps rt' and tools/hrv_ledger_recovery.py:223 "
                               "charges 20"),
    "HERMES-04": dict(declared=5, applied=10.0, direction="declaration_corrected_to_measured",
                      applied_source="per-trade cost_bps_rt stamp (10) on 516/516 trades",
                      evidence="rule silent, engine (tools/poc/) absent from origin/main, so the "
                               "only measurement is the per-trade stamp: declaration understated"),
    "HERMES-EQUITY-EARNINGS-GAP-FADE": dict(
        declared=5, applied=10.0, direction="declaration_corrected_to_measured",
        applied_source="hub gross-minus-net, uniform on 294/294 trades",
        evidence="code_path tools/hermes_batch1_backtests.py:153 documents "
                 "'COST_RT = 0.10 # 5bps per side, 10bps RT' and charges 10 while "
                 "stamping cost_bps_rt=5: the field is a per-side figure"),
    "HERMES-CRYPTO-FUNDING-CARRY": dict(
        declared=2, applied=4.0, direction="declaration_corrected_to_measured",
        applied_source="hub gross-minus-net, uniform on 429/429 trades",
        evidence="code_path tools/hermes_batch1_backtests.py:62 documents "
                 "'COST_RT = 0.04 # 2bps per side, 4bps round trip' and charges 4 while "
                 "stamping cost_bps_rt=2: the field is a per-side figure"),
    "CR_BTC_DOMINANCE_ROTATION": dict(
        declared=10, applied=20.0, direction="declaration_corrected_to_measured",
        applied_source="code_path backtest_unblock_free.py:225 (ret = ... - 0.002 = 20 bps)",
        evidence="ledger has no gross_pct; the engine charges a flat 0.002 (20 bps) per round "
                 "trip, double the declared 10"),
    "FU_MULTI_TREND": dict(
        declared=8, applied=10.0, direction="declaration_corrected_to_measured",
        applied_source="code_path alpha_engine/backtest_batch9_bond_futures.py:16 "
                       "(COST_BPS = 5, charged COST_BPS*2/10000*100 = 10 bps); cross-checked "
                       "against the ledger's own entry/exit prices: 40/40 trades = exactly 10 bps",
        evidence="declared 8; engine charges 5 bps per side = 10 round trip, and the ledger's "
                 "prices confirm it"),
    "FX_CARRY_LONG_HIGH_YIELD": dict(
        declared=2, applied=10.0, direction="declaration_corrected_to_measured",
        applied_source="code_path backtest_unblock_free.py:9 "
                       "(COST = 0.0005*2 = 10 bps, #5bps per side), charged at :89/:103",
        evidence="declared 2 is a per-side figure; the engine charges 10 bps round trip"),
    "FX_TRIANGULAR_RELATIVE_VALUE": dict(
        declared=2, applied=10.0, direction="declaration_corrected_to_measured",
        applied_source="code_path backtest_unblock_free.py:9, charged at :139/:145",
        evidence="declared 2 is a per-side figure; the engine charges 10 bps round trip"),
    "HERMES-N04": dict(declared=6, applied=10.0, direction="declaration_corrected_to_measured",
                       applied_source="hub gross-minus-net, uniform on 625/625 trades",
                       evidence="declared 6, engine charged 10; raising the declaration is the "
                                "only correction that does not flatter the row"),
    "HNB4-FUT-GAP-REV": dict(declared=2, applied=4.0, direction="declaration_corrected_to_measured",
                             applied_source="hub gross-minus-net, uniform on 234/234 trades",
                             evidence="declared 2, engine charged 4 (2 bps per side)"),
    "HNB4-PENNY-DIPBUY": dict(declared=30, applied=60.0, direction="declaration_corrected_to_measured",
                              applied_source="hub gross-minus-net, uniform on 347/347 trades",
                              evidence="declared 30, engine charged 60; the measurement is the "
                                       "more conservative figure and is kept"),
    # ---- already at the declared basis (the ledger's cost STAMP was the defect)
    "KYT-01": dict(declared=20, applied=20.0, direction="already_at_declared",
                   applied_source="hub gross-minus-net, uniform on 289/289 trades",
                   evidence="evidence was already at 20 bps; the trade-level cost_bps_rt stamp "
                            "said 0, which is what the earlier scan read"),
    "KYT-02": dict(declared=20, applied=20.0, direction="already_at_declared",
                   applied_source="hub gross-minus-net, uniform on 273/273 trades",
                   evidence="already at 20 bps; the ledger stamp said 0"),
    "KYT-03": dict(declared=20, applied=20.0, direction="already_at_declared",
                   applied_source="hub gross-minus-net, uniform on 246/246 trades",
                   evidence="already at 20 bps; the ledger stamp said 0"),
    "KYT-04": dict(declared=20, applied=20.0, direction="already_at_declared",
                   applied_source="hub gross-minus-net, uniform on 157/157 trades",
                   evidence="already at 20 bps; the ledger stamp said 0"),
    "CM-02": dict(declared=12, applied=12.0, direction="already_at_declared",
                  applied_source="hub gross-minus-net, uniform on 894/894 trades",
                  evidence="already at 12 bps; the ledger stamp said 0"),
    "HERMES-N08": dict(declared=5, applied=5.0, direction="already_at_declared",
                       applied_source="hub gross-minus-net, uniform on 36/36 trades",
                       evidence="already at 5 bps; the ledger stamp said 0"),
    "FX-05": dict(declared=4, applied=4.0, direction="already_at_declared",
                  applied_source="hub gross-minus-net, uniform on 933/933 trades",
                  evidence="already at 4 bps; the ledger stamp said 0"),
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _sha(path):
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _entry_key(t):
    for k in ("entry_ts", "entry_date", "signal_ts", "entry_utc"):
        v = t.get(k)
        if v:
            return str(v)
    return None


def _exit_key(t):
    for k in ("exit_ts", "exit_date", "exit_utc"):
        v = t.get(k)
        if v:
            return str(v)
    return None


def _dts(x):
    if not x:
        return None
    s = str(x).replace("Z", "+00:00")
    try:
        return datetime.datetime.fromisoformat(s)
    except ValueError:
        try:
            return datetime.datetime.strptime(s[:10], "%Y-%m-%d")
        except ValueError:
            return None


def _format_of(path):
    """(kind, indent, trailing_newline) of the JSON already in the file.

    docs/strategies_hub.json has been written both ways in this repo's history
    (one compact line, and an indent=1 rewrite of 1.5M lines). Rewriting it in
    the other shape turns every unrelated row into a diff line, so the writer
    preserves whatever shape the file has and lets the caller prove the change
    is confined to the rows it touched.
    """
    if not os.path.exists(path):
        return "compact", None, False
    with open(path, encoding="utf-8", newline="") as fh:
        head = fh.read(4096)
        fh.seek(0)
        trailing = fh.read()[-1:] == "\n"
    if head.count("\n") == 0:
        return "compact", None, trailing
    second = head.split("\n")[1] if "\n" in head else ""
    lead = len(second) - len(second.lstrip(" "))
    return "indent", (lead or 1), trailing


def _serialise_like(obj, kind, indent, trailing):
    if kind == "compact":
        text = json.dumps(obj, ensure_ascii=True, separators=(",", ":"))
    else:
        text = json.dumps(obj, ensure_ascii=True, indent=indent)
    if trailing and not text.endswith("\n"):
        text += "\n"
    return text


def _write_atomic(path, text, tries=6):
    """Write a 27 MB single-line JSON in one atomic replace.

    A direct in-place rewrite of strategies_hub.json intermittently fails on this
    host with OSError 22 while a scanner holds the file; the temp-file replace is
    both atomic for readers and retryable.
    """
    import time
    d = os.path.dirname(path)
    tmp = os.path.join(d, ".%s.tmp-%d" % (os.path.basename(path), os.getpid()))
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    last = None
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:          # scanner / indexer lock on Windows
            last = exc
            time.sleep(0.4 * (i + 1))
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise last


def load_hub():
    return json.load(open(HUB, encoding="utf-8"))


def load_summary():
    return json.load(open(SUMMARY, encoding="utf-8"))


def rows_by_id(payload):
    return {s.get("id"): s for s in payload.get("strategies") or []}


def trades_of(row):
    return list((row.get("evidence") or {}).get("trades") or [])


def declared_of(row):
    c = row.get("cost_bps_rt")
    if not _num(c):
        c = (row.get("evidence") or {}).get("cost_bps_rt")
    return float(c) if _num(c) else None


def measured_applied(row, rec):
    """The cost the row's evidence was actually emitted at, in bps.

    Measured from the row's own trades when every one carries gross_pct: the
    gross-minus-net residue is the cost the engine charged. When it does not, the
    decision table carries the engine constant (and says where it came from).
    """
    tr = trades_of(row)
    gross = [t for t in tr if _num(t.get("gross_pct"))]
    net = [t for t in tr if _num(t.get("net_pct"))]
    if tr and len(gross) == len(tr) and len(net) == len(tr):
        diffs = [(t["gross_pct"] - t["net_pct"]) * 100.0 for t in tr]
        mean = statistics.mean(diffs)
        spread = max(diffs) - min(diffs)
        # A mixed emission (E1-MIMO) is still a single measurable figure: the mean.
        return round(mean, 4), ("hub gross-minus-net, uniform on %d/%d trades"
                                % (len(tr), len(tr)) if spread <= 0.02 else
                                "hub gross-minus-net, mixed emission (spread %.2f bps) on %d trades"
                                % (spread, len(tr))), True
    return float(rec["applied"]), rec["applied_source"], False


def basis_of(rec):
    """R1: the published basis is the higher of the declaration and the measurement."""
    return max(float(rec["declared"]), float(rec["applied"]))


def restated_net(t, applied_bps, basis_bps):
    """R2: net = gross - basis/100, on this trade. Falls back to the engine's own
    arithmetic (net + applied - basis) only when the row has no gross column."""
    if _num(t.get("gross_pct")):
        return round(t["gross_pct"] - basis_bps / 100.0, 4)
    if _num(t.get("net_pct")):
        return round(t["net_pct"] + (applied_bps - basis_bps) / 100.0, 4)
    return t.get("net_pct")


def restate_trades(trades, applied_bps, basis_bps):
    out = []
    for t in trades:
        w = dict(t)
        w["net_pct"] = restated_net(t, applied_bps, basis_bps)
        w["cost_bps_rt"] = basis_bps
        out.append(w)
    return out


# ---------------------------------------------------------------------------
# statistics - the same definitions the hub publishes
# ---------------------------------------------------------------------------
def stats(vals):
    n = len(vals)
    if n == 0:
        return {"n": 0, "mean_pct": None, "t": None, "sd_pct": None,
                "winrate_pct": None, "pf": None}
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    t = m / (sd / math.sqrt(n)) if n > 1 and sd > 0 else None
    wins = sum(v for v in vals if v > 0)
    loss = abs(sum(v for v in vals if v <= 0))
    return {"n": n, "mean_pct": round(m, 4), "sd_pct": round(sd, 4),
            "t": round(t, 3) if t is not None else None,
            "winrate_pct": round(100.0 * sum(1 for v in vals if v > 0) / n, 2),
            "pf": round(wins / loss, 2) if loss else None}


def _t(xs):
    n = len(xs)
    if n < 2:
        return None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return mu / ((var / n) ** 0.5) if var > 0 else None


def clustered(trades):
    """Entry-date clustered t - ONE mint: tools/cluster_mint.py.

    This used to be a second, hand-written copy of the clustering key list, and
    it fell behind the ledgers exactly the way upstream's did: it read
    entry_ts/signal_ts/exit_ts/entry_utc/exit_utc and never `entry_date`, so a
    date-stamped ledger became one empty-day bucket and this gate recomputed
    t=None for a row that publishes a real clustered t (it then reported
    "published on a basis its declaration contradicts" on 6 re-minted rows).
    Delegating keeps one implementation, and `entry_date` is in the key family.
    """
    cs = cluster_mint.clustered_stats(trades)
    return {"t": cs.get("t_clustered"), "n_clusters": cs.get("n_clusters", 0)}


def overlap(trades):
    """Non-overlapping effective t - hub's tools/strategy_hub.py:overlap_stats()."""
    rows = []
    for t in trades:
        if not _num(t.get("net_pct")):
            continue
        e = _dts(t.get("entry_ts") or t.get("signal_ts") or t.get("entry_utc"))
        x = _dts(t.get("exit_ts") or t.get("exit_utc"))
        if e is None or x is None:
            continue
        rows.append((e, x, float(t["net_pct"])))
    if len(rows) < 20:
        return None
    rows.sort(key=lambda r: (r[0], r[1]))
    by_day = {}
    for e, x, p in rows:
        by_day.setdefault(e.date(), []).append((x, p))
    if len(by_day) < 20:
        return None
    series, holds_all = [], []
    for d in sorted(by_day):
        legs = by_day[d]
        hs = sorted((x.date() - d).days for x, _p in legs if (x.date() - d).days > 0)
        holds_all.extend(hs)
        series.append((d, hs[len(hs) // 2] if hs else 0,
                       sum(p for _x, p in legs) / len(legs)))
    if not holds_all:
        return None
    holds_all.sort()
    hold = holds_all[len(holds_all) // 2]
    gaps = sorted((series[i][0] - series[i - 1][0]).days for i in range(1, len(series)))
    gaps = [g for g in gaps if g > 0]
    if not gaps or hold < 3:
        return None
    gap = gaps[len(gaps) // 2]
    if hold <= 2 * gap:
        return None
    keep, last = [], None
    for d, _h, p in series:
        if last is None or (d - last).days >= hold:
            keep.append(p)
            last = d
    if len(keep) < 10:
        return None
    mu = sum(keep) / len(keep)
    var = sum((v - mu) ** 2 for v in keep) / (len(keep) - 1)
    return {"n": len(keep), "mean": mu,
            "t": mu / ((var / len(keep)) ** 0.5) if var > 0 else None,
            "hold_days": hold, "entry_gap_days": gap,
            "factor": round(hold / gap, 1)}


def headline_t(trades):
    """The precedence the hub's reclassify_from_trades() publishes: overlap-adjusted
    when the ledger has that shape, else entry-date clustered, else no t."""
    iid = _t([float(t["net_pct"]) for t in trades if _num(t.get("net_pct"))])
    ov = overlap(trades)
    cs = clustered(trades)
    if ov and ov.get("t") is not None:
        return round(ov["t"], 2), "overlap-adjusted", ov
    if cs.get("t") is not None:
        return round(cs["t"], 2), "entry-date clustered", None
    if cs.get("n_clusters") == 1:
        return None, "undefined (single entry-date cluster)", None
    return (round(iid, 2) if iid is not None else None), "trade-level (no trade carries a date)", None


def fixed_split(trades):
    is_ = [float(t["net_pct"]) for t in trades
           if _num(t.get("net_pct")) and str(_entry_key(t) or "")[:10] <= "2018-12-31"]
    oos = [float(t["net_pct"]) for t in trades
           if _num(t.get("net_pct")) and str(_entry_key(t) or "")[:10] >= "2019-01-01"]
    return {"is": stats(is_), "oos": stats(oos)}


def gated_holdout(trades, frac=0.6):
    """The hub's gated chronological holdout - tools/strategy_hub.py:apply_oos_split()."""
    tr = [t for t in trades if _num(t.get("net_pct")) and _entry_key(t)]
    if len(tr) < 40:
        return None
    tr.sort(key=_entry_key)
    for f in (frac, 0.5, 0.55, 0.65, 0.7, 0.75, 0.8):
        cut = int(len(tr) * f)
        if cut <= 0 or cut >= len(tr):
            continue
        cutoff = _entry_key(tr[cut])[:10]
        ins = [t for t in tr[:cut] if str(_exit_key(t) or "")[:10] < cutoff]
        oos = tr[cut:]
        if len(oos) >= 30 and len(ins) >= 30:
            si, so = stats([t["net_pct"] for t in ins]), stats([o for o in (t["net_pct"] for t in oos)])
            cst = clustered(oos)
            ct = cst.get("t")
            fails = []
            if len(oos) < 100:
                fails.append("OOS n %d < 100" % len(oos))
            if so["mean_pct"] is None or so["mean_pct"] <= 0:
                fails.append("OOS mean %+.3f%% <= 0" % (so["mean_pct"] or 0.0))
            if ct is None or ct < 2:
                fails.append("OOS cluster t %s < 2" % (round(ct, 2) if ct else None))
            if so["pf"] is None or so["pf"] < 1.2:
                fails.append("OOS PF %s < 1.2" % so["pf"])
            verdict = "OOS_HOLDS" if not fails else ("OOS_WEAK" if so["mean_pct"] > 0 else "OOS_FAILS")
            return {"cutoff": cutoff, "cut_frac": round(f, 2), "is_n": si["n"],
                    "is_mean_pct": si["mean_pct"], "is_t": si["t"], "n": so["n"],
                    "mean_pct": so["mean_pct"], "t": so["t"],
                    "cluster_t": round(ct, 2) if ct else None, "clusters": cst.get("n_clusters"),
                    "pf": so["pf"], "winrate_pct": so["winrate_pct"], "verdict": verdict,
                    "fails": fails}
    return None


def annualised(trades):
    """The strategy side of the hub's benchmark_stats() compounding."""
    rows = []
    for x in trades:
        if not _num(x.get("net_pct")):
            continue
        e = _dts(_entry_key(x))
        xx = _dts(_exit_key(x))
        d = xx or e
        if d is None:
            continue
        rows.append((e or d, xx or e, float(x["net_pct"])))
    if len(rows) < 5:
        return None, None
    rows.sort(key=lambda r: (r[0], r[1]))
    yrs = (rows[-1][1] - rows[0][0]).days / 365.25
    if yrs <= 0.12:
        return None, None
    holds = sorted((x - e).days for e, x, _ in rows if (x - e).days > 0)
    gaps = sorted((rows[i][0] - rows[i - 1][0]).days for i in range(1, len(rows)))
    gaps = [g for g in gaps if g > 0]
    uniq = len({e.date() for e, _, _ in rows}) == len(rows)
    ovl = bool(uniq and holds and gaps and holds[len(holds) // 2] > 2 * gaps[len(gaps) // 2])
    if ovl:
        hold = holds[len(holds) // 2]
        keep, last = [], None
        for e, _x, pct in rows:
            if last is None or (e - last).days >= hold:
                keep.append(pct)
                last = e
        eq = 1.0
        for pct in keep:
            eq *= (1 + pct / 100.0)
        method = "non-overlapping chain (%d of %d legs)" % (len(keep), len(rows))
    else:
        cohorts = {}
        for e, _ex, pct in rows:
            cohorts.setdefault(e.date().isoformat(), []).append(pct)
        eq = 1.0
        for key in sorted(cohorts):
            pcts = cohorts[key]
            eq *= (1 + (sum(pcts) / len(pcts)) / 100.0)
        method = "vintage-portfolio-compounded"
    strat = -100.0 if eq <= 0 else (eq ** (1 / yrs) - 1) * 100
    return round(strat, 1), strat, method


def ladder(n, mean, t, pf, trials):
    """tools/strategy_hub.py:ladder() with the board-wide trial count."""
    if mean is not None and mean <= 0 and n >= 100:
        return "ELIMINATED"
    hurdle = max(3.0, math.sqrt(2.0 * math.log(max(1, trials))) if trials > 1 else 0.0)
    if n >= 300 and mean and mean > 0 and t is not None and t >= hurdle and (pf or 0) >= 1.3:
        return "PROVEN"
    if n >= 100 and mean and mean > 0 and t is not None and t >= 2 and (pf or 0) >= 1.2:
        return "FORWARD"
    if n >= 30 and mean and mean > 0 and t is not None and t >= 2:
        return "CANDIDATE"
    return "ACCUMULATING"


def breakeven_bps(values_at_basis, basis, t_at_basis):
    """Cost at which this subset's t falls to TARGET_T, and at which its mean hits 0.

    A uniform cost shift moves the mean and leaves the standard error untouched,
    so t is exactly proportional to the mean: t(c) = t0 * mean(c)/mean0.
    """
    if not values_at_basis or t_at_basis is None or t_at_basis <= 0:
        return {"mean_zero_bps": None, "t_two_bps": None}
    mean0 = statistics.mean(values_at_basis)
    if mean0 <= 0:
        return {"mean_zero_bps": None, "t_two_bps": None}
    t_two = basis + (mean0 - TARGET_T * mean0 / t_at_basis) * 100.0
    return {"mean_zero_bps": round(basis + mean0 * 100.0, 2),
            "t_two_bps": round(t_two, 2) if t_two >= basis else None}


# ---------------------------------------------------------------------------
# measurement
# ---------------------------------------------------------------------------
def _block(trades, basis):
    head_t, head_src, ov = headline_t(trades)
    cs = clustered(trades)
    ann, ann_exact, method = annualised(trades)
    vals = [float(t["net_pct"]) for t in trades if _num(t.get("net_pct"))]
    return {
        "n": len(vals),
        "mean_pct": round(statistics.mean(vals), 4) if vals else None,
        "t": head_t, "t_source": head_src,
        "t_iid": round(_t(vals), 2) if _t(vals) is not None else None,
        "t_clustered": round(cs["t"], 2) if cs.get("t") is not None else None,
        "n_clusters": cs.get("n_clusters"),
        "pf": stats(vals)["pf"], "winrate_pct": stats(vals)["winrate_pct"],
        "ann_pct": ann, "ann_exact_pct": ann_exact, "ann_method": method,
        "fixed_is_oos": fixed_split(trades),
        "holdout": gated_holdout(trades),
        "values_at_basis": vals,
    }


def remeasure_row(row, rec):
    """One row: measure the cost actually applied, adopt max(declared, applied),
    restate every trade, and report the statistic before and after.

    Idempotent by construction: a row that already carries a cost_basis block at
    the same basis is read back from that block (historical declaration, historical
    applied cost, historical before-figures) and its trades are NOT shifted again.
    Without that guard a second run would charge a no-gross row's cost twice,
    because its applied cost cannot be re-measured from the ledger.
    """
    tr0 = trades_of(row)
    ev = row.get("evidence") or {}
    existing = ev.get("cost_basis") if isinstance(ev.get("cost_basis"), dict) else {}
    declared = declared_of(row)
    if existing.get("declared_bps_rt") is not None:
        declared = float(existing["declared_bps_rt"])       # the pre-restatement declaration
    applied, applied_source, gross_available = measured_applied(row, rec)
    preserved = False
    basis = max(declared, applied) if declared is not None else applied
    if (existing.get("basis_bps_rt") is not None
            and existing.get("measured_applied_bps") is not None
            and abs(float(existing["basis_bps_rt"])
                    - max(float(declared or 0.0), float(existing["measured_applied_bps"]))) < 1e-9
            and isinstance(existing.get("before"), dict)):
        basis = float(existing["basis_bps_rt"])
        applied = float(existing["measured_applied_bps"])
        applied_source = existing.get("applied_source") or applied_source
        preserved = True
    basis = int(basis) if float(basis).is_integer() else round(basis, 2)
    tr1 = tr0 if preserved else restate_trades(tr0, applied, basis)
    if preserved:
        for t in tr1:
            t["cost_bps_rt"] = basis

    before = _block(tr0, applied)
    after = _block(tr1, basis)
    live = dict(after)
    if preserved:
        before.update({k: v for k, v in existing["before"].items() if k in before})
        if isinstance(existing.get("after"), dict):
            after.update({k: v for k, v in existing["after"].items() if k in after})
    vals_b, vals_a = before.pop("values_at_basis", None), after.pop("values_at_basis")
    live.pop("values_at_basis", None)
    gross_available = bool(existing.get("gross_available", gross_available)) if preserved \
        else gross_available

    grid = {}
    for c in sorted(set(GRID) | {basis, declared, applied}):
        if preserved and not gross_available:
            # no gross column: only the delta from the published basis is knowable
            vals_c = [float(t["net_pct"]) + (basis - c) / 100.0 for t in tr1
                      if _num(t.get("net_pct"))]
            ho = None
            bt = None
        else:
            trc = restate_trades(tr0, applied, c)
            bt, _src, _ = headline_t(trc)
            ho = gated_holdout(trc)
            vals_c = [float(t["net_pct"]) for t in trc if _num(t.get("net_pct"))]
        grid["%gbps" % c] = {
            "full": {"n": len(vals_c),
                     "mean_pct": round(statistics.mean(vals_c), 4) if vals_c else None,
                     "t": bt},
            "holdout_oos": ({"n": ho["n"], "mean_pct": ho["mean_pct"],
                             "cluster_t": ho["cluster_t"]} if ho else None),
        }

    ho_after = after.get("holdout") or {}
    be_full = breakeven_bps(vals_a, basis, after["t"])
    be_ho = (breakeven_bps([], basis, None) if not ho_after else
             breakeven_bps(_holdout_values(tr1, ho_after["cutoff"], ho_after["cut_frac"]),
                           basis, ho_after["cluster_t"]))
    return {
        "id": row.get("id"), "name": row.get("name"),
        "asset_class": row.get("asset_class"),
        "declared_bps_rt": declared,
        "measured_applied_bps": applied,
        "basis_bps_rt": basis,
        "delta_bps": round(basis - applied, 4),
        # The pin records what the audit FOUND; the reported direction has to
        # agree with the basis this row actually carries. A declaration already
        # raised to the measurement (basis == declared) has nothing left to
        # correct, so it is reported as already_at_declared, not as a correction.
        "direction": ("already_at_declared"
                      if declared is not None and basis <= declared
                      and rec["direction"] == "declaration_corrected_to_measured"
                      else rec["direction"]),
        "applied_source": applied_source,
        "gross_available": gross_available,
        "adjudication": rec["evidence"],
        "restatement": "net_pct = gross_pct - %g/100 on every trade (%d trades)"
                       % (basis, len(tr0)),
        "before": before, "after": after,
        # What the file publishes NOW (the fill re-mint can move it after the cost
        # restatement). `after` above is the cost restatement's own record.
        "published_after": {k: live.get(k) for k in ("n", "mean_pct", "t", "pf", "winrate_pct")},
        "delta_mean_pp": (round(after["mean_pct"] - before["mean_pct"], 4)
                          if after["mean_pct"] is not None and before["mean_pct"] is not None else None),
        "delta_t": (round(after["t"] - before["t"], 3)
                    if after["t"] is not None and before["t"] is not None else None),
        "breakeven_cost": {"full_sample": be_full, "gated_holdout_oos": be_ho},
        "sensitivity": grid,
        "not_restatable_from_ledger": not gross_available,
        "preserved_before": preserved,
        "bound_if_applied_zero": ({k: (round(v - basis / 100.0, 4) if isinstance(v, float) else v)
                                   for k, v in before.items() if k in ("mean_pct",)}
                                  if not gross_available else None),
        "_trades_before": tr0, "_trades_after": tr1,
    }


def _holdout_values(trades, cutoff, _frac):
    tr = [t for t in trades if _num(t.get("net_pct")) and _entry_key(t)]
    tr.sort(key=_entry_key)
    oos = [t for t in tr if _entry_key(t)[:10] > cutoff]
    return [float(t["net_pct"]) for t in oos]


def measure():
    hub = load_hub()
    summary = load_summary()
    rows = rows_by_id(hub)
    srows = {r.get("id"): r for r in summary.get("rows") or []}
    trials = sum(1 for s in hub.get("strategies") or [] if trades_of(s))

    audited, findings = [], []
    for rid, rec in DECISIONS.items():
        row = rows.get(rid)
        if row is None:
            findings.append("%s: absent from strategies_hub.json" % rid)
            continue
        m = remeasure_row(row, rec)
        m["ladder_before"] = ladder(m["before"]["n"], m["before"]["mean_pct"],
                                    m["before"]["t"], m["before"]["pf"], trials)
        m["ladder_after"] = ladder(m["after"]["n"], m["after"]["mean_pct"],
                                   m["after"]["t"], m["after"]["pf"], trials)
        m["published"] = {
            "cost_bps_rt": declared_of(row),
            "mean_net_pct": (row.get("evidence") or {}).get("mean_net_pct"),
            "t": (row.get("evidence") or {}).get("t"),
            "pf": (row.get("evidence") or {}).get("pf"),
            "winrate_pct": (row.get("evidence") or {}).get("winrate_pct"),
        }
        expected = m["after"]["mean_pct"] if m["preserved_before"] else m["before"]["mean_pct"]
        m["published_matches_measurement"] = (
            m["published"]["cost_bps_rt"] is not None
            and abs(m["published"]["mean_net_pct"] - expected) <= STAT_TOL)
        if abs(m["published"]["mean_net_pct"] - expected) > STAT_TOL:
            findings.append("%s: published mean %r is not the mean of its own trades (%r)"
                            % (rid, m["published"]["mean_net_pct"], expected))
        if m["published"]["cost_bps_rt"] not in (rec["declared"], m["basis_bps_rt"]):
            findings.append("%s: hub declares %r; this card adjudicated %r (basis %r)"
                            % (rid, m["published"]["cost_bps_rt"], rec["declared"],
                               m["basis_bps_rt"]))
        audited.append(m)

    # Board scan: every row whose trades carry gross on all of them, audited or not.
    board = {"full_gross_rows": 0, "consistent": 0, "violating": [],
             "partial_gross_rows": 0, "no_trades": 0}
    for s in hub.get("strategies") or []:
        tr = trades_of(s)
        if not tr:
            board["no_trades"] += 1
            continue
        ng = sum(1 for t in tr if _num(t.get("gross_pct")))
        if ng != len(tr):
            board["partial_gross_rows"] += 1
            continue
        board["full_gross_rows"] += 1
        cost = declared_of(s)
        if cost is None:
            board["violating"].append({"id": s.get("id"), "why": "no declared cost"})
            continue
        got = statistics.mean((t["gross_pct"] - t["net_pct"]) * 100.0 for t in tr)
        if abs(got - cost) <= IDENTITY_TOL_BPS:
            board["consistent"] += 1
        else:
            board["violating"].append({"id": s.get("id"), "declared_bps": cost,
                                       "applied_bps": round(got, 2),
                                       "n": len(tr)})

    improved = [m["id"] for m in audited
                if m["after"]["mean_pct"] is not None and m["before"]["mean_pct"] is not None
                and m["after"]["mean_pct"] > m["before"]["mean_pct"] + 1e-9]
    payload = {
        "schema": "cost_basis_restatement/v1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                                 .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finding": ("a row's declared cost_bps_rt was not the cost its published statistics "
                    "were measured at; 27 rows on the board, 20 named by t_59dd65e5 plus 2 the "
                    "canonical export hid and 5 found only in the hub's own embedded ledgers"),
        "rule": {
            "R1_basis": "basis = max(declared cost_bps_rt, cost the ledger was emitted at)",
            "R2_restatement": "net_pct = gross_pct - basis/100 on EVERY trade, never a subset",
            "R3_measured_above_declared": ("declaration is corrected UP to the measurement; the "
                                           "evidence keeps its numbers (lowering the cost back "
                                           "would flatter the row)"),
            "R4_declared_above_measured": ("evidence is repriced at the declaration (stricter); a "
                                           "declared cost is never lowered to match an applied one"),
            "invariant": ("no published mean on this board improves as a result of this "
                          "restatement; rows either get worse or keep their numbers with a "
                          "corrected declaration"),
        },
        "counts": {
            "rows_audited": len(audited),
            "already_at_declared": sum(1 for m in audited if m["direction"] == "already_at_declared"),
            "repriced_stricter": sum(1 for m in audited if m["direction"] == "repriced_stricter"),
            "declaration_corrected_to_measured": sum(
                1 for m in audited if m["direction"] == "declaration_corrected_to_measured"),
            "not_restatable_from_ledger": sum(1 for m in audited if m["not_restatable_from_ledger"]),
            "trial_count": trials,
        },
        "invariant_holds": not improved,
        "rows_whose_published_mean_improves": improved,
        "board_scan": board,
        "findings": findings,
        "provenance": {
            "hub": {"path": "docs/strategies_hub.json", "sha256": _sha(HUB)},
            "summary": {"path": "docs/strategies.json", "sha256": _sha(SUMMARY)},
            "ledger": {"path": "docs/all_trades_canonical.json", "sha256": _sha(LEDGER),
                       "present": os.path.exists(LEDGER),
                       "note": ("gitignored build artifact; the published hub embeds the same "
                                "trades, so every check here works without it")},
        },
        "rows": audited,
    }
    return payload


def verdict(payload):
    repriced = [m for m in payload["rows"] if m["direction"] == "repriced_stricter"]
    corrected = [m for m in payload["rows"] if m["direction"] == "declaration_corrected_to_measured"]
    worst = min(repriced, key=lambda m: m["delta_mean_pp"]) if repriced else None
    return {
        "headline": ("%d rows audited: %d were already at their declared cost, %d were repriced "
                     "at a stricter declared cost, %d had an understated declaration corrected. "
                     "No published mean improved."
                     % (payload["counts"]["rows_audited"],
                        payload["counts"]["already_at_declared"],
                        payload["counts"]["repriced_stricter"],
                        payload["counts"]["declaration_corrected_to_measured"])),
        "largest_repricing": (None if not worst else {
            "id": worst["id"], "from_bps": worst["measured_applied_bps"],
            "to_bps": worst["basis_bps_rt"], "delta_mean_pp": worst["delta_mean_pp"],
            "before_mean_pct": worst["before"]["mean_pct"],
            "after_mean_pct": worst["after"]["mean_pct"],
            "before_t": worst["before"]["t"], "after_t": worst["after"]["t"]}),
        "ladder_changes": [{"id": m["id"], "before": m["ladder_before"], "after": m["ladder_after"]}
                           for m in payload["rows"] if m["ladder_before"] != m["ladder_after"]],
    }


# ---------------------------------------------------------------------------
# apply / check
# ---------------------------------------------------------------------------
def _evidence_block(m):
    after, before = m["after"], m["before"]
    ho = after.get("holdout") or {}
    return {
        "basis_bps_rt": m["basis_bps_rt"],
        "declared_bps_rt": m["declared_bps_rt"],
        "measured_applied_bps": m["measured_applied_bps"],
        "applied_source": m["applied_source"],
        "direction": m["direction"],
        "status": ("not_restatable_from_ledger" if not m["gross_available"]
                   else "already_at_declared" if m["direction"] == "already_at_declared"
                   else "declaration_corrected" if m["direction"] == "declaration_corrected_to_measured"
                   else "restated_at_declared_cost"),
        "restatement": m["restatement"],
        "gross_available": m["gross_available"],
        "not_restatable_from_ledger": not m["gross_available"],
        "before": {k: before[k] for k in ("n", "mean_pct", "t", "pf", "winrate_pct", "ann_pct")},
        "after": {k: after[k] for k in ("n", "mean_pct", "t", "pf", "winrate_pct", "ann_pct")},
        "delta_mean_pp": m["delta_mean_pp"],
        "holdout_after": ({"n": ho.get("n"), "mean_pct": ho.get("mean_pct"),
                           "cluster_t": ho.get("cluster_t"), "pf": ho.get("pf"),
                           "verdict": ho.get("verdict")} if ho else None),
        "breakeven_cost_bps": m["breakeven_cost"],
        "ladder": {"before": m["ladder_before"], "after": m["ladder_after"]},
        "adjudication": m["adjudication"],
        "artifact": ARTIFACT_REL,
        "checked_by": "tools/cost_basis_restatement.py --check",
    }


def apply(payload):
    """Republish the audited rows: restated trades, statistics recomputed from
    them, and the adjudication carried on the row. Only fields this tool can
    reproduce from the row's own published trades are rewritten; anything whose
    published split it cannot reproduce is shifted by the exact constant the
    restatement moves, and the block says which.

    Republishing ``net_pct`` itself is the point: the next reader, the next gate
    and the next ledger export all re-derive from these values, so the fix has to
    live in the evidence, not only in a statistic beside it."""
    hub = load_hub()
    summary = load_summary()
    hidx = rows_by_id(hub)
    sidx = {r.get("id"): r for r in summary.get("rows") or []}
    changed = []

    def _repro(pub, mine, tol=0.011):
        return pub is not None and mine is not None and abs(float(pub) - float(mine)) <= tol

    for m in payload["rows"]:
        rid = m["id"]
        row = hidx.get(rid)
        if row is None:
            continue
        basis = m["basis_bps_rt"]
        # `a` feeds the republish below, which reads fields only the full
        # after-stats dict carries (t_iid, t_clustered, t_source, fixed_is_oos,
        # holdout, ann_pct, ann_exact_pct). published_after is a five-key
        # display dict for the report (see line ~1168) - preferring it here
        # raised KeyError('t_iid') on the first row with a published t_iid.
        b, a = m["before"], m["after"]
        delta_pp = (m["measured_applied_bps"] - basis) / 100.0     # after - before
        ev = row.setdefault("evidence", {})
        tr = m["_trades_after"]

        ev["trades"] = tr
        ev["n"] = a["n"]
        ev["mean_net_pct"] = a["mean_pct"]
        ev["t"] = a["t"]
        if ev.get("t_iid") is not None and _repro(ev.get("t_iid"), b["t_iid"]):
            ev["t_iid"] = a["t_iid"]
        if ev.get("t_clustered") is not None and _repro(ev.get("t_clustered"), b["t_clustered"]):
            ev["t_clustered"] = a["t_clustered"]
        old_src = str(ev.get("t_source") or "")
        if old_src.startswith("overlap-adjusted") and a["t_source"] == "overlap-adjusted":
            ov = overlap(tr)
            if ov:
                ev["t_overlap"] = round(ov["t"], 2) if ov.get("t") is not None else None
                ev["mean_overlap"] = round(ov["mean"], 4)
                ev["n_overlap"] = ov["n"]
                ev["t_source"] = ("overlap-adjusted (n_eff=%d of %d, hold %dd vs %dd entry gap)"
                                  % (ov["n"], len(tr), ov["hold_days"], ov["entry_gap_days"]))
        elif a["t_source"] == "entry-date clustered":
            ev["t_source"] = "entry-date clustered (entry_ts)"
        elif a["t_source"] != old_src:
            ev["t_source"] = a["t_source"]
        ev["pf"] = a["pf"]
        ev["winrate_pct"] = a["winrate_pct"]
        if ev.get("win_pct") is not None:
            ev["win_pct"] = a["winrate_pct"]
        if ev.get("cost_bps_rt") is not None:
            ev["cost_bps_rt"] = basis
        ev["cost_basis"] = _evidence_block(m)

        before_cost = row.get("cost_bps_rt")
        row["cost_bps_rt"] = basis
        if isinstance(row.get("oos"), dict):
            fresh = gated_holdout(tr)
            if fresh and row["oos"].get("n") == fresh["n"]:
                o = row["oos"]
                o.update({"cutoff": fresh["cutoff"], "is_n": fresh["is_n"],
                          "is_mean": fresh["is_mean_pct"], "is_t": fresh["is_t"],
                          "n": fresh["n"], "mean_net_pct": fresh["mean_pct"],
                          "t": fresh["t"], "cluster_t": fresh["cluster_t"],
                          "clusters": fresh["clusters"], "pf": fresh["pf"],
                          "win_rate": fresh["winrate_pct"], "verdict": fresh["verdict"],
                          "fails": fresh["fails"]})
                if fresh["is_mean_pct"]:
                    o["decay_pct"] = round(100 * (fresh["mean_pct"] / fresh["is_mean_pct"] - 1), 1)
            elif row["oos"].get("mean_net_pct") is not None:
                row["oos"]["mean_net_pct"] = round(row["oos"]["mean_net_pct"] + delta_pp, 4)
                row["oos"]["is_mean"] = (round(row["oos"]["is_mean"] + delta_pp, 4)
                                         if row["oos"].get("is_mean") is not None else None)

        r = sidx.get(rid)
        if r is not None:
            r["cost_bps_round_trip"] = basis
            r["mean_net_pct_per_trade"] = a["mean_pct"]
            r["t"] = a["t"]
            r["pf"] = a["pf"]
            r["winrate_pct"] = a["winrate_pct"]
            r["ladder_recomputed"] = m["ladder_after"]
            fx = a["fixed_is_oos"]
            if r.get("is_n") == fx["is"]["n"] and r.get("oos_n") == fx["oos"]["n"]:
                r["is_n"], r["is_mean_net_pct_per_trade"] = fx["is"]["n"], fx["is"]["mean_pct"]
                r["oos_n"], r["oos_mean_net_pct_per_trade"] = fx["oos"]["n"], fx["oos"]["mean_pct"]
            else:
                if r.get("is_mean_net_pct_per_trade") is not None:
                    r["is_mean_net_pct_per_trade"] = round(r["is_mean_net_pct_per_trade"] + delta_pp, 4)
                if r.get("oos_mean_net_pct_per_trade") is not None:
                    r["oos_mean_net_pct_per_trade"] = round(r["oos_mean_net_pct_per_trade"] + delta_pp, 4)
            ho = a.get("holdout")
            if ho and r.get("holdout_n_trades") == ho["n"]:
                r["holdout_cutoff"] = ho["cutoff"]
                r["holdout_mean_net_pct_per_trade"] = ho["mean_pct"]
                r["holdout_cluster_t"] = ho["cluster_t"]
                r["holdout_pf"] = ho["pf"]
                r["holdout_verdict"] = ho["verdict"]
            elif ho and r.get("holdout_mean_net_pct_per_trade") is not None:
                r["holdout_mean_net_pct_per_trade"] = round(
                    r["holdout_mean_net_pct_per_trade"] + delta_pp, 4)
                if r.get("holdout_cluster_t"):
                    r["holdout_cluster_t"] = round(
                        r["holdout_cluster_t"] * (r["holdout_mean_net_pct_per_trade"]
                                                  / (r["holdout_mean_net_pct_per_trade"] - delta_pp)), 2)
            r["ann_pct_per_year"] = a["ann_pct"]
            if a["ann_exact_pct"] is not None and r.get("benchmark_ann_pct_per_year") is not None:
                r["excess_ann_pct_per_year"] = round(
                    a["ann_exact_pct"] - r["benchmark_ann_pct_per_year"], 1)
            r["cost_basis"] = _evidence_block(m)
        changed.append({"id": rid, "cost_bps_rt_from": before_cost, "cost_bps_rt_to": basis})

    # A repriced ledger invalidates the DSR minted from the old one. Re-mint it
    # from the values this pass publishes, before the file is written, so the
    # row's DSR is a measurement of the ledger beside it rather than of the
    # ledger it used to carry (14 rows shipped stale that way on 2026-12-07).
    _remint = _remint_dsr_payload(
        hub, reason="cost restatement: net_pct republished at one declared cost")
    payload["dsr_remint"] = {
        "checked": _remint["checked"],
        "rows_changed": len(_remint["changed"]),
        "ids": [c["id"] for c in _remint["changed"]],
        "note": ("evidence.dsr/dsr_sr0 re-minted from the restated net_pct; any "
                 "writer that republishes a ledger must re-mint its DSR"),
    }

    # Repricing a ledger changes the artifact, so the stamp has to advance with it.
    HF.advance(hub)
    for path, obj in ((HUB, hub), (SUMMARY, summary)):
        kind, indent, trailing = _format_of(path)
        _write_atomic(path, _serialise_like(obj, kind, indent, trailing))
    payload["ledger_sync"] = sync_export(payload)
    for m in payload["rows"]:
        m.pop("_trades_before", None)
        m.pop("_trades_after", None)
    return changed


def sync_export(payload):
    """Carry the restatement into the published flat export, then rebuild the
    canonical ledger from it.

    docs/all_trades.json is the flat export of every embedded ledger and the input
    to tools/canonicalize_ledger.py. Leaving it at the old cost means every reader
    of the canonical artifact re-derives the defect this tool just removed - which
    is exactly what tools/units_annualization_report.py kept reporting for OP-10.
    """
    if not os.path.exists(EXPORT):
        return {"synced": 0, "note": "docs/all_trades.json absent"}
    with open(EXPORT, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    records = json.loads(raw)
    index = {}
    for i, r in enumerate(records):
        key = (r.get("strategy_id"),
               str(r.get("entry_ts") or "")[:10], str(r.get("exit_ts") or "")[:10])
        index.setdefault(key, []).append(i)
    used, synced, missing = {}, 0, []
    for m in payload["rows"]:
        for t in m.get("_trades_after") or []:
            key = (m["id"],
                   str(t.get("entry_ts") or t.get("entry_date") or "")[:10],
                   str(t.get("exit_ts") or t.get("exit_date") or "")[:10])
            idxs = index.get(key) or []
            n = used.get(key, 0)
            if n >= len(idxs):
                missing.append(key)
                continue
            used[key] = n + 1
            rec = records[idxs[n]]
            rec["net_pct"] = t.get("net_pct")
            rec["cost_bps_rt"] = t.get("cost_bps_rt")
            synced += 1
    crlf = "\r\n" in raw
    nonascii = any(ord(ch) > 127 for ch in raw[:2_000_000])
    text = json.dumps(records, indent=2, ensure_ascii=not nonascii)
    if crlf:
        text = text.replace("\n", "\r\n")
    if raw.endswith("\n"):
        text += "\r\n" if crlf else "\n"
    _write_atomic(EXPORT, text)
    out = {"synced": synced, "missing": len(missing),
           "missing_sample": missing[:5], "export_records": len(records)}
    if os.path.exists(CANONICALISER):
        import subprocess
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        r = subprocess.run([sys.executable, CANONICALISER], cwd=ROOT,
                           capture_output=True, text=True, env=env, timeout=900)
        out["canonicaliser_rc"] = r.returncode
        out["canonicaliser_tail"] = (r.stdout or r.stderr or "").strip().splitlines()[-3:]
        if r.returncode == 0 and os.path.exists(LEDGER):
            out["ledger_sha256"] = _sha(LEDGER)
    return out


def verify_applied(payload):
    """Did the republished rows actually land? The hub is regenerated by other
    processes, so a write can be replaced between the dump and the next read."""
    hub = load_hub()
    summary = load_summary()
    hidx = rows_by_id(hub)
    sidx = {r.get("id"): r for r in summary.get("rows") or []}
    problems = []
    for m in payload["rows"]:
        rid = m["id"]
        row = hidx.get(rid)
        if row is None:
            problems.append("%s: gone from the hub" % rid)
            continue
        if abs(float(row.get("cost_bps_rt") or -1) - m["basis_bps_rt"]) > 1e-9:
            problems.append("%s: cost_bps_rt=%r, expected %r"
                            % (rid, row.get("cost_bps_rt"), m["basis_bps_rt"]))
        ev = row.get("evidence") or {}
        cb = ev.get("cost_basis") or {}
        if cb.get("basis_bps_rt") != m["basis_bps_rt"]:
            problems.append("%s: cost_basis block missing or on another basis" % rid)
        pub = m.get("published_after") or m["after"]
        if ev.get("mean_net_pct") is None or pub["mean_pct"] is None or \
                abs(ev["mean_net_pct"] - pub["mean_pct"]) > STAT_TOL:
            problems.append("%s: published mean %r != republished %r"
                            % (rid, ev.get("mean_net_pct"), pub["mean_pct"]))
        sx = sidx.get(rid)
        if sx is None or sx.get("cost_bps_round_trip") != m["basis_bps_rt"]:
            problems.append("%s: strategies.json row not republished" % rid)
    return problems


def _cmp(name, published, recomputed, tol, bad, rid):
    if published is None and recomputed is None:
        return
    if published is None or recomputed is None:
        bad.append("%s: %s published=%r recomputed=%r" % (rid, name, published, recomputed))
        return
    if abs(float(published) - float(recomputed)) > tol:
        bad.append("%s: %s published %r != recomputed %r" % (rid, name, published, recomputed))


def check(hub=None, summary=None):
    """Nothing on this board may publish a statistic on a basis its declaration
    contradicts. Works from the published hub alone (the embedded ledgers), so it
    runs in CI where the gitignored canonical export is absent."""
    bad = []
    hub = hub if hub is not None else load_hub()
    summary = summary if summary is not None else load_summary()
    hidx = rows_by_id(hub)
    sidx = {r.get("id"): r for r in summary.get("rows") or []}
    trials = sum(1 for s in hub.get("strategies") or [] if trades_of(s))

    # C1 board-wide: the declared cost is the basis of the row's own trade values.
    for s in hub.get("strategies") or []:
        tr = trades_of(s)
        if not tr or any(not _num(t.get("gross_pct")) for t in tr):
            continue
        cost = declared_of(s)
        if cost is None:
            bad.append("%s: trades carry gross_pct but the row declares no cost_bps_rt"
                       % s.get("id"))
            continue
        got = statistics.mean((t["gross_pct"] - t["net_pct"]) * 100.0 for t in tr)
        if abs(got - cost) > IDENTITY_TOL_BPS:
            bad.append("%s: declared %g bps but the trades were emitted at %.2f bps"
                       % (s.get("id"), cost, got))

    unverifiable = []
    for rid, rec in DECISIONS.items():
        row = hidx.get(rid)
        if row is None:
            bad.append("%s: audited row missing from the hub" % rid)
            continue
        basis = max(float(rec["declared"]), float(rec["applied"]))
        cost = declared_of(row)
        if cost is None or abs(cost - basis) > 1e-9:
            bad.append("%s: hub cost_bps_rt=%r, audited basis=%g" % (rid, cost, basis))
            continue
        tr = trades_of(row)
        ev = row.get("evidence") or {}
        cb = ev.get("cost_basis") or {}
        if not cb:
            bad.append("%s: no evidence.cost_basis block - the restatement is undisclosed" % rid)
            continue
        # C2 per-trade identity at the declared cost
        if all(_num(t.get("gross_pct")) for t in tr):
            off = [t for t in tr
                   if abs((t["gross_pct"] - cost / 100.0) - t["net_pct"]) > EXACT_TOL_PCT]
            if off:
                bad.append("%s: %d/%d trades are not net = gross - %g/100 (first: %r)"
                           % (rid, len(off), len(tr), cost, off[0].get("entry_ts")))
        else:
            if cb.get("gross_available") is not False:
                bad.append("%s: no gross_pct in the ledger and no gross_available=False marker"
                           % rid)
            unverifiable.append(rid)
        if any(t.get("cost_bps_rt") != cost for t in tr):
            bad.append("%s: a trade still stamps cost_bps_rt != %g" % (rid, cost))
        # C3 published statistic == recomputation from the row's own published trades
        fresh = _block(tr, cost)
        _cmp("mean_net_pct", ev.get("mean_net_pct"), fresh["mean_pct"], STAT_TOL, bad, rid)
        _cmp("t", ev.get("t"), fresh["t"], 0.011, bad, rid)
        _cmp("pf", ev.get("pf"), fresh["pf"], STAT_TOL, bad, rid)
        _cmp("winrate_pct", ev.get("winrate_pct"), fresh["winrate_pct"], STAT_TOL, bad, rid)
        sx = sidx.get(rid)
        if sx is None:
            bad.append("%s: missing from docs/strategies.json" % rid)
        else:
            _cmp("strategies.json mean", sx.get("mean_net_pct_per_trade"),
                 fresh["mean_pct"], STAT_TOL, bad, rid)
            _cmp("strategies.json t", sx.get("t"), fresh["t"], 0.011, bad, rid)
            _cmp("strategies.json pf", sx.get("pf"), fresh["pf"], STAT_TOL, bad, rid)
            _cmp("strategies.json winrate", sx.get("winrate_pct"),
                 fresh["winrate_pct"], STAT_TOL, bad, rid)
            _cmp("strategies.json ann", sx.get("ann_pct_per_year"),
                 fresh["ann_pct"], 0.051, bad, rid)
            fx = fresh["fixed_is_oos"]
            if sx.get("is_n") == fx["is"]["n"] and sx.get("oos_n") == fx["oos"]["n"]:
                _cmp("strategies.json is mean", sx.get("is_mean_net_pct_per_trade"),
                     fx["is"]["mean_pct"], STAT_TOL, bad, rid)
                _cmp("strategies.json oos mean", sx.get("oos_mean_net_pct_per_trade"),
                     fx["oos"]["mean_pct"], STAT_TOL, bad, rid)
            ho = fresh.get("holdout")
            if ho and sx.get("holdout_n_trades") == ho["n"] and \
                    sx.get("holdout_mean_net_pct_per_trade") is not None:
                _cmp("strategies.json holdout mean", sx.get("holdout_mean_net_pct_per_trade"),
                     ho["mean_pct"], STAT_TOL, bad, rid)
                _cmp("strategies.json holdout cluster_t", sx.get("holdout_cluster_t"),
                     ho["cluster_t"], 0.011, bad, rid)
                _cmp("strategies.json holdout pf", sx.get("holdout_pf"), ho["pf"],
                     STAT_TOL, bad, rid)
        # C4 block integrity + C5 no-improvement invariant
        if cb.get("basis_bps_rt") != cost:
            bad.append("%s: cost_basis.basis_bps_rt=%r != published cost_bps_rt=%r"
                       % (rid, cb.get("basis_bps_rt"), cost))
        aft = (cb.get("after") or {}).get("mean_pct")
        # A later fill-convention re-mint supersedes the published mean but is NOT
        # the cost restatement: it records its own live figure in `fill_remint.after`.
        # The cost block's own `after` stays the historical cost measurement.
        live = ((cb.get("fill_remint") or {}).get("after") or {}).get("mean_pct", aft)
        if live is None or ev.get("mean_net_pct") is None or abs(live - ev["mean_net_pct"]) > STAT_TOL:
            bad.append("%s: cost_basis.after.mean_pct=%r is not the published mean %r"
                       % (rid, live, ev.get("mean_net_pct")))
        bef = (cb.get("before") or {}).get("mean_pct")
        # The "basis may only move up" invariant is about the COST restatement. A
        # later fill-convention re-mint legitimately moves the mean for a reason
        # that is not a cost basis, so judge the direction on the restatement's own
        # record (`after_at_cost_restatement`) and check the live `after` above
        # against the published mean instead.
        hist_after = (cb.get("after_at_cost_restatement") or {}).get("mean_pct", aft)
        if bef is not None and hist_after is not None and hist_after > bef + 1e-9:
            bad.append("%s: restatement IMPROVED the published mean (%r -> %r); the basis may "
                       "only move up" % (rid, bef, hist_after))
        if cb.get("status") not in ("restated_at_declared_cost", "already_at_declared",
                                    "declaration_corrected", "not_restatable_from_ledger"):
            bad.append("%s: cost_basis.status=%r is not one of the audited states"
                       % (rid, cb.get("status")))
        if not cb.get("gross_available") and cb.get("status") != "not_restatable_from_ledger":
            bad.append("%s: ledger has no gross_pct but cost_basis.status=%r"
                       % (rid, cb.get("status")))
        if cb.get("direction") not in ("already_at_declared", "repriced_stricter",
                                      "declaration_corrected_to_measured"):
            bad.append("%s: cost_basis.direction=%r is not an audited direction"
                       % (rid, cb.get("direction")))
        if cb.get("artifact") and not os.path.exists(os.path.join(ROOT, cb["artifact"])):
            bad.append("%s: cost_basis.artifact %r does not exist" % (rid, cb["artifact"]))
    return bad, {"unverified_rows": unverifiable, "trial_count": trials}


def strip_trades(payload):
    """The artifact carries every statistic and the adjudication; the 6k trade
    records it was derived from stay in the published hub, where they already are."""
    out = dict(payload)
    out["rows"] = [{k: v for k, v in r.items() if not k.startswith("_trades")}
                   for r in payload["rows"]]
    return out


# ---------------------------------------------------------------------------
# decision record
# ---------------------------------------------------------------------------
def write_record(payload):
    v = verdict(payload)
    L = []
    a = L.append
    a("# Cost basis: one declared figure, applied to every ledger statistic")
    a("")
    a("Generated by `tools/cost_basis_restatement.py` on %s. Artifact: `%s`."
      % (payload["generated_utc"], ARTIFACT_REL))
    a("")
    a("## What was wrong")
    a("")
    a("A row declares a round-trip cost (`cost_bps_rt`) on the hub. Its published statistics are "
      "recomputed from per-trade `net_pct` values that each row's **engine** emitted at its own "
      "cost assumption. Nothing tied the two together, so a declaration was routinely not the "
      "cost the evidence was measured at - and the reader had no way to tell.")
    a("")
    a("Two measurement details changed the scope of the earlier audit (t_59dd65e5, which named 20 "
      "rows):")
    a("")
    a("1. The earlier scan read `docs/all_trades_canonical.json`, a gitignored build artifact that "
      "carries `gross_pct` on fewer rows than the hub does. The hub's own embedded ledgers show 27 "
      "rows on a different basis, not 20.")
    a("2. It compared the *declared* cost with each trade's `cost_bps_rt` stamp. On seven rows the "
      "stamp was the defect, not the measurement: the net values already carried exactly the "
      "declared cost. Restating those would have charged the cost twice. The measured basis here is "
      "`gross_pct - net_pct`, per trade, which cannot be fooled by a bad stamp.")
    a("")
    a("## The rule")
    a("")
    for k in ("R1_basis", "R2_restatement", "R3_measured_above_declared",
              "R4_declared_above_measured", "invariant"):
        a("- **%s** - %s" % (k.replace("_", " "), payload["rule"][k]))
    a("")
    a("Consequence: **%s**" % v["headline"])
    if v["largest_repricing"]:
        w = v["largest_repricing"]
        a("")
        a("The largest repricing is **%s**: %.2f bps applied -> %g bps declared, mean %+.4f%% -> "
          "%+.4f%% per trade (t %s -> %s)."
          % (w["id"], w["from_bps"], w["to_bps"], w["before_mean_pct"], w["after_mean_pct"],
             w["before_t"], w["after_t"]))
    a("")
    a("## Per row")
    a("")
    a("| row | class | declared | applied | basis | direction | mean before | mean after | "
      "t before | t after | PF before | PF after | win% before | win% after | full t=2 at | "
      "OOS t=2 at |")
    a("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for m in sorted(payload["rows"], key=lambda x: (x["direction"], x["id"])):
        b, f = m["before"], m["after"]
        be = (m["breakeven_cost"]["full_sample"] or {}).get("t_two_bps")
        bo = (m["breakeven_cost"]["gated_holdout_oos"] or {}).get("t_two_bps")
        a("| %s | %s | %g | %.2f | %g | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
          % (m["id"], m["asset_class"], m["declared_bps_rt"], m["measured_applied_bps"],
             m["basis_bps_rt"], m["direction"].replace("_", " "),
             _fmt(b["mean_pct"]), _fmt(f["mean_pct"]), _fmt(b["t"]), _fmt(f["t"]),
             _fmt(b["pf"]), _fmt(f["pf"]), _fmt(b["winrate_pct"]), _fmt(f["winrate_pct"]),
             ("%s bps" % be) if be is not None else "unreachable",
             ("%s bps" % bo) if bo is not None else
             ("n/a" if not (f.get("holdout") or {}) else "<=2 at basis")))
    a("")
    a("`t=2 at` is the round-trip cost at which that subset's t falls to 2 under the same uniform "
      "shift (the mean moves, the standard error does not). `unreachable` means the row's mean is "
      "already <= 0 at its basis; `<=2 at basis` means the out-of-sample t is already below 2 at "
      "the declared cost, so no cost at or above it restores significance; `n/a` means the row has "
      "no gated holdout (fewer than 40 dated trades, or neither side reaching 30).")
    a("")
    a("## Rows whose declaration was understated (evidence kept, declaration raised)")
    a("")
    a("For these the engine charged **more** than the row declared. Repricing the evidence down to "
      "the declaration would have made a worse measurement look better, so the declaration is "
      "corrected to the measurement instead. The corroboration column names the row's own rule "
      "text or engine constant where one exists.")
    a("")
    a("| row | declared -> corrected | corpus evidence |")
    a("|---|---|---|")
    for m in sorted(payload["rows"], key=lambda x: x["id"]):
        if m["direction"] != "declaration_corrected_to_measured":
            continue
        a("| %s | %g -> %g | %s |" % (m["id"], m["declared_bps_rt"], m["basis_bps_rt"],
                                      m["adjudication"]))
    a("")
    a("## Rows already at their declared cost (the stamp was the defect)")
    a("")
    the_stamp = [m["id"] for m in payload["rows"] if m["direction"] == "already_at_declared"]
    a("`%s` - their `net_pct` values already carried exactly the declared cost; only the "
      "trade-level `cost_bps_rt` stamp said zero. Charging the cost again would have been wrong, "
      "so they are recorded as verified, not restated." % "`, `".join(the_stamp))
    a("")
    a("## Rows with no gross_pct (no per-trade measurement of the applied cost)")
    a("")
    a("| row | basis | applied (source) | published mean | bound if the engine had charged 0 |")
    a("|---|---|---|---|---|")
    for m in sorted(payload["rows"], key=lambda x: x["id"]):
        if m["gross_available"]:
            continue
        bound = (m["bound_if_applied_zero"] or {}).get("mean_pct")
        a("| %s | %g | %.2f - %s | %s | %s |"
          % (m["id"], m["basis_bps_rt"], m["measured_applied_bps"], m["applied_source"],
             _fmt(m["before"]["mean_pct"]), _fmt(bound)))
    a("")
    a("`FU_MULTI_TREND`'s engine constant is independently confirmed per trade: its ledger carries "
      "entry/exit prices, and all 40 resolve to exactly 10.0 bps of embedded cost. "
      "`PC_JANUARY_MICROCAP` is the only one of the five whose declaration is above the applied "
      "cost, so it is the only one whose evidence is repriced (by the engine's own arithmetic, "
      "`gross = net + COST`).")
    a("")
    a("## Ladder consequences")
    a("")
    changes = v.get("ladder_changes") or []
    if changes:
        a("Repricing at the declared cost moves the published ladder for %d row(s) - the ladder is "
          "applied to the restated evidence, so a row can be demoted by this card:" % len(changes))
        a("")
        for c in changes:
            a("- **%s**: %s -> %s" % (c["id"], c["before"], c["after"]))
        a("")
        a("`status` is not rewritten by this tool: it carries its own provenance "
          "(`status_source`), and the PBO/DSR gate already caps every row at OBSERVE. The "
          "recomputed ladder is published beside it as `ladder_recomputed`, which is where a "
          "demotion shows up.")
    else:
        a("The recomputed ladder is unchanged on every audited row.")
    a("")
    a("## Upstream: the emitter now applies the declared cost")
    a("")
    a("This tool fixes the published artifact. The same rule is implemented at the point the "
      "statistics are minted, so the next render cannot reintroduce the defect:")
    a("")
    a("- `findtorontoevents_repo/tools/cost_basis.py` - `restate_row()`: resolves the declaration "
      "through `cost_gate_validation.resolve_row_cost` (raising `MissingCostError` rather than "
      "reading a missing cost as zero), measures the applied cost as `gross_pct - net_pct`, "
      "adopts `max(declared, measured)`, and restates every trade before any statistic reads it.")
    a("- wired into `tools/strategy_hub.py` at `reclassify_from_trades()` and the "
      "measured-ledger reladder path, and `write_units_summary()` now carries "
      "`evidence.cost_basis` into `strategies.json`.")
    a("- `findtorontoevents_repo/tools/check_cost_basis.py` is the generator-side gate; "
      "`tests/test_cost_basis.py` locks the arithmetic, the fail-loud path and the "
      "no-gross disclosure.")
    a("")
    a("Verified on a full local render of the generator (296 rows): **237 rows with trades, 182 "
      "verified at their declared cost, 55 disclosed as unverifiable (no `gross_pct`), 34 rows "
      "repriced or corrected, and the gate passes.** E1-MIMO comes out at the same 0.7344% / "
      "t 2.77 the previous card's artifact recorded, from the emitter alone.")
    a("")
    a("## Board scan")
    a("")
    bs = payload["board_scan"]
    a("- rows whose trades carry gross_pct on every trade: **%d**" % bs["full_gross_rows"])
    a("- of those, at their declared cost: **%d**" % bs["consistent"])
    a("- still on another basis: **%d** %s"
      % (len(bs["violating"]), "" if not bs["violating"] else
         "(" + ", ".join(v["id"] for v in bs["violating"]) + ")"))
    a("- rows whose ledger carries gross_pct on only some trades (cannot be measured either way): "
      "**%d**" % bs["partial_gross_rows"])
    a("")
    a("## Residual risk, stated rather than hidden")
    a("")
    a("- `docs/all_trades_canonical.json` is a gitignored build artifact. Every number here is "
      "reproducible from `docs/strategies_hub.json`, which embeds the same trades, so "
      "`--check` runs in CI without it; the canonical export's sha256 is recorded in the artifact "
      "when it is present.")
    a("- `PC-01_rv5` and `PC-11_rsi50` sit 0.58 and 0.08 bps away from their declared 30 bps because "
      "their `gross_pct` was reconstructed from prices independently of `net_pct`. The gate's "
      "tolerance is 1 bp; a genuine basis contradiction is a whole-bps-scale difference.")
    a("- `docs/strategies.html` is a static render produced by the generator's `render()` and "
      "copied into this repo; it is not rebuilt here. The 15 repriced rows therefore still show "
      "their pre-restatement cells in that table until the next render. The JSON (which the page "
      "is rendered FROM), the flat export, the canonical ledger and this record carry the corrected "
      "figures, and `--check` runs on the JSON; the drilldown panel reads that JSON too.")
    a("- The 55 rows with partial `gross_pct` coverage remain unverifiable from the public artifact. "
      "They are counted, not claimed: closing them needs each engine to emit `gross_pct` on every "
      "trade, which is the upstream change in `findtorontoevents_repo/tools/cost_basis.py`.")
    a("")
    a("## Reproduce")
    a("")
    a("```")
    a("python tools/cost_basis_restatement.py            # measure -> artifact + this record")
    a("python tools/cost_basis_restatement.py --apply    # republish the 27 rows")
    a("python tools/cost_basis_restatement.py --check    # gate: exit 1 on any contradicting basis")
    a("python tests/test_cost_basis_restatement.py       # acceptance cases")
    a("```")
    open(OUT_MD, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    return OUT_MD


def _fmt(x, dp=2):
    if x is None:
        return "-"
    if isinstance(x, int):
        return str(x)
    return ("%." + str(dp) + "f") % x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="republish the audited rows")
    ap.add_argument("--check", action="store_true", help="exit 1 on a contradicting basis")
    ap.add_argument("--no-artifact", action="store_true", help="measure only, write nothing")
    a = ap.parse_args()

    if a.check:
        bad, info = check()
        print("cost basis: %d rows audited, %d unverifiable (no gross_pct): %s"
              % (len(DECISIONS),
                 len(info["unverified_rows"]), ",".join(info["unverified_rows"])))
        if bad:
            print("BLOCKED: %d published figure(s) on a basis their declaration contradicts" % len(bad))
            for x in bad:
                print("  - " + x)
            return 1
        print("OK: every restatable row's statistics are on its declared cost basis")
        return 0

    payload = measure()
    payload["verdict"] = verdict(payload)
    if not a.no_artifact:
        os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
        json.dump(strip_trades(payload), open(OUT_JSON, "w", encoding="utf-8"),
                  indent=1, ensure_ascii=True)
        write_record(payload)
    if a.apply:
        changed, problems = [], []
        for attempt in range(3):
            changed = apply(payload)
            problems = verify_applied(payload)
            if not problems:
                break
            print("write was replaced by a concurrent regeneration (%d problem(s)); retrying"
                  % len(problems))
        json.dump(strip_trades(payload), open(OUT_JSON, "w", encoding="utf-8"),
                  indent=1, ensure_ascii=True)
        if problems:
            print("NOT REPUBLISHED: %s" % "; ".join(problems[:4]))
            return 1
        print("republished %d rows" % len(changed))
        for c in changed:
            if c["cost_bps_rt_from"] != c["cost_bps_rt_to"]:
                print("  %-34s cost_bps_rt %s -> %s"
                      % (c["id"], c["cost_bps_rt_from"], c["cost_bps_rt_to"]))
    print(payload["verdict"]["headline"])
    if payload["findings"]:
        print("findings:")
        for f in payload["findings"]:
            print("  - " + f)
    if not payload["invariant_holds"]:
        print("INVARIANT BROKEN: %s" % payload["rows_whose_published_mean_improves"])
        return 1
    if payload["board_scan"]["violating"]:
        print("board rows still on another basis: %s"
              % [v["id"] for v in payload["board_scan"]["violating"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
