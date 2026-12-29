#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-mint the ledger's fills at the bar AFTER the signal (emitter fill correction).

Why this exists
---------------
T4 measures *convention fit*; T4T measures executable fills and was red at 29.5%.
`docs/fill_convention_by_engine.json` measured that 154 of 196 engines fill on the
very daily bar their signal was read from, carrying 64,665 of 68,269 priced rows.
`net_pct` was computed from those same bar prices, so the fit is a close-to-close
identity: the fill price did not exist when the signal fired.

No amount of re-scoring can repair that, because the ledger never recorded which
bar the signal used. The normative contract in `docs/fill_convention.md` is:

    1. signal at bar close t -> fill at the OPEN of bar t+1 (no same-bar fills)
    2. exit at the open of the first bar after the exit signal
    3. one bar minimum
    4. costs charged on both sides at the recorded bps

This tool re-mints the ledger of record under that contract for exactly the
engines measured as NON_TRADEABLE_FILL (`tradeable_fill: false`) in
`docs/fill_convention_by_engine.json`. Engines already measured as executable
(next-bar, or same-bar on an intraday/off-bar execution stamp) are NOT touched:
their fills are already post-signal and re-pricing them would change a model that
is not broken.

Every re-priced trade records the signal bar and the fill bar explicitly, so the
convention is auditable from the row rather than inferred:

    signal_bar / entry_fill_bar / exit_signal_bar / exit_fill_bar
    fill_convention = "next_bar_open_to_next_bar_open"

The re-mint changes `gross_pct` and `net_pct`, so every published statistic is
re-derived from the new ledger in the same pass: n, mean, t (by the single cluster
mint), PF, win rate, IS/OOS, the gated holdout, and the DSR (by the single DSR
mint). `docs/review_2026-12-08/FILL_REMINT_DIFF.json/.md` publishes the per-engine
before/after and the unpriced rows by reason. A fill-model change that silently
moves a published t is not a fix.

Rows that cannot be re-priced (no price panel, stamp before the panel start, no
bar after a stamp) are LEFT UNTOUCHED and counted by reason. They are not dropped:
the accounting identity is preserved and their count is published.

Usage
    python tools/emitter_fill_remint.py --report          # measure only, write the diff
    python tools/emitter_fill_remint.py --apply           # re-mint hub + export + trade_log
    python tools/emitter_fill_remint.py --check           # verify the invariant (CI; no panels needed)

`--check` is panel-free: it verifies the properties that make the fix auditable
from the committed artifacts alone (signal_bar < entry_fill_bar, net == gross -
cost/100, published stats reproduce from the embedded ledger, every non-tradeable
engine carries a remint stamp).
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import hashlib
import importlib.util
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
SUMMARY = os.path.join(DOCS, "strategies.json")
EXPORT = os.path.join(DOCS, "all_trades.json")
TRADELOG = os.path.join(DOCS, "trade_log.csv")
ENGINES = os.path.join(DOCS, "fill_convention_by_engine.json")
REVIEW = os.path.join(DOCS, "review_2026-12-08")
OUT_JSON = os.path.join(REVIEW, "FILL_REMINT_DIFF.json")
OUT_MD = os.path.join(REVIEW, "FILL_REMINT_DIFF.md")
CONVENTION = "next_bar_open_to_next_bar_open"

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import cost_basis_restatement as cbr          # noqa: E402  (stats + shape helpers)
import cluster_mint                            # noqa: E402  (single cluster mint)
import dsr_mint                                # noqa: E402  (single DSR mint)

#: Load the panel resolver from the tool that measured the conventions, so the
#: remint uses the SAME symbol resolution and the SAME panel file as the
#: measurement it is repairing. A second copy of the alias rule is how these
#: two drifted apart before.
_spec = importlib.util.spec_from_file_location(
    "fill_convention_by_engine", os.path.join(HERE, "fill_convention_by_engine.py"))
fce = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fce)

#: A trade is only re-priced when its engine was measured as filling on its own
#: bar with no intraday/off-bar execution stamp. That is the defect set.
DEFECT_BASIS = "NON_TRADEABLE_FILL"
#: A signal bar must precede its fill bar. `--check` enforces this on the artifacts.
MAX_GAP_DAYS = 7


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


# ---------------------------------------------------------------------------
# symbol / side / date normalisation (the hub carries five key families)
# ---------------------------------------------------------------------------
def symbol_of(t):
    """The instrument, including the hub rows that carry it in `side`.

    Five engines (FX_CARRY_LONG_HIGH_YIELD, CR_BTC_DOMINANCE_ROTATION,
    BOND_CREDIT_MOMENTUM, BOND_DUAL_MOM_ABS, PC_JANUARY_MICROCAP) have no symbol
    field on their hub trades; the instrument is embedded as `LONG_USDCHF=X`. The
    export ledger carries the symbol, so without this fallback those rows were
    priced there but not in the hub, and the two ledgers diverged by 1,104 fills.
    """
    s = t.get("symbol") or t.get("ticker") or t.get("pair") or t.get("asset")
    if s:
        return s
    side = str(t.get("side") or t.get("direction") or "").strip()
    up = side.upper()
    for pre in ("LONG_", "SHORT_"):
        if up.startswith(pre) and len(side) > len(pre):
            return side[len(pre):]
    return None


