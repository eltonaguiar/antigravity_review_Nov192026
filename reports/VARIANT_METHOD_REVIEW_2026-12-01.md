# Variant-method review — pasted 20-hypothesis framework

Date: 2026-12-01

## What it gets right

- **Distinct hypotheses**, not just parameter tweaks. The current 20x8 registry is
  twenty parameter variants across six families; that is useful screening but it
  is not twenty independent mechanisms.
- **No-trade is a first-class outcome.** A model that cannot say NO is not a
  research process.
- **Data availability must be explicit.** A hypothesis that needs options IV,
  short interest, insider filings, earnings dates, or fundamentals cannot be
  tested on the cached OHLCV bars.

## What must not be adopted

- `Sharpe > 1.5` and "profitable in 80% of Monte Carlo runs" are absolute,
  un-deflated thresholds. They are exactly the kind of target the programme
  rejected: no benchmark, no trial-count correction, no cost model.
- Three to five variants per hypothesis multiplied across twenty hypotheses is
  60–100 tests per class. The DSR must be computed against that full trial
  count; otherwise the best variant is selected by noise.
- Monte Carlo resampling of trades is not a substitute for a chronological
  out-of-sample split with purge and embargo.
- A generic 20-item list repeated for every class is not 20 class-specific
  mechanisms. FX carry, bond duration, commodity roll yield, and crypto funding
  are different data problems.

## Required shape of a v2 hypothesis registry

Each item must carry:

```
id, class, hypothesis, mechanism, data fields required,
variants (with frozen parameters), data_available (true/false),
OOS split + purge/embargo, MC method, cost model, benchmark,
trial count, expected-max-Sharpe adjustment, PBO method,
kill rule, forward rule, owner, prereg_hash
```

If `data_available` is false, the item is `NOT_RUN_DATA`, not a backtest and not
a null result.

## Consequence for the current screen

The first screen remains valid for what it actually tested: 152 OHLCV variants,
0 PASS, 0 CANDIDATE. The best stock near-miss (`STK-14`, MA 50/200) has OOS
+5.33 bp but DSR 0.910 and PBO 0.868, so it is a KILL under the pre-registered
gate. Adding the pasted framework's twenty hypotheses is a **new pre-registered
trial set**, not a reason to relabel those results as candidates.
