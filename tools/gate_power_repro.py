#!/usr/bin/env python
"""Reproduction sweep for the gate_power page numbers (PF>=1.2 and the t>=2.0 rule).

Null model: iid per-trade returns with zero mean.
  normal : N(0, sigma), sigma=1 unless stated
  t4     : Student-t df=4 rescaled to unit variance
  t6     : Student-t df=6 rescaled to unit variance
  t3     : Student-t df=3 (infinite variance) rescaled to the normal IQR

Profit factor: PF = sum(x for x>0) / |sum(x for x<0)|.
  A trade set with no losing trades gets PF = +inf and counts as a pass.

t rule: t = mean / (sample_sd / sqrt(n)) = sr * sqrt(n-1), df = n-1.
  one-sided  : t >= 2.0
  two-sided  : |t| >= 2.0

Every cell records its own seed, rep count, hit count, point estimate,
binomial standard error and a Wilson 95% interval, so a discrepancy can be
separated from Monte Carlo noise. Cells are also recomputed with an independent
generator (Python's Mersenne Twister via random.gauss) to rule out a
numpy-Generator artefact.

Usage:
  python tools/gate_power_repro.py                       # 4000 reps/cell, 100k confirm
  python tools/gate_power_repro.py --reps 400 --high-reps 20000
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random as pyrandom

import numpy as np

PF_THRESHOLD = 1.2
T_THRESHOLD = 2.0
MASTER_SEED = 20261207
NULLS = ("normal", "t4")
NS = (100, 200, 300)


# ---------------------------------------------------------------- null draws
def draw(rng, null, n, reps):
    """(reps, n) array of iid zero-mean returns under `null` (numpy Generator)."""
    if null == "normal":
        return rng.standard_normal((reps, n))
    if null in ("t4", "t6"):
        df = int(null[1:])
        return rng.standard_t(df, size=(reps, n)) / math.sqrt(df / (df - 2.0))
    if null == "t3":
        x = rng.standard_t(3, size=(reps, n))
        iqr = float(np.subtract(*np.percentile(x, [75, 25])))
        return x * (2.0 * 0.6744897501960817 / iqr)
    raise ValueError(null)


def draw_scalar(rnd, null, n):
    """Same null drawn with Python's Mersenne Twister (independent generator)."""
    if null == "normal":
        return [rnd.gauss(0.0, 1.0) for _ in range(n)]
    df = int(null[1:])
    scale = math.sqrt(df / (df - 2.0))
    out = []
    for _ in range(n):
        z = rnd.gauss(0.0, 1.0)
        chi2 = rnd.gammavariate(df / 2.0, 2.0)
        out.append((z / math.sqrt(chi2 / df)) / scale)
    return out


# ------------------------------------------------------------------ statistics
def pf_hits(x, threshold=PF_THRESHOLD):
    pos = np.where(x > 0.0, x, 0.0).sum(axis=1)
    neg = -np.where(x < 0.0, x, 0.0).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        pf = np.where(neg > 0.0, pos / neg, np.inf)
    return int(np.count_nonzero(pf >= threshold))


def pf_hits_scalar(x, threshold=PF_THRESHOLD):
    pos = sum(v for v in x if v > 0.0)
    neg = -sum(v for v in x if v < 0.0)
    return neg <= 0.0 or pos / neg >= threshold


