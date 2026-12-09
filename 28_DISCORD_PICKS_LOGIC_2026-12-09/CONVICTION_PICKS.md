# conviction-picks — logic preserved for review

**Workflow:** `.github/workflows/conviction-picks.yml`
**Schedule:** `52 * * * *` (hourly at :52) + manual dispatch
**Entry point:** `python -m cross_aggregation.conviction_picks`
**Timeout:** (workflow default) · **Concurrency:** `conviction-picks-discord`

## Selection gates (from `cross_aggregation/conviction_picks.py`)

A pick must pass **all** of these:

| Gate | Value | Meaning |
|---|---|---|
| `MIN_SYSTEM_WR` | 0.55 | source system rolling win rate ≥ 55% |
| `MIN_SYSTEM_TRADES` | 15 | system must have ≥ 15 closed trades |
| `MIN_STRATEGY_WR` | 0.50 | strategy win rate ≥ 50% |
| `MIN_STRATEGY_TRADES` | 10 | strategy must have ≥ 10 closed trades |
| `MIN_RISK_REWARD` | 2.0 | R:R ≥ 2.0 (asymmetric payoff) |
| `MIN_ENTRY_ROOM` | 0.50 | at least 50% of the TP distance still available |
| `MIN_CONSENSUS_SYSTEMS` | 2 | ≥ 2 systems must agree |
| `MIN_CONFIDENCE` | 0.60 | minimum raw confidence |
| `MAX_PICKS_PER_RUN` | 3 | concentration = conviction (quant audit 2026-04-07) |
| DSR gate | — | systems can be blocked by a DSR reason before selection |

It also imports `trading.institutional_overlay.BayesianEdgeScorer` and `fc_crypto_pro`,
so the selection is not just thresholding.

## Outputs

- `cross_aggregation/data/conviction_picks.json` — the picks of this run
- `cross_aggregation/data/conviction_sent.json` — dedup state (`_load_dedup` / `_mark_sent`)
- both are committed with `[skip ci]`
- Discord: `DISCORD_WEBHOOK_CONVICTION` with fallback `DISCORD_WEBHOOK_PROPICKS`

## Downstream consumer (why it cannot simply be deleted)

`audit_trail/dashboard_generator.py:4043` registers it as a JSON pick source:

```python
("conviction_picks", "cross_aggregation/data/conviction_picks.json", None),
```

parsed via the `"picks"` key at `:8928` and aggregated at `:9111-9140`; the generator is
invoked by `audit-dashboard.yml:669`. Currently `picks: []`, so no pick passes all nine gates.

**Peer-review correction:** the Discord half is already a no-op in CI. `conviction_sent.json`
does not exist on `main`, and `conviction_picks.py:515-520` returns before `_save_dedup` when
the webhook env is empty. So removing the two webhook env lines is a workflow-only change;
no Python edit is needed.

The removal should be: **drop the webhook env (and the `conviction_sent.json` commit entry),
keep the scanner, the JSON write and the `conviction_picks.json` commit.**

## Review questions

- Are WR/trade-count thresholds measured on the same population as the pick? (rolling vs all-time)
- `MAX_PICKS_PER_RUN = 3` is described as "concentration = conviction". Is 3/hour too many
  for an "ultra-selective" label, or is dedup limiting it in practice?
- What is the dedup lifetime in `conviction_sent.json` — does it permanently suppress a
  symbol/direction pair?
- Does the DSR gate block often enough to matter, and is its reason recorded when it does?
