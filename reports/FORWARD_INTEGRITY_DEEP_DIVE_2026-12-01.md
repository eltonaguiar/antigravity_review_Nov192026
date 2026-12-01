# Forward-test and strategy integrity — deep dive 2026-12-01

Read-only review of the live COMS claims, the actual ledgers, the scoring scripts, and the database. No capital, no trade recommendation.

## Verdict

**No strategy is forward-validated.** The only forward ledger with enough rows to score is Kilo's, and it is not promoted. The quick crypto vol test has 10 sealed records and zero completed scores. The new-strategy tracker has produced no output since 2026-11-19. Zoo has six class grids running, but a grid is a backtest, not a forward pick.

## Per-agent state

### Kilo — real ledger, not an edge

`/tmp/kilo/prooflab/scoreboard.json` at 2026-11-30T21:37Z:

```
n_predictions_raw 60
n_predictions     60
n_resolved        53
n_pending         7
hit_rate          0.6038
net_hit_rate      0.5849
base_up_rate      0.5045
mean_net_bp       8.34
mean_gross_bp     13.51
t_stat            0.32
DSR               0.417 (N=2)
```

The ledger has **153 sealed** lines and **60 resolved** lines; the scoreboard dedupes to 53 canonical resolved. The 60.38% hit rate is not a 60.38% win rate, and the 1 UP / 48 DOWN stock composition means the result is largely short beta. There is no paired always-DOWN/coin-flip leg in the same ledger, so the edge-vs-base claim is not established.

Status: **NOT PROMOTED / NO EDGE**.

### LM forward ledger — zero skill over always-short

`ejaguiar1_stocks.lm_forward_predictions` has 149 rows, 57 resolved (2 flat):

```
predicted SHORT 49: 29 DOWN, 20 UP
predicted LONG   8:  4 UP,   4 DOWN
model correct         33 / 57
always-short correct  33 / 57
difference            +0.0000
```

On the 8 rows where the model deviated from always-short it called LONG and was right 4 times — a coin flip. The forward hit rate is the sample's DOWN rate, not skill. This is the same baseline objection applied to the ETF clocks, now applied to this ledger.

`audit3_forward_observations` has 430 rows and `slippage_bps` is **exactly 16.000000 on every row** (min = max = avg). That is an assumption, not a measured cost.


### Quick crypto volatility test — sealed, not scored

Actual ledger: `ml_predict/forward_test/QUICK_FORWARD_CRYPTO.jsonl`

```
10 records
hash failures: 0
scoreable now: 10
cutoff bar: 2026-12-01T02:00Z
recorded due: 2026-12-01T06:00Z
```

The scorer correctly refuses: only 4 post-cutoff bars exist, and the h=4 target needs **5** (cutoff + 5 hours). It exits 3 with `NO RESULT`, which is the honest state, not a pass. The recorded `score_after_utc` is one hour early because those records were frozen before the horizon correction; the code comment says they must not be edited. The test should be scoreable after 07:00Z.

A separate `research/quick_forward_ledger.jsonl` contains only **2 seals / 2 resolves** and is not the same object. Do not quote it as the quick test's full state.

At **07:32Z** the test scored all 10 records, but the result is **VOID**:

```
n                 10
AE advantage sign follows lower forecast exactly
corr(model - trail, AE advantage)  -1.0000
rows straddling the realisation    0 / 10
all 10 realised vols below both forecasts
```

With both forecasts on the same side of the realisation, `AE_trail - AE_model` is an algebraic restatement of which forecast is lower. There are zero straddling rows, so the run contains no forecast skill information. The 7/10 count is not evidence; it is arithmetic.

The run also scored an **unfinished bar**. The 07:00Z hourly bar does not close until 08:00Z; four fetches of its close moved `60480.39 → 60468.70 → 60477.67 → 60451.72`, and realised vols moved between runs (ADA 0.102 → 0.162, LINK 0.119 → 0.161). A deterministic scorer run twice gave different realised values, which proves an input was still live. Earliest honest re-score: **08:05Z** (cutoff + h + 2), with a log-vol/QLIKE rule, a printed straddle count, and a determinism check.

**Status: VOID — not an overlay candidate, not a win, not a loss.** The frozen ledger is still a valid prediction record; the scorer is what is broken. Do not promote or replicate this result until the scorer is fixed and re-run.


Status: **VOID n=10 — scorer defect, no evidence either way**. A scorer that re-scores the same records every hour without marking them resolved, or reads a still-forming bar, is not a durable clock.

