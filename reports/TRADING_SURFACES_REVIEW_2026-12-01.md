# Trading surfaces review — 2026-12-01

Live review of `/audit`, `/audit2`, `/audit3`, `/audit/hyrotrader`, and the Investment Hub links. 404s were rechecked directly with `curl`; other figures are from the rendered pages and their audit ledgers.

## Verdict

**No strategy on these surfaces clears the strong-strategy bar.** The bar used here: pre-registered, OOS or forward, net of measured costs, benchmark-relative, deflation-adjusted, reproducible. The audit3 kill tribunal reports **0 of 66 cells** surviving every gate (0 PROVEN_T2, 0 CANDIDATE, 6 KILL, 60 WEAK). All DSR values are far below 0.95.

## Strongest claims, still not money-ready

| Candidate | Surface | Evidence | Why it fails |
|---|---|---|---|
| `luxalgo_confluence` SHORT | `/audit2` | n=476, +0.67%/trade, CI [+0.35,+0.96], DSR 0.977 | **POST_HOC**, not pre-registered; no independent source; no forward rows; fails audit3 confirmation family |
| 4h VWAP mean-reversion | `/audit2` | OOS n=516, Sharpe 3.102, DSR 21.4, PBO 0.18 | A 1-bar execution lag drops PF to 0.957 and PBO to 0.84-0.97; no qualifying forward |
| Bollinger mean-reversion | `/audit2` | OOS n=38, WR 52.6%, PF 1.673, Sharpe 1.376 | n<100; 5 forward rows, 0% benchmark coverage |
| CRYPTO position-hold | `/audit2` | +2.006%/pick [+0.969,+3.077], n=145, q=0.001 vs hold | Zero forward rows; needs fresh pre-registration |
| `cot_positioning + CT=F` | `/audit` | Previously DSR=1.0 | **Falsified** 2026-05-13: 6.33x over-emission (38 raw signals from 6 unique CFTC weeks) |
| HyroTrader $5K challenge | `/audit/hyrotrader` | Phase 1 equity 4929.34 USDT, PnL -70.66 | Prop-firm **vehicle**, not a strategy; empty journal vs non-zero snapshot |

## Surface status

```
/audit                 200  coverage bias: ~21% of closed picks on selection path
/audit2                200  JS-only; 9,130 of 15,301 scored (59.7%)
/audit3                200  JS-only; 9,223 of 15,392 scored; 0/66 survive
/audit/hyrotrader      200  vehicle; no n/WR/PF/DSR diagnostics
```

## Broken links

Nine `/findstocks/portfolio2/*` links under Investment Hub return **404**:

```
dashboard.html      picks.html        horizon-picks.html
dividends.html      stats/index.html  stock-intel.html
daytrader-sim.html  penny-stocks.html smart-learning.html
```

Spot-checked live: `dashboard.html`, `picks.html`, and `consolidated.html` all return 404. `all-dashboards.html` still references the removed portfolio2 tree.

## External ML surfaces

- **Mercury 2**: DSR FAIL, test Sharpe -0.027; 27.3% WR / -30.49% on 44 closed trades.
- **Alpha Engine**: 0 active picks, 0 closed, 0% WR; beta/empty.
- **Trading Systems Hub**: “CODE RED — API Health Issues Detected”; tiles render `--`.
- **KIMI Rise of the Claw**: competition/leaderboard vehicle, no money-ready claim.
- **Cross-System Monitor / ML Battleground**: forward-test/incubator vehicles; no net-cost/benchmark/DSR proof surfaced.

## Coverage warning

`/audit` and `/audit3` drop large cohorts before scoring (auto-expired, integrity-excluded, expired-zero-pnl, missing closed_at). Headline win rates are not representative of the full book. The audit3 0/66 result is the strongest available negative, not proof that the excluded cohorts contain winners.

## Required before any promotion

- pre-registration before the next observation;
- n>=100 forward rows with benchmark coverage >=90%;
- net CI-LB > 0 at 2x measured slippage;
- IR >= 0.5 vs the matched benchmark;
- split-half stability;
- a real tradability check for the symbol universe, including stablecoin exclusion and dead-feed rejection.

No trades were placed. This is research review, not investment advice.
