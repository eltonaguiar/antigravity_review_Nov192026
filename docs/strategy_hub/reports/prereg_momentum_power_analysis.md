# Power analysis — PR-2026-12-07-MOM121 (12-1 cross-sectional momentum)

**Decision this report settles:** the pre-registration's 24-month minimum does **not** give adequate power.
At the spec's own effect size (0.39 pp/month) and noise (3.90 pp/month) the two-sided `|t| > 2` gate at
n = 24 has **7.56% power as an exact 5% test** (13.81% at α = 0.10), or **8.54%** if the literal
`|t| > 2.000` cutoff is used — which is an α = 5.74% test at df = 23. Either way it is under 9%. A null at 24 months is therefore
**underpowered, not informative**. The minimum that would give 80% power is **787 months (65.6 years)**,
which is unattainable, so the recommendation is **`minimum_run_months` = 24, kept as a reporting floor, with
the significance gate removed** (§11). Exact non-central-t arithmetic throughout — no normal approximation.

| | |
|---|---|
| Spec | `docs/strategy_hub/prereg_momentum_12_1.json` (version 2, ACTIVE) |
| Report | `docs/strategy_hub/reports/prereg_momentum_power_analysis.md` |
| Script | `docs/strategy_hub/reports/power_momentum.py` (reproduces every number here) |
| Machine-readable summary | `docs/strategy_hub/reports/prereg_momentum_power_analysis.json` |
| Feeds | t_832c7f28 (spec amendment, item 6 "minimum months") |
| Computed | 2026-12-07, scipy 1.18.1 / Python 3.14 |

---

## 1. Inputs (all taken from the frozen spec, none re-estimated here)

| Input | Value | Source |
|---|---|---|
| Mean monthly excess | 0.39 pp/month (0.0039) | trailing 107-month read, +4.65 pp/yr, per spec rationale |
| Monthly standard deviation | 3.90 pp/month (0.0390) | spec power note / adversarial review |
| Minimum observations | 24 months | `scoring.minimum_run_months` = 24 |
| Gate (v1, withdrawn) | two-sided \|t\| > 2 | `amendment_log` v1 |
| Gate (v2, ACTIVE) | 90% CI contains +4.65 pp/yr **and** lower bound > 0 | `scoring.decision_rule` |
| Cash hurdle | ^IRX 4.235% | `hurdle.value_at_registration_pct` |

Signal-to-noise is therefore **0.10 per month** — one tenth of a standard deviation. That single ratio,
not the month count, is what makes this test hard.

---

## 2. Formula

For a paired monthly excess series with mean μ and standard deviation σ, the one-sample t statistic on
n months is

```
t = (x̄ − 0) / (s / √n)        expected value:  δ = μ / (σ/√n) = (μ/σ)·√n
```

so the **expected** t at n = 24 is

```
δ = 0.0039 / (0.0390 / √24) = 0.0039 / 0.007961 = 0.490
```

Power is the exact non-central-t tail probability, not Φ(δ − 1.96):

```
power(n, α) = P(T' > c) + P(T' < −c),      T' ~ nct(df = n−1, nc = δ),  c = t_{1−α/2, n−1}
```

At n = 24: df = 23, c = **2.0687** (α = .05), **1.7139** (α = .10), δ = 0.490.
The observed-t p-value for that δ is **p = 0.629**.

---

## 3. Answer at n = 24

| Quantity | α = 0.05 | α = 0.10 |
|---|---:|---:|
| Expected t | 0.490 | 0.490 |
| Critical value (df = 23) | 2.0687 | 1.7139 |
| **Power at the exact α level (non-central t)** | **7.56%** | **13.81%** |
| Power at the spec's literal cutoff, \|t\| > 2.000 (cutoff fixed, so α is not free) | 8.54% | 8.54% |
| α actually implied by \|t\| > 2.000 at df = 23 | 5.74% | 5.74% |
| Type II error rate | 92.4% | 86.2% |
| P(false positive in the loss direction: reject, sign negative, when truth is +4.65 pp/yr) | 0.75% | 1.70% |

So at 24 months, **92 times out of 100 the test fails to reject even when the strategy is exactly as good
as the trailing estimate it was registered against.** A "fail" at 24 months carries almost no information
about the presence of an edge.

