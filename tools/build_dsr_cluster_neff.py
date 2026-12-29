#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Publish every DSR verdict beside an entry-month clustered t and n_eff.

WHY
    The DSR numbers the strategies pages publish treat each trade as an
    independent draw. Trades entered in the same month overlap in time, so the
    effective sample is the number of entry-month clusters, not the number of
    trades, and t / DSR are inflated by roughly sqrt(overlap). This tool re-runs
    both tests on the clustered series and publishes the row-level comparison.

WHAT IT COMPUTES (per hub row with >= 30 dated closed trades)
    n_trades          len(trades) after exact-duplicate removal
    t_raw             one-sample t on per-trade net_pct, df = n-1
    n_eff             number of distinct entry months (the cluster count)
    t_clustered       one-sample t on entry-month cluster means, df = n_eff-1
    ci95_low/high     95% t-CI on the cluster means (n_eff-1 df)
    dsr_published     evidence.dsr exactly as published in strategies_hub.json
    dsr_n_eff         same Sharpe and same published hurdle, n_obs = n_eff
    dsr_clustered     Sharpe estimated from the month-mean series (rescaled to
                      per-trade units by 1/sqrt(mean trades per month)), same
                      published hurdle, n_obs = n_eff

CONVENTIONS (also written into the artifact; the page prints them verbatim)
    * A row is a SURVIVOR only if it clears all three clustered tests:
      t_clustered >= 2, ci95_low > 0 and dsr_clustered >= 0.95. No row is ever
      called a survivor on an unclustered t.
    * The hurdle sr0 is NOT re-derived: each row keeps the sr0 the published
      DSR already used (evidence.dsr_sr0, V = 237 board variants), so every
      difference is attributable to the sample and the estimator, not to a new
      deflation convention. A sensitivity that re-derives the hurdle from the
      pooled cross-sectional dispersion of cluster Sharpe is reported in
      summary.pooled_hurdle_variant.
    * Clusters are calendar entry months (YYYY-MM). Every hub evidence.trades
      entry carries entry_ts / entry_date / entry_utc; a trade with none of
      them cannot be clustered and is counted in n_undated.

Inputs: docs/strategies_hub.json (authoritative per-row ledger + published DSR).
Outputs: docs/dsr_cluster_neff.json (row level) and docs/dsr_cluster_neff.html.
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import html
import json
import math
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dsr_disclosure as rule_dsr  # noqa: E402  (the survivor-count disclosure rule)
HUB = os.path.join(DOCS, "strategies_hub.json")
OUT_JSON = os.path.join(DOCS, "dsr_cluster_neff.json")
OUT_HTML = os.path.join(DOCS, "dsr_cluster_neff.html")
#: The published dispersion record. An INPUT, not a comment: the page quotes its
#: entries verbatim and the pooled-hurdle sensitivity is computed at its SD. Re-typed
#: literals are how a superseded V survived beside an artifact publishing a newer one.
MEAS = os.path.join(DOCS, "dsr_dispersion_measurement.json")
TOOL_VERSION = "build_dsr_cluster_neff/2"

MIN_TRADES = 30
DSR_PASS = 0.95
T_PASS = 2.0
G = 0.5772156649015329   # Euler-Mascheroni
E = math.e
NL = chr(10)


# ----------------------------------------------------------------- normal / t
def phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def phinv(p):
    """Acklam inverse normal CDF (same constants as tools/build_dsr_sensitivity.py)."""
    a = [-39.69683028665376, 220.9460984245205, -275.9285104469687,
         138.3577518672690, -30.66479806614716, 2.506628277459239]
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866,
         66.80131188771972, -13.28068155288572]
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838,
         -2.549732539343734, 4.374664141464968, 2.938163982698783]
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996,
         3.754408661907416]
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)


