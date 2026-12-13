<!-- source: ChatGPT (chatgpt.com, logged-in agent profile), prompt = analysis/brief.md, captured via BrowserOS neo. -->

# External critique: chatgpt

# **Quantitative research audit: what your results actually establish**

My blunt assessment: **you have probably exhausted a fairly large portion of conventional daily-price technical analysis without finding statistically defensible directional alpha. You have not established that directional alpha is absent, or that de-risking is the only remaining opportunity.**

There are three separate problems:

1. Your tested strategy families are heavily concentrated around the same underlying information: historical prices and volatility.
1. Your evaluation framework may be structurally biased toward making exposure-reducing strategies look unsuccessful.
1. Your search has largely ignored sources of return that are not simple directional predictions.

I would not run another 100 RSI, EMA, breakout and volatility variants. That would be more of the same experiment.

Here is how I would approach this.

## **1. Are you structurally missing a research direction?**

Major research gap

Yes. Your nine families are not really nine independent hypotheses.

Breakouts, trend filters, RSI bands, moving averages and momentum are variations of price-history-based directional exposure.

Volatility targeting, inverse-volatility weighting and exposure floors are variations of exposure management.

You have essentially tested two hypotheses:

- Historical prices predict future direction.
- Historical volatility predicts future risk.

The second hypothesis survived. The first did not.

But there are other sources of return.

### **Six methodologies I would investigate**

**A. Cross-sectional momentum and relative strength**

High priority

Stop asking whether an asset goes up tomorrow.

Ask whether asset A performs better than asset B over the next 5, 20 or 60 days.

Test:

- Cross-sectional rank momentum.
- Industry/sector-neutral momentum.
- Residual momentum after removing market beta.
- Cross-sectional mean reversion.
- Top-quintile versus bottom-quintile spreads.

Why: an asset can have unpredictable absolute direction while its relative performance is predictable.

Your 20 equities and small ETF universe are limiting, but this is still worth testing.

**B. Carry and term-structure strategies**

High priority

These are conspicuously absent.

Test:

- Futures roll yield.
- Currency interest-rate carry.
- Crypto perpetual funding.
- Futures curve backwardation versus contango.
- Bond carry and roll-down.

Why: returns can be predictable without predicting spot-price direction.

Important: OHLC alone is insufficient. You need historical futures curves, interest rates and funding rates, timestamped without lookahead.

**C. Overnight versus intraday decomposition**

High priority

Daily OHLC contains information you have barely exploited.

Decompose:

- Overnight return: previous close to current open.
- Intraday return: open to close.
- Opening gap continuation versus reversal.
- High-low range expansion.
- Close location within daily range.

Test whether overnight and intraday returns have different conditional distributions.

This is particularly interesting because an asset can have no predictable full-day direction but exhibit predictable intraday behavior.

**D. Relative-value statistical arbitrage**

Test:

- Cointegration with rolling formation windows.
- Market-beta-neutral residual mean reversion.
- ETF versus constituent baskets.
- Pair spreads.
- Cross-asset dislocations.

Your existing individual-asset directional tests cannot establish whether relative-value relationships are predictable.

Beware: pair selection must happen inside the training window.

**E. Volatility regime transitions**

You already have evidence that volatility is predictable.

But you have mostly used that information to reduce exposure.

Test:

- Volatility-of-volatility.
- Volatility regime transitions.
- Range-based volatility forecasts.
- Volatility acceleration versus level.
- Conditional correlation changes.

Specifically investigate whether the *change in volatility regime* contains information beyond trailing realized volatility.

Your existing result says additional features add almost nothing to the level forecast. It does not establish that they have no value for regime transitions.

**F. Breadth and cross-asset confirmation**

Test:

- Percentage of equities above 20/50/200-day averages.
- Advance/decline measures.
- Cross-asset trend agreement.
- Equity versus bond relative performance.
- Correlation breakdowns.

One asset's direction might be unpredictable while the market's internal state provides useful conditional information.

**My interpretation:** B, C and D are the most important missing research categories. A and F are also worth investigating. E is a refinement of your existing volatility work.

One important distinction: volatility predictability is not automatically volatility-trading profitability. You have demonstrated a forecasting result, not necessarily an exploitable return premium.

## **2. What implementation errors could produce this exact pattern?**

This is where I would spend serious time before conducting more research.

The combination of:

- Negative t_vs_hold in all seven classes.
- Zero dominance points across 84 comparisons.
- Strategies consistently earning less than holding.
- Volatility forecasts working reasonably well.

is compatible with a genuinely unsuccessful strategy program.

However, it is also compatible with a common implementation defect.

Here are the checks I would prioritize.

### **Critical implementation audit**

