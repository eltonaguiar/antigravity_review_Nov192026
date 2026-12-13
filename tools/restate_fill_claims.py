#!/usr/bin/env python3
"""Re-derive the hub's fill-price coverage and HEADLINE OFF flags from its own ledger.

Why this exists
---------------
A fill-model change (``tools/emitter_fill_remint.py --apply``) re-prices every fill in
the embedded ledger. Two blocks that DESCRIBE that ledger are written by the upstream
builder (``tools/strategy_hub.py``) and were therefore left describing the pre-repricing
fills:

  ``evidence.price_coverage``   n / n_priced / priced_share_pct against the trades
  ``row.headline_mismatch``     the submission's headline vs this hub's recompute

``tools/publish_gate.py`` refuses both: a row whose ledger re-prices 253 of 254 fills
while ``price_coverage.n_priced`` says 0 is publishing a stale fact, and a row whose
recompute has moved more than 0.25 pp/trade (or 0.10 PF) away from the submitted
headline without a ``headline_mismatch`` flag is publishing two numbers and showing one.

This tool re-derives both from the ledger the hub actually publishes, calling the
builder's own ``_fill_price_coverage`` so there is ONE definition of coverage rather
than a second copy that can drift. The headline flag uses the builder's own tolerances
(``HEADLINE_MEAN_TOL_PP`` / ``HEADLINE_PF_TOL``) and its published shape, and the deltas
are recomputed from the current pass rather than read back from the row.

What it does not do: it does not touch the submitted headline (that is history), does
not re-price a fill (that is the emitter's job), and does not render the page. After
``--apply`` the page chips come from the builder the next time a flagged row is
rendered (``tools/render_review_rows.py --ids ... --builder ...``).

Usage
    python tools/restate_fill_claims.py --check          # exit 1 on drift, write nothing
    python tools/restate_fill_claims.py --apply
    python tools/restate_fill_claims.py --apply --builder <path/to/strategy_hub.py>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")

#: The review gate's floor; the builder uses the same one (FILLS_PX_MIN_N).
MIN_TRADES = 5
_DIFF = None
#: Fallbacks if the builder cannot be imported (its own published constants).
DEFAULT_MEAN_TOL_PP = 0.25
DEFAULT_PF_TOL = 0.10


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    return None


def load_builder(path):
    """Import the upstream builder module so its coverage function is the only one."""
    if not path or not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location("strategy_hub_builder", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:                                  # pragma: no cover
        print("restate_fill_claims: could not import %s (%s)" % (path, exc))
        return None
    return mod


def coverage_for(trades, builder):
    """Coverage block for a row: the builder's own function, or a plain count."""
    if builder is not None and hasattr(builder, "_fill_price_coverage"):
        return builder._fill_price_coverage(trades)
    priced = sum(1 for t in trades
                 if _num(t.get("entry_px")) and _num(t.get("exit_px")))
    n = len(trades)
    return {"n": n, "n_priced": priced, "n_unpriced": n - priced,
            "priced_share_pct": round(100.0 * priced / n, 2) if n else None}


def ledger_stats(trades):
    nets = [_num(t.get("net_pct")) for t in trades]
    nets = [x for x in nets if x is not None]
    if not nets:
        return None, None, None
    mean = sum(nets) / len(nets)
    wins = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x <= 0))
    pf = (wins / losses) if losses else None
    return len(nets), mean, pf


def _truthful_note(row, cov, trades):
    """Correct a coverage note that claims nothing is priced while fills carry prices.

    The upstream builder writes "the ledger records entry/exit dates and net_pct only -
    no price column at all, so none of the N fill(s) can be re-priced" whenever priced<n
    and no price LEG family was rejected. That sentence was true of the pre-remint
    ledger; after tools/emitter_fill_remint.py --apply most fills carry entry_px/exit_px
    and only a handful could not be priced. Repeating the old sentence publishes a false
    statement about the row, so it is replaced with the count and the emitter's reasons.
    """
    n, priced = cov.get("n"), cov.get("n_priced")
    note = str(cov.get("note") or "")
    if not (isinstance(n, int) and isinstance(priced, int)) or not (0 < priced < n):
        return cov
    if "no price column at all" not in note:
        return cov
    reasons = _unpriced_reasons(row.get("id"))
    if reasons:
        why = ", ".join("%s %d" % (k, v) for k, v in sorted(reasons.items()))
        cov["note"] = ("%d of %d fill(s) carry no entry_px/exit_px: the emitter left them "
                       "unpriced (%s); the other %d are re-priced at their own recorded "
                       "bars" % (n - priced, n, why, priced))
    else:
        cov["note"] = ("%d of %d fill(s) carry no entry_px/exit_px and could not be "
                       "re-priced; the other %d are" % (n - priced, n, priced))
    return cov


def _unpriced_reasons(engine_id):
    """The emitter's unpriced-by-reason counts for one engine, from the recorded diff."""
    global _DIFF
    if _DIFF is None:
        _DIFF = {}
        path = os.path.join(DOCS, "review_2026-12-08", "FILL_REMINT_DIFF.json")
        if os.path.exists(path):
            try:
                doc = json.load(open(path, encoding="utf-8"))
                _DIFF = {k: (v.get("rows") or {}).get("unpriced") or {}
                         for k, v in (doc.get("engines") or {}).items()}
            except Exception:
                _DIFF = {}
    return _DIFF.get(engine_id) or {}