def t_stats(x):
    n = x.shape[1]
    mean = x.mean(axis=1)
    sd = x.std(axis=1, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(sd > 0.0, mean / (sd / math.sqrt(n)), 0.0)


def wilson(k, reps, z=1.959963984540054):
    p = k / reps
    denom = 1.0 + z * z / reps
    centre = (p + z * z / (2.0 * reps)) / denom
    half = z * math.sqrt(p * (1.0 - p) / reps + z * z / (4.0 * reps * reps)) / denom
    return max(0.0, 100.0 * (centre - half)), min(100.0, 100.0 * (centre + half))


def cell(k, reps):
    p = k / reps
    lo, hi = wilson(k, reps)
    return {
        "hits": int(k),
        "reps": int(reps),
        "pct": round(100.0 * p, 3),
        "se_pct": round(100.0 * math.sqrt(p * (1.0 - p) / reps), 3),
        "ci95_pct": [round(lo, 3), round(hi, 3)],
    }


def seed_for(*parts):
    """Deterministic, reproducible per-cell seed."""
    h = MASTER_SEED
    for p in parts:
        for ch in str(p):
            h = (h * 1099511628211 + ord(ch)) % (2 ** 63 - 1)
    return h


# ---------------------------------------------------------------------- sweeps
def run_primary(reps):
    rows = []
    for null in NULLS:
        for n in NS:
            seed = seed_for("pf", null, n, reps)
            rng = np.random.default_rng(seed)
            k = pf_hits(draw(rng, null, n, reps))
            rows.append({"test": "PF>=%s" % PF_THRESHOLD, "null": null, "n": n,
                         "generator": "numpy.default_rng",
                         "seed": seed, **cell(k, reps)})
    return rows


def run_extra_nulls(reps):
    rows = []
    for null in ("t3", "t6"):
        for n in NS:
            seed = seed_for("pf", null, n, reps)
            rng = np.random.default_rng(seed)
            k = pf_hits(draw(rng, null, n, reps))
            rows.append({"test": "PF>=%s" % PF_THRESHOLD, "null": null, "n": n,
                         "generator": "numpy.default_rng",
                         "seed": seed, **cell(k, reps)})
    return rows


def run_crosscheck_random(reps):
    """Independent generator (MT19937 + random.gauss) on the same cells."""
    rows = []
    for null in NULLS:
        for n in NS:
            seed = seed_for("xcheck", null, n, reps)
            rnd = pyrandom.Random(seed)
            hits = sum(1 for _ in range(reps) if pf_hits_scalar(draw_scalar(rnd, null, n)))
            rows.append({"test": "PF>=%s" % PF_THRESHOLD, "null": null, "n": n,
                         "generator": "python random.gauss",
                         "seed": seed, **cell(hits, reps)})
    return rows


def run_t_rule(reps):
    rows = []
    for n in NS:
        seed = seed_for("t", n, reps)
        rng = np.random.default_rng(seed)
        t = t_stats(draw(rng, "normal", n, reps))
        rows.append({"test": "t>=%s one-sided" % T_THRESHOLD, "null": "normal", "n": n,
                     "seed": seed, **cell(np.count_nonzero(t >= T_THRESHOLD), reps)})
        rows.append({"test": "|t|>=%s two-sided" % T_THRESHOLD, "null": "normal", "n": n,
                     "seed": seed, **cell(np.count_nonzero(np.abs(t) >= T_THRESHOLD), reps)})
    return rows


def run_n_sweep(reps, grid=None):
    """P(PF>=1.2) across n on the normal null; locates the n that yields ~16.5%."""
    rows = []
    for n in (grid if grid is not None else range(100, 361, 20)):
        seed = seed_for("pf-sweep", n, reps)
        rng = np.random.default_rng(seed)
        k = pf_hits(draw(rng, "normal", n, reps))
        rows.append({"null": "normal", "n": n, "seed": seed, **cell(k, reps)})
    return rows


def interpolate_target(rows, target_pct):
    """Linear interpolation of the n whose measured P(PF>=1.2) equals target_pct."""
    pts = sorted((r["n"], r["pct"]) for r in rows)
    for (n0, p0), (n1, p1) in zip(pts, pts[1:]):
        if (p0 - target_pct) * (p1 - target_pct) <= 0 and p0 != p1:
            return round(n0 + (p0 - target_pct) * (n1 - n0) / (p0 - p1), 1)
    return None


def run_scale_check(reps):
    """PF is a ratio, so it must be invariant to sigma."""
    rows = []
    for sigma in (0.5, 1.0, 2.0, 5.0):
        seed = seed_for("pf-scale", sigma, 100, reps)
        rng = np.random.default_rng(seed)
        x = sigma * draw(rng, "normal", 100, reps)
        rows.append({"null": "normal", "n": 100, "sigma": sigma, "seed": seed,
                     **cell(pf_hits(x), reps)})
    return rows


def run_high_precision(reps, seed_base=771103):
    """Independent high-rep confirmation (different seed, 100k reps by default)."""
    rows = []
    for null in NULLS:
        for n in NS:
            seed = seed_base + n + (0 if null == "normal" else 5000)
            rng = np.random.default_rng(seed)
            k = pf_hits(draw(rng, null, n, reps))
            rows.append({"test": "PF>=%s" % PF_THRESHOLD, "null": null, "n": n,
                         "seed": seed, **cell(k, reps)})
    for n in NS:
        seed = seed_base + 90000 + n
        rng = np.random.default_rng(seed)
        t = t_stats(draw(rng, "normal", n, reps))
        rows.append({"test": "t>=%s one-sided" % T_THRESHOLD, "null": "normal", "n": n,
                     "seed": seed, **cell(np.count_nonzero(t >= T_THRESHOLD), reps)})
        rows.append({"test": "|t|>=%s two-sided" % T_THRESHOLD, "null": "normal", "n": n,
                     "seed": seed, **cell(np.count_nonzero(np.abs(t) >= T_THRESHOLD), reps)})
    return rows


def run_ultra_precision(total, seed_base=424242, chunk=50000):
    """500k-rep chunked confirmation of the headline cells, unrelated seeds."""
    rows = []
    for null in NULLS:
        for n in NS:
            seed = seed_base + n + (0 if null == "normal" else 10000)
            rng = np.random.default_rng(seed)
            k = done = 0
            while done < total:
                m = min(chunk, total - done)
                k += pf_hits(draw(rng, null, n, m))
                done += m
            rows.append({"test": "PF>=%s" % PF_THRESHOLD, "null": null, "n": n,
                         "seed": seed, **cell(k, total)})
    return rows


def run_df_grid(reps, n=300):
    """How heavy must the tail be for P(PF>=1.2) to reach 16.5% at n=300?

    Raw standard_t draws: PF is homogeneous of degree 0, so rescaling is moot.
    """
    rows = []
    for df in (2.0, 2.5, 3.0, 4.0, 5.0):
        seed = seed_for("df-grid", df, n, reps)
        rng = np.random.default_rng(seed)
        x = rng.standard_t(df, size=(reps, n))
        rows.append({"null": "t%s" % df, "n": n, "seed": seed, **cell(pf_hits(x), reps)})
        if n == 300:
            m = 40000
            rng2 = np.random.default_rng(seed + 7)
            rows[-1]["n100_pct"] = round(
                100.0 * pf_hits(rng2.standard_t(df, size=(m, 100))) / m, 3)
            rows[-1]["n100_reps"] = m
    return rows


def theory():
    """Closed-form tails for the t rule (exact under the normal null)."""
    from scipy import stats

    out = {}
    for n in NS:
        df = n - 1
        out[str(n)] = {
            "df": df,
            "one_sided_pct": round(100.0 * float(stats.t.sf(T_THRESHOLD, df)), 4),
            "two_sided_pct": round(200.0 * float(stats.t.sf(T_THRESHOLD, df)), 4),
            "normal_limit_one_sided_pct": round(100.0 * float(stats.norm.sf(T_THRESHOLD)), 4),
            "normal_limit_two_sided_pct": round(200.0 * float(stats.norm.sf(T_THRESHOLD)), 4),
        }
    return out


def asym_pf(n):
    """Rough analytic anchor: PF = 1 + S/W with S~N(0,n) and E[W]=n/sqrt(2pi).

    Treats W as fixed, so it understates the true right tail (W and S are
    negatively correlated). Sanity anchor only, not a reported number.
    """
    e_w = n / math.sqrt(2.0 * math.pi)
    z = ((PF_THRESHOLD - 1.0) * e_w) / math.sqrt(n)
    p = 0.5 * math.erfc(z / math.sqrt(2.0))
    return {"n": n, "z": round(z, 4), "pct": round(100.0 * p, 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "gate_power_repro_results.json"))
    ap.add_argument("--reps", type=int, default=4000)
    ap.add_argument("--high-reps", type=int, default=100000)
    ap.add_argument("--sweep-reps", type=int, default=20000)
    a = ap.parse_args()

    sweep = run_n_sweep(a.sweep_reps)
    sweep_fine = run_n_sweep(a.sweep_reps, grid=range(160, 231, 10))
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "script": os.path.abspath(__file__),
        "master_seed": MASTER_SEED,
        "reps_per_cell": a.reps,
        "high_precision_reps": a.high_reps,
        "sweep_reps": a.sweep_reps,
        "pf_threshold": PF_THRESHOLD,
        "t_threshold": T_THRESHOLD,
        "pf_definition": "PF = sum(x>0) / |sum(x<0)|; a no-loser set gives PF=inf and counts as a pass",
        "nulls": {
            "normal": "iid N(0, sigma), sigma=1 unless stated",
            "t4": "Student-t df=4 rescaled to unit variance",
            "t6": "Student-t df=6 rescaled to unit variance",
            "t3": "Student-t df=3 (infinite variance) rescaled to the normal IQR",
        },
        "primary": run_primary(a.reps),
        "extra_nulls": run_extra_nulls(a.reps),
        "crosscheck_python_random": run_crosscheck_random(a.reps),
        "t_rule": run_t_rule(a.reps),
        "n_sweep_normal": sweep,
        "n_sweep_fine_normal": sweep_fine,
        "n_at_16_5pct_interpolated": interpolate_target(sweep + sweep_fine, 16.5),
        "scale_check_n100": run_scale_check(a.reps),
        "high_precision": run_high_precision(a.high_reps),
        "ultra_precision_500k": run_ultra_precision(500000),
        "df_grid_n300": run_df_grid(40000, 300),
        "theory_t_rule": theory(),
        "asym_anchor_pf": [asym_pf(n) for n in NS],
    }

    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    def show(title, rows, keys):
        print()
        print(title)
        print(" | ".join("%11s" % k for k in keys))
        for r in rows:
            print(" | ".join("%11s" % str(r.get(k, "")) for k in keys))

    print("reps/cell=%d  high_reps=%d  sweep_reps=%d  master_seed=%d  generated=%s"
          % (a.reps, a.high_reps, a.sweep_reps, MASTER_SEED, payload["generated_at"]))
    show("PRIMARY  P(PF>=1.2)%", payload["primary"],
         ["null", "n", "reps", "seed", "hits", "pct", "se_pct", "ci95_pct"])
    show("EXTRA NULLS", payload["extra_nulls"],
         ["null", "n", "seed", "hits", "pct", "se_pct", "ci95_pct"])
    show("CROSS-CHECK python random.gauss", payload["crosscheck_python_random"],
         ["null", "n", "seed", "hits", "pct", "se_pct", "ci95_pct"])
    show("T RULE", payload["t_rule"],
         ["test", "n", "seed", "hits", "pct", "se_pct", "ci95_pct"])
    show("N SWEEP (normal, coarse)", payload["n_sweep_normal"],
         ["n", "seed", "hits", "pct", "se_pct"])
    show("N SWEEP (normal, fine 160-230)", payload["n_sweep_fine_normal"],
         ["n", "seed", "hits", "pct", "se_pct"])
    print("\nn at which P(PF>=1.2) == 16.5%%: %s" % payload["n_at_16_5pct_interpolated"])
    show("SIGMA SCALE CHECK (n=100)", payload["scale_check_n100"],
         ["sigma", "seed", "hits", "pct", "se_pct", "ci95_pct"])
    show("HIGH PRECISION (reps=%d)" % a.high_reps, payload["high_precision"],
         ["test", "null", "n", "seed", "hits", "pct", "se_pct"])
    show("ULTRA PRECISION (reps=500000)", payload["ultra_precision_500k"],
         ["test", "null", "n", "seed", "hits", "pct", "se_pct"])
    show("DF GRID at n=300 (raw standard_t)", payload["df_grid_n300"],
         ["null", "n", "seed", "hits", "pct", "se_pct", "n100_pct", "n100_reps"])
    print()
    print("T-rule theory:", json.dumps(payload["theory_t_rule"]))
    print("Asymptotic PF anchor:", json.dumps(payload["asym_anchor_pf"]))
    print()
    print("wrote %s" % a.out)


if __name__ == "__main__":
    main()
