# Hardening spec — from audit findings to a passable review
Generated 2026-12-06 · scope: antigravity_review_Nov192026 + fte_repo + diag/edge · PAPER ONLY, no capital, not advice.

## 0. What is actually proven today (not asserted — file-cited)

| Claim | Evidence file | Value |
|---|---|---|
| Audit verdict | `README.md` | PROVEN **0**, CANDIDATE **1** (`luxalgo_confluence SHORT`, discovery, cannot promote), KILL 10, WEAK 34, INSUFFICIENT_N 126 |
| Coverage | `README.md` | 3,500 of 16,330 closed picks scored = **21.4%** |
| Full-gate failures | `fte_repo/README.md` | **0/23** hypotheses survived clean OOS + effective-N + capital + execution; all 9 classes `sizing_allowed: false` |
| Forward tests | `docs/forward_progress.json` | 7 filed, **0 closed**; KYT-05 open 170 days, 0 trades |
| Contest evidence | `CONTEST/ROUND_01_2026-11-23/RESULTS.md` | 48 picks / 12 entrants: **15 inside bracket, 26 outside, 7 NAV**; no fill occurred |
| Backtest ledger | `docs/all_trades.json` | 79,440 trades, 1981–2026 — backtest, never shadow-traded |
| Deflated Sharpe, honest N | `diag/edge/review_out/` (parent compute) | N=487 → **1 of 28** survives DSR ≥ 0.95; power for true SR 0.5 at n=100–300 ≈ **0.000** |
| Top-5 drawdown | `diag/edge/review_out/top5_recompute.json` | fractional-capital CAGR 83–166%/yr at **maxDD 62–93%**; leader win rate 43.7% with negative median trade |
| Vol data defect | `diag/edge/data/IDX_FVX.csv` | not a VIX level series (0.19–5.23) — invalid for regime conditioning |

Two facts that follow and must be stated in any review answer:
1. "Live picks" cannot be scored yet: the chain emitted → displayed → gated → authorised → filled → resolved has **0 authorised and 0 filled** today.
2. The 21.4% coverage means any headline expectancy is conditional on missingness being MCAR, which nobody has tested. Report a sensitivity band, never a point estimate.

## 1. Why the current numbers cannot pass a serious review

- **No chain of custody.** Displayed picks are merged from several sources with per-class filter strengths; phase-one gates "shadow" (tag) rather than reject. A pick on a dashboard is not an eligible trade.
- **Resolver defect.** `EXPIRED → WON` mislabeling inflates surfaced win rates (raw 33% vs 78–88% on banners). Every downstream number inherits it.
- **Coverage bias.** 78.6% unscored is not ignorable. Without an MCAR test (symbol/class/time distribution of scored vs unscored) the estimate has no defensible interval.
- **No forward ledger.** Without one, `PROVEN` can never be minted, so the top of the ladder is unreachable by construction — a design gap, not bad luck.
- **Gate has no power.** At an honest trial count, DSR 0.95 rejects a true annual Sharpe of 0.5 with probability ≈1. The gate is measuring "did you get lucky on a million variants", not edge.
- **Returns are beta in disguise.** Top crypto candidates earn 17.9%/trade in SPY uptrends and 0.2% in downtrend-stress.

## 2. Hard gates to implement (P0–P7), each with an acceptance test

**P0 — One ledger of record.** Append-only JSONL, one event per row (`signal`, `decision`, `order`, `fill`, `exit`, `resolve`), each row carrying `prev_hash` (BLAKE2b of the previous row) so tampering is detectable. Deterministic build: the dashboard is rendered only from this file.
*Accept: rebuild reproduces every published number bit-for-bit; emitted = displayed = gated + rejected; wins+losses+breakeven+unresolved = total, with zero exceptions.*

**P1 — Point-in-time data and survivorship.** Frozen universe snapshots per decision date, delisted symbols included, corporate actions applied as-of. Quarantine zero-PnL and ghost rows instead of scoring them.
*Accept: universe file hash per date; zero rows where a feature timestamp postdates the decision timestamp; scored-row coverage ≥95% or the strategy is marked INSUFFICIENT_N, never scored.*

**P2 — Execution simulator with an intrabar rule fixed in advance.** Signal on closed bar, fill at next open with gap adjustment; if stop and target are both touched inside one bar, apply the conservative rule (stop first) unless higher-frequency data proves otherwise; slippage = spread/2 + impact (participation of ADV), fees per venue, funding/borrow for shorts and perps.
*Accept: replay 100 known paper fills within ±1 tick; a synthetic both-barriers-touched test asserts the stop-first branch; cost stress at 1.5× and 2× reported for every survivor.*

