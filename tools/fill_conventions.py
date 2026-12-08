#!/usr/bin/env python3
"""Shared fill-convention lattice + gap arithmetic for the T4 reconciliation.

A fill convention names the bar price at which each leg was filled:

    same_bar_open    the open of the bar the leg is stamped on
    same_bar_close   the close of that bar
    next_bar_open    the open of the first bar STRICTLY AFTER the stamp
    next_bar_close   the close of that bar

`next_bar_*` is the normative tradeable convention (signal at bar t, fill at t+1).
`same_bar_*` is the fill-date reading: the stamp is the FILL, so the price is on the
stamped bar. Which reading an engine uses is an engine-level property and is MEASURED
(tools/fill_convention_by_engine.py), never assumed.

Two arithmetic corrections are part of the convention comparison, not a tolerance change:

  * the ledger's `gross_pct` is the price-only return scaled by the row's own `lev`,
    so the bar-derived return is multiplied by `lev` before comparison;
  * `net_pct` is `gross_pct - cost_bps_rt`, so a net comparison subtracts the row's
    recorded cost from the prediction. A gross-to-gross comparison subtracts nothing:
    recorded costs cancel on both sides.

The 25 bps tolerance is unchanged and is applied to the like-for-like return.
"""
from __future__ import annotations

TOL_BPS = 25.0

ENTRY_FIELDS = ("same_bar_open", "same_bar_close", "next_bar_open")
EXIT_FIELDS = ("same_bar_open", "same_bar_close", "next_bar_open", "next_bar_close")

# Deterministic order doubles as the tie-break priority: a fill-date reading (same_bar_*)
# is preferred over a signal-date reading only when it reproduces at least as well.
CONVENTIONS = tuple("%s_to_%s" % (e, x) for e in ENTRY_FIELDS for x in EXIT_FIELDS)
DEFAULT_CONVENTION = "next_bar_open_to_next_bar_open"

#: Conventions whose fill price is knowable STRICTLY BEFORE the bar it is stamped on can be
#: read to its close: the signal is read on bar t and the order fills on bar t+1. Everything
#: else fills on the stamped bar itself, which is only tradeable if the stamp is the FILL time
#: (not the signal time). `tradeable_fill` therefore needs BOTH facts: a next-bar convention,
#: or an engine that stamps intraday times (so the stamp is an execution time inside the bar).
TRADEABLE_CONVENTIONS = tuple(c for c in CONVENTIONS if c.startswith("next_bar"))


def is_tradeable_convention(convention):
    """True when the convention alone guarantees the fill is after the signal bar."""
    return convention in TRADEABLE_CONVENTIONS


def is_post_signal_fill(convention):
    """True when the fill price does not come from the bar the signal was computed on.

    `next_bar_close` reads the CLOSE of the bar after the stamp, which is knowable before any
    later bar opens, so it is post-signal even though it is not a next-bar OPEN fill.
    """
    return convention.startswith("next_bar")


def parse(convention):
    """Return (entry_field, exit_field); raise ValueError on an unknown name."""
    if convention not in CONVENTIONS:
        raise ValueError("unknown fill convention %r (known: %s)" % (convention, ", ".join(CONVENTIONS)))
    e, x = convention.split("_to_", 1)
    return e, x


def leg_prices(bars, ie, ix, i, j, convention):
    """(entry price, exit price) for a convention, or None when a bar is missing.

    bars[ie] is the stamped entry bar and bars[ix] the stamped exit bar; bars[i] and
    bars[j] are the first bars strictly after each stamp (i/j computed by the caller).
    """
    e, x = parse(convention)
    try:
        p_e = {"same_bar_open": bars[ie][1], "same_bar_close": bars[ie][4],
               "next_bar_open": bars[i][1]}[e]
        p_x = {"same_bar_open": bars[ix][1], "same_bar_close": bars[ix][4],
               "next_bar_open": bars[j][1], "next_bar_close": bars[j][4]}[x]
    except IndexError:
        return None
    if not p_e or not p_x or p_e <= 0 or p_x <= 0:
        return None
    return float(p_e), float(p_x)


def is_short(trade):
    return str(trade.get("side") or "LONG").upper().startswith("SHORT")


def bar_return_pct(trade, bars, ie, ix, i, j, convention):
    """Levered price-only return implied by the convention, or None."""
    px = leg_prices(bars, ie, ix, i, j, convention)
    if px is None:
        return None
    p_e, p_x = px
    v = (p_x / p_e - 1.0) * 100.0
    if is_short(trade):
        v = -v
    lev = trade.get("lev")
    try:
        lev = float(lev) if lev is not None else 1.0
    except (TypeError, ValueError):
        lev = 1.0
    return v * lev


def repro_gap_bps(trade, bars, ie, ix, i, j, convention):
    """Signed gap (bps) between the convention's return and the ledger's own return.

    Positive means the bar convention earns more than the ledger recorded. Prefers the
    price-only `gross_pct`; falls back to `net_pct` with the recorded round-trip cost
    deducted from the prediction when the ledger row carries no gross field.
    """
    pred = bar_return_pct(trade, bars, ie, ix, i, j, convention)
    if pred is None:
        return None
    gross = trade.get("gross_pct")
    if gross is not None:
        try:
            return (pred - float(gross)) * 100.0
        except (TypeError, ValueError):
            pass
    net = trade.get("net_pct")
    if net is None:
        return None
    try:
        cost = float(trade.get("cost_bps_rt") or 0.0) / 100.0
        return ((pred - cost) - float(net)) * 100.0
    except (TypeError, ValueError):
        return None


def within(gap_bps, tol=TOL_BPS):
    return gap_bps is not None and abs(gap_bps) <= tol