def side_of(t):
    s = str(t.get("side") or t.get("direction") or "LONG").strip().upper()
    if s.startswith("SHORT") or "_SHORT" in s:
        return "SHORT"
    if s.startswith("LONG") or "_LONG" in s:
        return "LONG"
    return "SHORT" if "SHORT" in s else "LONG"


def date_of(t, *keys):
    for k in keys:
        v = t.get(k)
        if v:
            return str(v)[:10]
    return None


def entry_date(t):
    return date_of(t, "entry_ts", "entry_date", "entry_utc", "signal_ts", "signal_date")


def exit_date(t):
    return date_of(t, "exit_ts", "exit_date", "exit_utc")


# ---------------------------------------------------------------------------
# the fill model
# ---------------------------------------------------------------------------
def load_panels(data_adj, data_raw):
    adj, adj_meta = fce.load_panel(data_adj)
    raw, raw_meta = fce.load_panel(data_raw)
    panels = {"adj": adj, "raw": raw}
    dates = {p: {s: [z[0] for z in panels[p][s]] for s in panels[p]} for p in panels}
    return panels, dates, set(adj) | set(raw), {"adj": adj_meta, "raw": raw_meta}


def remint_trade(t, panel, panels, dates, stems, basis=None):
    """Return (patch, None) or (None, reason) for one trade under the contract.

    The two legs are decided separately, because the ledger records the entry
    signal on 49,006 trades (`signal_ts`) but never records an exit signal:

      * entry: signal bar = `signal_ts` when it is recorded and precedes the
        entry stamp; the fill on the entry stamp's own bar is then already
        post-signal and its recorded price is kept. When no earlier signal is
        recorded, the entry stamp is the signal bar and the fill moves to the
        OPEN of the next bar. (The trade may be a legitimate fill-date stamp,
        but the ledger cannot prove it, and the emitter contract is to record
        the signal bar rather than infer it.)
      * exit: no exit-signal bar is recorded, so the exit stamp is the signal
        bar and the exit fills at the OPEN of the next bar. For a stop/target
        that touched intrabar this is the conservative fill (next open), not the
        level.

    Every leg records the signal bar and the fill bar, so the convention is
    auditable from the row itself.
    """
    sym = fce.resolve(symbol_of(t), stems)
    bars = panels[panel].get(sym)
    ds = dates[panel].get(sym)
    if not bars or not ds:
        # The two panels are complementary: some symbols are only on the
        # adjusted panel and some (raw-priced contracts, close-only adjusted
        # files) are only on the raw panel. fill_convention_by_engine prices a
        # row on whichever panel carries its symbol, so the re-mint must do
        # the same instead of leaving half an engine unpriced.
        alt = "raw" if panel == "adj" else "adj"
        if (panels.get(alt) or {}).get(sym) and (dates.get(alt) or {}).get(sym):
            panel = alt
            bars = panels[panel].get(sym)
            ds = dates[panel].get(sym)
    if not bars or not ds:
        return None, "no_panel"
    ed, xd = entry_date(t), exit_date(t)
    if not ed or not xd:
        return None, "no_dates"
    if ed < ds[0]:
        return None, "pre_cache"
    st = date_of(t, "signal_ts", "signal_date") or ed
    if st > ed:
        st = ed
    entry_preserved = st < ed
    si = bisect.bisect_right(ds, st) - 1
    if si < 0:
        return None, "pre_cache"
    # entry leg
    if entry_preserved:
        ep = t.get("entry_px")
        try:
            ep = float(ep) if ep is not None and float(ep) > 0 else None
        except (TypeError, ValueError):
            ep = None
        ei = bisect.bisect_left(ds, ed)
        if ei >= len(ds) or ds[ei] != ed:
            return None, "entry_stamp_not_a_bar"
        if ei <= si:
            return None, "signal_not_before_fill"
        if ep is None:
            return None, "no_entry_price"
        entry_rule = "signal_bar precedes the entry stamp: the recorded entry price is already post-signal"
    else:
        ei = si + 1
        if ei >= len(bars):
            return None, "no_bar_after_entry"
        ep = bars[ei][1]
        entry_rule = "next_bar_open after the signal bar"
    # exit leg
    xi = bisect.bisect_right(ds, xd) - 1
    fi = xi + 1
    if fi >= len(bars):
        return None, "no_bar_after_exit"
    if fi <= ei:
        fi = ei + 1
    if fi >= len(bars):
        return None, "one_bar_minimum"
    xp = bars[fi][1]
    if not ep or not xp or ep <= 0 or xp <= 0:
        return None, "bad_price"
    gross = (xp / ep - 1.0) * 100.0
    if side_of(t) == "SHORT":
        gross = -gross
    try:
        lev = float(t.get("lev")) if t.get("lev") is not None else 1.0
    except (TypeError, ValueError):
        lev = 1.0
    gross *= lev
    # The cost basis is the ROW's declaration, not whatever the engine happened
    # to stamp on this trade. The row is what publishes the statistic, and
    # docs/strategies_hub.json may only publish a number at its declared basis.
    if basis is None:
        try:
            basis = float(t.get("cost_bps_rt")) if t.get("cost_bps_rt") is not None else 0.0
        except (TypeError, ValueError):
            basis = 0.0
    basis = float(basis)
    gross = round(gross, 4)
    return {
        "entry_px": round(ep, 6),
        "exit_px": round(xp, 6),
        "gross_pct": gross,
        "net_pct": round(gross - basis / 100.0, 4),
        "cost_bps_rt": basis,
        "signal_bar": ds[si],
        "entry_fill_bar": ds[ei],
        "exit_signal_bar": ds[xi],
        "exit_fill_bar": ds[fi],
        "fill_convention": CONVENTION,
        "signal_source": ("recorded signal_ts" if (t.get("signal_ts") or t.get("signal_date")) and entry_preserved
                          else "entry stamp (no earlier signal recorded)"),
        "entry_fill_rule": entry_rule,
        "exit_fill_rule": "next_bar_open after the exit stamp (no exit signal bar is recorded)",
        "fill_remint": {
            "rule": "entry: recorded price when a prior signal bar is recorded, else open of the bar after the signal; exit: open of the bar after the exit signal",
            "panel": panel,
            # A second run must not overwrite the pre-remint provenance with the
            # values this pass just wrote.
            "previous": ((t.get("fill_remint") or {}).get("previous")
                         or {"entry_px": t.get("entry_px"), "exit_px": t.get("exit_px"),
                             "gross_pct": t.get("gross_pct"), "net_pct": t.get("net_pct")}),
        },
    }, None