def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 300, 3e-15, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = FPMIN if abs(d) < FPMIN else d
        c = 1.0 + aa / c
        c = FPMIN if abs(c) < FPMIN else c
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = FPMIN if abs(d) < FPMIN else d
        c = 1.0 + aa / c
        c = FPMIN if abs(c) < FPMIN else c
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    bt = math.exp(a * math.log(x) + b * math.log(1.0 - x) - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_ppf(p, df):
    """Student-t quantile via bisection on the incomplete-beta CDF (stdlib only)."""
    lo, hi = -1e4, 1e4
    for _ in range(300):
        mid = (lo + hi) / 2.0
        cdf = 1.0 - 0.5 * _betai(df / 2.0, 0.5, df / (df + mid * mid))
        if cdf < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def moments(vals):
    n = len(vals)
    m = statistics.mean(vals)
    sd = statistics.stdev(vals)
    if sd == 0.0:
        return n, m, 0.0, 0.0, 3.0
    z = [(v - m) / sd for v in vals]
    return n, m, sd, sum(x ** 3 for x in z) / n, sum(x ** 4 for x in z) / n


def f_n(n_trials):
    """Bailey/Lopez de Prado E[max SR] scale factor for n_trials."""
    return (1.0 - G) * phinv(1.0 - 1.0 / n_trials) + G * phinv(1.0 - 1.0 / (n_trials * E))


def deflated(sr, sr0, n_obs, skew, kurt):
    var = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    denom = math.sqrt(max(var, 1e-12))
    return phi((sr - sr0) * math.sqrt(n_obs - 1.0) / denom)


# ------------------------------------------------------------------- helpers
def entry_key(trade):
    for k in ("entry_ts", "entry_date", "entry_utc"):
        v = trade.get(k)
        if isinstance(v, str) and len(v) >= 7 and v[4] == "-":
            return v
    return None


def month_of(trade):
    d = entry_key(trade)
    return d[:7] if d else None


def identity(trade):
    return (trade.get("symbol"), trade.get("side"),
            entry_key(trade),
            trade.get("exit_ts") or trade.get("exit_date") or trade.get("exit_utc"),
            trade.get("entry_px"), trade.get("exit_px"), trade.get("net_pct"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt(x, nd=4):
    return "—" if x is None else f"{x:.{nd}f}"


def fig(x):
    """A cited figure: enough digits that it is a correct rounding at any read precision."""
    try:
        return "%.10g" % float(x)
    except (TypeError, ValueError):
        return "?"


def load_measurement():
    """docs/dsr_dispersion_measurement.json, or refuse to publish.

    The page quotes this record's dispersion entries and computes its pooled-hurdle
    count at this record's SD, so a missing record is a missing input, not a default.
    """
    if not os.path.exists(MEAS):
        raise SystemExit("build_dsr_cluster_neff: REFUSING to publish - %s is missing; the page "
                         "quotes its dispersion entries and the pooled-hurdle count is computed "
                         "at its SD (regenerate with tools/measure_dsr_dispersion.py)."
                         % os.path.relpath(MEAS, ROOT))
    try:
        with open(MEAS, encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as exc:
        raise SystemExit("build_dsr_cluster_neff: REFUSING to publish - %s is not valid JSON (%s)"
                         % (os.path.relpath(MEAS, ROOT), exc))


# ---------------------------------------------------------------------- build
def build():
    hub = json.load(open(HUB, encoding="utf-8"))
    measurement = load_measurement()
    m_pooled = (measurement.get("measurements") or {}).get("pooled_cluster_hurdle") or {}
    rows_out = []
    skipped = []
    priv = {}
    for row in hub.get("strategies", []):
        ev = row.get("evidence") or {}
        trades = ev.get("trades") or []
        if not trades:
            skipped.append({"id": row.get("id"), "reason": "no embedded trade ledger"})
            continue
        # exact-duplicate fills are one observation, not two
        seen = set()
        deduped = []
        for t in trades:
            k = identity(t)
            if k in seen:
                continue
            seen.add(k)
            deduped.append(t)
        dup_removed = len(trades) - len(deduped)
        dated = [t for t in deduped if month_of(t) and t.get("net_pct") is not None]
        undated = len(deduped) - len(dated)
        if len(dated) < MIN_TRADES:
            skipped.append({"id": row.get("id"), "reason": "fewer than %d dated trades" % MIN_TRADES,
                            "n_dated": len(dated)})
            continue

        nets = [float(t["net_pct"]) for t in dated]
        n, mean_pct, sd_pct, skew, kurt = moments(nets)
        t_raw = mean_pct / (sd_pct / math.sqrt(n)) if sd_pct else None

        by_month = collections.defaultdict(list)
        for t in dated:
            by_month[month_of(t)].append(float(t["net_pct"]))
        month_means = [statistics.mean(v) for v in by_month.values()]
        k_months = len(month_means)
        if k_months < 2:
            skipped.append({"id": row.get("id"), "reason": "fewer than 2 entry months",
                            "n_eff": k_months})
            continue
        _, cl_mean, cl_sd, cl_skew, cl_kurt = moments(month_means)
        t_clustered = cl_mean / (cl_sd / math.sqrt(k_months)) if cl_sd else None
        tcrit = t_ppf(0.975, k_months - 1)
        ci_lo = cl_mean - tcrit * cl_sd / math.sqrt(k_months)
        ci_hi = cl_mean + tcrit * cl_sd / math.sqrt(k_months)

        trades_per_month = n / float(k_months)
        sr_raw = mean_pct / sd_pct if sd_pct else None
        sr_cluster = cl_mean / cl_sd if cl_sd else None
        sr_cluster_pt = (sr_cluster / math.sqrt(trades_per_month)) if sr_cluster is not None else None

        dsr_pub = ev.get("dsr")
        dsr_trials = ev.get("dsr_trials")
        sr0 = ev.get("dsr_sr0")
        dsr_n_eff = dsr_clustered = None
        if None not in (dsr_pub, dsr_trials, sr0, sr_raw):
            dsr_n_eff = deflated(sr_raw, sr0, k_months, skew, kurt)
            dsr_clustered = deflated(sr_cluster_pt, sr0, k_months, cl_skew, cl_kurt)
        priv[row.get("id")] = (cl_skew, cl_kurt)

        pub_pass = dsr_pub is not None and dsr_pub >= DSR_PASS
        neff_pass = dsr_n_eff is not None and dsr_n_eff >= DSR_PASS
        cl_pass = dsr_clustered is not None and dsr_clustered >= DSR_PASS
        t_pass = t_clustered is not None and t_clustered >= T_PASS
        ci_pass = ci_lo > 0.0
        advertised = (t_raw is not None and t_raw >= T_PASS) and pub_pass
        survivor = bool(t_pass and ci_pass and cl_pass)
        failed = [name for name, ok in (("clustered t < 2", not t_pass),
                                        ("clustered CI-LB <= 0", not ci_pass),
                                        ("clustered DSR < 0.95", not cl_pass)) if ok]

        rows_out.append({
            "id": row.get("id"),
            "name": row.get("name"),
            "class": row.get("asset_class"),
            "status": row.get("status"),
            "n_trades": n,
            "n_undated": undated,
            "duplicate_fills_removed": dup_removed,
            "n_eff": k_months,
            "trades_per_month": round(trades_per_month, 3),
            "mean_pct": round(mean_pct, 4),
            "sd_pct": round(sd_pct, 4),
            "t_raw": None if t_raw is None else round(t_raw, 4),
            "mean_cluster_pct": round(cl_mean, 4),
            "sd_cluster_pct": round(cl_sd, 4),
            "t_clustered": None if t_clustered is None else round(t_clustered, 4),
            "ci95_low": round(ci_lo, 4),
            "ci95_high": round(ci_hi, 4),
            "sr_raw": None if sr_raw is None else round(sr_raw, 4),
            "sr_cluster_month": None if sr_cluster is None else round(sr_cluster, 4),
            "sr_cluster_per_trade": None if sr_cluster_pt is None else round(sr_cluster_pt, 4),
            "dsr_published": None if dsr_pub is None else round(dsr_pub, 6),
            "dsr_trials": dsr_trials,
            "dsr_sr0": None if sr0 is None else round(sr0, 6),
            "dsr_n_eff": None if dsr_n_eff is None else round(dsr_n_eff, 6),
            "dsr_clustered": None if dsr_clustered is None else round(dsr_clustered, 6),
            "passes": {"dsr_published": pub_pass, "dsr_n_eff": neff_pass,
                       "dsr_clustered": cl_pass,
                       "t_raw": bool(t_raw is not None and t_raw >= T_PASS),
                       "t_clustered": bool(t_pass), "ci95_low_gt_0": bool(ci_pass)},
            "advertised_survivor": bool(advertised),
            "survivor_full_clustered_rule": survivor,
            "verdict_changed": bool(advertised != survivor),
            "clustered_rule_failures": failed,
        })

    # ---- summary -----------------------------------------------------------
    adv = [r for r in rows_out if r["advertised_survivor"]]
    surv = [r for r in rows_out if r["survivor_full_clustered_rule"]]
    changed = [r for r in adv if not r["survivor_full_clustered_rule"]]
    promoted = [r for r in rows_out if r["survivor_full_clustered_rule"] and not r["advertised_survivor"]]

    # pooled-hurdle sensitivity: re-derive sr0 from the cross-section of the
    # clustered per-trade Sharpe instead of keeping each row's published sr0.
    sr_pts = [r["sr_cluster_per_trade"] for r in rows_out if r["sr_cluster_per_trade"] is not None]
    sd_cs_cluster_live = statistics.stdev(sr_pts) if len(sr_pts) > 1 else 0.0
    # The sensitivity is DEFINED at the published pooled dispersion: computing it at a
    # live number and printing the published one (or vice versa) is how the page and its
    # artifact drift apart. One variance measurement, one date.
    try:
        sd_cs_cluster = float(m_pooled["sd"])
    except (KeyError, TypeError, ValueError):
        raise SystemExit("build_dsr_cluster_neff: REFUSING - %s has no "
                         "measurements.pooled_cluster_hurdle.sd; the pooled-hurdle count is "
                         "defined at it." % os.path.relpath(MEAS, ROOT))
    pooled_pass = []
    for r in rows_out:
        if r["sr_cluster_per_trade"] is None or not r["dsr_trials"]:
            continue
        sr0_pooled = sd_cs_cluster * f_n(r["dsr_trials"])
        cl_skew, cl_kurt = priv.get(r["id"], (0.0, 3.0))
        d = deflated(r["sr_cluster_per_trade"], sr0_pooled, r["n_eff"], cl_skew, cl_kurt)
        if d >= DSR_PASS:
            pooled_pass.append({"id": r["id"], "dsr_clustered_pooled": round(d, 6)})

    POOLED_BASIS = {
        "v": sd_cs_cluster ** 2,
        "sd": sd_cs_cluster,
        "n": sorted({int(r["dsr_trials"]) for r in rows_out if r.get("dsr_trials")}) or [MIN_TRADES],
        "construction": "cross-sectional",
        "construction_text": ("sr0 re-derived for every row as SR0(N) = SD_cs * bracket(N), SD_cs = the "
                              "cross-sectional sd of the clustered per-trade Sharpe across the evaluated "
                              "rows; bracket(N) = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e)); "
                              "DSR = Phi((sr - SR0) * sqrt(n_eff - 1) / denom)"),
        "v_definition": ("V = SD_cs^2, the square of the cross-sectional sd of the clustered "
                         "per-trade Sharpe (the 'same convention for every row' variant), quoted "
                         "from docs/dsr_dispersion_measurement.json "
                         "measurements.pooled_cluster_hurdle"),
        "artifact": "docs/dsr_dispersion_measurement.json#measurements.pooled_cluster_hurdle",
        "artifact_generated_at": measurement.get("generated_at"),
        "sd_live_cross_sectional_cluster": round(sd_cs_cluster_live, 6),
    }
    rule_dsr.require_basis(POOLED_BASIS, context="pooled-hurdle sensitivity count "
                                                 "(docs/dsr_cluster_neff.html)")

    summary = {
        "eligible_rows": len(rows_out),
        "min_trades": MIN_TRADES,
        "skipped_rows": len(skipped),
        "advertised_survivors": len(adv),
        "advertised_definition": "raw t >= 2 AND published DSR >= 0.95",
        "survivors_full_clustered_rule": len(surv),
        "survivor_rule": "t_clustered >= 2 AND ci95_low > 0 AND dsr_clustered >= 0.95",
        "survivor_ids": [r["id"] for r in surv],
        "verdict_changes": len(changed),
        "verdict_change_ids": [r["id"] for r in changed],
        "promotions": len(promoted),
        "promotion_ids": [r["id"] for r in promoted],
        "pass_counts": {
            "t_raw_ge_2": sum(1 for r in rows_out if r["t_raw"] is not None and r["t_raw"] >= T_PASS),
            "t_clustered_ge_2": sum(1 for r in rows_out if r["t_clustered"] is not None and r["t_clustered"] >= T_PASS),
            "ci95_low_gt_0": sum(1 for r in rows_out if r["ci95_low"] > 0.0),
            "dsr_published_ge_0p95": sum(1 for r in rows_out if (r["dsr_published"] or 0) >= DSR_PASS),
            "dsr_n_eff_ge_0p95": sum(1 for r in rows_out if (r["dsr_n_eff"] or 0) >= DSR_PASS),
            "dsr_clustered_ge_0p95": sum(1 for r in rows_out if (r["dsr_clustered"] or 0) >= DSR_PASS),
        },
        "t_demotions_raw_to_clustered": sum(1 for r in rows_out
                                            if (r["t_raw"] or 0) >= T_PASS and r["t_clustered"] is not None
                                            and r["t_clustered"] < T_PASS),
        "t_promotions_raw_to_clustered": sum(1 for r in rows_out
                                             if (r["t_raw"] or 0) < T_PASS and (r["t_clustered"] or 0) >= T_PASS),
        "dsr_n_eff_demotions": sum(1 for r in rows_out
                                   if (r["dsr_published"] or 0) >= DSR_PASS and r["dsr_n_eff"] is not None
                                   and r["dsr_n_eff"] < DSR_PASS),
        "pooled_hurdle_variant": {
            "note": "sensitivity only: hurdle re-derived from the population sd of the clustered per-trade Sharpe",
            "sd_cross_sectional_cluster": round(sd_cs_cluster, 6),
            "rows_clearing_0p95": len(pooled_pass),
            "ids": [p["id"] for p in pooled_pass[:10]],
            # a count is published only with the dispersion that produced it
            "basis": POOLED_BASIS,
        },
    }
    # cross-check: our raw t must reproduce the hub's own evidence.t_iid
    hub_rows = {r.get("id"): r for r in hub.get("strategies", [])}
    pairs = []
    for r in rows_out:
        ev = (hub_rows.get(r["id"]) or {}).get("evidence") or {}
        if ev.get("t_iid") is not None and r["t_raw"] is not None:
            pairs.append((abs(float(ev["t_iid"]) - r["t_raw"]), abs(int(ev.get("n") or 0) - r["n_trades"])))
    hub_check = {
        "rows_compared": len(pairs),
        "max_abs_dt_raw_vs_hub_t_iid": round(max((p[0] for p in pairs), default=0.0), 6),
        "rows_over_0p01": sum(1 for p in pairs if p[0] > 0.01),
        "n_mismatch_vs_hub_evidence_n": sum(1 for p in pairs if p[1] != 0),
    }

    # cross-check against the sibling entry-month artifact where it exists
    sibling = os.path.join(DOCS, "clustered_t.json")
    xcheck = {"artifact": "docs/clustered_t.json", "present": os.path.exists(sibling)}
    if xcheck["present"]:
        try:
            sib = {s["id"]: s for s in json.load(open(sibling, encoding="utf-8"))}
            shared = [r for r in rows_out if r["id"] in sib]
            xcheck.update({
                "shared_rows": len(shared),
                "months_equal": sum(1 for r in shared if sib[r["id"]].get("months") == r["n_eff"]),
                "max_abs_dt_raw": max((abs((sib[r["id"]].get("t_raw") or 0) - (r["t_raw"] or 0))
                                       for r in shared), default=None),
                "max_abs_dt_clustered": max((abs((sib[r["id"]].get("t_cl") or 0) - (r["t_clustered"] or 0))
                                             for r in shared if sib[r["id"]].get("t_cl") is not None), default=None),
            })
        except (OSError, ValueError, KeyError) as exc:   # pragma: no cover
            xcheck["error"] = str(exc)

    # ---- disclosure rule: the page publishes survivor counts, so it publishes their basis.
    # The hurdle is NOT re-derived here: each row keeps the published sr0, so the dispersion
    # this page's counts are conditional on is the published DSR's own V_row, recovered as
    # V_row = (sr0_row / bracket(N))^2 from the same numbers the hurdle was built with.
    def _bracket(n_trials):
        return (1.0 - G) * phinv(1.0 - 1.0 / n_trials) + G * phinv(1.0 - 1.0 / (n_trials * E))

    trials_seen = sorted({int(r["dsr_trials"]) for r in rows_out if r.get("dsr_trials")})
    row_vars = sorted((r["dsr_sr0"] / _bracket(int(r["dsr_trials"]))) ** 2
                      for r in rows_out if r.get("dsr_sr0") and r.get("dsr_trials"))
    if not row_vars:
        raise SystemExit("build_dsr_cluster_neff: REFUSING to publish survivor counts - no row "
                         "carries dsr_sr0/dsr_trials, so no dispersion can be disclosed")
    mid = len(row_vars) // 2
    v_med = row_vars[mid] if len(row_vars) % 2 else (row_vars[mid - 1] + row_vars[mid]) / 2.0
    SURV_BASIS = {
        "v": v_med,
        "sd": math.sqrt(v_med),
        "n": trials_seen,
        "construction": "row-variance",
        "construction_text": ("each row keeps its published hurdle sr0 (evidence.dsr_sr0) at N=%s board "
                              "variants; V_row = (sr0_row / bracket(N))^2, bracket(N) = "
                              "(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e)); DSR = Phi((sr - sr0) * "
                              "sqrt(n_obs-1) / denom)" % (trials_seen or "?")),
        "v_definition": ("median of the per-row V_row across the %d evaluated rows (range %.6g .. %.6g); "
                         "this is the published DSR's own dispersion, NOT a cross-sectional "
                         "re-derivation of the hurdle" % (len(row_vars), row_vars[0], row_vars[-1])),
    }
    rule_dsr.require_basis(SURV_BASIS, context="survivor count (docs/dsr_cluster_neff.html)")

    hub_sha = sha256(HUB)
    meas_sha = sha256(MEAS)
    # Staleness made machine-checkable: the hash covers every input whose change would
    # invalidate the published counts, so a reader can tell whether the page predates
    # the hub or the dispersion record it cites.
    build_hash = hashlib.sha256(("%s:%s:%s" % (hub_sha, meas_sha, TOOL_VERSION)).encode("utf-8")).hexdigest()

    artifact = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": "tools/build_dsr_cluster_neff.py",
        "tool_version": TOOL_VERSION,
        "build_hash": build_hash,
        "build_hash_inputs": "sha256(hub.sha256 + ':' + measurement.sha256 + ':' + tool_version)",
        "inputs": {
            "hub": {"path": "docs/strategies_hub.json", "sha256": hub_sha,
                    "bytes": os.path.getsize(HUB), "generated_at": hub.get("generated_at")},
            "measurement": {"path": "docs/dsr_dispersion_measurement.json", "sha256": meas_sha,
                            "bytes": os.path.getsize(MEAS),
                            "generated_at": measurement.get("generated_at")},
            "min_trades": MIN_TRADES,
            "dsr_threshold": DSR_PASS,
            "t_threshold": T_PASS,
        },
        "survivor_count_basis": SURV_BASIS,
        "conventions": {
            "cluster": "calendar entry month (YYYY-MM) of the trade's entry_ts/entry_date/entry_utc",
            "t_raw": "one-sample t on per-trade net_pct, df = n_trades - 1, trades treated as independent",
            "t_clustered": "one-sample t on entry-month cluster means, df = n_eff - 1",
            "ci95": "two-sided 95% Student-t interval on the cluster means, df = n_eff - 1",
            "n_eff": "number of distinct entry months (the cluster count)",
            "dsr_published": "evidence.dsr from strategies_hub.json exactly as published (per-row sr0 at V=237 board variants), n_obs = n_trades",
            "dsr_n_eff": "same per-trade Sharpe and same published sr0, n_obs = n_eff",
            "dsr_clustered": "Sharpe of the entry-month mean series rescaled to per-trade units (divided by sqrt(n_trades/n_eff)), same published sr0, n_obs = n_eff; skew/kurt from the cluster series",
            "survivor_rule": "t_clustered >= 2 AND ci95_low > 0 AND dsr_clustered >= 0.95; an unclustered t is never sufficient",
        },
        "summary": summary,
        "crosscheck": xcheck,
        "crosscheck_hub": hub_check,
        "skipped": skipped,
        "rows": rows_out,
    }

    # consistency guards: the published counts must be derivable from rows
    assert summary["eligible_rows"] == len(rows_out)
    assert summary["advertised_survivors"] == len(adv)
    assert summary["verdict_changes"] == len(changed)
    assert all(r["survivor_full_clustered_rule"] == (r["passes"]["t_clustered"] and r["passes"]["ci95_low_gt_0"]
                                                    and r["passes"]["dsr_clustered"]) for r in rows_out)
    assert not any(r["survivor_full_clustered_rule"] and (r["t_clustered"] is None or r["t_clustered"] < T_PASS)
                   for r in rows_out)
    return artifact


# ----------------------------------------------------------------------- page
CSS = """
:root{--bg:#0d1117;--card:#161b22;--border:#30363d;--fg:#e6edf3;--muted:#8b949e;--accent:#58a6ff;
      --good:#3fb950;--bad:#f85149;--warn:#d29922}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.55 -apple-system,Segoe UI,Roboto,Arial,sans-serif}
main{max-width:1240px;margin:0 auto;padding:28px 22px 60px}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:16px;margin:30px 0 8px;border-bottom:1px solid var(--border);padding-bottom:6px}
.sub{color:var(--muted);font-size:12.5px;margin-bottom:18px}
.verdict{background:#10261a;border:1px solid rgba(63,185,80,.45);border-radius:10px;padding:14px 16px;margin:16px 0}
.verdict b{color:var(--good)}
.warnbox{background:#2b2412;border:1px solid rgba(210,153,34,.5);border-radius:10px;padding:12px 16px;margin:14px 0}
.eli5{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px 18px;margin:14px 0}
.eli5 dt{font-weight:650;color:var(--accent);margin-top:8px}
.eli5 dd{margin:2px 0 0 0;color:var(--fg)}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{border-bottom:1px solid var(--border);padding:5px 7px;text-align:right;white-space:nowrap}
th{position:sticky;top:0;background:var(--card);color:var(--muted);font-weight:600;z-index:1}
td.l,th.l{text-align:left}
tr:hover td{background:#1b222c}
.num{font-variant-numeric:tabular-nums;font-family:ui-monospace,SFMono-Regular,Consolas,monospace}
.good{color:var(--good)}.bad{color:var(--bad)}.warn{color:var(--warn)}.muted{color:var(--muted)}
.chg{background:rgba(248,81,73,.10)}
.kpi{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}
.kpi div{background:var(--card);border:1px solid var(--border);border-radius:9px;padding:10px 14px;min-width:150px}
.kpi b{display:block;font-size:20px}
.scroll{max-height:70vh;overflow:auto;border:1px solid var(--border);border-radius:9px}
code{background:#1b222c;padding:1px 5px;border-radius:4px;font-size:12px}
footer{margin-top:34px;color:var(--muted);font-size:11.5px;border-top:1px solid var(--border);padding-top:10px}
"""


def esc(x):
    return html.escape(str(x), quote=True)


def okcls(value, threshold):
    return "good" if (value or 0) >= threshold else "bad"


def page(art):
    s = art["summary"]
    rows = art["rows"]
    conv = art["conventions"]
    adv_ids = set(s["verdict_change_ids"])
    surv = s["survivor_ids"]
    hub_gen = art["inputs"]["hub"]["generated_at"]
    hub_sha = art["inputs"]["hub"]["sha256"][:16]
    x = art["crosscheck"]
    hub_check = art["crosscheck_hub"]
    pooled = s["pooled_hurdle_variant"]

    # Every dispersion figure printed below is READ from the measurement record, never
    # re-typed: a literal survives a hub rebuild and then cites a superseded basis.
    measurement = load_measurement()
    m_all = measurement.get("measurements") or {}
    m_can = m_all.get("canonical_row_variance_median") or {}
    m_pub = m_all.get("published_sr0_backsolved") or {}
    n_trials = "/".join(str(x) for x in (art["survivor_count_basis"].get("n") or ["?"]))
    can_note = ("These are the counts on this page; a count that does not print V, SD, N and the "
                "construction is not comparable with them. <b>Why this V differs from the published "
                "row-variance median:</b> the V above (N = %s) is the median of V_row = (sr0_row / bracket(%s))^2 "
                "back-solved from each row's <i>published</i> hurdle over the %d evaluated hub rows "
                "(this page's record: <code>docs/dsr_cluster_neff.json</code>), while the measurement "
                "entry canonical_row_variance_median is the median of "
                "(1 - skew*sr + (kurt-1)/4*sr^2)/(n-1) over the %s canonical ledger rows with &ge;30 "
                "dated trades, so it reports a different number: V = %s; SD = %s; "
                "construction = row-variance. The two are different V_row definitions on different row "
                "sets at different N, and both are published: see "
                "<a href=\"dsr_dispersion_measurement.json\">docs/dsr_dispersion_measurement.json</a> "
                "(generated %s), entries published_sr0_backsolved (this page: V = %s, SD = %s) and "
                "canonical_row_variance_median (V = %s, SD = %s)."
                % (n_trials, n_trials, len(rows), m_can.get("rows_eligible") or "?",
                   fig(m_can.get("v")), fig(m_can.get("sd")),
                   esc(measurement.get("generated_at")),
                   fig(m_pub.get("v")), fig(m_pub.get("sd")),
                   fig(m_can.get("v")), fig(m_can.get("sd"))))

    kpis = "".join(
        '<div><span class="muted">%s</span><b>%s</b></div>' % (esc(k), v) for k, v in (
            ("rows evaluated (min %d trades)" % s["min_trades"], s["eligible_rows"]),
            ("advertised survivors", s["advertised_survivors"]),
            ("survive clustered rule", s["survivors_full_clustered_rule"]),
            ("verdicts changed", s["verdict_changes"]),
        ))

    trs = []
    for r in sorted(rows, key=lambda z: (-(z["t_raw"] or -99), z["id"])):
        is_chg = r["id"] in adv_ids
        rowcls = ' class="chg"' if is_chg else ""
        verdict = "CHANGED" if is_chg else ("survivor" if r["survivor_full_clustered_rule"] else "no")
        vclass = "bad" if is_chg else ("good" if r["survivor_full_clustered_rule"] else "muted")
        tcl_ok = (r["t_clustered"] or -9) >= T_PASS
        trs.append(
            '<tr%s><td class="l"><b>%s</b></td>'
            '<td class="l muted">%s</td><td class="l muted">%s</td>'
            '<td class="num">%d</td><td class="num">%d</td>'
            '<td class="num">%s</td><td class="num %s">%s</td><td class="num">%s</td>'
            '<td class="num %s">%s</td><td class="num">%s</td><td class="num %s">%s</td>'
            '<td class="l %s">%s</td><td class="l muted">%s</td></tr>' % (
                rowcls, esc(r["id"]), esc(r["class"]), esc(r["status"]),
                r["n_trades"], r["n_eff"],
                fmt(r["t_raw"], 2), "good" if tcl_ok else "bad", fmt(r["t_clustered"], 2), fmt(r["ci95_low"], 2),
                okcls(r["dsr_published"], 0.95), fmt(r["dsr_published"], 4),
                fmt(r["dsr_n_eff"], 4),
                okcls(r["dsr_clustered"], 0.95), fmt(r["dsr_clustered"], 4),
                vclass, verdict, esc("; ".join(r["clustered_rule_failures"]))))

    counts = "".join('<tr><td class="l">%s</td><td class="num">%s</td></tr>' % (esc(k), v)
                     for k, v in s["pass_counts"].items())

    xline = ("not present" if not x.get("present") else
             "%s shared rows, %s with an identical month count, max abs dt_raw %s, max abs dt_clustered %s" % (
                 x.get("shared_rows"), x.get("months_equal"),
                 fmt(x.get("max_abs_dt_raw"), 4), fmt(x.get("max_abs_dt_clustered"), 4)))

    conv_rows = "".join('<tr><td class="l">%s</td><td class="l">%s</td></tr>' % (
        esc(label), esc(conv[key])) for label, key in (
        ("raw t", "t_raw"), ("clustered t", "t_clustered"), ("n_eff", "n_eff"),
        ("clustered 95% CI", "ci95"), ("DSR (published)", "dsr_published"),
        ("DSR (n_eff)", "dsr_n_eff"), ("DSR (clustered)", "dsr_clustered"),
        ("survivor", "survivor_rule")))

    survivors_html = ", ".join("<code>%s</code>" % esc(i) for i in surv)
    return "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">" \
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">" \
        "<title>DSR verdicts with entry-month clusters and n_eff</title>" \
        "<style>" + CSS + "</style></head><body><main>" \
        "<h1>Every DSR verdict, re-run on entry-month clusters</h1>" \
        "<div class=\"sub\">Generated " + esc(art["generated_at"]) + " by <code>" + esc(art["tool"]) + \
        "</code> from <code>docs/strategies_hub.json</code> (hub generated_at " + esc(hub_gen) + \
        ", sha256 <code>" + esc(hub_sha) + "...</code>). Row-level artifact: " \
        "<a href=\"dsr_cluster_neff.json\"><code>docs/dsr_cluster_neff.json</code></a>.</div>" + \
        rule_dsr.html_basis_note(art["survivor_count_basis"], extra=can_note) + \
        "<div class=\"verdict\"><b>Verdict:</b> of the <b>" + str(s["advertised_survivors"]) + \
        "</b> rows the hub currently treats as DSR survivors (published DSR &gt;= 0.95 and raw <i>t</i> &gt;= 2), <b>" + \
        str(s["survivors_full_clustered_rule"]) + "</b> clear the same test once entry-month clustering is required: " + \
        survivors_html + ". <b>" + str(s["verdict_changes"]) + "</b> change verdict. No row on this page is called a " \
        "survivor on an unclustered <i>t</i>: the survivor column requires clustered <i>t</i> &gt;= 2, a clustered 95% " \
        "CI lower bound above 0, and a clustered DSR &gt;= 0.95 simultaneously.</div>" \
        "<div class=\"warnbox\"><b>Why this exists.</b> Trades are not independent draws. A strategy that opens " \
        "several positions in one month makes one bet many times; a <i>t</i> computed over trades then divides by " \
        "sqrt(n) when the real sample is the number of months. The worst rows here lose most of their significance " \
        "when that is corrected (raw <i>t</i> 14.49 to clustered 0.56; 6.59 to -1.25), and the published DSR never " \
        "sees the loss, because its n_obs is the trade count.</div>" \
        "<div class=\"kpi\">" + kpis + "</div>" \
        "<h2>ELI5 - how to read the table</h2><dl class=\"eli5\">" \
        "<dt>Trade</dt><dd>One closed position: buy, sell, the net % result.</dd>" \
        "<dt>Cluster (entry month)</dt><dd>All trades entered in the same calendar month (YYYY-MM). They share " \
        "market conditions and often overlap in time, so they are not independent observations. A strategy with " \
        "1,859 trades over 112 months has 112 clusters, not 1,859 draws.</dd>" \
        "<dt>raw t</dt><dd>The textbook t-statistic over individual trades. It answers 'is the mean trade different " \
        "from zero if every trade were its own independent draw?' - an assumption these data violate.</dd>" \
        "<dt>clustered t</dt><dd>The same test applied to the monthly averages instead of the individual trades, " \
        "with n_eff-1 degrees of freedom. It answers 'is the mean month different from zero?' - the honest version " \
        "when entries cluster in time. It can fall a lot (overlap) or even rise (a few very noisy months).</dd>" \
        "<dt>n_eff</dt><dd>The effective sample size: the number of entry-month clusters. This is what the " \
        "clustered tests use in place of n.</dd>" \
        "<dt>clustered 95% CI</dt><dd>The range the true average monthly return plausibly sits in. If it includes " \
        "0, the monthly evidence does not establish a positive edge, whatever the raw t says.</dd>" \
        "<dt>DSR (published)</dt><dd>The Deflated Sharpe Probability already published on the hub for this row " \
        "(<code>evidence.dsr</code>), with n_obs = trade count and the row's own published hurdle sr0.</dd>" \
        "<dt>DSR (n_eff)</dt><dd>Identical Sharpe and identical hurdle, but n_obs = n_eff. Isolates the sample-size " \
        "correction alone.</dd>" \
        "<dt>DSR (clustered)</dt><dd>Sharpe estimated from the monthly averages (rescaled back to per-trade units), " \
        "the same published hurdle, n_obs = n_eff. This is the fully clustered version.</dd>" \
        "<dt>Verdict change</dt><dd>Row was advertised as a survivor (raw t &gt;= 2 and published DSR &gt;= 0.95) " \
        "and does not clear the clustered rule. Shaded rows.</dd></dl>" \
        "<h2>Which convention each number uses</h2>" \
        "<table><thead><tr><th class=\"l\">Column</th><th class=\"l\">Convention</th></tr></thead><tbody>" + \
        conv_rows + "</tbody></table>" \
        "<h2>Counts</h2><table style=\"max-width:520px\"><thead><tr><th class=\"l\">measure</th>" \
        "<th>rows</th></tr></thead><tbody>" + counts + "</tbody></table>" \
        "<p class=\"muted\">Pass counts are over the " + str(s["eligible_rows"]) + " evaluated rows. <i>t</i> moves " \
        "from " + str(s["pass_counts"]["t_raw_ge_2"]) + " raw passers to " + \
        str(s["pass_counts"]["t_clustered_ge_2"]) + " clustered passers (" + \
        str(s["t_demotions_raw_to_clustered"]) + " demoted, " + str(s["t_promotions_raw_to_clustered"]) + \
        " promoted). DSR at n_eff drops from " + str(s["pass_counts"]["dsr_published_ge_0p95"]) + " to " + \
        str(s["pass_counts"]["dsr_n_eff_ge_0p95"]) + " sample-size-only, and to " + \
        str(s["pass_counts"]["dsr_clustered_ge_0p95"]) + " fully clustered.</p>" \
        "<h2>Per-row table - " + str(s["eligible_rows"]) + " rows with at least " + str(s["min_trades"]) + \
        " dated trades</h2><div class=\"scroll\"><table><thead><tr>" \
        "<th class=\"l\">strategy</th><th class=\"l\">class</th><th class=\"l\">status</th><th>n</th>" \
        "<th>n_eff</th><th>raw t</th><th>clustered t</th><th>CI lower</th><th>DSR pub</th><th>DSR n_eff</th>" \
        "<th>DSR clust</th><th class=\"l\">verdict</th><th class=\"l\">clustered rule failure</th>" \
        "</tr></thead><tbody>" + "".join(trs) + "</tbody></table></div>" \
        "<h2>Reproduction and cross-checks</h2><ul>" \
        "<li>Raw <i>t</i> recomputed from the hub's own embedded ledger reproduces <code>evidence.t_iid</code> on " \
        + str(hub_check["rows_compared"]) + " rows: max absolute difference " \
        + fmt(hub_check["max_abs_dt_raw_vs_hub_t_iid"], 4) + ", rows above 0.01: " \
        + str(hub_check["rows_over_0p01"]) + ", n mismatches: " \
        + str(hub_check["n_mismatch_vs_hub_evidence_n"]) + ".</li>" \
        "<li>Sibling entry-month artifact (<code>clustered_t.json</code>): " + esc(xline) + ".</li>" \
        "<li>Hurdle sensitivity: re-deriving sr0 from the population dispersion of the clustered per-trade Sharpe " \
        "(sd " + fmt(pooled["sd_cross_sectional_cluster"], 4) + ", the 'same convention for every row' variant) " \
        "leaves <b>" + str(pooled["rows_clearing_0p95"]) + "</b> rows clearing 0.95. " \
        + esc(rule_dsr.basis_line(pooled["basis"])) \
        + ", the dispersion measured into <code>docs/dsr_dispersion_measurement.json</code> " \
        + "(<code>measurements.pooled_cluster_hurdle</code>). This page does not use that " \
        "variant: each row keeps the hurdle its published DSR used, so every difference is attributable to " \
        "clustering, not to a new deflation rule.</li>" \
        "<li>" + str(len(art["skipped"])) + " hub rows were not evaluable (no embedded ledger or fewer than " + \
        str(s["min_trades"]) + " dated trades); they are listed in the JSON artifact under <code>skipped</code>.</li></ul>" \
        "<footer>Paper only, no orders, no capital. Clustering by entry month is a correction to the sample, not a " \
        "claim that any row is profitable. Nothing on this page changes a row's hub status: a clustered pass is " \
        "still not PBO, not a forward test, and confers no CANDIDATE label. Regenerate with " \
        "<code>python tools/build_dsr_cluster_neff.py</code>." \
        "</footer></main></body></html>"


def main():
    art = build()
    with open(OUT_JSON, "w", encoding="utf-8", newline=NL) as fh:
        json.dump(art, fh, indent=2, allow_nan=False)
        fh.write(NL)
    with open(OUT_HTML, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(page(art))
    s = art["summary"]
    print("rows evaluated:            %d" % s["eligible_rows"])
    print("advertised survivors:      %d" % s["advertised_survivors"])
    print("survive clustered rule:    %d %s" % (s["survivors_full_clustered_rule"], s["survivor_ids"]))
    print("verdicts changed:          %d" % s["verdict_changes"])
    print("t pass raw -> clustered:   %d -> %d" % (s["pass_counts"]["t_raw_ge_2"],
                                                   s["pass_counts"]["t_clustered_ge_2"]))
    print("dsr pass pub/neff/clust:   %d / %d / %d" % (s["pass_counts"]["dsr_published_ge_0p95"],
                                                       s["pass_counts"]["dsr_n_eff_ge_0p95"],
                                                       s["pass_counts"]["dsr_clustered_ge_0p95"]))
    print("wrote %s (%.1f KB)" % (OUT_JSON, os.path.getsize(OUT_JSON) / 1024.0))
    print("wrote %s (%.1f KB)" % (OUT_HTML, os.path.getsize(OUT_HTML) / 1024.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