**P3 — Statistics that match the search.** HAC (Newey–West) t-stats, stationary block-bootstrap CI on expectancy, DSR with the honest trial count (every variant logged, effective-N correction for correlated trials), PBO from CPCV.
*Accept: a published power curve computed on the actual sample; the gate threshold is declared from that curve, not copied. No strategy passes on pooled numbers alone.*

**P4 — Walk-forward and regime conditioning.** Anchored/rolling folds with purge; report per-fold Sharpe, fraction of folds positive, and the sign of the final fold. Regime states defined ex ante (trend × realised-vol), performance reported per state with n and CI.
*Accept: ≥4/5 folds positive AND last fold >0 AND positive in ≥2 regime states with n≥30. This alone retires most of the current top 6.*

**P5 — Portfolio risk, not pick risk.** Volatility-targeted sizing, per-trade risk budget, correlation/cluster caps, gross/net exposure limits, daily/weekly loss limits, drawdown kill-switch, capacity ceiling by ADV, ES95/ES99 and time-under-water.
*Accept: a portfolio simulator that reports vol-targeted CAGR/Sharpe/DD for the whole book, not the sum of independent per-trade returns; a concentration report proving no single asset/factor dominates.*

**P6 — Forward paper protocol.** Pre-registration file with a hash before the first bar; prospective only, no backfilled picks; a sample-size target derived from the power curve (100 closed is a floor, not proof); divergence band between forward and OOS.
*Accept: forward vs OOS |ΔSharpe| inside the pre-declared band, or the strategy is marked DEGRADED and retired.*

**P7 — Governance that fails closed.** Approved-strategy registry (name + version + hash). The scanner reads the registry and refuses anything unapproved, stale, or in breach; promotion is automated off the gate outputs.
*Accept: a test run with an unapproved strategy exits non-zero and emits nothing; a breached strategy is auto-retired within one cycle.*

## 3. Metrics and methodologies currently overlooked (with formulas)

1. **Deflated Sharpe with honest N** — DSR = Φ( ((SR−SR0)·√(n−1)) / √(1 − γ3·SR + ((γ4−1)/4)·SR²) ), SR0 = sd(SR)·[(1−γ)Φ⁻¹(1−1/N) + γΦ⁻¹(1−1/(Ne))].
2. **PBO / CPCV** — probability the selected config underperforms the median out-of-sample; requires stratified fold combinations, not one split.
3. **HAC / Newey–West t-stat** — daily strategy returns are autocorrelated; naive t overstates significance by 20–40% on trend rules.
4. **Block bootstrap CI on expectancy** — blocks ≥ holding period so serial dependence survives resampling.
5. **Effective sample size** — n_eff ≈ n / mean concurrent positions; a 12-leg book with 300 trades has ~25 independent bets.
6. **Expectancy in R-multiples and payoff ratio** — average win / average loss, profit factor, expectancy per unit risk; win rate alone is meaningless.
7. **Max drawdown, time under water, recovery factor, Ulcer index** — the top candidates fail here (62–93% DD) even when CAGR looks spectacular.
8. **Tail risk** — ES95/ES99, skew, kurtosis, and share of total P&L from the best 5 trades (our leaders are right-tail dependent).
9. **Beta/alpha and information ratio vs a matched benchmark** — plus up/down capture; raw "beats buy-and-hold" is the wrong hurdle for timing books.
10. **Regime-conditional performance** — trend × vol states defined ex ante; a strategy that only works in one state is a beta proxy.
11. **Cost sensitivity and break-even cost** — the cost level at which edge disappears; must exceed 2× the modelled cost.
12. **Capacity / market impact** — participation of ADV, days-to-liquidate, and the size at which the edge dies.
13. **Concentration and effective number of bets** — cluster by asset, factor, and signal family; duplicate signals are one bet.
14. **Data coverage and reconciliation ratios** — emitted/displayed/gated/filled/resolved counts with an explicit `unresolved` state; never convert missing to zero or win.
15. **Live-vs-backtest divergence band** — pre-declared tolerance on Sharpe/expectancy, tested per strategy version.

## 4. What the next reviewer will demand, mapped

