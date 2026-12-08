"""Composite / pair fill convention (v1, 2026-12-07).

A ledger symbol such as "NQ=F/ES=F", "GLD/SLV" or
"ETH/BTC (pair LONG SHORT)" names a SPREAD, not an instrument. It has no price
panel of its own, so a single-panel containment test cannot apply: before this
convention every such fill fell out of the containment denominator as
"no_price_file", indistinguishable from a genuinely unknown ticker. 675 of
105,026 canonical fills were in that state (464 FU-04, 136 GLD/SLV, 75 crypto
ratio pair).

The convention, so a reader can reproduce every number:

1. Parse: "<A>/<B>" with an optional trailing parenthetical descriptor. A
   symbol without exactly one "/" is not composite. Placeholder spellings
   ("n/a", "none", "-") are NOT composites; they mean the engine stamped no
   instrument at all and are reported separately as no_symbol_stamped.
2. Legs resolve independently through the price panel (path_for + documented
   aliases). If neither leg has a panel the cell is composite_leg_unavailable;
   the fills are excluded WITH that reason, never folded into no_price_file.
3. Return convention: the difference of leg returns,
       r = (A_x/A_e - 1) - (B_x/B_e - 1)
   the dollar-neutral relative-value return. Per (strategy, symbol) cell:
       diff_verified    >=90% of measurable fills within 0.25 pp of the row's
                        own gross_pct, median <= 0.25 pp
       diff_approx      median <= 1.00 pp (direction or weights not stamped)
       not_reproducible otherwise (the ledger cannot be re-derived from the
                        legs; the row must stamp legs[] to be auditable)
   The ratio convention ((A/B) exit over entry) is measured alongside and
   reported, because for small leg moves it is within tolerance of the
   difference; the difference is preferred when both pass.
4. Price basis: the stamped entry_px/exit_px may be one leg's price or the
   spread level. The basis is "legA", "legB" or "ratio" when the exact
   stamped-bar closes reproduce BOTH stamps (median ratio within 2%, the same
   gap used for the adjusted/raw basis split). "none" means the stamp is not on
   any recoverable basis and containment is not applicable.
5. Direction: when the signed difference is closer to gross_pct on >=95% of
   fills the direction is recovered; otherwise it is reported as
   composite_direction_unstamped and never guessed. A row whose side is "BOTH"
   on a pair records neither leg's direction, so its sign is not auditable.

Nothing here is guessed: every classification is a function of the ledger rows
and the price panel, and every cell publishes the medians it was decided on.
"""

from __future__ import annotations

import statistics

PLACEHOLDER_SYMBOLS = {"n/a", "na", "n.a.", "none", "null", "-", ""}

TOL_PP = 0.25          # "reproduces the row's gross_pct" tolerance, in pp
VERIFIED_SHARE = 0.90  # share of fills that must land inside TOL_PP
APPROX_PP = 1.00       # median |error| accepted as "approximate"
P90_TAIL_PP = 1.00     # a verified convention must also keep its 90th percentile inside this
BASIS_FIT_PCT = 2.0    # same gap as the adjusted/raw panel split
DIRECTION_SHARE = 0.95


def is_placeholder(sym):
    """True when the engine stamped no instrument at all ("n/a", "none", ...)."""
    return sym is None or str(sym).strip().lower() in PLACEHOLDER_SYMBOLS


def split_composite(sym):
    """(legA, legB) for a pair/composite symbol, else None.

    'NQ=F/ES=F' -> ('NQ=F', 'ES=F')
    'ETH/BTC (pair LONG SHORT)' -> ('ETH', 'BTC')
    'n/a' -> None   'ABCD12' -> None   'A/B/C' -> None
    """
    if sym is None:
        return None
    s = str(sym).strip()
    if s.lower() in PLACEHOLDER_SYMBOLS:
        return None
    if s.endswith(")") and "(" in s:
        s = s[: s.rfind("(")].strip()
    parts = s.split("/")
    if len(parts) != 2:
        return None
    a, b = (p.strip() for p in parts)
    if not a or not b:
        return None
    return (a, b)


