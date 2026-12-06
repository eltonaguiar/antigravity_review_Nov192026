#!/usr/bin/env python3
"""How many hypotheses can this system afford to test and still prove anything?

DSR power depends on N (trials), n (trades) and the true Sharpe. Using the hub's own dispersion
after removing estimation noise (var_true = var_cross_sectional - mean estimation variance), this
tool answers the only question that matters for design: at n=300 trades, what is the largest number
of pre-registered trials that keeps 80% power at DSR 0.95?

Answer for this hub: 2 for an annual Sharpe of 0.75-1.0, 4 for 1.5, 93 for 2.5. With 296 strategies
and 522 enumerated variants, proof is impossible by construction - not because the strategies are
bad, but because the multiple-testing correction is larger than any edge the data could carry.
"""
from __future__ import annotations
import json, math, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(DOCS, "dsr_power_design.json")
G = 0.5772156649

def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))

def PhiInv(p):
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > 1 - pl:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)

Z95 = 1.6448536269514722

def main():
    src = json.load(open(os.path.join(DOCS, "dsr_sensitivity.json"), encoding="utf-8"))
    rows = src["rows"]
    sd_cs = src["sd_cross_sectional"]
    var_est = statistics.mean((1 + 0.5 * r["sr"] ** 2) / (r["n"] - 1) for r in rows)
    var_true = max(0.0, sd_cs ** 2 - var_est)
    sd_true = math.sqrt(var_true)

    def sr0(N, sd):
        return sd * ((1 - G) * PhiInv(1 - 1.0 / N) + G * PhiInv(1 - 1.0 / (N * math.e)))

    def power(N, n, sr_true, sd=sd_true, thr=Z95):
        se = math.sqrt((1 + 0.5 * sr_true ** 2) / (n - 1))
        cut = sr0(N, sd) + thr / math.sqrt(n - 1)
        return 1 - Phi((cut - sr_true) / se)

    def max_n(sr_true, n=300, target=0.8):
        lo, hi = 2, 500000
        if power(2, n, sr_true) < target:
            return 2
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if power(mid, n, sr_true) >= target:
                lo = mid
            else:
                hi = mid - 1
        return lo

    edge = {"annual_0.5": 0.10, "annual_0.75": 0.15, "annual_1.0": 0.20,
            "annual_1.5": 0.30, "annual_2.5": 0.50}
    table = []
    for N in (5, 10, 20, 50, 100, 296, 522):
        row = {"N": N, "sr0_per_trade": round(sr0(N, sd_true), 3)}
        for k, sr in edge.items():
            row[k + "_power_n300"] = round(power(N, 300, sr), 4)
        table.append(row)
    affordable = {k: max_n(sr) for k, sr in edge.items()}
    payload = {
        "schema": "dsr-power-design/v1",
        "sd_cross_sectional_observed": round(sd_cs, 4),
        "mean_estimation_variance": round(var_est, 5),
        "sd_true_after_removing_noise": round(sd_true, 4),
        "power_at_n300": table,
        "max_trials_for_80pct_power_at_n300": affordable,
        "verdict": ("At 300 trades the hub can afford about %d pre-registered hypotheses to detect an "
                    "annual Sharpe of 1.0 with 80%% power. It runs 296 strategies and 522 enumerated "
                    "variants, so no strategy can be proven regardless of skill."
                    % affordable["annual_1.0"]),
        "design_rule": ("Pre-register at most 5-10 hypotheses, size n to the power curve for the edge you "
                        "believe you have, and treat any hypothesis added later as a new trial count."),
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), indent=2)
    print(json.dumps(payload, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