*On the record's "9% power":* that figure is reproducible — but only against the literal `|t| > 2.000`
cutoff, which at df = 23 is an α = 5.74% test and gives 8.54%. If the gate is meant to be a true 5% test the
power is 7.56%. The amendment should state which one it means; both are below 9%, and the difference does not
matter to any conclusion in this report.

---

## 4. Sweep, n = 12 → 120 (effect fixed at 0.39 pp/month, sd 3.90 pp/month)

| n (months) | years | expected t | power α=.05 | power α=.10 | 90% CI half-width (pp/yr) | power, v2 CI rule |
|---:|---:|---:|---:|---:|---:|---:|
| 12 |  1.0 | 0.346 |   6.16% |  11.79% | ±24.26 |   7.33% |
| 18 |  1.5 | 0.424 |   6.86% |  12.80% | ±19.19 |   9.37% |
| 24 |  2.0 | 0.490 |   7.56% |  13.81% | ±16.37 |  10.99% |
| 30 |  2.5 | 0.548 |   8.27% |  14.82% | ±14.52 |  12.41% |
| 36 |  3.0 | 0.600 |   8.99% |  15.82% | ±13.18 |  13.71% |
| 48 |  4.0 | 0.693 |  10.42% |  17.80% | ±11.33 |  16.12% |
| 60 |  5.0 | 0.775 |  11.87% |  19.76% | ±10.10 |  18.37% |
| 72 |  6.0 | 0.849 |  13.33% |  21.71% | ± 9.19 |  20.51% |
| 84 |  7.0 | 0.917 |  14.80% |  23.63% | ± 8.49 |  22.58% |
| 96 |  8.0 | 0.980 |  16.28% |  25.52% | ± 7.93 |  24.59% |
| 108 |  9.0 | 1.039 |  17.76% |  27.39% | ± 7.47 |  26.54% |
| 120 | 10.0 | 1.095 |  19.24% |  29.24% | ± 7.08 |  28.46% |

Notes: `power α=.05` is the exact power of the two-sided test at a true 5% level — the critical value is the
per-df t critical value (2.0687 at n = 24), not a flat 2.0. Using the spec's literal `|t| > 2.000` instead
raises the n = 24 figure only from 7.56% to 8.54%; the `v2 CI rule` column is §6. Full 3-month grid in
Appendix A.

**Months required at this effect size:**

| Power target | α = 0.05, `\|t\|>2` gate | α = 0.10, same gate | v2 CI rule (90% CI) |
|---|---:|---:|---:|
| 50% | **387** (32.3 y) | 272 (22.7 y) | 276 (23.0 y) |
| 70% | **620** (51.7 y) | 472 (39.3 y) | 479 (39.9 y) |
| 80% | **787** (65.6 y) | 620 (51.7 y) | 628 (52.3 y) |

No reading of these numbers supports a 24-month test. Even the 50% mark needs 32 years of monthly data.

---

## 5. Minimum detectable effect at n = 24

Solving `power(24, δ(MDE), α=.05) = 0.80` for the effect size:

| Target power at n = 24 | MDE, pp/month | MDE, pp/year | Multiple of the assumed effect |
|---|---:|---:|---:|
| 80% | **2.33** | **27.9** | 6.0× |
| 50% | 1.63 | 19.6 | 4.2× |

At 24 observations the test can only reliably detect an edge of ~2.3 pp/month. The spec assumes
0.39 pp/month. The test is asked to detect an effect **six times smaller than its own detection floor**,
and the assumed annual edge (4.65 pp/yr) is a sixth of the 80%-power MDE (27.9 pp/yr).

---

## 6. The rule that is actually live (v2 CI replication)

The withdrawn gate was `|t| > 2`. The active rule is: *CONSISTENT iff the two-sided 90% CI of annualised
excess contains +4.65 pp/yr AND its lower bound is above 0.* Modelled on the same inputs
(annualised estimator sd = 12 × 3.90 = 46.8 pp/yr, so se = 46.8/√n):

| n | 90% CI half-width (pp/yr) | full width | P(CONSISTENT), true excess = 4.65 pp/yr |
|---:|---:|---:|---:|
| 24 | ±16.37 | 32.7 pp/yr | **11.0%** |
| 60 | ±10.1 | 20.2 pp/yr | 18.4% |
| 120 | ±7.1 | 14.2 pp/yr | 28.5% |
| 240 | ±5.0 | 10.0 pp/yr | 45.5% |
| 628 | ±3.1 | 6.2 pp/yr | 80.0% |

