# Gate-power reproduction sweep — authoritative numbers

Generated 2026-12-07 by `tools/gate_power_repro.py` (retained, re-runnable).
Raw results: `tools/gate_power_repro_results.json`.
No file in `docs/` was touched.

## Method

- Null: iid per-trade returns, **zero mean**. `normal` = N(0,1); `t4` = Student-t df=4
  rescaled to unit variance; `t6` = df=6; `t3` = df=3 (infinite variance, IQR-normalised —
  irrelevant for PF, which is scale-free).
- **PF = sum(x for x>0) / |sum(x for x<0)|**; a set with no losing trade gets PF = +inf and
  counts as a pass at PF >= 1.2.
- **t rule**: t = mean / (sample_sd / sqrt(n)) = sr * sqrt(n-1), df = n-1. One-sided is
  t >= 2.0; two-sided is |t| >= 2.0.
- Every cell carries its own seed, rep count, hit count, binomial SE and Wilson 95% interval.
  Seeds are derived deterministically from `MASTER_SEED = 20261207` and the cell's label, so a
  re-run reproduces the table exactly (verified by running the script twice).
- Two independent RNGs were used for the headline cells: numpy `default_rng` (PCG64) and
  Python's `random.Random` (MT19937 + `random.gauss` / `gammavariate`). They agree inside noise,
  so no generator artefact is involved.

## Table 1 — primary grid, 4000 reps per cell (as specified)

| n | null | P(PF>=1.2) % | ±SE | Wilson 95% | hits/reps | seed |
|---|---|---|---|---|---|---|
| 100 | normal | **22.675** | 0.662 | 21.404–23.998 | 907/4000 | 3935757952607163092 |
| 200 | normal | **16.075** | 0.581 | 14.969–17.246 | 643/4000 | 5540653619143337602 |
| 300 | normal | **10.550** | 0.486 | 9.636–11.540 | 422/4000 | 7145549285679512112 |
| 100 | t4 | **26.800** | 0.700 | 25.450–28.194 | 1072/4000 | 6555850917383128851 |
| 200 | t4 | **18.425** | 0.613 | 17.254–19.657 | 737/4000 | 8160746583919303361 |
| 300 | t4 | **12.525** | 0.523 | 11.535–13.587 | 501/4000 | 542270213600702064 |

Extra tail shapes at 4000 reps (same seeds scheme): t6 = 25.15 / 17.20 / 11.55; t3 = 26.95 /
20.23 / 15.50 (±0.5–0.7 each).

## Table 2 — authority pass: 1,000,000 reps per cell at n=100/200/300, 200,000 at n=1000 (use these on the page)

| n | null | P(PF>=1.2) % | ±SE | seed |
|---|---|---|---|---|
| 100 | normal | **23.502** | 0.042 | 650100 |
| 200 | normal | **15.287** | 0.036 | 650200 |
| 300 | normal | **10.459** | 0.031 | 650300 |
| 100 | t4 | **25.938** | 0.044 | 653100 |
| 200 | t4 | **18.117** | 0.039 | 653200 |
| 300 | t4 | **13.267** | 0.034 | 653300 |
| 1000 | normal | 1.100 | 0.023 | 881000 (200k reps) |
| 1000 | t4 | 2.057 | 0.032 | 884000 (200k reps) |

Corroboration at 100k–1.5M reps with unrelated seeds: normal 23.45–23.61 / 15.19–15.35 /
10.41–10.61; t4 25.86–26.01 / 17.99–18.14 / 13.11–13.27. All inside ~1 SE.

## Table 3 — t >= 2.0 rule: one-sided vs two-sided

| n | one-sided measured % | one-sided exact theory % | two-sided measured % | two-sided exact theory % |
|---|---|---|---|---|
| 100 | 2.424 ± 0.015 | 2.412 | 4.844 ± 0.021 | 4.824 |
| 200 | 2.339 ± 0.015 | 2.343 | 4.678 ± 0.021 | 4.686 |
| 300 | 2.278 ± 0.015 | 2.320 | 4.628 ± 0.021 | 4.641 |
| 1000 | 2.274 ± 0.033 | 2.289 | 4.565 ± 0.047 | 4.577 |

