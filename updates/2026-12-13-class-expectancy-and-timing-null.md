# Class expectancy and the same-asset timing null: where the estate's money actually comes from

**2026-12-13** · paper-only analysis, no gate changed, no strategy killed

Third revision. Two corrections landed after the first version: an inflated beta column
(dividing by near-zero recorded returns) and a trade length measured in calendar days but used
as a bar count. Both are fixed in the tool and the artifact regenerated; the tables below are
that run. FOREX is now measured, and the same-bar trades that daily bars cannot see are
counted rather than silently dropped.

## What was asked

After the fill remint made the ledger honest, the open question was whether any asset class
beats its own cost and its own multiple-testing bill on a defensible sample. Four independent
models asked the same question all ranked measurement integrity above new signals, so this is
a measurement answer, not a new strategy.

## Tool 1 — `tools/class_expectancy_audit.py` → `docs/class_expectancy_audit.json`

Per class, on the repriced ledger: fills, **non-overlapping** n (greedy by exit — accept a
trade only if its entry is at or after the previous accepted exit), inflation, mean net %,
profit factor, win rate, and t judged against the **Bonferroni bar for 296 tested rows,
|t| >= 3.76** rather than 1.96.

| class | rows | live | fills | n_eff | inflation | mean net % | PF | win % | t | clears 3.76 |
|---|---|---|---|---|---|---|---|---|---|---|
| FUTURES | 22 | 17 | 24240 | 21979 | 1.1x | 0.0376 | 1.045 | 46.8 | 1.43 | no |
| ETF | 37 | 29 | 16071 | 9095 | 1.8x | 0.5211 | 1.493 | 54.5 | 10.57 | yes |
| FOREX | 31 | 11 | 19483 | 7298 | 2.7x | -0.0266 | 0.95 | 49.5 | -1.01 | no |
| EQUITY | 49 | 41 | 13202 | 7221 | 1.8x | 1.1567 | 1.635 | 54.7 | 10.95 | yes |
| CRYPTO | 50 | 39 | 17511 | 5290 | 3.3x | 2.6491 | 2.06 | 46.2 | 8.0 | yes |
| BOND | 36 | 10 | 6025 | 3776 | 1.6x | 0.0615 | 1.064 | 49.6 | 1.16 | no |
| COMMODITY | 24 | 13 | 4241 | 2125 | 2.0x | 0.5857 | 1.253 | 48.1 | 2.25 | no |
| OPTIONS | 16 | 13 | 1234 | 1058 | 1.2x | -0.0745 | 0.973 | 49.6 | -0.24 | no |
| PENNY | 16 | 12 | 4165 | 619 | 6.7x | -0.9665 | 0.82 | 42.3 | -1.37 | no |
| MEMECOIN | 15 | 13 | 618 | 518 | 1.2x | 2.2761 | 1.395 | 47.3 | 1.74 | no |

**106,790 fills → 58,979 non-overlapping (1.8x inflation)**, 6.7x in penny stocks. Taken at
face value CRYPTO, EQUITY and ETF clear the bar, contradicting the estate's own KILL verdicts.
That contradiction is why the second tool exists: a pooled t over many rules that all hold the
same asset is evidence of correlation, not of edge.

## Tool 2 — `tools/timing_skill_null.py` → `docs/timing_skill_null.json`

Per trade: the symbol's own return over the trade's own window, **measured in bars (index of
the exit date minus index of entry), not calendar days**, signed by the trade's side, versus
**K=25 random windows of the same bar length on the same symbol drawn within ±365 days of the
trade's start**. Reports mean delta, its t, the share of trades beating the null at z > 1.96,
and beta (asset's window move ÷ recorded net return, only where the recorded return is at
least 0.05 pp so the ratio means something).

