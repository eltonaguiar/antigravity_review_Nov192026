#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-mint the hub's deflated Sharpe from the ledger the row publishes.

``evidence.dsr`` is a MEASUREMENT of ``evidence.trades[]``: the Bailey/Lopez de
Prado deflated Sharpe at the board's trial count, with population moments
(ddof=0) and ``SR0 = bracket(N)/sqrt(n)``. Any process that republishes
``net_pct`` - a cost-basis restatement, a gap-through-stop fill correction, a
ledger merge, a dedupe - invalidates the published number unless it re-mints it
from the NEW ledger. Leaving the old value in place publishes a measurement of a
ledger that no longer exists (14 rows did exactly that on 2026-12-07).

This module is the single implementation of that mint:

  * ``tools/remint_hub_dsr.py`` uses it to repair and verify a published hub;
  * ``tools/cost_basis_restatement.py`` calls it after repricing, so a cost
    restatement cannot leave a stale DSR behind again.

The formula mirrors ``alpha_engine/audit3_tribunal.deflated_sharpe`` exactly:
population sd/skew/kurtosis, ``sr0`` scaled by ``sqrt(1/n)``, and the full
skew/kurtosis denominator (not the normal-returns shortcut).
"""
from __future__ import annotations

import datetime
import math
import statistics

#: The hub rounds evidence.dsr to 4 dp, so a recomputation is considered a
#: reproduction inside this window (half a rounding unit on either side).
TOL = 2e-4
#: evidence.dsr_sr0 is published to 5 dp.
SR0_TOL = 2e-5
#: The hub publishes no DSR below this many trades (deflated_sharpe floor).
MIN_N = 10
DSR_THRESHOLD = 0.95


def norm_cdf(x):
    """Standard normal CDF via math.erf."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_ppf(p):
    """Standard normal inverse CDF (Acklam's approximation, ~1e-9)."""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00)
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def bracket(n_trials):
    """Expected maximum of n_trials null Sharpes at unit dispersion."""
    gamma = 0.5772156649015329
    return ((1.0 - gamma) * norm_ppf(1.0 - 1.0 / n_trials)
            + gamma * norm_ppf(1.0 - 1.0 / (n_trials * math.e)))


def nets_of(row):
    """The row's per-trade net returns, in published order."""
    ev = row.get("evidence") or {}
    out = []
    for t in ev.get("trades") or []:
        if not isinstance(t, dict):
            continue
        v = t.get("net_pct")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        out.append(float(v))
    return out


def deflated_sharpe(nets, n_trials):
    """Bailey/Lopez de Prado DSR on per-trade returns (hub convention)."""
    n = len(nets)
    if n < MIN_N or not n_trials or int(n_trials) < 2:
        return None
    sd = statistics.pstdev(nets)
    if sd <= 1e-12:
        return None
    mu = statistics.mean(nets)
    sr = mu / sd
    skew = sum((x - mu) ** 3 for x in nets) / n / (sd ** 3)
    kurt = sum((x - mu) ** 4 for x in nets) / n / (sd ** 4)
    sr0 = bracket(int(n_trials)) * math.sqrt(1.0 / n)
    denom = math.sqrt(max(1e-12, 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr))
    return {"sharpe": sr, "sr0": sr0,
            "dsr": norm_cdf((sr - sr0) * math.sqrt(n - 1) / denom),
            "skew": skew, "kurtosis": kurt, "n": n, "n_trials": int(n_trials)}


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def mint_row(row, n_trials=None, reason=None):
    """Re-mint one row in place from its own ``evidence.trades``.

    ``n_trials`` is the board-wide multiplicity count the hub deflates at. When
    the row already carries ``evidence.dsr_trials`` that value wins, so a repair
    preserves the published convention instead of silently changing V.

    Returns a dict describing the row (whether or not anything changed), or
    None when the ledger is too small/degenerate to support a DSR.
    """
    ev = row.get("evidence")
    if not isinstance(ev, dict):
        return None
    nets = nets_of(row)
    trials = ev.get("dsr_trials") or n_trials or row.get("dsr_trials")
    if not trials or int(trials) < 2:
        return None
    got = deflated_sharpe(nets, int(trials))
    if not got:
        return None
    before = {"dsr": ev.get("dsr"), "dsr_sr0": ev.get("dsr_sr0")}
    after = {"dsr": round(got["dsr"], 4), "dsr_sr0": round(got["sr0"], 5)}
    ev["dsr"] = after["dsr"]
    ev["dsr_sr0"] = after["dsr_sr0"]
    ev["dsr_trials"] = got["n_trials"]
    changed = (before["dsr"] != after["dsr"] or before["dsr_sr0"] != after["dsr_sr0"])
    if changed:
        ev["dsr_remint"] = {
            "at": _now(),
            "reason": reason or "ledger republished after the first mint",
            "previous_dsr": before["dsr"],
            "previous_dsr_sr0": before["dsr_sr0"],
            "n": got["n"],
            "n_trials": got["n_trials"],
        }
    return {"id": row.get("id") or row.get("name"), "n": got["n"],
            "n_trials": got["n_trials"], "before": before, "after": after,
            "changed": changed}


