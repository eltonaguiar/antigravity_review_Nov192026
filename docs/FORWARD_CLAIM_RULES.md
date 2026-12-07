# Forward-test claim language and kill rules

## What may be claimed today

    pre-registered tests            7   (all realized_n = 0)
    open paper legs                13   (not closed observations)
    closed forward observations     0

Therefore the strongest defensible claim is **"forward monitored"** / **"paper-tested"**. The phrase
**"forward validated"** is not supported: validation needs independent, closed observations that clear a
pre-declared sample minimum and performance criterion. An open leg is not an observation; a test with
`realized_n = 0` is a clock, not a result. Any page still saying "forward validated" is wrong and should
read "forward monitored (paper)".

## Named kill rules (declared before the window, not after)

| rule | trigger | consequence |
|---|---|---|
| **Data-integrity kill** | missing, stale or inconsistent market/order data | run invalidated, evaluation paused until the feed is repaired |
| **Execution kill** | realised slippage, spread, fees or rejected orders breach the pre-set cost budget | stop; the strategy is not executable at this size |
| **Risk-limit kill** | drawdown, exposure or loss breaches a hard cap | stop trading pending review |
| **Thesis/implementation kill** | material code, parameter or rule change | the forward clock resets; a new pre-registration is required and counts as a new trial |
| **Evidence kill** | at the fixed horizon, the sample minimum or the pre-declared criterion is unmet | remain research-only; no post-hoc extension, no relabelling |

Rules are frozen with the test. Extending a horizon after seeing the result is the failure mode these
rules exist to prevent, and it is equivalent to adding trials.
