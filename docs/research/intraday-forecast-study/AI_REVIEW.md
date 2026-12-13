# BrowserOS second opinion

2026-12-13: Duck.ai / GPT-6 Luna was given a short description of the public
null results and the reported, not independently replicated, volatility
result. It suggested (1) compare HAR sizing to constant exposure and simple
volatility sizing; (2) run the unmeasured crypto OHLCV horizons against
zero-return and historical-mean baselines; and (3) freeze forecasts, execution
assumptions, costs and the end date before a prospective paper run.

The model is not evidence that these work. Its suggestion to match *realized*
exposure must not be implemented using future information: freeze scaling
rules using training data or prior observations, report actual exposure
afterwards, and compare on identical available information. Its suggestion to
purge the entire feature lookback at every boundary can unnecessarily discard
valid past history; purge overlapping **labels** and apply any extra embargo
as specified in the experiment. No debate, new strategy win, net performance
or forward test resulted from this single opinion.