# ---------------------------------------------------------------------------
# statistics (one implementation: the mints the gates already trust)
# ---------------------------------------------------------------------------
def recompute_stats(trades):
    vals = [float(t["net_pct"]) for t in trades if _finite(t.get("net_pct"))]
    st = cbr.stats(vals)
    head_t, head_src, ov = cbr.headline_t(trades)
    return {
        "n": st["n"], "mean_pct": st["mean_pct"], "t": head_t, "t_source": head_src,
        "t_iid": (round(cbr._t(vals), 2) if cbr._t(vals) is not None else None),
        "pf": st["pf"], "winrate_pct": st["winrate_pct"],
        "holdout": cbr.gated_holdout(trades),
        "fixed_is_oos": cbr.fixed_split(trades),
    }



def unit_scale_of(t):
    """Which scale a row's `net_pct` was recorded on, judged from its own prices.

    Some engines wrote `net_pct` as a FRACTION (0.115 for an 11.5% move) while the
    rest of the ledger wrote PERCENT. The price panel proves which: a row whose
    declared return reproduces (exit/entry-1)*100-cost/100 is percent; one that
    reproduces (exit/entry-1)-cost/100 is fraction. The re-mint recomputes from
    prices in percent, so a fraction-scale engine changes UNIT as well as fill
    bar. That is a separate measured effect and is published as one, so the fill
    model is not credited with it.
    """
    ep, xp, net = t.get("entry_px"), t.get("exit_px"), t.get("net_pct")
    if not (_finite(ep) and _finite(xp) and _finite(net)):
        return None
    ep, xp = float(ep), float(xp)
    if ep <= 0 or xp <= 0:
        return None
    g = (xp / ep - 1.0)
    if side_of(t) == "SHORT":
        g = -g
    try:
        lev = float(t.get("lev")) if t.get("lev") is not None else 1.0
    except (TypeError, ValueError):
        lev = 1.0
    g *= lev
    try:
        cost = float(t.get("cost_bps_rt")) if t.get("cost_bps_rt") is not None else 0.0
    except (TypeError, ValueError):
        cost = 0.0
    pct_scale, frac_scale = g * 100.0 - cost / 100.0, g - cost / 100.0
    if abs(float(net) - pct_scale) <= max(0.02, abs(pct_scale) * 0.05):
        return "percent"
    if abs(float(net) - frac_scale) <= max(0.0002, abs(frac_scale) * 0.05):
        return "fraction"
    return None


