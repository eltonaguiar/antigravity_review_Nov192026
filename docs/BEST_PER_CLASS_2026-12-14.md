# Best we have per asset class — as of 2026-12-14

state compiled 2026-12-14 09:28:36 EST · paper only, zero capital, no trade recommendations
Two different rulers are shown and they must not be mixed:
- **Strategy ruler**: our own walk-forward sweeps (next-open fills, per-side cost, OOS = 2025-07-01 onward).
- **Ledger ruler**: the live `intrabar_truth_by_class.json` baseline converted to NET of cost (see round 5).

| class | best strategy result (OOS) | source | ledger PF gross -> **net** | verdict |
|---|---|---|---|---|
| CRYPTO | sign-ensemble 20/50/100 + 15% vol target: Sharpe **0.816** (1000-bar) / **0.900** (Yahoo 5y) @10bps/side | round 3/4 | 1.028 -> **0.883** | champion stands; 20/50 drop DSR 0.788 = NOT_PROVEN |
| EQUITY | KELT long-only: PF **1.343**, n=37, mean +1.20% @10bps | round 4 | 1.146 -> **1.052** | only challenger above 1.2 with CI clean-ish; n<100 |
| ETF | KELT long-only: PF **2.503**, n=28, mean +1.67% | round 4 | 0.080 -> **0.073** | small-n artefact risk; ledger fails badly |
| FUTURES | none of our challengers (KELT 0.632) | round 2/4 | 1.333 -> **1.250** (n=103) | the only solid net-positive ledger, but n<150 |
| COMMODITY | DONCH20: PF 1.322, n=16 (CI [-5.34, 9.82]) | round 2 | 1.066 -> 0.988 | nothing usable; hysteresis fails both halves |
| FOREX | nothing positive; best MA50/200 0.714, n=14 | round 2/4 | 0.627 -> 0.538 | execution-bound (breakeven ~7.5 bps/side) |

Class PBO from stratcons c40 (probability of backtest overfitting, <0.5 is the bar): COMMODITY 0.324, FOREX 0.362,
CRYPTO 0.443, ETF 0.456, EQUITY 0.500 — i.e. every class is at or near the overfitting line, which is why no class
has converted a good-looking number into a promotion.

What would change the picture: for CRYPTO a third dataset confirming the 20/50 ordering with a CI excluding zero;
for EQUITY and FUTURES more resolved trades (n>=150); for ETF/FOREX/COMMODITY a rule that survives disjoint halves
at realistic cost. Until then: **0 of 6 classes has a promotable strategy.**
