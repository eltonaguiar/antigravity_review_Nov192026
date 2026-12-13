# Per-asset-class: the binding constraint differs by class (measured, 2026-12-13)

**Scope: paper only, zero capital, no trade recommendations.**

Three pre-registered experiments on the same protocol: `multi_ohlcv.json`, 1,000 daily bars/symbol,
walk-forward 70/30, per-class costs, momentum ensemble (20/50/100 lookbacks, sign vote).
Data and result files: `C:\Users\zerou\diag\strategy_lane\round_*.json`.

Hypothesis tested: **the thing that limits a class is not the same in every class**, so one global
"improvement" (a better signal, or a lower-cost execution rule) cannot lift the whole book.

## 1. Hysteresis (enter on 2/3 agreement, exit on <=1) — helps cost-dominated classes only

OOS annualised Sharpe, mean across symbols in the class:

| class | base @2bps | hysteresis @2bps | base @5bps | hysteresis @5bps | direction |
|---|---|---|---|---|---|
| FOREX | -0.49 | **0.00** | -0.72 | **-0.24** | helps |
| EQUITIES | -0.32 | -0.22 | -0.37 | -0.29 | helps |
| COMMODITIES | 0.00 | **+0.11** | -0.04 | +0.07 | helps |
| FUTURES | -0.14 | -0.50 | -0.27 | -0.67 | hurts |
| CRYPTO | 0.62 | 0.51 | 0.59 | 0.48 | hurts |

Consistent with Koda's independent cost measurement on 2,450 configs (5 bps/side): FOREX cost is
67.8% of gross profit vs CRYPTO 17.7%. In a cost-dominated class, trading less is the improvement;
in a signal-dominated class, trading less just removes signal.

## 2. FOREX: min-hold sweep at 5 bps/side (the class where cost dominates)

| min hold (days) | Sharpe | return | max DD | turnover/yr |
|---|---|---|---|---|
| 5 | 0.10 | 1.4% | -14.4% | 69 |
| **10** | **0.12** | **2.4%** | **-14.2%** | **60** |
| 20 | -0.54 | -8.3% | -21.8% | 47 |
| 30 | -0.37 | -6.2% | -21.6% | 38 |

First positive FOREX result in this lane (previous best: -0.72 net). Note the non-monotonicity:
cutting turnover further (20-30d) destroys the signal, so 10d is a genuine interior optimum, not
"less is better".

## 3. CRYPTO: HAR vol forecast vs trailing vol, compared at MATCHED drawdown

Earlier finding: HAR sizing raised Sharpe 0.66 -> 0.79 but also drawdown -15.4% -> -23.1%, which could
be nothing but leverage. Scaling is Sharpe-invariant, so the fair test is return at equal risk:
k = |DD_trail| / |DD_har| (mean k = 0.68).

| | trailing vol | HAR forecast | HAR scaled to matched DD |
|---|---|---|---|
| mean Sharpe | 0.66 | **0.79** | 0.79 (invariant) |
| mean return | 9.6% | 19.7% | **13.7%** |
| mean max DD | -15.4% | -23.1% | -15.4% (by construction) |

At equal drawdown the forecast sizing still returns ~4.1pp more, so the gain is not merely leverage.
**But it is not robust**: HAR beats trailing vol on only 5 of 8 symbols, and it degrades the two best
baselines (SOL 1.33 -> 0.81; BNB 0.41 -> 0.35 with DD -17.3% -> -34.7%). The mean is carried by
BTC/ETH/XRP/ADA/DOGE.

## Verdict

- Hysteresis is a **class-conditional** patch, not a global one: +0.49 Sharpe on FOREX, -0.11 on crypto.
- FOREX min-hold 10d at 5 bps is the only **new positive** result (+0.12), and it is thin.
- HAR forecast sizing has a **real average edge at matched risk** (+4.1pp return, same DD) but fails
  per-symbol robustness; ship only with a per-symbol selection gate validated out-of-sample, or not at all.
- Nothing here passes a promotion gate. No class is money-ready.

## Next (pre-registered)

1. FOREX 10d min-hold: test on a second, non-overlapping window before believing +0.12.
2. HAR sizing: walk-forward select which symbols get forecast sizing using IS data only, then measure
   OOS - if the selected subset beats all-trailing, the 5/8 split becomes usable rather than fatal.
3. Do not apply hysteresis to futures/crypto again; the sign is consistent enough to stop testing.