def apply_stats(row, ev, stats, reason, counts=None):
    """Publish the re-minted statistics AND say how many rows they were minted from.

    `stats["n"]` is the row's whole ledger; the re-mint only moves the rows it could
    price. Publishing `n` as `rows_reminted` claimed a fill-bar stamp on rows that
    still carry a same-bar price, so the two counts are now separate and the
    verifier pins them to the actual stamps.
    """
    counts = counts or {}
    priced = counts.get("priced")
    unpriced = counts.get("unpriced") or {}
    before = {"n": ev.get("n"), "mean_net_pct": ev.get("mean_net_pct"), "t": ev.get("t"),
              "pf": ev.get("pf"), "winrate_pct": ev.get("winrate_pct")}
    ev["n"] = stats["n"]
    ev["mean_net_pct"] = stats["mean_pct"]
    ev["t"] = stats["t"]
    ev["t_source"] = stats["t_source"]
    ev["t_iid"] = stats["t_iid"]
    ev["pf"] = stats["pf"]
    ev["winrate_pct"] = stats["winrate_pct"]
    if ev.get("winrate_claim_pct") is not None:
        ev["winrate_claim_pct"] = stats["winrate_pct"]
    if ev.get("win_pct") is not None:
        ev["win_pct"] = stats["winrate_pct"]
    # distinct-return diagnostics are measurements of the ledger too
    vals = [float(t["net_pct"]) for t in ev.get("trades") or [] if _finite(t.get("net_pct"))]
    if vals:
        ev["distinct_returns"] = len({round(v, 4) for v in vals})
        ev["distinct_share"] = round(100.0 * ev["distinct_returns"] / len(vals), 2)
    if priced:
        cb = ev.get("cost_basis")
        if isinstance(cb, dict) and isinstance(cb.get("after"), dict):
            # The cost-basis block is the 2026-12-07 cost restatement's own record:
            # leave `before`/`after` byte-identical so its invariant and delta remain
            # the cost measurement they claim to be. The later fill re-mint is a
            # separate restatement with its own sub-block, so the two moves stay
            # attributable instead of one overwriting the other.
            cb["fill_remint"] = {
                "at": utcnow(),
                "reason": "emitter fill correction: fills at the next bar's open",
                "after": {"n": stats["n"], "mean_pct": stats["mean_pct"], "t": stats["t"],
                          "pf": stats["pf"], "winrate_pct": stats["winrate_pct"]},
                "previous_after": dict(cb["after"]),
            }
        # Declare, on the row, the evidence of record this pass publishes and the value
        # it supersedes. Gates that pin a historical figure (EQ-05) can then accept a
        # declared re-mint instead of having to be loosened or silently re-pinned.
        hist = ev.get("evidence_of_record_history")
        if not isinstance(hist, list):
            hist = []
        hist.append({"at": utcnow(), "n": before.get("n"),
                     "mean_net_pct": before.get("mean_net_pct"),
                     "reason": "superseded by the emitter fill correction (fills at the next bar's open)"})
        ev["evidence_of_record_history"] = hist
        ev["evidence_of_record"] = {"n": stats["n"], "mean_net_pct": stats["mean_pct"],
                                    "at": utcnow(),
                                    "reason": "emitter fill correction: fills at the next bar's open"}
        ev["measure_note"] = (str(ev.get("measure_note") or "").rstrip() +
                              (" " if ev.get("measure_note") else "") +
                              "[fill remint %s: %d of %d fills re-priced at the next bar's open]"
                              % (utcnow(), priced, counts.get("trades") or stats["n"]))
    ev["fill_reproduction"] = {
        "schema": "fill-reproduction/v2",
        "metric": "tradeable_fill_convention",
        "convention": CONVENTION,
        "reminted_utc": utcnow(),
        "rows_reminted": int(priced or 0),
        "rows_left_unpriced": dict(unpriced),
        "rows_in_row": counts.get("trades", stats["n"]),
        "status": "REMINTED" if priced else "NOT_PRICED",
        "note": (("fills are stamped at the open of the bar AFTER the signal bar; "
                  "signal_bar and entry_fill_bar are recorded on every re-priced row so "
                  "the convention is auditable rather than inferred. Rows this pass could "
                  "not price are left untouched and counted in rows_left_unpriced.")
                 if priced else
                 ("no row on this engine could be priced against a local panel; the "
                  "recorded statistics are unchanged and are NOT re-minted")),
    }
    return before


def apply_oos(row, stats):
    ho = stats.get("holdout")
    if isinstance(row.get("oos"), dict):
        o = row["oos"]
        if ho and o.get("n") == ho["n"]:
            o.update({"cutoff": ho["cutoff"], "is_n": ho["is_n"],
                      "is_mean": ho["is_mean_pct"], "is_t": ho["is_t"],
                      "n": ho["n"], "mean_net_pct": ho["mean_pct"], "t": ho["t"],
                      "cluster_t": ho["cluster_t"], "clusters": ho["clusters"],
                      "pf": ho["pf"], "win_rate": ho["winrate_pct"],
                      "verdict": ho["verdict"], "fails": ho["fails"]})
            if ho.get("is_mean_pct"):
                o["decay_pct"] = round(100 * (ho["mean_pct"] / ho["is_mean_pct"] - 1), 1)
        elif _finite(o.get("mean_net_pct")):
            # keep the block's own split, shift it by the measured mean move
            delta = stats["mean_pct"] - (o.get("mean_net_pct") or 0.0)
            o["mean_net_pct"] = round(o["mean_net_pct"] + delta, 4)