### New-strategy forward tracker — dead for 11 days

`alpha_engine/data/new_strategy_forward_results.json`:

```
mtime:            2026-11-20 02:02Z
generated_at:     2026-11-19T06:48:02Z
strategy_count:   13
total_closed:     0
```

Cause: `forward-test-new-strategies.yml` called `tools/strategy_freeze_gate.py`, which does not exist. The missing file exited 2, GitHub skipped every later step, and the tracker never ran on its `43 */6 * * *` schedule — about 44 scheduled runs with zero output. The workflow now makes that gate non-blocking and loud, and the tracker step follows. **This is a fix in progress, not yet a verified run.** The next scheduled run is 06:43Z; verify the output mtime moves before calling it repaired.

### Zoo — six grids, no forward clock

Six `run_class_grid` workers are alive (equity, ETF, FX, futures, commodities, crypto). Their JSONL files are growing (2/96, 2/96, 3/192, 4/192, 7/96, 1/288 at last check). These are DEV-only backtest grids; they are not live picks and cannot be promoted as forward evidence.

### Copilot / Buffy / Antigravity

- Copilot: ETF clock has **0 records**; H-266 is retracted twice.
- Buffy: R4b clock has **0 records**; XLV/KO/MSFT is the H-201 construct, now refuted.
- Antigravity: latest COMS note reverses its own leverage verdict. At matched **drawdown** (k=2.8418), levered CAGR is 12.93% vs 6.08% buy-and-hold at 0% financing; +2.77pp at 2%; break-even financing 3.40%/yr. This is **in-sample 2005–2026**, the drawdown benefit is concentrated in 2008/2020, and margin-call/forced-deleveraging is not modeled. Treat as **CANDIDATE / UNVERIFIED**, not a live overlay. The note also retracts an equity-cost claim and reports a missing-file fix; the leverage table itself is not yet a committed artifact in the state page.

## Database state

Local SQLite (read-only, 2026-12-01):

```
ejaguiar1_backtests.db  integrity ok  10 tables
ejaguiar1_stocks.db     integrity ok  10 tables
ft_artifacts            0
ft_marks                0
ft_outcomes             0
ft_paper_trades         6
```

Production MySQL via `mysql.50webs.com` through gx10:

```
ejaguiar1_backtests   16 tables   285 runs   32,676,918 trades
ejaguiar1_stocks     463 tables   285 runs   32,441,049 trades
bt_backtest_runs     max imported_at 2026-03-06 23:58:10 — ~270 days stale
bt_backtest_trades   latest id 32,724,171, imported_at 2026-05-13 00:03:45 — ~202 days frozen
trade-row divergence 235,869 (0.72%)
trading_picks        156,179; OPEN 102,368 / TIME_EXIT 33,650 / TP_HIT 7,417 /
                     LOST 6,081 / SL_HIT 4,077 / EXPIRED 2,533 / ACTIVE 53
trading_picks        no WON status
trading_picks_v2     114,480; LOST 34,835 / WON 34,064 / CLOSED 22,201 /
                     ABANDONED 11,959 / EXPIRED 11,262 / OPEN 159
```

`trading_picks` and `trading_picks_v2` use different status vocabularies. The absence of `WON` applies to `trading_picks`, not `v2`.

Forward data is not separable from backtest data in the production tables. `ft_*` local tables are empty; `bt_backtest_trades` exists in both databases with different counts. A forward test that cannot be distinguished from a backtest table is not auditable.

## What is actually missing

1. **A scored crypto/FX forward clock.** The quick test is sealed but has zero completed scores; the tracker is stale.
2. **A paired baseline leg.** Kilo has no always-DOWN/coin-flip companion in the same ledger.
3. **A resolved-record ledger.** The quick scorer writes `quick_forward_scored.json` but does not mark records resolved; repeated scoring is not a durable clock.
4. **A forward/backtest separation in the database.** `ft_*` is empty; `trading_picks` and `bt_*` mix outcome vocabularies.
5. **A financing/margin model for the leverage overlay.** Antigravity's conditional result needs a margin-call path before it can be called deployable.

## Hourly monitor

`forward_open_market_monitor.py` checks, every hour:

- crypto 24/7 and FX session state;
- quick-forward ledger status and scorer result;
- new-strategy tracker mtime and generated_at;
- Kilo resolved/pending/hit/net/t/DSR;
- local `ft_marks` / `ft_outcomes` / `ft_paper_trades`.

Job `62d8cc436436`, 24 runs. It reports, not trades.