def remint_payload(payload, reason=None, only=None):
    """Re-mint every row that carries a published ledger.

    ``only`` restricts the pass to a set of ids (a repair of named rows). Any
    annotation in ``annotate`` (id -> text) is appended to that row's
    ``status_source`` when it is not already there, so the reason a value was
    stale survives beside the value itself.
    """
    rows = payload.get("strategies") or []
    only = set(only or [])
    board_trials = [int((s.get("evidence") or {}).get("dsr_trials") or 0)
                    for s in rows if ((s.get("evidence") or {}).get("trades") or [])]
    board_trials = max([x for x in board_trials if x >= 2] or [2])
    checked, changed = 0, []
    for row in rows:
        rid = row.get("id") or row.get("name")
        if only and rid not in only:
            continue
        if not ((row.get("evidence") or {}).get("trades") or []):
            continue
        res = mint_row(row, n_trials=board_trials, reason=reason)
        if not res:
            continue
        checked += 1
        if res["changed"]:
            changed.append(res)
    return {"checked": checked, "changed": changed}


def annotate_status_source(payload, notes):
    """Append each note to its row's status_source once (idempotent)."""
    rows = {str(r.get("id")): r for r in payload.get("strategies") or []}
    applied = []
    for rid, text in (notes or {}).items():
        row = rows.get(str(rid))
        if row is None:
            continue
        base = str(row.get("status_source") or "").strip()
        if text in base:
            continue
        row["status_source"] = (base + "; " + text).strip("; ") if base else text
        applied.append(rid)
    return applied


def audit_payload(payload, tol=TOL):
    """Does every published evidence.dsr reproduce from the row's own ledger?"""
    residual, sr0_bad = [], []
    with_dsr = 0
    for row in payload.get("strategies") or []:
        ev = row.get("evidence") or {}
        if ev.get("dsr") is None:
            continue
        with_dsr += 1
        nets = nets_of(row)
        trials = ev.get("dsr_trials") or 237
        got = deflated_sharpe(nets, trials)
        if not got:
            residual.append({"strategy_id": row.get("id"), "n_trials": trials,
                             "published": ev.get("dsr"), "recomputed": None,
                             "delta": None, "n": len(nets)})
            continue
        rec = round(got["dsr"], 4)
        delta = (rec - float(ev["dsr"])) if ev.get("dsr") is not None else None
        if delta is None or abs(delta) > tol:
            residual.append({"strategy_id": row.get("id"), "n_trials": got["n_trials"],
                             "published": ev.get("dsr"), "recomputed": rec,
                             "delta": round(delta, 6) if delta is not None else None,
                             "n": got["n"]})
        if ev.get("dsr_sr0") is not None and abs(round(got["sr0"], 5) - float(ev["dsr_sr0"])) > SR0_TOL:
            sr0_bad.append({"strategy_id": row.get("id"), "published": ev.get("dsr_sr0"),
                            "recomputed": round(got["sr0"], 5)})
    return {"rows_with_published_dsr": with_dsr,
            "rows_reproduced": with_dsr - len(residual),
            "residual_rows": len(residual), "tolerance": tol,
            "residual": residual, "sr0_mismatches": sr0_bad}