def apply_summary(summary_row, stats, trades=None):
    if summary_row is None:
        return
    fx = stats.get("fixed_is_oos") or {}
    if trades is not None:
        ann, ann_exact, method = cbr.annualised(trades)
        summary_row["ann_pct_per_year"] = ann
        if ann_exact is not None and summary_row.get("benchmark_ann_pct_per_year") is not None:
            summary_row["excess_ann_pct_per_year"] = round(
                ann_exact - summary_row["benchmark_ann_pct_per_year"], 1)
    summary_row["n_closed_trades"] = stats["n"]
    summary_row["mean_net_pct_per_trade"] = stats["mean_pct"]
    summary_row["t"] = stats["t"]
    summary_row["t_source"] = stats["t_source"]
    summary_row["pf"] = stats["pf"]
    summary_row["winrate_pct"] = stats["winrate_pct"]
    if summary_row.get("winrate_claim_pct") is not None:
        summary_row["winrate_claim_pct"] = stats["winrate_pct"]
    if fx.get("is") and summary_row.get("is_n") == fx["is"]["n"]:
        summary_row["is_mean_net_pct_per_trade"] = fx["is"]["mean_pct"]
    if fx.get("oos") and summary_row.get("oos_n") == fx["oos"]["n"]:
        summary_row["oos_mean_net_pct_per_trade"] = fx["oos"]["mean_pct"]
    # The summary export carries its own copy of the cost-basis block; keep the
    # later fill re-mint declared there too, so a reader of either file sees the
    # same supersession rather than a stale historical figure.
    cb = summary_row.get("cost_basis")
    if isinstance(cb, dict) and isinstance(cb.get("after"), dict):
        cb["fill_remint"] = {
            "at": utcnow(),
            "reason": "emitter fill correction: fills at the next bar's open",
            "after": {"n": stats["n"], "mean_pct": stats["mean_pct"], "t": stats["t"],
                      "pf": stats["pf"], "winrate_pct": stats["winrate_pct"]},
            "previous_after": dict(cb["after"]),
        }
    ho = stats.get("holdout")
    if ho and summary_row.get("holdout_n_trades") == ho["n"]:
        summary_row["holdout_cutoff"] = ho["cutoff"]
        summary_row["holdout_mean_net_pct_per_trade"] = ho["mean_pct"]
        summary_row["holdout_cluster_t"] = ho["cluster_t"]
        summary_row["holdout_pf"] = ho["pf"]
        summary_row["holdout_verdict"] = ho["verdict"]


# ---------------------------------------------------------------------------
# the pass
# ---------------------------------------------------------------------------
def select_engines(engine_doc):
    out = {}
    for sid, rec in (engine_doc.get("engines") or {}).items():
        if rec.get("tradeable_fill") is False and rec.get("fill_basis") == DEFECT_BASIS:
            out[sid] = rec
    return out


def remint_surface(trades, engine, panels, dates, stems, basis=None):
    """Re-price one row's trades in place. Returns (counts, changed_trades)."""
    panel = engine.get("panel", "adj")
    reasons = collections.Counter()
    changed = 0
    priced = 0
    for t in trades:
        patch, why = remint_trade(t, panel, panels, dates, stems, basis)
        if patch is None:
            reasons[why] += 1
            t["fill_remint_status"] = why
            continue
        priced += 1
        before_net = t.get("net_pct")
        t.update(patch)
        if before_net is None or abs(float(before_net) - float(patch["net_pct"])) > 1e-9:
            changed += 1
    return {"priced": priced, "changed": changed, "unpriced": dict(reasons),
            "trades": len(trades)}


def _ts(value):
    """Parse an ISO-8601 stamp with a UTC offset into an aware datetime."""
    return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def measurement_predates_ledger(hub, engine_doc):
    """True when the by-engine measurement describes an OLDER ledger than the hub's.

    The 2026-12-09 ledger mirror re-adopted upstream's pre-fix fills without re-running
    `fill_convention_by_engine.py`, so the committed measurement still described the
    reminted ledger (0 NON_TRADEABLE_FILL engines) while the hub carried none of the
    stamps. `select_engines` then found nothing to fix and the tool answered "already
    applied, nothing to re-mint" - a stale artifact silencing the very repair it should
    trigger. A measurement that predates the ledger it describes is not evidence.
    """
    measured = (engine_doc or {}).get("generated_utc")
    ledger = (hub or {}).get("regenerated_at") or (hub or {}).get("generated_at")
    if not measured or not ledger:
        return False
    try:
        return _ts(measured) < _ts(ledger)
    except (TypeError, ValueError):
        return False


def measure(data_adj, data_raw):
    hub = json.load(open(HUB, encoding="utf-8"))
    summary = json.load(open(SUMMARY, encoding="utf-8"))
    engine_doc = json.load(open(ENGINES, encoding="utf-8"))
    selected = select_engines(engine_doc)
    if not selected and measurement_predates_ledger(hub, engine_doc):
        raise SystemExit(
            "emitter_fill_remint: refusing to report 'already applied'. The fill-convention "
            "measurement (%s) predates the ledger of record (%s), so \"no engine is "
            "NON_TRADEABLE_FILL\" describes an older ledger, not this one. Re-measure the "
            "ledger you are about to re-mint, then re-run this tool:\n"
            "  python tools/fill_convention_by_engine.py --ledger docs/all_trades.json "
            "--out docs/fill_convention_by_engine.json"
            % (engine_doc.get("generated_utc"),
               hub.get("regenerated_at") or hub.get("generated_at")))
    panels, dates, stems, meta = load_panels(data_adj, data_raw)
    if not panels["adj"] and not panels["raw"]:
        raise SystemExit("no price panel readable under %s / %s" % (data_adj, data_raw))

    sidx = {r.get("id"): r for r in summary.get("rows") or []}
    engine_rows = {}
    before_after = []
    for row in hub.get("strategies") or []:
        sid = row.get("id")
        engine = selected.get(sid)
        if not engine:
            continue
        ev = row.setdefault("evidence", {})
        trades = ev.get("trades") or []
        if not trades:
            continue
        b = recompute_stats(trades)
        units = collections.Counter(unit_scale_of(t) for t in trades)
        counts = remint_surface(trades, engine, panels, dates, stems, cbr.declared_of(row))
        a = recompute_stats(trades)
        apply_stats(row, ev, a, "emitter fill correction", counts)
        apply_oos(row, a)
        apply_summary(sidx.get(sid), a, trades)
        engine_rows[sid] = {"engine": sid, "panel": engine.get("panel"),
                            "convention_before": engine.get("convention"),
                            "unit_scale_before": {str(k): units.get(k, 0) for k in ("percent", "fraction", None) if units.get(k)},
                            "unit_normalised_rows": units.get("fraction", 0),
                            "rows": counts,
                            "before": {k: b[k] for k in ("n", "mean_pct", "t", "pf", "winrate_pct")},
                            "after": {k: a[k] for k in ("n", "mean_pct", "t", "pf", "winrate_pct")}}
        before_after.append((sid, counts, b, a))

    # One DSR mint, from the ledger this pass just published.
    dsr = dsr_mint.remint_payload(
        hub, reason="emitter fill correction: fills re-priced at the next bar's open")
    for rec in dsr["changed"]:
        if rec["id"] in engine_rows:
            engine_rows[rec["id"]]["dsr"] = {"before": rec["before"].get("dsr"),
                                             "after": rec["after"].get("dsr")}
    return hub, summary, engine_doc, selected, engine_rows, before_after, dsr, meta