| class | fills | measured | bar coverage | recorded % | delta % | t | beat null % | beta |
|---|---|---|---|---|---|---|---|---|
| BOND | 6025 | 700 | 76.0% | -0.010 | -0.088 | -0.77 | 3.9 | 0.97 |
| CRYPTO | 17511 | 700 | 68.6% | 4.481 | **1.842** | **2.68** | 6.9 | 2.12 |
| EQUITY | 13202 | 700 | 50.0% | 1.337 | 0.119 | 0.44 | 3.9 | 2.30 |
| ETF | 16071 | 700 | 73.8% | 0.807 | -0.359 | -1.76 | 3.1 | 2.54 |
| FOREX | 19483 | 700 | 85.4% | 0.023 | 0.128 | 1.82 | 6.1 | 0.92 |
| OPTIONS | 1234 | 700 | 85.4% | 0.006 | -0.045 | -0.16 | 4.0 | 0.25 |
| PENNY | 4165 | 700 | 93.5% | 0.452 | 0.748 | 1.37 | 5.7 | 1.18 |
| MEMECOIN | 618 | 564 | 91.3% | 1.836 | 0.638 | 0.52 | 5.1 | 0.85 |
| COMMODITY | 4241 | 476 | 11.2% | 0.325 | -0.615 | -2.02 | 2.9 | 0.48 |
| FUTURES | 24240 | 0 | 0.0% | — | — | — | — | — |

## The finding

1. **Nothing clears the family-wise bar.** CRYPTO is the strongest thing in the estate at
   +1.84 pp per trade over era-matched random windows, t=2.68 — nominal p≈0.007, but short of
   both the 3.76 bar for 296 rows and the ~2.81 bar for 10 classes. Every other class is
   indistinguishable from random windows on the same asset.
2. **ETF's anti-skill does not survive a bar-accurate length.** It read t=-2.45 when trade
   length was calendar days (which overstated the window); on true bar counts it is -0.36 pp at
   t=-1.76. Still the wrong sign, no longer a finding.
3. **EQUITY is pure drift.** +0.12 pp over the null at t=0.44 while the asset's own window move
   was 2.3x the recorded return: the rules capture a fraction of the market's move after stops
   and costs, and time nothing.
4. **FOREX is noise**: +0.13 pp at t=1.82 across 19,483 fills (85.4% covered). It was excluded
   from the first run only because the hub names pairs `EURUSD=X` and the panels store
   `EURUSD_X`. It is the estate's second-largest class, so that string mismatch mattered.
5. **The daily-bar blind spot is large and now counted.** Trades whose entry and exit land on
   the same bar cannot be measured at all: EQUITY 3,956 (30%), ETF 3,866 (24%), CRYPTO 1,598
   (9%). They are excluded from the table, not treated as zero, and they are exactly the
   trades an intrabar ordering test would have to settle. FUTURES (24,240 fills, 23% of the
   estate) has no local bars at all — continuous contracts `CL=F`/`GC=F`/`ES=F` are not in the
   panels — so it remains unmeasured.

## Corrections (audit trail)

- **Bar count, not calendar days.** Length was `(exit - entry).days` used as a bar count, so a
  7-calendar-day equity trade was measured over 5 bars. Fixed (`index_of(exit) - index_of(entry)`).
  This moved ETF from t=-2.45 to -1.76 and CRYPTO from 2.00 to 2.68.
- **Beta no longer divides by noise.** The ratio now requires |recorded| >= 0.05 pp. The first
  version produced a FOREX beta of -36.8 and CRYPTO/EQUITY values of 2.78/5.77; corrected they
  are 2.12/2.30. The claim that the recorded return is smaller than the asset's move holds; the
  earlier "3-6x" magnitude did not.
- **Coverage arithmetic.** An earlier draft said two thirds of fills were unmeasured; the
  artifact supports 40.9% in classes with zero coverage (44.8% counting COMMODITY's 11.2%).

## Limits, stated

- Close-to-close daily bars; intrabar ordering is invisible and same-bar trades are excluded.
- The null removes asset and era drift but **not** cross-sectional correlation between a
  class's rules: a class can still look significant because all its rules hold the same asset
  at once. 700 trades per class is a sample, not the population.
- Non-overlap is per strategy; pooling strategies on one symbol re-introduces overlap at class
  level, which is why the timing null carries the weight.

## Verdict

Nothing in the measured classes has demonstrated tradable edge that survives a timing null and
a multiple-testing bar. CRYPTO is the only class with a signal left standing near the bar, and
it is not over it; EQUITY and FOREX are market drift after costs; FUTURES and the same-bar
trades remain unmeasured rather than assumed. This matches the estate's standing verdict — no
strategy clears its gates, capital deployed $0 — and it replaces "we think it is beta" with a
number, plus a precise list of what cannot yet be measured.