def _index(bars):
    return {row[0]: row for row in (bars or [])}


def _closes(bars):
    return {row[0]: row[4] for row in (bars or [])}


def _p90(values):
    """Nearest-rank 90th percentile; stdlib has no quantile for n<2."""
    s = sorted(values)
    return s[min(len(s) - 1, int(round(0.9 * (len(s) - 1))))] if s else None


def _summ(errs):
    if not errs:
        return {"n": 0, "median_abs_pp": None, "p90_abs_pp": None, "share_within_tol": None}
    inside = sum(1 for e in errs if e <= TOL_PP) / float(len(errs))
    return {"n": len(errs), "median_abs_pp": round(statistics.median(errs), 4),
            "p90_abs_pp": round(_p90(errs), 4), "share_within_tol": round(inside, 4)}


def classify_cell(rows, bars_for, panels=("adj", "raw")):
    """Classify one (strategy, composite symbol) cell against its two legs.

    rows: ledger dicts with entry_ts/exit_ts/entry_px/exit_px/gross_pct.
    bars_for(sym, panel) -> [(date, open, high, low, close)] or None.
    """
    legs = split_composite(rows[0].get("symbol")) if rows else None
    if not legs:
        return {"composite": False}
    leg_a, leg_b = legs
    out = {"composite": True, "symbol": rows[0].get("symbol"), "legs": [leg_a, leg_b],
           "fills": len(rows), "panels_available": [], "legs_available": 0,
           "n_measurable": 0, "n_missing_bars": 0, "n_no_gross": 0,
           "conventions": {}, "price_basis": "none", "basis_medians": None,
           "direction": "unknown", "direction_counts": {},
           "return_convention": "unmeasurable", "best_convention": None,
           "reasons": []}

    # Pick the panel where both legs have bars; prefer the first listed.
    chosen = None
    for panel in panels:
        ia, ib = _index(bars_for(leg_a, panel)), _index(bars_for(leg_b, panel))
        if ia and ib:
            chosen = (panel, ia, ib)
            break
        if ia or ib:
            out["panels_available"].append(panel)
    if chosen is None:
        out["reasons"].append("composite_leg_unavailable")
        out["return_convention"] = "unmeasurable"
        out["containment_applicable"] = False
        return out
    panel, ia, ib = chosen
    out["panel"] = panel
    out["legs_available"] = 2
    out["panels_available"].append(panel)

    errs = {"ratio": [], "diff": [], "legA": [], "legB": []}
    dcount = {"longA_shortB": 0, "shortA_longB": 0, "tie": 0}
    pa, pb, pr = [], [], []   # price-basis ratios vs legA, legB, ratio level
    for t in rows:
        ed, xd = str(t.get("entry_ts"))[:10], str(t.get("exit_ts"))[:10]
        ra, rb = ia.get(ed), ia.get(xd)
        sa, sb = ib.get(ed), ib.get(xd)
        if not (ra and rb and sa and sb):
            out["n_missing_bars"] += 1
            continue
        g = t.get("gross_pct")
        if g is None:
            out["n_no_gross"] += 1
        ae, ax, be, bx = ra[4], rb[4], sa[4], sb[4]
        if not (ae and ax and be and bx):
            out["n_missing_bars"] += 1
            continue
        out["n_measurable"] += 1
        rA, rB = ax / ae - 1.0, bx / be - 1.0
        preds = {"ratio": ((ax / bx) / (ae / be) - 1.0) * 100.0,
                 "diff": (rA - rB) * 100.0,
                 "legA": rA * 100.0, "legB": rB * 100.0}
        if g is None:
            continue
        g = float(g)
        for k, v in preds.items():
            errs[k].append(abs(v - g))
        d = preds["diff"]
        if abs(d - g) < abs(-d - g):
            dcount["longA_shortB"] += 1
        elif abs(-d - g) < abs(d - g):
            dcount["shortA_longB"] += 1
        else:
            dcount["tie"] += 1
        ep, xp = t.get("entry_px"), t.get("exit_px")
        if ep and xp:
            pa.append((float(ep) / ae, float(xp) / ax))
            pb.append((float(ep) / be, float(xp) / bx))
            pr.append((float(ep) / (ae / be), float(xp) / (ax / bx)))
    out["direction_counts"] = dcount
    n_dir = dcount["longA_shortB"] + dcount["shortA_longB"]
    if n_dir:
        if dcount["longA_shortB"] / float(n_dir) >= DIRECTION_SHARE:
            out["direction"] = "longA_shortB"
        elif dcount["shortA_longB"] / float(n_dir) >= DIRECTION_SHARE:
            out["direction"] = "shortA_longB"
        else:
            out["direction"] = "unstamped"

    conv = {k: _summ(v) for k, v in errs.items()}
    out["conventions"] = conv

    def passes(name):
        s = conv[name]
        return (s["n"] > 0 and s["median_abs_pp"] is not None
                and s["median_abs_pp"] <= TOL_PP
                and (s["share_within_tol"] or 0) >= VERIFIED_SHARE
                # the head must not hide a tail: 90% exact plus 10% wildly off is not
                # a reproduced convention, it is a mostly-reproduced one
                and (s["p90_abs_pp"] is not None and s["p90_abs_pp"] <= P90_TAIL_PP))

    if passes("diff"):
        out["return_convention"] = "diff_verified"
        out["best_convention"] = "diff"
    elif passes("ratio"):
        out["return_convention"] = "ratio_verified"
        out["best_convention"] = "ratio"
    else:
        cands = [(v["median_abs_pp"], k) for k, v in conv.items()
                 if v["n"] and v["median_abs_pp"] is not None]
        if cands:
            best_med, best_name = min(cands)
            out["best_convention"] = best_name
            out["return_convention"] = ("diff_approx" if best_med <= APPROX_PP
                                        else "not_reproducible")
        else:
            out["return_convention"] = "unmeasurable"
    if out["return_convention"] in ("diff_verified", "ratio_verified"):
        others = [k for k in ("ratio", "diff") if k != out["best_convention"] and passes(k)]
        if others:
            out["also_within_tol"] = others
    if out["return_convention"] == "not_reproducible" and out["n_measurable"]:
        out["reasons"].append("composite_return_not_reproducible")

    fit = BASIS_FIT_PCT / 100.0

    def _med(pairs):
        if len(pairs) < 3:
            return None
        return (statistics.median(a for a, b in pairs),
                statistics.median(b for a, b in pairs))

    basis = {}
    for name, pairs in (("legA", pa), ("legB", pb), ("ratio", pr)):
        m = _med(pairs)
        if m is not None:
            basis[name] = [round(m[0], 6), round(m[1], 6)]
    out["basis_medians"] = basis or None
    fitting = [name for name in ("legA", "legB", "ratio")
               if basis.get(name) and abs(basis[name][0] - 1) <= fit
               and abs(basis[name][1] - 1) <= fit]
    out["bases_fitting"] = fitting
    if fitting:
        out["price_basis"] = fitting[0]
        if len(fitting) > 1:
            # proportional legs make two bases equally consistent with the stamp; the
            # first is used and the ambiguity is published rather than hidden
            out["reasons"].append("composite_basis_ambiguous")
    elif basis:
        out["reasons"].append("composite_price_basis_unresolved")
    if out["direction"] == "unstamped":
        out["reasons"].append("composite_direction_unstamped")
    if out["n_missing_bars"]:
        out["reasons"].append("composite_bars_missing")
    out["containment_applicable"] = out["price_basis"] != "none"
    return out
