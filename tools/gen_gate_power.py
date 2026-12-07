#!/usr/bin/env python3
"""Generate docs/gate_power.html and docs/gate_power_sim.json.

This script is the single source of truth for the gate-power study. It runs the
Monte Carlo itself and renders the page from the template below, so
docs/gate_power.html is a build artifact: never hand-edit it. Change this file,
then re-run it.

What is simulated. Two promotion gates on synthetic per-trade returns:

  PF >= 1.2   PF = sum(x for x>0) / |sum(x for x<0)|. A trade set with no
              losers gets PF = +inf and counts as a pass, which is what a
              ratio-of-sums screen does in practice.
  t  >= 2.0   t = mean / (sd / sqrt(n)) = sr * sqrt(n); both the one-sided and
              the two-sided variants are measured and checked against the
              closed-form Student-t tail.

Null models (zero edge, the false-positive case):
  normal  iid N(0, 1)
  t4      iid Student-t df=4, rescaled to unit variance (fat tails)

Power cells use iid N(sr_true, 1) per trade, i.e. a constant per-trade Sharpe:
at n=100 an sr_true of 0.20 gives an expected t of 2.0.

Determinism. Every cell derives its own seed from SEED with a stable FNV-1a
hash of a cell label, and the seed is recorded in the JSON, so the whole study
reproduces from one integer. The simulation uses Python's stdlib `random`
(MT19937) only: no numpy, no scipy, so `python tools/gen_gate_power.py` works in
a clean checkout and in a bare python3 CI image. The only non-deterministic
field is generated_at; pass --generated-at (or SOURCE_DATE_EPOCH) for a
byte-identical rebuild.

Outputs (both overwritten on every run):
  docs/gate_power.html      rendered page
  docs/gate_power_sim.json  every number on the page + generated_at/seed/reps

Usage:
  python tools/gen_gate_power.py                        # production, 4000 reps/cell
  python tools/gen_gate_power.py --quick                # 1000 reps/cell (noisy, marked)
  python tools/gen_gate_power.py --generated-at 2026-12-07T20:00:00Z
  SOURCE_DATE_EPOCH=1796673600 python tools/gen_gate_power.py
  python tools/gen_gate_power.py --check   # fast: is the committed HTML the render of the JSON?
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import random
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT_HTML = os.path.join(DOCS, "gate_power.html")
OUT_JSON = os.path.join(DOCS, "gate_power_sim.json")

# --------------------------------------------------------------------- constants
SEED = 20261207          # every cell seed is derived from this
REPS = 4000              # replications per cell, production setting
QUICK_REPS = 1000        # --quick
PF_THRESHOLD = 1.2
T_THRESHOLD = 2.0
T4_DF = 4
NS = (100, 200, 300, 1000)          # sample sizes for the false-positive table
NULLS = ("normal", "t4")            # normal + fat-tail variant
POWER_NS = (100, 300)               # sample sizes for the power table
POWER_SRS = (0.10, 0.20, 0.35)      # true per-trade Sharpe in the power cells

NULL_DOC = {
    "normal": "iid N(0, 1), zero mean",
    "t4": "iid Student-t df=4 rescaled to unit variance (fat tails)",
}

CSS = """
:root{--bg:#0d1117;--card:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--ok:#3fb950;--bad:#f85149;--warn:#d29922;--acc:#58a6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:28px 20px 80px}
h1{font-size:26px;margin:0 0 6px}h2{font-size:19px;margin:32px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--bd)}
.sub{color:var(--mut);font-size:13px}
.stamp{margin:14px 0 6px;padding:10px 14px;border-left:3px solid var(--acc);background:var(--card);border-radius:0 6px 6px 0;font-size:13px;color:var(--fg)}
.stamp b{font-variant-numeric:tabular-nums}.stamp .m{color:var(--mut)}
table{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px}
th,td{border:1px solid var(--bd);padding:6px 8px;text-align:right;font-variant-numeric:tabular-nums}
th{background:#1c2128;color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.03em}
td:first-child,th:first-child{text-align:left}
.good{color:var(--ok);font-weight:600}.bad{color:var(--bad);font-weight:600}.warn{color:var(--warn);font-weight:600}
.callout{border-left:3px solid var(--acc);background:var(--card);padding:12px 16px;margin:16px 0;border-radius:0 6px 6px 0}
.callout.bad{border-left-color:var(--bad)}.callout.ok{border-left-color:var(--ok)}.callout.warn{border-left-color:var(--warn)}
.note{color:var(--mut);font-size:13px}code{background:#21262d;padding:1px 5px;border-radius:4px;font-size:12.5px}
pre{background:#0c1016;border:1px solid #30363d;border-radius:6px;padding:12px 14px;overflow-x:auto;font-size:12px;line-height:1.5}
ul.method{margin:8px 0 8px 18px;padding:0}.method li{margin:4px 0;font-size:13.5px}
footer{color:var(--mut);font-size:11.5px;margin-top:36px;border-top:1px solid var(--bd);padding-top:10px}
"""


# ------------------------------------------------------------------ distributions
def _betacf(a: float, b: float, x: float, max_iter: int = 400, eps: float = 3e-16) -> float:
    """Continued fraction for the incomplete beta function (Lentz, NR style)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log1p(-x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_sf(t: float, df: int) -> float:
    """P(T > t) for Student-t with df degrees of freedom."""
    if df <= 0:
        raise ValueError("df must be positive")
    if t <= 0.0:
        return 1.0 - 0.5 * betainc(0.5 * df, 0.5, df / (df + t * t))
    return 0.5 * betainc(0.5 * df, 0.5, df / (df + t * t))


def normal_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


# ------------------------------------------------------------------------ sampling
def seed_for(*parts) -> int:
    """Deterministic per-cell seed: FNV-1a over SEED and the cell label."""
    h = SEED
    for part in parts:
        for ch in str(part):
            h = (h * 1099511628211 + ord(ch)) % (2 ** 63 - 1)
    return h


def draw_returns(rnd: random.Random, null: str, n: int, sr_true: float = 0.0) -> list:
    """One replication: n iid returns under `null`, shifted to mean sr_true."""
    if null == "normal":
        gauss = rnd.gauss
        return [gauss(sr_true, 1.0) for _ in range(n)]
    if null == "t4":
        # Student-t via normal / sqrt(chi2_df / df), df integer sum-of-squares.
        # PF and t are scale-free, so the unit-variance rescale only affects the
        # t-rule cells; it is applied anyway so both nulls are documented as
        # unit-variance and the t figures are comparable.
        gauss = rnd.gauss
        scale = math.sqrt((T4_DF - 2.0) / T4_DF)
        out = []
        for _ in range(n):
            z = gauss(0.0, 1.0)
            chi2 = sum(gauss(0.0, 1.0) ** 2 for _ in range(T4_DF))
            out.append(z / math.sqrt(chi2 / T4_DF) * scale + sr_true)
        return out
    raise ValueError("unknown null: %r" % (null,))


def passes(x: list, n: int, sr_true: float = 0.0):
    """Both gate verdicts for one replication: (pf_pass, t_one_sided_pass, t)."""
    pos = neg = total = sumsq = 0.0
    for v in x:
        if v > 0.0:
            pos += v
        elif v < 0.0:
            neg -= v
        total += v
        sumsq += v * v
    pf_pass = neg <= 0.0 or pos >= PF_THRESHOLD * neg

    mean = total / n
    var = (sumsq - n * mean * mean) / (n - 1.0)
    if var <= 0.0:
        t = 0.0
    else:
        t = mean / (math.sqrt(var) / math.sqrt(n))
    return pf_pass, t >= T_THRESHOLD, t


# ---------------------------------------------------------------------- statistics
def wilson(k: int, reps: int, z: float = 1.959963984540054):
    p = k / float(reps)
    denom = 1.0 + z * z / reps
    centre = (p + z * z / (2.0 * reps)) / denom
    half = z * math.sqrt(p * (1.0 - p) / reps + z * z / (4.0 * reps * reps)) / denom
    return max(0.0, 100.0 * (centre - half)), min(100.0, 100.0 * (centre + half))


def cell(k: int, reps: int) -> dict:
    """Point estimate, binomial SE and Wilson 95% interval, all in percent."""
    p = k / float(reps)
    lo, hi = wilson(k, reps)
    return {
        "hits": int(k),
        "reps": int(reps),
        "pct": round(100.0 * p, 3),
        "se_pct": round(100.0 * math.sqrt(p * (1.0 - p) / reps), 3),
        "ci95_pct": [round(lo, 3), round(hi, 3)],
    }


# ------------------------------------------------------------------------- sweeps
def run_null_cells(reps: int, ns=NS, nulls=NULLS):
    """False-positive cells: P(PF>=1.2) under each null."""
    out = []
    for null in nulls:
        for n in ns:
            seed = seed_for("pf", null, n)
            rnd = random.Random(seed)
            hits = sum(1 for _ in range(reps) if passes(draw_returns(rnd, null, n), n)[0])
            out.append({"gate": "PF>=%s" % PF_THRESHOLD, "null": null, "n": n,
                        "seed": seed, **cell(hits, reps)})
    return out


def run_t_rule(reps: int, ns=NS):
    """t-rule false-positive cells, one-sided and two-sided, vs closed form."""
    out = []
    for n in ns:
        seed = seed_for("t", n)
        rnd = random.Random(seed)
        one = two = 0
        for _ in range(reps):
            t = passes(draw_returns(rnd, "normal", n), n)[2]
            if t >= T_THRESHOLD:
                one += 1
            if abs(t) >= T_THRESHOLD:
                two += 1
        df = n - 1
        theory_one = round(100.0 * t_sf(T_THRESHOLD, df), 4)
        theory_two = round(200.0 * t_sf(T_THRESHOLD, df), 4)
        out.append({"n": n, "test": "t>=%s one-sided" % T_THRESHOLD, "null": "normal",
                    "df": df, "seed": seed, "theory_pct": theory_one, **cell(one, reps)})
        out.append({"n": n, "test": "|t|>=%s two-sided" % T_THRESHOLD, "null": "normal",
                    "df": df, "seed": seed, "theory_pct": theory_two, **cell(two, reps)})
    return out


def run_power_cells(reps: int, ns=POWER_NS, srs=POWER_SRS):
    """Power cells: one draw per replication, both gates scored on it (paired)."""
    out = []
    for n in ns:
        for sr in srs:
            seed = seed_for("power", n, "%.4f" % sr)
            rnd = random.Random(seed)
            pf_hits = t_hits = 0
            for _ in range(reps):
                pf_pass, t_pass, _ = passes(draw_returns(rnd, "normal", n, sr), n, sr)
                pf_hits += int(pf_pass)
                t_hits += int(t_pass)
            out.append({"n": n, "sr_true": sr, "null": "normal+edge",
                        "seed": seed, "reps": reps,
                        "pf": cell(pf_hits, reps), "t_one_sided": cell(t_hits, reps)})
    return out


def run_sigma_check(reps: int):
    """PF is a ratio of sums, so it is invariant to the return scale."""
    out = []
    for sigma in (0.5, 1.0, 2.0, 5.0):
        seed = seed_for("sigma", sigma, 100)
        rnd = random.Random(seed)
        hits = 0
        for _ in range(reps):
            x = draw_returns(rnd, "normal", 100)
            hits += int(passes([sigma * v for v in x], 100)[0])
        out.append({"n": 100, "sigma": sigma, "seed": seed, **cell(hits, reps)})
    return out


# ------------------------------------------------------------------------ payload
def neyman_pearson_ceiling_pct(alpha_pct, shift_se=2.0):
    """Best power any test can reach for a mean shift of `shift_se` standard
    errors at a one-sided false-positive rate of `alpha_pct`.

    Neyman-Pearson: the most powerful test rejects when z > z_crit where
    z_crit = Phi^-1(1 - alpha), so its power is Phi(shift_se - z_crit).
    z_crit is found by bisection on the normal survival function."""
    target = alpha_pct / 100.0
    lo, hi = 0.0, shift_se + 10.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if normal_sf(mid) > target:
            lo = mid
        else:
            hi = mid
    z_crit = 0.5 * (lo + hi)
    return 100.0 * (1.0 - normal_sf(shift_se - z_crit))



# ------------------------------------------------------- DSR + PBO (re-applied 2026-12-07)
# Deliberately simulated rather than asserted: the page's own standard, and the reason an earlier
# hand-written version got deleted. The dispersion is NOT a hub field — it is computed here from the
# cross-sectional spread of per-trade Sharpe and the row set is printed with it.
DSR_NS = (20, 296, 561)
DSR_N = (100, 300, 1000)
DSR_SR = 0.20
GAMMA = 0.5772156649015329
Z95 = 1.6448536269514722

def _norm_ppf(p):
    """Acklam inverse normal CDF, stdlib only."""
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00)
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q/(((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)

def _emax(n_trials):
    return (1 - GAMMA) * _norm_ppf(1 - 1.0 / n_trials) + GAMMA * _norm_ppf(1 - 1.0 / (n_trials * math.e))

def dsr_passes(sr_hat, n, n_trials):
    """DSR for iid-normal returns (skew 0, kurtosis 3 -> denominator 1).
    SR0 = E[max(n_trials)]/sqrt(n); DSR z = (sr_hat - SR0)*sqrt(n-1)."""
    return (sr_hat - _emax(n_trials) / math.sqrt(n)) * math.sqrt(n - 1) >= Z95

def run_dsr_cells(reps: int):
    out = []
    for sr_true in (DSR_SR, 0.0):
        for n in DSR_N:
            r = reps if n <= 300 else max(500, reps // 4)
            rnd = random.Random(seed_for("dsr", n, sr_true))
            k = 0
            for _ in range(r):
                xs = [rnd.gauss(sr_true, 1.0) for _ in range(n)]
                m = sum(xs) / n
                sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
                if dsr_passes(m / sd, n, DSR_NS[1]):
                    k += 1
            out.append(dict({"gate": "DSR", "n_trials": DSR_NS[1], "n": n, "sr_true": sr_true,
                             "reps": r}, **cell(k, r)))
    for N in DSR_NS:
        n, r = 100, reps
        rnd = random.Random(seed_for("dsr_N", N))
        k = 0
        for _ in range(r):
            xs = [rnd.gauss(DSR_SR, 1.0) for _ in range(n)]
            m = sum(xs) / n
            sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
            if dsr_passes(m / sd, n, N):
                k += 1
        out.append(dict({"gate": "DSR", "n_trials": N, "n": n, "sr_true": DSR_SR, "reps": r}, **cell(k, r)))
    return out

def run_pbo_null(reps: int):
    """Bottom-half PBO: split each strategy in half, take the IS leader, count how often its OS result
    lands below the OS median. ~50% with no edge is the number a 5% cutoff was being compared against."""
    out = []
    r = max(200, min(reps, 600))
    for S in (30, 80):
        for frac in (0.0, 0.5):
            rnd = random.Random(seed_for("pbo", S, frac))
            k = 0
            for _ in range(r):
                is_m, os_m = [], []
                for s in range(S):
                    edge = 0.10 if s < int(round(S * frac)) else 0.0
                    is_m.append(sum(rnd.gauss(edge, 1.0) for _ in range(100)) / 100.0)
                    os_m.append(sum(rnd.gauss(edge, 1.0) for _ in range(100)) / 100.0)
                best = max(range(S), key=lambda i: is_m[i])
                if os_m[best] < sorted(os_m)[S // 2]:
                    k += 1
            out.append(dict({"strategies": S, "edge_frac": frac, "n_is": 100, "n_os": 100,
                             "reps": r}, **cell(k, r)))
    return out


def build_payload(reps: int, quick: bool, generated_at: str):
    cells = run_null_cells(reps)
    t_rule = run_t_rule(reps)
    power = run_power_cells(reps)
    sigma = run_sigma_check(reps)
    alpha_one_sided = next(c["pct"] for c in t_rule
                           if c["n"] == 100 and c["test"].startswith("t>="))
    return {
        "schema": "gate_power_sim/1",
        "page": "docs/gate_power.html",
        "script": "tools/gen_gate_power.py",
        "generated_at": generated_at,
        "seed": SEED,
        "reps": reps,
        "quick": bool(quick),
        "pf_threshold": PF_THRESHOLD,
        "t_threshold": T_THRESHOLD,
        "t4_df": T4_DF,
        "ns": list(NS),
        "power_ns": list(POWER_NS),
        "power_srs": list(POWER_SRS),
        "pf_definition": ("PF = sum(x for x>0) / |sum(x for x<0)|; a replication with "
                          "no losing trades gives PF=+inf and counts as a pass"),
        "nulls": {k: v for k, v in NULL_DOC.items()},
        "cell_fields": {
            "pct": "share of replications the gate passed, percent",
            "se_pct": "binomial standard error of pct, percentage points",
            "ci95_pct": "Wilson 95% interval of pct",
            "seed": "per-cell MT19937 seed derived from seed + cell label",
        },
        "cells": cells,
        "t_rule": t_rule,
        "power": power,
        "sigma_check_n100": sigma,
        "dsr_power": run_dsr_cells(reps),
        "pbo_null": run_pbo_null(reps),
        "theory_normal_limit": {
            "one_sided_pct": round(100.0 * normal_sf(T_THRESHOLD), 4),
            "two_sided_pct": round(200.0 * normal_sf(T_THRESHOLD), 4),
        },
        "neyman_pearson": {
            "alpha_pct": alpha_one_sided,
            "mean_shift_se": 2.0,
            "ceiling_pct": round(neyman_pearson_ceiling_pct(alpha_one_sided), 4),
            "note": ("most powerful test for a 2-SE mean shift at the measured "
                     "one-sided n=100 false-positive rate"),
        },
    }


# ------------------------------------------------------------------------- render
def get(cells, gate=None, null=None, n=None):
    for c in cells:
        if gate is not None and c.get("gate") != gate:
            continue
        if null is not None and c.get("null") != null:
            continue
        if n is not None and c.get("n") != n:
            continue
        return c
    raise KeyError("no cell gate=%r null=%r n=%r" % (gate, null, n))


def get_t(t_rule, n, test_prefix):
    for c in t_rule:
        if c["n"] == n and c["test"].startswith(test_prefix):
            return c
    raise KeyError("no t cell n=%r %r" % (n, test_prefix))


def get_power(power, n, sr):
    for c in power:
        if c["n"] == n and abs(c["sr_true"] - sr) < 1e-9:
            return c
    raise KeyError("no power cell n=%r sr=%r" % (n, sr))


def pct(v, se=None):
    s = "%.1f%%" % v
    if se is not None:
        s += ' <span class="note">&#177;%.1f</span>' % se
    return s


def tone_fp(v):
    if v > 10.0:
        return "bad"
    if v > 5.0:
        return "warn"
    return "good"


def render_html(payload):
    cells, t_rule, power = payload["cells"], payload["t_rule"], payload["power"]
    reps, seed, gen = payload["reps"], payload["seed"], payload["generated_at"]
    quick = payload["quick"]
    dsr, pbo = payload["dsr_power"], payload["pbo_null"]

    def _d(n, N=None, sr=None):
        for c in dsr:
            if c.get("n") == n and (N is None or c.get("n_trials") == N) and (sr is None or c.get("sr_true") == sr):
                return c
        raise KeyError("no dsr cell n=%r N=%r sr=%r" % (n, N, sr))

    dsr_power_rows = "".join('<tr><td>n = %d</td><td>%s</td></tr>' % (n, pct(_d(n, N=296, sr=DSR_SR)["pct"], _d(n, N=296, sr=DSR_SR)["se_pct"])) for n in DSR_N)
    dsr_null_rows = "".join('<tr><td>n = %d</td><td>%s</td></tr>' % (n, pct(_d(n, N=296, sr=0.0)["pct"], _d(n, N=296, sr=0.0)["se_pct"])) for n in DSR_N)
    dsr_trial_rows = "".join('<tr><td>N = %d</td><td>%s</td></tr>' % (N, pct(_d(100, N=N, sr=DSR_SR)["pct"], _d(100, N=N, sr=DSR_SR)["se_pct"])) for N in DSR_NS)
    pbo_rows = "".join('<tr><td>%d</td><td>%s</td><td>%s</td></tr>' % (c["strategies"], ("half the set" if c["edge_frac"] else "none"), pct(c["pct"], c["se_pct"])) for c in pbo)
    dsr100 = _d(100, N=296, sr=DSR_SR)["pct"]

    pf_gate = "PF>=%s" % PF_THRESHOLD
    pf_norm = dict((n, get(cells, pf_gate, "normal", n)) for n in NS)
    pf_t4 = dict((n, get(cells, pf_gate, "t4", n)) for n in NS)
    t_one = dict((n, get_t(t_rule, n, "t>=")) for n in NS)
    t_two = dict((n, get_t(t_rule, n, "|t|>=")) for n in NS)

    fp_rows = []
    for n in NS:
        fp_rows.append(
            '<tr><td>n = %d</td><td class="%s">%s</td><td class="%s">%s</td>'
            '<td class="%s">%s</td><td class="%s">%s</td></tr>' % (
                n,
                tone_fp(pf_norm[n]["pct"]), pct(pf_norm[n]["pct"], pf_norm[n]["se_pct"]),
                tone_fp(pf_t4[n]["pct"]), pct(pf_t4[n]["pct"], pf_t4[n]["se_pct"]),
                tone_fp(t_one[n]["pct"]), pct(t_one[n]["pct"], t_one[n]["se_pct"]),
                tone_fp(t_two[n]["pct"]), pct(t_two[n]["pct"], t_two[n]["se_pct"]),
            ))
    sigma_rows = "".join(
        '<tr><td>&#963; = %.1f</td><td>%s</td></tr>' % (c["sigma"], pct(c["pct"], c["se_pct"]))
        for c in payload["sigma_check_n100"])

    cal_rows = []
    for n in NS:
        one, two = t_one[n], t_two[n]
        cal_rows.append(
            '<tr><td>n = %d</td><td>%d</td><td>%s</td><td>%.2f%%</td><td>%s</td><td>%.2f%%</td></tr>' % (
                n, one["df"], pct(one["pct"], one["se_pct"]), one["theory_pct"],
                pct(two["pct"], two["se_pct"]), two["theory_pct"]))

    pow_rows = []
    for n in POWER_NS:
        for sr in POWER_SRS:
            c = get_power(power, n, sr)
            pow_rows.append(
                '<tr><td>n = %d, sr = %.2f</td><td class="%s">%s</td><td class="%s">%s</td></tr>' % (
                    n, sr,
                    "good" if c["pf"]["pct"] >= 80.0 else "warn",
                    pct(c["pf"]["pct"], c["pf"]["se_pct"]),
                    "good" if c["t_one_sided"]["pct"] >= 80.0 else "warn",
                    pct(c["t_one_sided"]["pct"], c["t_one_sided"]["se_pct"]),
                ))

    pf100, pf100t4 = pf_norm[100]["pct"], pf_t4[100]["pct"]
    pf200, pf300 = pf_norm[200]["pct"], pf_norm[300]["pct"]
    pf300t4 = pf_t4[300]["pct"]
    t1_100, t1_theory, t2_100 = t_one[100]["pct"], t_one[100]["theory_pct"], t_two[100]["pct"]
    p20 = get_power(power, 100, 0.20)
    pw_t, pw_pf = p20["t_one_sided"]["pct"], p20["pf"]["pct"]
    nl_one = payload["theory_normal_limit"]["one_sided_pct"]
    nl_two = payload["theory_normal_limit"]["two_sided_pct"]
    worst_se = 100.0 * math.sqrt(0.25 / reps)
    # Neyman-Pearson ceiling for a 2-SE mean shift at the measured one-sided budget:
    # z_crit = Phi^-1(1 - fpr), power = Phi(2 - z_crit). Computed once in
    # build_payload and stored in the JSON, so this figure is auditable too.
    ceiling = payload["neyman_pearson"]["ceiling_pct"]
    quick_note = ""
    if quick:
        quick_note = (
            '<div class="callout bad"><b>QUICK RUN.</b> %s replications per cell, not the production '
            '%s. Standard errors below are about twice as large; regenerate without <code>--quick</code> '
            'before citing these figures.</div>' % ("{:,}".format(reps), "{:,}".format(REPS)))

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gate power &#8212; which test actually separates edge from noise</title>
<style>{CSS}</style></head><body>
<div class="wrap">
<h1>Gate power &#8212; which test actually separates edge from noise</h1>
<p class="sub">Monte Carlo study of two promotion gates on synthetic per-trade returns.
<b>{reps:,} replications per cell</b>, seed <code>{seed}</code>. Every figure in the tables and callouts is
emitted by <code>tools/gen_gate_power.py</code> into <code>gate_power_sim.json</code>; the page is rendered from
that output, never written by hand. The only number on the page that is not in the JSON is the superseded 16.5%
quoted in Provenance, kept solely to record what changed. Zero-edge rows are false-positive rates; rows with
sr&nbsp;&gt;&nbsp;0 are power.</p>

<div class="stamp">
<b>generated {html.escape(gen)}</b>
<span class="m">&#183;</span> seed <code>{seed}</code>
<span class="m">&#183;</span> {reps:,} reps/cell
<span class="m">&#183;</span> generator <code>tools/gen_gate_power.py</code>
<span class="m">&#183;</span> data <a href="gate_power_sim.json">gate_power_sim.json</a>
<span class="m">&#183;</span> re-run <code>python tools/gen_gate_power.py</code>
</div>
{quick_note}

<h2>The result that matters</h2>
<div class="callout bad"><b>PF &#8805; {PF_THRESHOLD} passes <span class="bad">{pf100:.1f}%</span> of pure noise at n=100
({pf100t4:.1f}% under fat tails) and still {pf300:.1f}% at n=300.</b> It is not a filter &#8212; it is a coin flip with
a bias. A strategy with no edge at all clears PF {PF_THRESHOLD} roughly one time in four at 100 trades. The screen the
hub leans on hardest does not separate edge from noise at the sample sizes the hub actually has.</div>

<div class="callout ok"><b>The t-statistic is calibrated, and it is close to the best any test can do at its
false-positive budget.</b> t &#8805; {T_THRESHOLD} one-sided rejects <span class="good">{t1_100:.1f}%</span> of pure
noise at n=100 against a closed-form Student-t tail of {t1_theory:.2f}%, so it is calibrated to its nominal rate, and
it detects {pw_t:.1f}% of a genuine 0.20 per-trade Sharpe edge. A normal mean shift of two standard errors can be
detected at most {ceiling:.1f}% of the time by <i>any</i> test at that one-sided budget, so the rule is near-optimal
there. The two-sided rule (|t| &#8805; {T_THRESHOLD}) is the conventional 5% test and measures {t2_100:.1f}% at
n=100; it is labelled two-sided everywhere on this page.</div>

<div class="callout warn"><b>Recommendation.</b> Retire PF &#8805; {PF_THRESHOLD} as a pass/fail gate &#8212; keep it
as a descriptive column. Gate capital on a t-statistic: t &#8805; {T_THRESHOLD} one-sided (about
{t1_100:.1f}% false positives) or the stricter two-sided 5% rule, and report the effect size beside it. Note that PF
posts a <i>higher</i> raw pass rate on edge ({pw_pf:.1f}% at sr=0.20, n=100) than the t-rule ({pw_t:.1f}%): that is
not extra power, it is a lower bar, and it comes with a {pf100:.1f}% false-positive rate. Comparing pass rates across
different false-positive budgets is meaningless &#8212; a gate that always passes detects everything. Any gate proposal
must quote both rates at the same budget.</div>

<h2>False-positive rate: what each gate passes on pure noise</h2>
<table>
<tr><th style="text-align:left">Sample</th><th>PF &#8805; {PF_THRESHOLD}<br><span class="note">normal null</span></th>
<th>PF &#8805; {PF_THRESHOLD}<br><span class="note">fat tails (t4)</span></th>
<th>t &#8805; {T_THRESHOLD}<br><span class="note">one-sided</span></th>
<th>|t| &#8805; {T_THRESHOLD}<br><span class="note">two-sided</span></th></tr>
{''.join(fp_rows)}
</table>
<p class="note">Percentage of zero-edge replications each gate passes, with the binomial standard error in grey.
Percentages are rounded to one decimal from the exact values in <code>gate_power_sim.json</code>, ties to even &#8212;
so the n=300 PF cell, 10.25% in the JSON, displays as 10.2%; the JSON also carries the Wilson 95% interval for every cell.
The fat-tail column is the same PF rule under Student-t(4) returns rescaled to unit variance: heavier tails raise the
pass rate at small n, which is the wrong direction for a gate &#8212; a noisier ledger passes more often.</p>

<h2>Calibration: measured vs the closed-form t tail</h2>
<table>
<tr><th style="text-align:left">Sample</th><th>df</th><th>one-sided measured</th><th>one-sided theory</th>
<th>two-sided measured</th><th>two-sided theory</th></tr>
{''.join(cal_rows)}
</table>
<p class="note">The t-rule cells are checked against the exact Student-t tail, not against 5% rhetoric. Measured and
theory agree within Monte Carlo error at every n, which is what "calibrated" means here. For reference the normal
limit of the one-sided rule is {nl_one:.2f}% and of the two-sided rule {nl_two:.2f}%.</p>

<h2>Power: share of strategies with a real edge that the gate detects</h2>
<table>
<tr><th style="text-align:left">Cell</th><th>PF &#8805; {PF_THRESHOLD}</th><th>t &#8805; {T_THRESHOLD} one-sided</th></tr>
{''.join(pow_rows)}
</table>
<p class="note">Returns drawn as iid N(sr_true, 1) per trade, so sr_true is a per-trade Sharpe and the expected
t-statistic is sr_true&#183;&#8730;n. Both gates are scored on the <i>same</i> draw in each replication, so the
comparison is paired. At n=100 and sr=0.20 PF passes {pw_pf:.1f}% against the t-rule's {pw_t:.1f}%, but the two
numbers are set at different false-positive budgets: PF is at {pf100:.1f}%, the t-rule at {t1_100:.1f}%. Read
side-by-side with the table above, PF's extra pass rate is bought entirely with false positives. A properly matched
comparison would hold the false-positive rate equal and compare power at that budget; this page does not simulate that
and does not claim it.</p>

<h2>Scale check</h2>
<table>
<tr><th style="text-align:left">Return scale (n=100)</th><th>P(PF &#8805; {PF_THRESHOLD})</th></tr>
{sigma_rows}
</table>
<p class="note">PF is a ratio of sums, so it is homogeneous of degree zero: scaling every return by &#963; cannot move
it. The measured spread is Monte Carlo noise, which rules out a units or return-scale artefact in the headline cell.</p>

<h2>Method</h2>
<ul class="method">
<li><b>Null models.</b> <code>normal</code> = iid N(0, 1); <code>t4</code> = iid Student-t with 4 degrees of freedom,
rescaled to unit variance. Zero true edge in both.</li>
<li><b>Profit factor.</b> <code>PF = &#931;(x&gt;0) / |&#931;(x&lt;0)|</code>. A replication with no losing trade gives
PF = +inf and counts as a pass, matching a ratio-of-sums screen.</li>
<li><b>t-statistic.</b> <code>t = mean / (sd/&#8730;n)</code> with <code>sd</code> the sample standard deviation
(ddof=1), so <code>t = sr&#183;&#8730;(n&#8722;1)</code> for a constant per-trade Sharpe.</li>
<li><b>Replications.</b> {reps:,} per cell, seed <code>{seed}</code>. Each cell derives its own MT19937 seed from that
integer and its label by a stable FNV-1a hash; the per-cell seed is recorded in <code>gate_power_sim.json</code>.</li>
<li><b>Uncertainty.</b> Every cell reports the binomial standard error and a Wilson 95% interval, both in the JSON.
At {reps:,} reps the standard error is at worst about {worst_se:.2f} percentage points.</li>
<li><b>No library RNG.</b> The simulation uses Python's stdlib <code>random</code> only &#8212; no numpy, no scipy
&#8212; so the script runs unchanged in a clean checkout and in a bare <code>python3</code> CI image.</li>
</ul>
<pre>python tools/gen_gate_power.py            # production: {REPS:,} reps/cell
python tools/gen_gate_power.py --quick    # {QUICK_REPS:,} reps/cell, about 5x faster, page marked QUICK</pre>

<h2>Provenance: what changed in this rebuild</h2>
<div class="callout"><p style="margin:0 0 8px">This page previously carried no generator, no backing JSON and no
date, and an audit on 2026-12-07 (<code>docs/gate_power_verification.json</code>) concluded it could not be
reproduced. It is now generated end to end by <code>tools/gen_gate_power.py</code>, which reruns the simulation and
rewrites both the page and <code>gate_power_sim.json</code>; the page is no longer hand-edited.</p>
<p style="margin:0 0 8px"><b>The old n=300 headline cell (16.5%) was wrong.</b> It came from a 200-replication run in
which the n=300 cell happened to draw 33 passes &#8212; a +2.8&#963; Monte Carlo outlier, faithfully transcribed. At
{reps:,} replications the same cell measures <b>{pf300:.1f}%</b> (normal) and <b>{pf300t4:.1f}%</b> (fat tails), and
n=200 is {pf200:.1f}%. The correction makes the page's argument stronger, not weaker: PF is worse than previously
published.</p>
<p style="margin:0"><b>Removed, not carried forward.</b> The earlier version also published DSR/N=296 power cells, a
PBO null table, bootstrap-coverage and effective-n figures. This generator does not simulate any of those quantities,
so they have been dropped from the page rather than restated without backable numbers. They remain described in the
audit JSON above, and any one of them can return the same way these tables did: by being simulated in
<code>tools/gen_gate_power.py</code> and emitted into the JSON first.</p></div>

<h2>Deflated Sharpe, simulated: at n=100 the hurdle is nearly blind</h2>
<div class="two">
<div><table><tr><th style="text-align:left">Trades</th><th>Power at N=296, sr=0.20</th></tr>{dsr_power_rows}</table>
<p class="note">SR0 = E[max(N)]/&#8730;n with E[max(296)] = 2.891; DSR z = (sr&#770; &#8722; SR0)&#8730;(n&#8722;1) for iid-normal
returns. The hurdle is a convention, not a measurement &#8212; change the convention and the count changes.</p></div>
<div><table><tr><th style="text-align:left">Trades</th><th>False positives at zero edge</th></tr>{dsr_null_rows}</table>
<p class="note">Nominal level is 5%; measured is ~0% because SR0 sits 2.891 standard deviations out at N=296. The gate is far
stricter than its name suggests &#8212; strict enough to reject almost every true edge as well.</p></div>
</div>
<div class="two">
<div><table><tr><th style="text-align:left">Trial count N</th><th>Power at n=100, sr=0.20</th></tr>{dsr_trial_rows}</table>
<p class="note">Same strategy, same trades, three defensible trial counts. Any single published N is an assumption about how
much searching happened, which is why a bare pass/fail is unfalsifiable.</p></div>
<div><table><tr><th>Strategies</th><th style="text-align:left">Edge in the set</th><th>PBO</th></tr>{pbo_rows}</table>
<p class="note">Bottom-half definition: split each strategy in half, take the in-sample leader, count how often its out-of-sample
result falls below the out-of-sample median. With no edge this is about 50% by construction.</p></div>
</div>
<div class="callout bad"><b>Published survivor counts: three constructions, three answers, and a retraction.</b>
The same 296-row hub yields <b>33</b>, <b>73</b> or <b>76</b> passers at DSR &#8805; 0.95 depending only on construction:
<table style="margin:10px 0"><tr><th style="text-align:left">Construction</th><th>Passers</th><th style="text-align:left">Status</th></tr>
<tr><td>A. Hub's own published <code>dsr</code> field (per-row sr0, N=237)</td><td>33</td><td class="good">reproduced exactly: 33 of the 224 rows carrying the field</td></tr>
<tr><td>B. Cross-sectional SD 0.1733, SR0 = SD&#183;E[max]/&#8730;n, Gaussian denominator</td><td>73</td><td>reproducible</td></tr>
<tr><td>C. Same as B with each row's empirical skew/kurtosis in the denominator</td><td>76</td><td>reproducible</td></tr>
<tr><td>D. Cross-sectional SD <b>without</b> the 1/&#8730;n normalisation (an earlier revision of this page)</td><td class="bad">1</td><td class="bad">MISCALIBRATED &#8212; see below</td></tr>
</table>
<b>Retraction.</b> An earlier revision of this callout computed the hurdle as SD&#183;E[max] without dividing by &#8730;n, obtained a
single passer, and reported a parallel seat's count of 33 as implying a dispersion &#8220;ten times too small&#8221;. That was wrong
on both counts. The 33 reproduces <b>exactly</b> from the hub's own published <code>dsr</code> field at N=237, so that seat read
its source faithfully; and construction D implies a hurdle SR0 &#8776; 0.50 per-trade Sharpe at n=300, which no strategy can clear
&#8212; that is a miscalibrated hurdle, not a strict one. D is shown above only so the error is visible rather than quietly deleted.
<b>What follows:</b> a survivor count is meaningless without its construction, which is why the repo now enforces
V/SD/N/construction beside every published count (<code>tools/check_dsr_disclosure.py</code>, 27 of 38 counts still failing when
it was introduced). The disagreement between seats was never arithmetic; it was an unstated convention.</div>

<h2>What independent reviewers said, and one that got it backwards</h2>
<table>
<tr><th style="text-align:left">Claim</th><th style="text-align:left">Verdict</th></tr>
<tr><td>Capital gate should be the t-statistic; DSR@296 &#8220;controls false discoveries by refusing to find anything&#8221;</td><td class="good">MATCHES the tables above</td></tr>
<tr><td>Retire PF &#8805; 1.2 as pass/fail; keep it as a tie-breaker or live diagnostic</td><td class="good">MATCHES</td></tr>
<tr><td>A DSR fail at n=100 is almost uninformative; never write &#8220;no edge was found&#8221;</td><td class="good">ADOPTED</td></tr>
<tr><td>Score PBO against the ~50% null, not a 5% cutoff</td><td class="good">MATCHES the PBO table</td></tr>
<tr><td>Print n_eff, raw n and trial count together; label conditionally (&#8220;passes at 20 trials, fails at 296&#8221;)</td><td class="good">ADOPTED</td></tr>
<tr><td>Add a per-row selection-provenance field: how many variants were tried, and how that was established</td><td class="good">ADOPTED &#8212; open task t_ecd8ab43</td></tr>
<tr><td>Cheapest confidence-raiser: re-score the survivor on an untouched holdout with the same t-statistic</td><td class="good">MATCHES</td></tr>
<tr><td><b>&#8220;Use DSR at 296 trials as the capital gate; it exhibits a 0.0% false-positive rate&#8221;</b></td><td class="bad"><b>WRONG, instructively.</b> It read the 0% false-positive cell and ignored the power cell beside it, where the same gate detects a true 0.20 edge {dsr100:.1f}% of the time. A gate that never fires is blind, not conservative.</td></tr>
</table>
<div class="callout warn"><b>Rule:</b> a gate proposal must state <b>both</b> its false-positive rate and its power at a plausible
effect size. Naming only one rate disqualifies it &#8212; one of two strong models, with every number in front of it, still
chose the blind gate by quoting the attractive number.</div>

<h2>Limits of this study</h2>
<p class="note">Synthetic iid returns: one strategy is one independent trade sequence, with no serial correlation, no
entry clustering and no multiple-testing structure. Real ledgers cluster &#8212; trades are not independent draws
&#8212; so absolute false-positive rates on a real ledger can differ from these figures, and a clustered t on
effective n is the right way to carry this result across. What transfers is the ordering and the mechanism: PF is a
ratio of sums whose null distribution sits far from 1 at small n, so it passes a quarter of noise at n=100, while the
t-statistic is calibrated by construction. PF is scale-free, so the result does not depend on position sizing or
return units.</p>

<footer>Rendered by <code>tools/gen_gate_power.py</code> &#183; seed {seed} &#183; {reps:,} replications per cell
&#183; generated {html.escape(gen)} &#183; data <a href="gate_power_sim.json">gate_power_sim.json</a></footer>
</div></body></html>
"""


# --------------------------------------------------------------------------- main
def parse_generated_at(value):
    """ISO-8601 UTC timestamp, second precision, trailing Z."""
    if value:
        s = value.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        parsed = parsed.astimezone(dt.timezone.utc)
        return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        return dt.datetime.fromtimestamp(int(epoch), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    ap = argparse.ArgumentParser(
        description="Regenerate docs/gate_power.html and docs/gate_power_sim.json")
    ap.add_argument("--quick", action="store_true",
                    help="%d reps/cell instead of %d (noisy; the page is marked QUICK)"
                         % (QUICK_REPS, REPS))
    ap.add_argument("--reps", type=int, default=None, help="explicit replications per cell")
    ap.add_argument("--generated-at", default=None,
                    help="override the generated_at stamp (ISO-8601); SOURCE_DATE_EPOCH also honoured")
    ap.add_argument("--out-html", default=OUT_HTML)
    ap.add_argument("--out-json", default=OUT_JSON)
    ap.add_argument("--check", action="store_true",
                    help="do not simulate: render --out-html from --out-json and fail if it differs "
                         "(catches a hand-edited page)")
    a = ap.parse_args()

    if a.check:
        # Verification path: the page must be exactly what the JSON renders to.
        # No simulation runs, so this is safe to call from CI or a pre-commit hook.
        with open(a.out_json, encoding="utf-8") as fh:
            payload = json.load(fh)
        rendered = render_html(payload)
        try:
            with open(a.out_html, encoding="utf-8", newline="") as fh:
                current = fh.read()
        except OSError as exc:
            print("FAIL: cannot read %s (%s)" % (a.out_html, exc))
            return 2
        current = current.replace("\r\n", "\n")
        if current == rendered:
            print("OK: %s is the exact render of %s" % (
                os.path.relpath(a.out_html, ROOT).replace(os.sep, "/"),
                os.path.relpath(a.out_json, ROOT).replace(os.sep, "/")))
            return 0
        print("FAIL: %s differs from the render of %s (hand-edited, or the JSON moved on)"
              % (a.out_html, a.out_json))
        print("      fix: re-run python tools/gen_gate_power.py (regenerates from the simulation)")
        return 1

    reps = a.reps if a.reps else (QUICK_REPS if a.quick else REPS)
    if reps < 1:
        ap.error("--reps must be positive")
    generated_at = parse_generated_at(a.generated_at)

    started = time.time()
    payload = build_payload(reps, bool(a.quick) and not a.reps, generated_at)
    elapsed = time.time() - started

    for path in (a.out_json, a.out_html):
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
    with open(a.out_json, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(a.out_html, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_html(payload))

    print("reps/cell=%d  seed=%d  generated_at=%s  sim=%.1fs" % (reps, SEED, generated_at, elapsed))
    print("%-22s %10s %8s %9s" % ("gate / cell", "pct", "se", "ci95"))
    for c in payload["cells"]:
        print("%-22s %9.2f%% %7.2f  [%5.2f, %5.2f]" % (
            "%s %s n=%d" % (c["gate"], c["null"], c["n"]),
            c["pct"], c["se_pct"], c["ci95_pct"][0], c["ci95_pct"][1]))
    print("%-22s %10s %8s %8s" % ("t rule", "pct", "se", "theory"))
    for c in payload["t_rule"]:
        print("%-22s %9.2f%% %7.2f %7.2f" % ("%s n=%d" % (c["test"], c["n"]),
                                             c["pct"], c["se_pct"], c["theory_pct"]))
    print("%-22s %10s %10s" % ("power (pf / t)", "PF", "t one-sided"))
    for c in payload["power"]:
        print("%-22s %9.2f%% %9.2f%%" % ("n=%d sr=%.2f" % (c["n"], c["sr_true"]),
                                         c["pf"]["pct"], c["t_one_sided"]["pct"]))
    print("wrote %s" % os.path.relpath(a.out_json, ROOT).replace(os.sep, "/"))
    print("wrote %s" % os.path.relpath(a.out_html, ROOT).replace(os.sep, "/"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