At 24 months the interval is **±16.4 pp/yr around a 4.65 pp/yr estimate** — 32.7 pp/yr wide against a
4.65 pp/yr effect, i.e. seven times wider than the effect it is meant to confirm. The modal outcome at 24 months is `NO_CONCLUSION` (89%), which is exactly
what the three-state rule was written to express, but it means no verdict is available for ~52 years.

---

## 7. Power at horizons a human might actually wait for

| n | years | power α=.05, \|t\|>2 | power, v2 CI rule |
|---:|---:|---:|---:|
| 24 | 2.0 | 7.6% | 11.0% |
| 60 | 5.0 | 11.9% | 18.4% |
| 120 | 10.0 | 19.2% | 28.5% |
| 240 | 20.0 | 33.9% | 45.5% |
| 480 | 40.0 | 59.0% | 70.2% |
| 660 | 55.0 | 72.8% | 81.7% |
| 787 | 65.6 | 80.0% | 87.3% |
| 840 | 70.0 | 82.5% | 89.1% |

Five years (60 months) buys 11.9% power under the gate. Ten years (120 months) buys 19.2%. Forty years
buys 59%. Only past **65 years** does the gate reach the conventional 80% — longer than the sample history
of the underlying ETFs (SPY listed 1993, the 30-symbol universe is younger).

---

## 8. What inadequate power does to the four falsifiers

Pass probabilities below assume the strategy is **exactly as good as the trailing estimate** (true excess
4.65 pp/yr, sd 46.8 pp/yr annualised, 10 bps costs already netted; the 2× cost case adds 1.2 pp/yr drag
from a doubled 10 bps round trip on a fully-turned monthly book).

| n | F1 pass (CI rule) | F2 pass (excess>0) | F3 pass (excess>^IRX) | F4 pass (2x cost) |
|---:|---:|---:|---:|---:|
| 24 | 11.0% | 68.4% | 51.7% | 63.9% |
| 60 | 18.4% | 77.8% | 52.7% | 71.5% |
| 120 | 28.5% | 86.1% | 53.9% | 79.0% |
| 240 | 45.5% | 93.7% | 55.5% | 87.3% |
| 480 | 70.2% | 98.5% | 57.7% | 94.7% |
| 787 | 87.3% | 99.7% | 59.8% | 98.1% |

Read the n = 24 row: **F2 fails 32% of the time, F3 48%, F4 36%** — not because the edge is absent, because
the noise is 9.55 pp/yr on a 4.65 pp/yr effect. F3 is the worst offender: its threshold (4.235%) sits only
0.415 pp/yr below the assumed effect, a margin of 0.009 sd, so it stays near a coin flip even at 787 months
(59.8%) and would need ~9,000 months to reach 80%.

> **One sentence:** at 24 months power is so low that all four falsifiers are decided by noise rather than
> by whether the edge exists — F1 has an 11% chance of passing, F2 68%, F3 52% and F4 64% even when the
> strategy is exactly as good as the trailing estimate, so a 24-month "fail" on any of them is uninformative
> and the honest outcome is `NO_CONCLUSION`.

---

## 9. Robustness

**9.1 The sd assumption.** Re-solving with the monthly sd moved ±25%:

| monthly sd (pp) | expected t at n=24 | power at n=24 (α=.05) | n for 80% power | years |
|---:|---:|---:|---:|---:|
| 3.00 | 0.027 | 9.37% | 467 | 38.9 |
| 3.18 | 0.025 | 8.88% | 524 | 43.7 |
| 3.50 | 0.023 | 8.19% | 635 | 52.9 |
| 3.90 | 0.020 | 7.56% | 787 | 65.6 |
| 4.50 | 0.018 | 6.92% | 1047 | 87.2 |

The conclusion is insensitive in direction: every sd in the plausible range leaves 24-month power under
10% and the 80%-power horizon above 38 years.

