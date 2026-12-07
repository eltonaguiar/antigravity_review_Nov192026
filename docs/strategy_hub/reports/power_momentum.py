#!/usr/bin/env python3
"""Power analysis for pre-registration PR-2026-12-07-MOM121 (xs_momentum 12-1).

Inputs frozen in docs/strategy_hub/prereg_momentum_12_1.json:
  mean monthly excess   = 0.39 pp/month  (0.0039)
  monthly sd            = 3.90 pp        (0.0390)   -> signal/noise = 0.1 per month
  n_min                 = 24 monthly observations
  gate (v1)             = two-sided |t| > 2  (expected |t| at n=24 is 0.49, not 2)
  gate (v2, active)     = 90% CI replication rule

All power numbers use the exact non-central t (scipy.stats.nct), not a normal approx.
Run: python power_momentum.py  (prints a JSON blob to stdout)
"""
import json
import math

from scipy import stats

MEAN = 0.0039          # 0.39 pp/month
SD = 0.0390            # 3.90 pp/month
N_MIN = 24
TRAILING_ANNUAL = 0.0465   # +4.65 pp/yr trailing estimate in the spec
ALPHA = 0.05


def t_crit(alpha, df):
    """Two-sided critical value: P(|T_df| > c) = alpha."""
    return stats.t.ppf(1 - alpha / 2, df)


def power_t(n, mean=MEAN, sd=SD, alpha=ALPHA):
    """Exact power of the two-sided one-sample t-test, |t| > crit."""
    df = n - 1
    nc = mean / (sd / math.sqrt(n))          # non-centrality = expected t
    crit = t_crit(alpha, df)
    return float(stats.nct.sf(crit, df, nc) + stats.nct.cdf(-crit, df, nc))


def expected_t(n, mean=MEAN, sd=SD):
    return mean / (sd / math.sqrt(n))


def n_for_power(target, mean=MEAN, sd=SD, alpha=ALPHA, n_max=100000):
    """Smallest integer n whose exact power >= target."""
    n = 2
    while n <= n_max:
        if power_t(n, mean, sd, alpha) >= target:
            return n
        n += 1
    return None


def mde_for_power(n, target=0.80, sd=SD, alpha=ALPHA):
    """Smallest effect size (fraction/month) whose exact power at n is >= target."""
    df = n - 1
    crit = t_crit(alpha, df)

    def p(delta):
        nc = delta / (sd / math.sqrt(n))
        return float(stats.nct.sf(crit, df, nc) + stats.nct.cdf(-crit, df, nc))

    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if p(mid) >= target:
            hi = mid
        else:
            lo = mid
    return hi


# ---------------------------------------------------------------- CI replication rule
# v2 decision rule (ACTIVE): CONSISTENT iff the two-sided 90% CI of the annualised
# excess CONTAINS the trailing estimate (+4.65 pp/yr) AND its lower bound is > 0.
# Model: annualised excess estimator X ~ N(mu_a, sigma_a/sqrt(n)) with
#        sigma_a = 12 * monthly sd, i.e. 46.8 pp/yr for sd = 3.9 pp/month.
SIGMA_ANNUAL = 12 * SD          # 0.468 = 46.8 pp/yr
Z90 = stats.norm.ppf(0.95)


def ci_halfwidth(n, t_based=True):
    se = SIGMA_ANNUAL / math.sqrt(n)
    crit = stats.t.ppf(0.95, n - 1) if t_based else Z90
    return crit * se


def power_ci_rule(n, mu=TRAILING_ANNUAL, t_based=True):
    """P(CI contains mu AND lower bound > 0) when the true excess is mu."""
    hw = ci_halfwidth(n, t_based)
    se = SIGMA_ANNUAL / math.sqrt(n)
    lo_req = max(hw, mu - hw)
    return float(stats.norm.sf((lo_req - mu) / se))


def n_for_power_ci(target, mu=TRAILING_ANNUAL, n_max=100000):
    n = 3
    while n <= n_max:
        if power_ci_rule(n, mu) >= target:
            return n
        n += 1
    return None


def mde_ci_rule(n, target=0.80):
    """True annualised excess needed for target power under the CI rule."""
    hw = ci_halfwidth(n)
    se = SIGMA_ANNUAL / math.sqrt(n)

    def p(mu):
        lo_req = max(hw, mu - hw)
        return float(stats.norm.sf((lo_req - mu) / se))

    lo, hi = 0.0, 5.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if p(mid) >= target:
            hi = mid
        else:
            lo = mid
    return hi


out = {
    "inputs": {
        "mean_monthly_pp": MEAN * 100,
        "sd_monthly_pp": SD * 100,
        "n_min": N_MIN,
        "signal_to_noise_per_month": MEAN / SD,
        "trailing_annual_excess_pp": TRAILING_ANNUAL * 100,
    },
    "at_n24": {
        "expected_t": expected_t(N_MIN),
        "t_crit_alpha05_df23": t_crit(0.05, 23),
        "t_crit_alpha10_df23": t_crit(0.10, 23),
        "power_alpha05": power_t(N_MIN, alpha=0.05),
        "power_alpha10": power_t(N_MIN, alpha=0.10),
        "p_value_of_expected_t": float(2 * stats.t.sf(abs(expected_t(N_MIN)), 23)),
        "ci90_halfwidth_annual_pp": ci_halfwidth(N_MIN) * 100,
        "ci90_fullwidth_annual_pp": 2 * ci_halfwidth(N_MIN) * 100,
        "power_ci_rule_v2": power_ci_rule(N_MIN),
    },
    "n_for_power": {
        "alpha05": {str(p): n_for_power(p, alpha=0.05) for p in (0.50, 0.70, 0.80)},
        "alpha10": {str(p): n_for_power(p, alpha=0.10) for p in (0.50, 0.70, 0.80)},
        "ci_rule_v2": {str(p): n_for_power_ci(p) for p in (0.50, 0.70, 0.80)},
    },
    "mde_at_n24": {
        "alpha05_power80_pp_month": mde_for_power(N_MIN, 0.80) * 100,
        "alpha05_power80_pp_year": mde_for_power(N_MIN, 0.80) * 12 * 100,
        "alpha05_power50_pp_month": mde_for_power(N_MIN, 0.50) * 100,
        "ci_rule_power80_pp_year": mde_ci_rule(N_MIN) * 100,
    },
    "sweep": [],
}

for n in range(12, 121):
    out["sweep"].append({
        "n": n,
        "expected_t": round(expected_t(n), 3),
        "power_alpha05": round(power_t(n, alpha=0.05), 4),
        "power_alpha10": round(power_t(n, alpha=0.10), 4),
        "ci90_halfwidth_pp_yr": round(ci_halfwidth(n) * 100, 1),
        "power_ci_rule": round(power_ci_rule(n), 4),
    })

out["long_horizon"] = [
    {"n": n,
     "years": round(n / 12, 1),
     "power_alpha05": round(power_t(n, alpha=0.05), 3),
     "power_ci_rule": round(power_ci_rule(n), 3)}
    for n in (24, 60, 120, 240, 480, 660, 840)
]

out["n_for_80pct_power_by_effect"] = {
    f"{e:.2f}_pp_month": n_for_power(0.80, mean=e / 100, sd=SD)
    for e in (0.39, 0.50, 0.75, 1.00, 1.50, 2.00)
}

print(json.dumps(out, indent=1))