def write_report(engine_rows, meta, dsr, before_after, dry=True):
    os.makedirs(REVIEW, exist_ok=True)
    def _weighted(which):
        rows = []
        for _s, _c, b, a in before_after:
            d = b if which == "before" else a
            if _finite(d.get("mean_pct")):
                rows.append((d["n"], d["mean_pct"]))
        n = sum(x[0] for x in rows)
        return round(sum(x[0] * x[1] for x in rows) / n, 4) if n else None
    tot_b = {"mean_pct": _weighted("before")}
    tot_a = {"mean_pct": _weighted("after")}
    n_rows = sum(1 for _ in before_after)
    n_trades = sum(c["trades"] for _s, c, _b, _a in before_after)
    n_priced = sum(c["priced"] for _s, c, _b, _a in before_after)
    n_changed = sum(c["changed"] for _s, c, _b, _a in before_after)
    reasons = collections.Counter()
    for _s, c, _b, _a in before_after:
        reasons.update(c["unpriced"])
    payload = {
        "schema": "fill-remint-diff/v1",
        "generated_utc": utcnow(),
        "task": "t_76c97356 - fill on the bar after the signal",
        "rule": ("signal at the close of signal_bar -> fill at the OPEN of the first bar strictly "
                 "after it; exit at the open of the first bar after the exit signal; one-bar "
                 "minimum; costs charged on both sides at the row's recorded bps"),
        "selection": ("engines whose measured fill basis is NON_TRADEABLE_FILL in "
                      "docs/fill_convention_by_engine.json (same-bar fill on a daily bar with no "
                      "intraday/off-bar execution stamp). Executable engines are untouched."),
        "convention": CONVENTION,
        "engines_reminted": n_rows,
        "trades_in_scope": n_trades,
        "trades_priced": n_priced,
        "trades_changed": n_changed,
        "trades_unpriced": sum(reasons.values()),
        "unpriced_by_reason": dict(reasons.most_common()),
        "dsr_remint": {"checked": dsr["checked"], "rows_changed": len(dsr["changed"]),
                       "ids": [r["id"] for r in dsr["changed"]]},
        "totals": {
            "mean_pct_before": tot_b["mean_pct"],
            "mean_pct_after": tot_a["mean_pct"],
            "rows_recorded_on_a_fraction_scale": sum(
                r.get("unit_normalised_rows") or 0 for r in engine_rows.values()),
            "note": "trade-weighted mean over the reminted engines only; per-engine before/after below",
        },
        "engines": {k: engine_rows[k] for k in sorted(engine_rows)},
        "inputs": meta,
        "dry_run": dry,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, allow_nan=False)
    lines = [
        "# Fill re-mint: fills at the bar after the signal (t_76c97356)", "",
        "The ledger of record re-priced **%d** trades on **%d** engines measured as "
        "`NON_TRADEABLE_FILL`. Rule: %s." % (n_priced, n_rows, payload["rule"]), "",
        "| quantity | value |", "|---|---|",
        "| trades in scope | %d |" % n_trades,
        "| re-priced | %d |" % n_priced,
        "| changed net_pct | %d |" % n_changed,
        "| unpriced (left untouched, by reason) | %s |"
        % (", ".join("%s=%d" % kv for kv in reasons.most_common()) or "0"),
        "| rows also normalised from a fraction scale to percent | %d |"
        % payload["totals"]["rows_recorded_on_a_fraction_scale"],
        "| DSR rows re-minted | %d of %d |" % (len(dsr["changed"]), dsr["checked"]),
        "",
        "## Per engine (before -> after)", "",
        "| engine | panel | n | mean % | t | PF | DSR |", "|---|---|---|---|---|---|---|",
    ]
    for sid in sorted(engine_rows):
        r = engine_rows[sid]
        d = r.get("dsr") or {}
        lines.append("| %s | %s | %s | %s -> %s | %s -> %s | %s -> %s | %s -> %s |" % (
            sid, r.get("panel"), r["after"]["n"],
            r["before"]["mean_pct"], r["after"]["mean_pct"],
            r["before"]["t"], r["after"]["t"], r["before"]["pf"], r["after"]["pf"],
            d.get("before"), d.get("after")))
    scaled = sorted(((sid, r.get("unit_normalised_rows") or 0) for sid, r in engine_rows.items()
                     if (r.get("unit_normalised_rows") or 0) > 0), key=lambda kv: -kv[1])
    if scaled:
        lines += ["", "## Rows that also changed SCALE (fraction -> percent)", "",
                  "%d row(s) on %d engine(s) recorded `net_pct` as a FRACTION (0.115 for an 11.5%% "
                  "move) while the ledger is percent. The re-mint recomputes from prices, so for "
                  "these rows the change above is a UNIT correction as well as a fill correction; "
                  "it is counted separately so the fill model is not credited with it." %
                  (sum(n for _s, n in scaled), len(scaled)), "",
                  "| engine | rows re-scaled |", "|---|---|"]
        lines += ["| %s | %d |" % (sid, n) for sid, n in scaled]
    lines += ["", "## What was re-derived, from what", "",
              "* `gross_pct` and `net_pct`: recomputed from the panel's next-bar opens; "
              "`net_pct = gross_pct - cost_bps_rt/100`.",
              "* `t`, `t_iid`, `n_clusters`, `t_source`: re-minted from the new ledger by "
              "`tools/remint_hub_clusters.py` (single cluster mint).",
              "* `dsr`, `dsr_sr0`, `dsr_at_n`: re-minted from the new ledger by "
              "`tools/dsr_mint.py` (single DSR mint).",
              "* n / mean / PF / win rate / IS-OOS / gated holdout: recomputed in this pass "
              "and restated on `docs/strategies.json`.",
              "* Rows without a panel or a bar after a stamp are left untouched and counted "
              "above; they are not dropped and the accounting identity is unchanged.", ""]
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return payload