| Potential error | What it produces | What to inspect |
| --- | --- | --- |
| Exposure applied on signal day | Lookahead or timing distortion | Signal timestamp versus execution timestamp |
| Incorrect turnover calculation | Excessive transaction costs | Cost based on absolute change in exposure |
| Cost charged on unchanged exposure | Artificial underperformance | Turnover must be zero when exposure is unchanged |
| Wrong volatility annualization | Exposure systematically too low | Daily versus annualized volatility units |
| Incorrect benchmark construction | Artificially poor relative returns | Identical price series, dividend treatment and currency |
| Missing cash return | Artificial cash-drag underperformance | Return earned while exposure is below 100% |
| Futures roll errors | Artificial futures underperformance | Contract stitching and roll adjustments |
| Incorrect return alignment | Negative or distorted strategy returns | Signal date, execution date, holding period |
| Exposure sign inversion | Systematic directional losses | Long/short sign and position mapping |
| Incorrect compounding | Distorted CAGR and drawdown | Daily equity curve reconstruction |

### **Five particularly important tests**

**A. Turnover and cost accounting**

This is probably my first inspection.

If exposure changes from 1.0 to 0.5, turnover is 0.5.

If it changes from 0.5 to 0.0, turnover is 0.5.

If it remains at 0.5, turnover is zero.

Your cost calculation should be something equivalent to:

Costt=∣ΔExposuret∣×c

where c is the appropriately defined cost per unit of exposure traded.

Be particularly careful with your terminology.

If the stated 10 bps is a round-trip cost for a complete entry and exit, you must not accidentally charge 10 bps on entry and another 10 bps on exit.

Also distinguish between a complete position reversal and a partial exposure adjustment.

Run three versions:

1. Zero costs.
1. Your stated costs.
1. Twice your stated costs.

If strategies still systematically underperform in the zero-cost version, transaction costs are not the primary explanation.

**B. Volatility units**

Your sizing formula:

Exposure=0.15PredictedVol

is meaningless without establishing the volatility units.

Is predicted volatility:

- Daily standard deviation?
- Annualized standard deviation?
- Ten-day realized volatility?
- Annualized ten-day realized volatility?

For example, 20% annualized volatility corresponds to approximately 1.26% daily volatility.

Using 0.0126 instead of 0.20 changes the exposure calculation dramatically.

Check every transformation, including the volatility forecast target and the exposure calculation.

**C. Benchmark equivalence**

This is an important conceptual issue.

If your strategy is 50% invested and the benchmark is continuously 100% invested, you are comparing different capital exposures.

That comparison is valid if the objective is outperforming fully invested buy-and-hold on actual portfolio returns.

But it does not establish that the strategy has negative alpha.

You need three benchmarks:

- Fully invested buy-and-hold.
- Cash plus the same asset exposure, with matching capital accounting.
- Beta-matched buy-and-hold.

The third is particularly important.

If the strategy has lower market beta, compare it with a benchmark having comparable market exposure.

Also verify adjusted equity prices, ETF distributions and bond coupon treatment. If your benchmark is total return but the strategy is price return, your comparison is invalid.

**D. Execution timing**

For daily OHLC strategies, this is non-negotiable.

If a signal uses today's close, it cannot execute at today's close unless you have a defensible mechanism for producing that signal before the closing execution price.

A conservative implementation:

- Calculate signal using today's completed bar.
- Apply the position on the next tradable bar.
- Calculate return using the actual execution convention.
- Charge turnover costs at that execution.

Repeat with next-open and next-close execution assumptions.

**E. Statistical calculation**

Your t_vs_hold calculation needs scrutiny.

You are calculating something like:

dt=Rstrategy,t−Rbenchmark,tt=dˉSE(dˉ)

But daily financial returns exhibit serial dependence and heteroskedasticity.

A naive paired t-test can substantially misstate uncertainty.

Use:

- Newey-West HAC standard errors.
- Moving-block bootstrap.
- Stationary bootstrap.

Also verify that missing observations are aligned rather than silently dropped differently between the strategy and benchmark.

### **One diagnostic I would insist on**

Build a single asset, single strategy, 20-day breakout example and manually reconstruct every transaction.

For each trade, produce:

| Date | Signal | Exposure | Execution | Gross return | Turnover | Cost | Net return |
| --- | --- | --- | --- | --- | --- | --- | --- |

Then independently reproduce the equity curve from that table.

If the independently reconstructed result differs from your engine, stop the research program until the discrepancy is explained.

## **3. Are your statistical gates appropriate?**

**Partially. Your Bonferroni gate is defensible, but your overall framework mixes several different statistical questions.**

### **A. Bonferroni over 140 variants**

Defensible baseline

Bonferroni is not inherently wrong.

It controls family-wise error even when tests are dependent, provided the individual p-values are valid and the testing family is correctly specified.

However, there are three issues.

**First: what exactly constitutes the testing family?**

You have 140 variants, but your actual research decisions may include:

- Seven asset classes.
- Multiple strategy families.
- Multiple parameter combinations.
- Exposure floors.
- Volatility targets.
- Multiple benchmarks.
- Multiple performance metrics.
- De


Content truncated at 15000 chars. Full content (16877 chars) saved to: C:\Users\zerou\.browseros\tool-output\s-63333265366436662d663430662d343139382d393965302d303762643836373166653738\32fc5d3e-c711-4609-b221-b5cb2b82e4e9\read.md
[Saved output: 32fc5d3e-c711-4609-b221-b5cb2b82e4e9. Use read_output with outputId and part; omit part to list parts.]
Tip: When you finish this task, close your task’s tab group.
