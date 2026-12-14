# Round 6 — five class reviewers, one claimed PASS, and the recompute that rejected it

date: 2026-12-14 09:52:56 EST · paper only, zero capital
dispatch: deleg_d74d60fa (5 workers: CRYPTO, EQUITY, ETF, FOREX, COMMODITY+FUTURES).

## 1. CRYPTO — C1 "PASS" is an artifact of the wrong comparison
The worker wrote `PASS` for C1 (inverse-vol / signal-side scaling) and returned an **empty table**. Its JSON
compares `base_sr 0.3629` (20/50/100) against `champ_sr 1.5771`, and the `champ` in that file is the **20/50
lookback** — i.e. it re-ran the already-rejected lookback drop and called it C1. Its diagnostics are also
unnormalised: `max_dd ≈ 7.06e8` and `mean_weight ≈ 13` are not drawdown fractions or weights. So the PASS is
unsupported.
Recomputed C1 properly (per-symbol weight ∝ sign/sigma normalised to 1x gross, then portfolio 15% vol target from
lagged portfolio vol; same 10 bps/side, 70/30 split):

| dataset | base OOS SR | C1 OOS SR | halves base | halves C1 | mean-diff CI | symbols better |
|---|---|---|---|---|---|---|
| ds1 1000-bar | 0.816 | 0.841 (+0.025) | 0.674 / 1.977 | 0.972 / 1.606 | [-0.0988%, +0.0382%] | **0/8** |
| ds2 Yahoo 5y | 0.900 | 1.000 (+0.100) | 1.889 / 0.970 | 1.766 / 0.963 | [-0.0896%, +0.0183%] | **3/8** |

Zero-cost check: base 0.958 -> C1 0.983 (ds1), 1.021 -> 1.132 (ds2) — same direction, still small. **Verdict
NOT_PROVEN**: CI includes zero both times, halves do not both improve, and it is not a cost artifact either way.
C2 (cap + 30-day min hold) the worker marked NOT_PROVEN and my earlier 2x cap result already covers it.

## 2. EQUITY — worker harness disagrees with ours, no promotion either way
Its base run is n_OOS=121, PF=2.30, mean 2.34% — our verified KELT long-only on the same yf/*.json data is n=37,
PF 1.343, mean 1.20%. Different trade generation, so its E1/E2/E3 numbers cannot be accepted as improvements:
E1 regime filter (close>SMA200) n=95 (below gate), E2 2x cap PF unchanged, E3 20 bps degrades PF 2.30 -> 2.12.
Read only for direction: a regime filter costs sample, a weight cap changes nothing on PF, and the edge is
cost-sensitive. All are NOT_PROVEN on the pre-registered rule; the verified EQUITY champion stays KELT long-only.

## 3. ETF — cross-sectional rank shows a second-half failure
T1 (daily rank of 5 ETFs by 20-bar return, hold top 2, monthly rebalance): PF 2.26, mean net +0.516%, n=21 trades,
halves **+0.0141 / -0.0029** and CI [-0.0034, +0.0177] -> NOT_PROVEN, fails both-halves and CI.
T2 (KELT long-only gated on SPY > 200SMA): PF 1.02, n=272, halves +0.0023 / -0.0020, CI [-0.0042, +0.0052] -> null.
The ETF best remains KELT long-only PF 2.503 on 28 trades, which is below the n gate by itself.

## 4. FOREX — not a cost story, simply no edge in these rules
F1 (60-bar breakout, 20-bar min hold, 60-bar time stop, 4 bps/side): n=126, PF 0.477, mean -0.515%, both halves
negative, CI [-0.832, -0.221]. The cost ladder is the important part: **PF at 0 bps is still 0.536** and the mean is
negative at every step from 0 to 8 bps. F2 (top-2 weekly RS) n=55, PF 0.472 — fails n gate. So the earlier
"execution-bound (~7.5 bps breakeven)" framing is too generous for this rule: it loses before costs. FOREX stays
no-strategy.

## 5. COMMODITY + FUTURES — nothing beats the ledger
K1 commodities (50-bar TSMOM, 10-bar min hold, 8 bps/side): all four symbols fail, PF far below the 0.988 net
baseline. K2 futures KELT on ES/NQ: n=13 and n=14, NQ=F PF 2.01 but CI includes zero and n<100; both NOT_PROVEN on
sample size. FUTURES net PF 1.250 (n=103) remains the best verified number in that class.

## 6. Standings after round 6
- Promotions: **none**. 0 of 6 classes has a strategy that clears the four gates.
- CRYPTO champion unchanged (Sharpe 0.816 / 0.900); C1 inverse-vol scaling NOT_PROVEN.
- EQUITY KELT long-only is still the only >1.2 PF rule with a clean-ish CI, on 37 trades.
- FUTURES ledger net PF 1.250 remains the single most solid verified figure, on n=103 (under the n>=150 bar).
- FOREX: F1 proves the rule loses at zero cost, so no cost assumption will rescue it.
- What would move the needle next: more resolved trades in EQUITY/FUTURES (n>=150), and a rule for ETF/FOREX/
  COMMODITY that is positive in both halves before costs.