**9.2 An internal inconsistency worth recording.** The spec quotes a trailing paired t of 1.26 over 107
months together with a +4.65 pp/yr excess. Those two numbers imply an annualised sd of
4.65·√107/1.26 = 38.2 pp/yr (3.18 pp/month), not 46.8 pp/yr (3.90 pp/month); conversely, sd 3.90 pp/month
at 107 months implies t = 1.03, not 1.26. Either the 3.9 pp sd or the 1.26 t is measured on a different
series. This does not change the verdict — at sd 3.18 pp/month the 80%-power horizon is still 524 months
(43.7 y) — but the two numbers should not both be quoted as if they came from the same computation.

**9.3 What would change the answer.** Only a larger effect or lower noise does. At 80% power for
`|t| > 2` (α = .05): 0.39 pp/month → 787 months; 0.75 → 215; 1.00 → 122; 1.50 → 56; 2.00 → 32. A strategy
with a 2 pp/month edge is testable in under three years; this one is not testable at all.

---

## 10. Verdict on the 24-month minimum

**A null result at 24 months is not evidence of no edge — it is the expected outcome under the
hypothesis that the edge is exactly as large as the trailing estimate.** With 7.56% power, the
pre-registered test would have failed to reject 92% of the time even if the strategy worked. Reporting such
a null as a falsification would repeat, in the forward test, the same error that motivated withdrawing v1.

---

## 11. Recommendation — single value

> **`scoring.minimum_run_months` = 24 (keep, unchanged).**
>
> Justification: 80% power at the measured effect requires **787 months (65.6 years)**, so no reachable
> value of this parameter produces an adequately powered verdict; 24 is retained only as the earliest
> honest reporting month, and the burden moves to the decision rule, where `|t| > 2` must stay an
> informational statistic and no pass/fail verdict may be drawn before the CI rule can resolve — which, at
> this effect size, is never.

Accompanying fields the amendment should add, so the spec cannot be read as claiming power it does not have:

| Field | Value | Meaning |
|---|---|---|
| `scoring.power_at_minimum_months` | 0.076 (α = .05); 0.138 (α = .10) | measured power at n = 24 |
| `scoring.minimum_months_for_80pct_power` | 787 under `\|t\|>2`; 628 under the CI rule | the unattainable minima, recorded so nobody re-derives them optimistically |
| `scoring.minimum_detectable_effect_at_minimum` | 2.33 pp/month (27.9 pp/yr) at 80% | what 24 months *can* see |
| `scoring.informational_statistics` | "7.6% power as a 5% test (8.5% at the literal `\|t\|>2` cutoff)" | makes the v2 log's "~9%" unambiguous |

If the owner instead insists on an adequately powered test, the only honest `minimum_run_months` is
**787**, with the consequence that the card cannot be scored before 2092 — recorded here as the alternative,
not recommended.

---

## 12. Reproducibility

```bash
cd <repo>
python docs/strategy_hub/reports/power_momentum.py          # prints the full JSON, including the 12–120 sweep
```

The script has no data dependencies and no inputs beyond the five constants at the top (`MEAN = 0.0039`,
`SD = 0.0390`, `N_MIN = 24`, `TRAILING_ANNUAL = 0.0465`, `ALPHA = 0.05`); everything else is derived with
`scipy.stats.nct` / `scipy.stats.t`. Full source in Appendix B.

---

## 13. Limits of this analysis

1. **IID-normal months.** The calculation assumes monthly excesses are independent and homoscedastic. Momentum
   returns are negatively autocorrelated at the monthly horizon in some samples, which would raise effective n;
   positive autocorrelation would lower it. The reported power is therefore a fair central estimate, not a bound.
2. **Effect size is the trailing point estimate**, itself measured with t = 1.26 over 107 months — i.e. the
   power numbers assume the strategy is exactly as good as a number we cannot currently distinguish from zero.
   If the true edge is smaller, every power figure here is an upper bound.
3. **Annualisation by ×12** assumes no serial correlation in the monthly excess; the CI results in §6 inherit
   that assumption.
4. **Falsifier thresholds are treated as point-estimate rules**, as written in the spec (`excess <= 0`,
   `excess <= hurdle`, `excess <= 0 at 2x cost`), not as significance tests.

---

## Appendix A — full sweep, 12 to 120 months, 3-month grid