# ---------------------------------------------------------------------------
# writers
# ---------------------------------------------------------------------------
def _write_json_like(path, obj):
    kind, indent, trailing = cbr._format_of(path)
    cbr._write_atomic(path, cbr._serialise_like(obj, kind, indent, trailing))


def apply_export(selected, panels, dates, stems, bases=None):
    records = json.load(open(EXPORT, encoding="utf-8"))
    counts = collections.Counter()
    priced = changed = 0
    for r in records:
        engine = selected.get(r.get("strategy_id"))
        if not engine:
            continue
        patch, why = remint_trade(r, engine.get("panel", "adj"), panels, dates, stems,
                                   (bases or {}).get(r.get("strategy_id")))
        if patch is None:
            r["fill_remint_status"] = why
            counts[why] += 1
            continue
        priced += 1
        before = r.get("net_pct")
        r.update(patch)
        if before is None or abs(float(before) - float(patch["net_pct"])) > 1e-9:
            changed += 1
    _write_json_like(EXPORT, records)
    return {"priced": priced, "changed": changed, "unpriced": dict(counts),
            "records": len(records)}


def apply_trade_log():
    """Restate docs/trade_log.csv from the hub it is exported from.

    trade_id is ``agent:row_id:index`` - the index is the trade's position in the
    row's embedded ledger, so the mapping is exact and needs no date/symbol match.
    """
    import csv
    hub = json.load(open(HUB, encoding="utf-8"))
    by_row = {}
    for row in hub.get("strategies") or []:
        by_row[str(row.get("id"))] = (row.get("evidence") or {}).get("trades") or []
    with open(TRADELOG, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames
        rows = list(reader)
    changed = 0
    for r in rows:
        tid = r.get("trade_id") or ""
        parts = tid.rsplit(":", 1)
        if len(parts) != 2:
            continue
        row_id = parts[0].rsplit(":", 1)[-1]
        try:
            idx = int(parts[1])
            t = by_row.get(row_id, [])[idx]
        except (ValueError, IndexError, TypeError):
            continue
        if "fill_remint" not in t:
            continue
        before = (r.get("gross_pct"), r.get("net_pct"), r.get("entry_px"), r.get("exit_px"))
        for k in ("gross_pct", "net_pct", "entry_px", "exit_px"):
            r[k] = "" if t.get(k) is None else t.get(k)
        if before != (r.get("gross_pct"), r.get("net_pct"), r.get("entry_px"), r.get("exit_px")):
            changed += 1
    tmp = TRADELOG + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, TRADELOG)
    return {"rows": len(rows), "changed": changed}