| Reviewer requirement | Our answer |
|---|---|
| Immutable ledger | P0 hash-chained JSONL + deterministic rebuild |
| Point-in-time data, delisted names | P1 universe snapshots + corporate actions |
| Precise execution simulator | P2 next-open, stop-first intrabar rule, costs, capacity |
| Untouched evaluation | P4 frozen folds + P6 pre-registered forward |
| Experiment accounting | P3 trial registry, effective N, DSR/PBO |
| Risk and benchmark reporting | P5 portfolio simulator + metric list in §3 |
| Predeclared pass/fail, fail-closed | P7 registry + auto-retire + refusal test |

## 5. Ten-day order of work

- D1–2: P0 ledger + reconciliation test; freeze the universe.
- D3–4: fix the `EXPIRED → WON` resolver; backfill; coverage/MCAR report.
- D5–6: P2 execution simulator; replay 100 fills; 2× cost table.
- D7–8: P3 statistics + power curve; re-score every candidate under the new gate.
- D9: P4 walk-forward + regime tables.
- D10: P6 pre-registration for the survivors + P7 fail-closed scanner test.

Nothing in this document requires loosening an existing gate. The gates stay; the evidence gets strong enough to be judged by them.


## 6. Reviewer feedback round 3 — merged, with measurements

Each claim was tested against the files rather than accepted or dismissed. Three were modified, one rejected as stated, one accepted outright.

| Reviewer claim | What our data shows | Decision |
|---|---|---|
| "Many trade rows ended with zero PnL" | In `docs/all_trades.json`: **2 of 79,440** rows have net_pct == 0 (0.003%). The "69% zero-PnL / 22,947 ghost rows" figure belongs to the **production picks database** (README), a different population. Do not merge them. | MODIFIED — correct concern, wrong dataset |
| "Zero PnL means pipeline breakdown" | The real telemetry defect here is **1,752 undated rows (2.2%)**: `entry_ts`/`exit_ts` are null. All 53 `R13_meme_rev` rows are in that set, as are 803 of `R6_crypto_rp_mom_top3`. An undated trade cannot be overlap-checked, walk-forwarded, or regime-conditioned. | ACCEPTED, sharpened to "undated" not "zero" |
| "Require ≥200 non-overlapping trades" | Non-overlapping counts (greedy by exit): CRYPTO_BB_BREAKOUT 129, R3-MIMO 94, HERMES-N02 211, KYT-02 163, KYT-01 169. The rule as written would retire 4 of the 5 current leaders immediately. | ACCEPTED as a gate, with the impact stated |
| "CPCV with a mandatory embargo" | Correct, and our 21-day purge is only right for daily holds. Embargo must equal **max holding period across the family** (10–20 bars here), not a generic 21 days. | ACCEPTED, parameterised |
| "CUSUM regime filter + max-drawdown circuit breaker" | Nothing implements either. CUSUM on daily strategy P&L (h = 4–5σ, k = 0.5σ) and a breaker at **min(15%, 0.5 × backtest maxDD)** are both cheap and testable. | ACCEPTED |
| "Point-in-time data, exclude delisted" | `data/` holds current symbols only and no delisted names; survivorship is unquantified. | ACCEPTED (already P1) |
| "Immutable ledgers, OVERFIT_DISQUALIFIED on any change" | Not implemented. Registration hash exists in `preregistrations.json` but nothing invalidates a run whose parameters changed after filing. | ACCEPTED (P7 + new flag) |

### Gates added by this round

- **G9 — no undated trades.** `entry_ts` and `exit_ts` are mandatory; a row without them is quarantined, never scored. (Currently fails: 1,752 rows.)
- **G10 — OVERFIT_DISQUALIFIED.** A strategy whose parameters, universe, or entry/exit rule differ from its registered hash is disqualified automatically; the run is kept for the record and excluded from ranking.
- **G11 — CUSUM + drawdown breaker.** CUSUM(h=4σ) on daily strategy returns trips a regime-exit; a drawdown breaker at min(15%, 0.5 × backtest maxDD) halts the strategy and requires re-registration to resume.
- **G12 — non-overlap floor.** At least 200 non-overlapping trades before a strategy may be called a candidate. With current data this admits HERMES-N02 (211) and retires the other four leaders.

### Consequence for the "single survivor"

`R13_meme_rev` — the only row that passed DSR in one of my estimates — has **53 undated trades**. Under G9 it is quarantined before any statistic is computed. That settles the disagreement recorded in `diag/edge/review_out/INDEX.md`: zero credible survivors, and now for a structural reason rather than an estimator argument.