Exact theory = 100 * t.sf(2, df=n-1) and 200 * t.sf(2, df=n-1). The normal limit (df -> inf) is
2.275% one-sided / 4.550% two-sided. The page's "t>=2.0 calibrated 4%" is the **two-sided**
figure, rounded down from 4.6–4.8% by 200-rep noise; the one-sided figure is 2.28–2.42%.

## Why the page's 16.5% at n=300 is wrong

1. **The page is a faithful transcript of a 200-replication run.** Its own subtitle says
   "200 replications per cell" and it cites `gate_power_sim.py --variant gates --reps 200`.
   Running that script with its default seed (20261207) reproduces the page exactly:
   n=100 PF 24.0%, n=300 PF 16.5%, t>=2.0 4.0%. The same script at `--reps 4000` gives
   24.5% / **10.7%** / 2.7%.
2. **16.5% is 33/200.** The 200-rep estimator at n=300 has mean 10.44% and SD 2.19pp
   (200 independent seeds), so 16.5% sits at **+2.77σ**; about 1% of 200-rep runs land at or
   above it. The number is an unlucky Monte Carlo draw, not a computation bug — and at 200 reps
   it cannot be distinguished from noise without an interval, which the page never printed.
3. **It is not a mislabelled n=200 row.** The true n=200 value is 15.29%; 16.5% corresponds to
   n ≈ 183 (fine sweep interpolation: 182.6). The row label is right; the precision is wrong.
4. **It is not a fat-tail effect.** To reach 16.5% at n=300 on a Student-t null you would need
   df ≈ 2.7 (df=3 → 15.17%, df=2.5 → 17.36%), and such a null measures 27–29% at n=100 —
   contradicting the page's own 24.0% n=100 cell, which is normal-consistent.

Verdict on the discrepancy: **confirmed error, explained** — a 200-rep MC outlier carried into
the page as if it were a stable rate. Correct value at n=300: **10.46% ± 0.03** (normal),
**13.27% ± 0.03** (t4).

The n=100 cell (24.0%) is fine: 24.0% is 0.8σ above the 23.50% authority value at 4000 reps, so
it reproduces "exactly" only in the sense that the page just reprints the same 200-rep script
output; the stable figure is 23.50% ± 0.04.

## Scale invariance (n=100, normal, 4000 reps)

| sigma | P(PF>=1.2) % | ±SE |
|---|---|---|
| 0.5 | 23.475 | 0.670 |
| 1.0 | 22.925 | 0.665 |
| 2.0 | 23.925 | 0.675 |
| 5.0 | 23.175 | 0.667 |

Spread of 1pp against a 1.35pp 1-sigma band: no units artefact. PF is homogeneous of degree 0, so
this is expected — the earlier discrepancy cannot be a sigma/scale problem.

## What the rebuilt page should say

- Null and methodology inline: iid zero-mean returns, PF = gross wins / |gross losses|,
  4000 reps (or more) per cell, seed 20261207, SE per cell.
- PF >= 1.2 false-positive rate: **23.5% at n=100, 15.3% at n=200, 10.5% at n=300**
  (normal null); fat-tail t4: 25.9% / 18.1% / 13.3%. The headline argument ("PF 1.2 is not a
  filter") survives intact — it is the n=300 cell that must drop from 16.5% to 10.5%.
- t >= 2.0: label it **one-sided 2.3%** (2.28% normal limit, 2.42% at n=100); if the two-sided
  figure is quoted, say two-sided and use **4.6–4.8%**, not a bare "4%".
- If the generator keeps 200 reps, it must print the ±SE (2.2pp at n=300) or use >= 20000 reps
  for a 1-decimal table (SE <= 0.3pp).

## Reproduce

```
python tools/gate_power_repro.py                 # 4000 reps/cell + 100k confirm + sweeps (~35 s)
python tools/gate_power_repro.py --reps 400 --high-reps 20000   # quick
```
Outputs `tools/gate_power_repro_results.json` (deterministic for a given seed).

## Limits

- Synthetic iid returns only; serial correlation, heteroskedasticity and regime shifts are not
  modelled. PF's null distribution is a property of the ratio, so tail shape matters only
  modestly (13.3% vs 10.5% at n=300), but autocorrelation would change it materially.
- Interpolation of the n at which P(PF>=1.2) = 16.5% (n ≈ 183) comes from a 20k-rep grid with
  +-0.27pp per point, so treat it as "n is in the 180-190 range", not an exact n.
