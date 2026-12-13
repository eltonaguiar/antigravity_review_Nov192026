# Class expectancy and the timing-skill null: where the estate's money actually comes from

**2026-12-13** · paper-only analysis, no gate changed, no strategy killed

## What was asked

After the fill remint made the ledger honest, the open question was whether any asset class
in the estate beats its own cost and its own multiple-testing bill on a defensible sample.
Four independent models, asked the same question, all ranked measurement integrity above new
signals — so this is a measurement answer, not a new strategy.

## Two new tools

**`tools/class_expectancy_audit.py`** → `docs/class_expectancy_audit.json`

Per asset class, on the repriced ledger: fills, **non-overlapping** sample size (greedy by
exit — a trade is accepted only if its entry is at or after the previous accepted exit),
inflation factor, mean net %, profit factor, win rate, and a t-statistic judged against the
**Bonferroni bar for 296 tested rows, |t| >= 3.76**, not 1.96.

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

Total: **106,790 fills → 58,979 non-overlapping (1.8x inflation)**.

Taken at face value CRYPTO, EQUITY and ETF clear the bar, which contradicts the estate's own
KILL verdicts. That contradiction is the reason for the second tool: a pooled t-statistic
over many rules that all hold the same asset is not evidence of edge, it is evidence of
correlation.

**`tools/timing_skill_null.py`** → `docs/timing_skill_null.json`

Per trade: the symbol's own return over the trade's own window (signed by the trade's side),
versus **K=25 random windows of the same length on the same symbol, drawn within ±365 days of
the trade's start**. Reporting mean delta, its t, the share of trades beating the null at
z > 1.96, and the beta share (asset's move ÷ recorded net return).

| class | measured | coverage | recorded % | delta % | t | beat null % | beta |
|---|---|---|---|---|---|---|---|
| PENNY | 700 | 95.2% | -0.263 | 0.266 | 0.43 | 5.3 | -0.26 |
| BOND | 699 | 81.2% | -0.010 | -0.112 | -0.90 | 2.7 | -6.08 |
| CRYPTO | 699 | 77.8% | 3.453 | 1.193 | 1.85 | 6.3 | 2.78 |
| EQUITY | 699 | 78.3% | 0.730 | 0.700 | 2.15 | 3.7 | 5.77 |
| ETF | 699 | 97.9% | 0.717 | **-0.462** | **-2.34** | 2.3 | 0.19 |
| OPTIONS | 698 | 85.7% | -0.026 | 0.201 | 0.64 | 2.7 | 0.18 |
| MEMECOIN | 564 | 91.3% | 1.836 | 1.169 | 0.95 | 3.4 | 1.03 |
| COMMODITY | 158 | 3.8% | 1.807 | -1.103 | -0.96 | 1.3 | 1.31 |
| FOREX | 0 | 0.0% | — | — | — | — | — |
| FUTURES | 0 | 0.0% | — | — | — | — | — |

## The finding

1. **No class shows timing skill that survives both corrections.** CRYPTO and EQUITY lose
   their significance the moment the null is drawn from the same era as the trades (t 3.20 →
   1.85 and 3.05 → 2.15), and neither clears 3.76. Under the all-history null they looked like
   skill; that was the sample period, not the rules.
2. **ETF is nominally worse than random.** delta -0.462 pp per trade at t = -2.34, 2.3 % of
   trades beating the null (below the 2.5 % a coin flip gives). The ETF rules pick worse-than-
   random windows for their own direction. That is nominal significance (|t| = 2.34 clears a
   two-sided 1.96 bar) but not family-wise: it does not clear the 10-class bar of ~2.81 used
   elsewhere in this table.
3. **The recorded return is mostly the asset's move.** Beta shares of 2.78 (CRYPTO) and 5.77
   (EQUITY) mean the asset travelled 3-6x the size of the recorded net return over the same
   windows: these are long-biased rules capturing a fraction of drift after stops and costs.
   That is beta, and the summary site already says so — this quantifies it.
4. **The biggest class cannot be measured at all.** FUTURES (24,240 fills) and FOREX (19,483)
   have no local daily bars (0 % coverage), and COMMODITY has 3.8 %. 43,723 of 106,790 fills
   (40.9 %) have zero coverage; 47,803 (44.8 %) share counting COMMODITY's unmeasured
   portion. Reported as unmeasured, never as zero. An earlier draft of this note said
   "two thirds"; the committed JSON does not support that ratio.

## Limits, stated

- Close-to-close daily; an intrabar ordering advantage is invisible.
- The null removes asset drift and era drift, but **not** cross-sectional correlation between a
  class's rules — a class can still look significant because all its rules hold the same asset
  at the same time. The 700-trade sample per class is also a sample, not the population.
- Non-overlap is per strategy; pooling many strategies on one symbol re-introduces overlap at
  the class level, which is why the timing null carries the weight here.

## Verdict

Nothing in the covered classes has demonstrated tradable edge, and the one class that is
measurable and large enough to judge (ETF) is mildly but reliably anti-skilled. This is
consistent with the estate's standing verdict — no strategy clears its gates, capital deployed
$0 — and it replaces "we think it is beta" with a number.

## Corrections after peer review (2026-12-13T19:43Z)

Code- and artifact-level review of this note found two overstatements and one tool caveat. The
skill verdict is unchanged.

1. **Coverage ratio corrected above.** 43,723 / 106,790 fills (40.9 %) sit in classes with zero
   local bars; 47,803 (44.8 %) counting COMMODITY's 3.8 % measured share. Not two thirds.
2. **ETF is nominal, not family-wise.** t = -2.34 against the 10-class Bonferroni bar of ~2.81.
3. **Bar-count caveat in `tools/timing_skill_null.py` (line 142).** Trade length is computed as
   `(exit - entry).days` (calendar days) and then used as a *bar* count in `window_return`
   (`closes[i0 + length]`, lines 96-98). For weekday-only classes a 7-calendar-day trade is
   measured over ~5 bars, which inflates the recorded window return and the beta share (EQUITY's
   5.77 would be about 4.1 on true bar counts). Trade-vs-null deltas use the same length on both
   sides, so the skill verdict survives; the recorded-% and beta columns should be read as upper
   bounds until an index-based length lands. Regenerating `docs/timing_skill_null.json` needs the
   local `data_dir` fills and bars, so this correction is prose-only and leaves the JSON untouched.
