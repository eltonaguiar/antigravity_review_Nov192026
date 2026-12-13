# External critique round: three models, three fixes, one new result

**2026-12-13** · paper only · gates strengthened.

Three outside models (ChatGPT, Gemini, Google AI Studio / Gemini 4 Hydrogen at thinking=High) were
given the full per-class result set, the gate design, and the falsification questions, driven
through BrowserOS neo. Verbatim transcripts are in `reports/critiques-2026-12-13/` with the exact
prompt in `BRIEF.md`. This records what they said, what I tested in response, and what changed.

## The three critiques, compressed

All three independently converged on the same three structural biases:

1. **Exposure was capped at 1.0, so only de-risking was ever tested.** Gemini: "Capping exposure at
   1.0 breaks volatility-managed portfolios (Moreira & Muir 2017). Vol-targeting only beats
   buy-and-hold on CAGR when you lever up in quiet markets to offset the exposure you cut in
   volatile markets." AI Studio made the same point and predicted a null result for exactly this
   reason.
2. **Cash earned 0%.** From 2022-2026 T-bills paid 4-5.5%. "If uninvested cash sits at 0% in your
   backtest, any de-risked strategy artificially bleeds" (Gemini). This biases every result against
   every strategy that ever holds cash.
3. **Every test was single-class against its own buy-and-hold.** The combination of uncorrelated
   sleeves is the one free lunch available, and it was never measured.

Secondary but real: cross-sectional (relative) signals were never tested — only time-series
direction; and for FUTURES/FOREX/BOND/CRYPTO the primary return drivers (roll yield, carry, funding
rates) are not in OHLC data at all.

They also supplied a checklist of implementation errors that would produce our exact pattern
(longer version in the ChatGPT transcript): exposure applied on the signal day instead of the next
bar, cost charged on unchanged exposure, wrong volatility annualisation, benchmark built from a
different series, missing cash return, futures roll errors, return misalignment, sign inversion.

## What I tested in response

**A. Leakage and accounting audit — `tests/test_no_lookahead.py`.** Rebuilds exposure on frames
truncated at 2016-06-30, 2019-12-31 and 2022-06-30 and requires every earlier weight to be
identical. Also asserts cost is zero when exposure does not change, and that `ret_next[t]` equals
`ret[t+1]`. **Result: 0 failures** across panels. The pattern is not an implementation artifact of
the classes the critics listed.

**B. Leverage frontier — `tools/leverage_frontier.py`, `docs/leverage_frontier.json`.** Sweeps
exposure cap {1.0, 1.5, 2.0} × target vol {0.10, 0.15, 0.20} × floor {0, 0.5}, credits cash at 4%/yr
on (1-w), charges leverage at rf+100bps, and measures a combined equal-weight book across all seven
classes.

## What changed, honestly

**Leverage did not rescue anything on Sharpe.** The best-Sharpe point in every class is still at
cap 1.0. Levering up raised drawdown roughly in proportion to return, and the financing cost ate
the rest. Gemini's prediction was directionally right about the mechanism but did not produce a
Sharpe improvement in this data.

**Correcting cash yield and the cap produced the first dominance points of this project.** On
COMMODITY, at cap 1.5-2.0 and target vol 0.20:

| object | CAGR | max DD | Sharpe |
|---|---|---|---|
| buy and hold | 14.18% | -48.6% | 0.631 |
| vol-sized, cap 1.5, floor 0.0, target 0.20 | 14.20% | **-33.8%** | 0.716 |
| vol-sized, cap 2.0, floor 0.5, target 0.20 | 14.54% | **-34.6%** | 0.710 |

That satisfies the dominance criterion (higher CAGR and smaller drawdown) for the first time in
seven classes. But the paired t on the daily return difference versus holding is **-0.34** — the
return edge is indistinguishable from zero, and slightly negative on average. What is real is the
drawdown: 15 points lower at no measurable return cost. Calling that "beats holding" would be the
same mistake this project has now corrected twice; calling it "same return, a third less drawdown"
is what the numbers support.

**The combined book still does not dominate.** Equal-weighting all seven sized sleeves against
equal-weighting all seven holdings gives CAGR 20.46% and -56.7% drawdown for holding; no grid point
beats it on both axes. Diversification across these sleeves did not produce the free lunch the
critics expected, at least not with this sizing rule and this seven-class mix.

## What is now queued, in priority order

1. **Carry / term structure.** The largest acknowledged gap. Needs front-vs-second-month futures
   curves, perp funding rates, and bond roll-down — none of which are in the current OHLC panels.
   This is a data acquisition task, not a modelling task.
2. **Cross-sectional book.** Time-series direction is dead, but a market-neutral long/short ranked
   on cross-sectional momentum and low-vol is untested here. The 20-name equity panel is too thin;
   needs 300+ names to be worth running, so this also waits on data.
3. **Risk parity across classes rather than vol targeting within class.** The combined-book test used
   the same sizing rule everywhere; inverse-volatility weights across classes are the cheaper,
   better-documented version and are runnable on existing data.

## Credit where it is due

The leverage-cap critique was correct and consequential: it did change a published verdict (zero
dominating points became one class with dominating points). The cash-yield critique was also
correct and is a straightforward bug in economic terms, now fixed. The "implementation error"
checklist is preserved as an executable test rather than a paragraph.