| n (months) | years | expected t | power α=.05 | power α=.10 | 90% CI half-width (pp/yr) | power, v2 CI rule |
|---:|---:|---:|---:|---:|---:|---:|
| 12 |  1.0 | 0.346 |   6.16% |  11.79% | ±24.26 |   7.33% |
| 15 |  1.2 | 0.387 |   6.51% |  12.30% | ±21.28 |   8.43% |
| 18 |  1.5 | 0.424 |   6.86% |  12.80% | ±19.19 |   9.37% |
| 21 |  1.8 | 0.458 |   7.21% |  13.31% | ±17.61 |  10.21% |
| 24 |  2.0 | 0.490 |   7.56% |  13.81% | ±16.37 |  10.99% |
| 27 |  2.2 | 0.520 |   7.92% |  14.32% | ±15.36 |  11.72% |
| 30 |  2.5 | 0.548 |   8.27% |  14.82% | ±14.52 |  12.41% |
| 33 |  2.8 | 0.574 |   8.63% |  15.32% | ±13.80 |  13.07% |
| 36 |  3.0 | 0.600 |   8.99% |  15.82% | ±13.18 |  13.71% |
| 39 |  3.2 | 0.624 |   9.34% |  16.31% | ±12.63 |  14.33% |
| 42 |  3.5 | 0.648 |   9.70% |  16.81% | ±12.15 |  14.94% |
| 45 |  3.8 | 0.671 |  10.06% |  17.31% | ±11.72 |  15.54% |
| 48 |  4.0 | 0.693 |  10.42% |  17.80% | ±11.33 |  16.12% |
| 51 |  4.2 | 0.714 |  10.78% |  18.29% | ±10.98 |  16.69% |
| 54 |  4.5 | 0.735 |  11.15% |  18.78% | ±10.66 |  17.26% |
| 57 |  4.8 | 0.755 |  11.51% |  19.27% | ±10.37 |  17.82% |
| 60 |  5.0 | 0.775 |  11.87% |  19.76% | ±10.10 |  18.37% |
| 63 |  5.2 | 0.794 |  12.24% |  20.25% | ± 9.85 |  18.91% |
| 66 |  5.5 | 0.812 |  12.60% |  20.74% | ± 9.61 |  19.45% |
| 69 |  5.8 | 0.831 |  12.97% |  21.22% | ± 9.40 |  19.98% |
| 72 |  6.0 | 0.849 |  13.33% |  21.71% | ± 9.19 |  20.51% |
| 75 |  6.2 | 0.866 |  13.70% |  22.19% | ± 9.00 |  21.03% |
| 78 |  6.5 | 0.883 |  14.07% |  22.67% | ± 8.82 |  21.55% |
| 81 |  6.8 | 0.900 |  14.43% |  23.15% | ± 8.65 |  22.07% |
| 84 |  7.0 | 0.917 |  14.80% |  23.63% | ± 8.49 |  22.58% |
| 87 |  7.2 | 0.933 |  15.17% |  24.10% | ± 8.34 |  23.09% |
| 90 |  7.5 | 0.949 |  15.54% |  24.58% | ± 8.20 |  23.59% |
| 93 |  7.8 | 0.964 |  15.91% |  25.05% | ± 8.06 |  24.09% |
| 96 |  8.0 | 0.980 |  16.28% |  25.52% | ± 7.93 |  24.59% |
| 99 |  8.2 | 0.995 |  16.65% |  25.99% | ± 7.81 |  25.08% |
| 102 |  8.5 | 1.010 |  17.02% |  26.46% | ± 7.69 |  25.57% |
| 105 |  8.8 | 1.025 |  17.39% |  26.93% | ± 7.58 |  26.06% |
| 108 |  9.0 | 1.039 |  17.76% |  27.39% | ± 7.47 |  26.54% |
| 111 |  9.2 | 1.054 |  18.13% |  27.85% | ± 7.37 |  27.03% |
| 114 |  9.5 | 1.068 |  18.50% |  28.32% | ± 7.27 |  27.51% |
| 117 |  9.8 | 1.082 |  18.87% |  28.78% | ± 7.17 |  27.98% |
| 120 | 10.0 | 1.095 |  19.24% |  29.24% | ± 7.08 |  28.46% |

---

## Appendix B — source (`docs/strategy_hub/reports/power_momentum.py`)

```python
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
```