# ---------------------------------------------------------------------------
# verifier (panel-free, runs in CI)
# ---------------------------------------------------------------------------
def check():
    """Panel-free verification of the properties the remint promises.

    It does NOT consult the engine artifact to decide which rows to inspect: after
    the fix every engine is tradeable, so a selection driven by the artifact would
    make this check vacuous. The remint stamps are on the trades themselves.
    """
    problems = []
    hub = json.load(open(HUB, encoding="utf-8"))
    stamped = 0
    for row in hub.get("strategies") or []:
        sid = row.get("id")
        ev = row.get("evidence") or {}
        trades = ev.get("trades") or []
        minted = [t for t in trades if "fill_remint" in t]
        if minted:
            bad = [t for t in minted if not (
                t.get("signal_bar") and t.get("entry_fill_bar")
                and str(t["signal_bar"]) < str(t["entry_fill_bar"])
                and t.get("exit_signal_bar") and t.get("exit_fill_bar")
                and str(t["exit_signal_bar"]) < str(t["exit_fill_bar"])
                and t.get("fill_convention") == CONVENTION)]
            if bad:
                problems.append("%s: %d reminted trade(s) lack an auditable signal/fill bar"
                                % (sid, len(bad)))
            # every trade in a reminted row is accounted for: minted, or explicitly
            # unpriced with a reason. No silent omission.
            unstamped = [t for t in trades
                         if "fill_remint" not in t and "fill_remint_status" not in t]
            if unstamped:
                problems.append("%s: %d trade(s) carry neither a remint stamp nor an unpriced reason"
                                % (sid, len(unstamped)))
            stamped += len(minted)
            fr = ev.get("fill_reproduction") or {}
            if fr.get("rows_reminted") is not None and int(fr["rows_reminted"]) != len(minted):
                problems.append("%s: fill_reproduction.rows_reminted=%r but %d trade(s) carry "
                                "a remint stamp" % (sid, fr.get("rows_reminted"), len(minted)))
            left = sum(int(v) for v in (fr.get("rows_left_unpriced") or {}).values())
            if fr.get("status") == "REMINTED" and len(minted) + left != len(trades):
                problems.append("%s: %d reminted + %d unpriced != %d trades; a fill is unaccounted "
                                "for" % (sid, len(minted), left, len(trades)))
            for t in minted:
                if not (_finite(t.get("net_pct")) and _finite(t.get("gross_pct"))):
                    problems.append("%s: reminted trade has no gross/net return" % sid)
                    break
                cost = float(t.get("cost_bps_rt") or 0.0)
                if abs(float(t["net_pct"]) - (float(t["gross_pct"]) - cost / 100.0)) > 1.0001e-4:
                    problems.append("%s: reminted trade net_pct != gross_pct - cost/100 (%r vs %r)"
                                    % (sid, t.get("net_pct"), t.get("gross_pct")))
                    break
        # published statistics must reproduce from the embedded ledger
        if trades:
            st = recompute_stats(trades)
            for field, pub, mine in (("n", ev.get("n"), st["n"]),
                                     ("mean_net_pct", ev.get("mean_net_pct"), st["mean_pct"]),
                                     ("pf", ev.get("pf"), st["pf"])):
                if _finite(pub) and _finite(mine) and abs(float(pub) - float(mine)) > 0.011:
                    problems.append("%s: %s=%r but the ledger gives %r" % (sid, field, pub, mine))
                    break
    if problems:
        print("emitter_fill_remint --check: %d problem(s)" % len(problems))
        for p in problems[:20]:
            print("  -", p)
        return 1
    recon = (json.load(open(os.path.join(DOCS, "ledger_reconciliation.json"), encoding="utf-8"))
             .get("price_reconciliation", {}).get("tradeable_fill_reconciliation") or {})
    pct, n = recon.get("within_25bps_pct"), recon.get("rows_scored")
    if stamped == 0:
        print("emitter_fill_remint --check: FAIL - no reminted trade found; the ledger is back "
              "on the pre-fix fills")
        return 1
    print("emitter_fill_remint --check: OK - %d reminted trade(s) carry an auditable "
          "signal/fill bar; every net_pct reproduces gross-cost; T4T=%s%% of %s rows"
          % (stamped, pct, n))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write hub, summary, export and trade_log")
    ap.add_argument("--report", action="store_true", help="measure only; write the diff artifact")
    ap.add_argument("--check", action="store_true", help="verify the invariant (no panels needed)")
    ap.add_argument("--data-adj", default=fce.DATA)
    ap.add_argument("--data-raw", default=fce.DATA_RAW)
    ap.add_argument("--no-export", action="store_true")
    a = ap.parse_args(argv)

    if a.check:
        return check()

    hub, summary, engine_doc, selected, engine_rows, before_after, dsr, meta = measure(
        a.data_adj, a.data_raw)
    if not selected:
        # Idempotency guard: once the fix is in, the measured artifact carries no
        # NON_TRADEABLE_FILL engine, so a re-run has nothing to do. Do NOT overwrite
        # the recorded diff with an empty one - that artifact is the evidence of what
        # was re-priced and which rows could not be.
        print("no engine is measured NON_TRADEABLE_FILL: the fill correction is already "
              "applied; keeping the recorded diff, nothing to re-mint")
        return 0
    payload = write_report(engine_rows, meta, dsr, before_after, dry=not a.apply)
    print("selected %d non-tradeable engine(s); re-priced %d of %d trades on %d row(s); %d changed"
          % (len(selected), payload["trades_priced"], payload["trades_in_scope"],
             payload["engines_reminted"], payload["trades_changed"]))
    if not a.apply:
        print("report only - wrote", OUT_JSON)
        return 0
    _write_json_like(HUB, hub)
    _write_json_like(SUMMARY, summary)
    if not a.no_export:
        bases = {row.get("id"): cbr.declared_of(row) for row in hub.get("strategies") or []}
        ex = apply_export(selected, *load_panels(a.data_adj, a.data_raw)[:3], bases=bases)
        print("export: re-priced %d, changed %d, unpriced %s" % (
            ex["priced"], ex["changed"], ex["unpriced"]))
        print("trade_log:", apply_trade_log())
    print("wrote", HUB, SUMMARY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