def restate_row(row, builder, mean_tol, pf_tol):
    """Return (changed, reasons) after re-deriving coverage and the headline flag."""
    ev = row.setdefault("evidence", {})
    trades = [t for t in (ev.get("trades") or []) if isinstance(t, dict)]
    changed = []
    if len(trades) < MIN_TRADES:
        return changed, "too few trades to judge"

    cov = coverage_for(trades, builder)
    cov = _truthful_note(row, cov, trades)
    if ev.get("price_coverage") != cov:
        changed.append("price_coverage")
        ev["price_coverage"] = cov

    # The row-level FILLS UNPRICED flag travels with the same count: after a remint
    # every fill carries a price, and a flag that survives that is a false accusation
    # on the page (publish_gate refuses it by name).
    # The row-level chip is "FILLS UNPRICED", i.e. NO fill can be re-priced; a partially
    # priced row is a different chip and must not carry this flag (publish_gate refuses a
    # flag over a row whose fills are priced).
    # The published shape is a DICT (n / n_unpriced / note): the renderer reads it to
    # choose between the FILLS UNPRICED and FILLS PARTIAL chips, so a bare True crashes
    # the builder. It is written whenever any fill is unpriced, not only when all are.
    n_unp = cov.get("n_unpriced")
    want_flag = ({"n": cov.get("n"), "n_unpriced": n_unp,
                  "note": str(cov.get("note") or "")}
                 if isinstance(n_unp, int) and n_unp > 0 else None)
    if want_flag is not None:
        if row.get("fills_unpriced") != want_flag:
            changed.append("fills_unpriced")
            row["fills_unpriced"] = want_flag
    elif "fills_unpriced" in row:
        changed.append("fills_unpriced")
        row.pop("fills_unpriced", None)

    headline = ev.get("headline") if isinstance(ev.get("headline"), dict) else None
    n, mean, pf = ledger_stats(trades)
    if not headline or mean is None:
        return changed, "no submitted headline"
    claim_m = _num(headline.get("mean_net_pct"))
    claim_pf = _num(headline.get("pf"))
    if claim_m is None:
        return changed, "headline carries no mean"

    d_mean = round(mean - claim_m, 4)
    d_pf = (round(pf - claim_pf, 4)
            if (pf is not None and claim_pf is not None) else None)

    # Deltas are recomputed from THIS pass, never read back from the row.
    for key, val in (("ledger_vs_headline", d_mean), ("ledger_vs_headline_pf", d_pf)):
        if val is not None and abs(val) > 1e-6:
            if ev.get(key) != val:
                changed.append(key)
                ev[key] = val
        elif key in ev:
            changed.append(key)
            ev.pop(key, None)

    material = (abs(d_mean) > mean_tol
                or (d_pf is not None and abs(d_pf) > pf_tol))
    if material:
        want = {
            "submitted_n": headline.get("n"),
            "submitted_mean_net_pct": (round(claim_m, 4)),
            "submitted_pf": claim_pf,
            "ledger_n": n,
            "ledger_mean_net_pct": round(mean, 4),
            "ledger_pf": (round(pf, 4) if pf is not None else None),
            "delta_mean_pp": d_mean,
            "delta_pf": d_pf,
            "tolerance": {"mean_pp": mean_tol, "pf": pf_tol},
        }
        if row.get("headline_mismatch") != want:
            changed.append("headline_mismatch")
            row["headline_mismatch"] = want
    elif "headline_mismatch" in row:
        changed.append("headline_mismatch")
        row.pop("headline_mismatch", None)
    return changed, None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write docs/strategies_hub.json")
    ap.add_argument("--check", action="store_true", help="exit 1 if anything would change")
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--builder", default=os.environ.get("REVIEW_HUB_BUILDER", ""),
                    help="path to the upstream tools/strategy_hub.py (coverage function)")
    a = ap.parse_args(argv)

    builder = load_builder(a.builder)
    mean_tol = float(getattr(builder, "HEADLINE_MEAN_TOL_PP", DEFAULT_MEAN_TOL_PP)) if builder else DEFAULT_MEAN_TOL_PP
    pf_tol = float(getattr(builder, "HEADLINE_PF_TOL", DEFAULT_PF_TOL)) if builder else DEFAULT_PF_TOL

    hub = json.load(open(a.hub, encoding="utf-8"))
    drift = {}
    for row in hub.get("strategies") or []:
        changed, _why = restate_row(row, builder, mean_tol, pf_tol)
        if changed:
            drift[row.get("id")] = changed

    if a.check:
        if drift:
            print("restate_fill_claims: DRIFT - %d row(s) describe a ledger they no longer "
                  "carry (coverage=price_coverage, HEADLINE OFF=headline_mismatch)" % len(drift))
            for rid in sorted(drift)[:10]:
                print("  %-28s %s" % (rid, ",".join(drift[rid])))
            return 1
        print("restate_fill_claims: OK - every row's price coverage and headline flag "
              "describe its own ledger%s" % ("" if builder else " (builder not loaded: counts only)"))
        return 0

    if not a.apply:
        print("restate_fill_claims: %d row(s) would change; re-run with --apply" % len(drift))
        return 0
    if not drift:
        print("restate_fill_claims: nothing to change")
        return 0
    # Write with the same helper the other hub mints use, so the artifact keeps the
    # review side's one serialisation (indent=1) instead of a second dialect.
    try:
        import emitter_fill_remint as _efr
        _writer = getattr(_efr, "_write_json_like", None)
    except Exception:                                          # pragma: no cover
        _writer = None
    if _writer is not None:
        _writer(a.hub, hub)
    else:
        with open(a.hub, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(hub, fh, indent=1, ensure_ascii=False)
    flags = sum(1 for row in hub["strategies"] if isinstance(row.get("headline_mismatch"), dict))
    print("restate_fill_claims: rewrote %d row(s); %d row(s) now carry HEADLINE OFF"
          % (len(drift), flags))
    return 0


if __name__ == "__main__":
    sys.exit(main())
