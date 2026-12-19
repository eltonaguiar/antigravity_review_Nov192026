# Trading Edge Tracker — Research Audit 2026-12-19

Source: `Trading Edge Tracker — 2026-12-14 (3).xlsx`, OVERALL tab (workbook dated 2026-12-14; the "Q2 2027 / Q3 2027" header is a rolling-checkpoint label, not a future result).
Auditor: subq-savant (Hermes) · 2026-12-19 · paper only, no orders, no capital.

## 1) Edge Summary by Class

No class has demonstrated statistical edge. The DSR field is uniformly ROBUST_NO_CLASS_PROVEN and every class's OOS profit factor is below 1.

- One-config 60/40 purge split OOS PF: CRYPTO 0.710 (n=2,979), EQUITY 0.597 (274), ETF 0.819 (155), FOREX 0.310 (56), BOND 0.628 (12). Uniform IS->OOS degradation; EQUITY loses 51% of PF.
- OOS trade Sharpe (KODA one-config split, 9,882 rows): CRYPTO -0.181 [-0.222,-0.144], EQUITY -0.170, ETF -0.105 [-0.229,+0.011], FOREX -0.314, COMMODITY not estimable.
- DSR: CRYPTO round8 0.0; EQUITY round10 0.7026 -> full-grid 0.1811; COMMODITY 0.2094 -> 0.0001; ETF round9 0.0102 / audit3 0.0013.
- Confirmed kill: FOREX (PF 0.536 at zero cost, 712 rows), BOND (audit3 PF 0.58 n=37; intrabar PF 0.293, WR 7%, split-half unstable).
- Insufficient data: PENNY_STOCK (PF 0.178, n=4), MEME (no audit3 bucket, label mismatch), MUTUAL_FUND (n/a; H-MF-01 not proven).

## 2) Candidate Strategy Assessment

- **MA50/200 long-short (CRYPTO)** - OOS PF 1.353, n=149, CI crosses 0, full-grid DSR 0.0. n just clears 100 and the mean per-trade return is indistinguishable from zero. Formal kill unless a new pre-registered hypothesis; no more tuning.
- **KELT OOS (EQUITY)** - PF 1.343, n=37, round10 DSR 0.7026 -> full-grid 0.1811. n is 3x below the bar. Watch row only; not a kill target, not investable.
- **KELT OOS (ETF)** - PF 1.51, n=52. Same story; fold into the slot-4 forward watch.
- **DONCH20 (COMMODITY)** - PF 1.322, n=16, DSR 0.0001. Unusable sample; require n>=100 or kill.
- **M_L252_k8 (ETF slot 4)** - backtest OOS CAGR 13.82% vs hold 12.28%, Sharpe 0.85 vs 0.78, maxDD -22.64% vs -34.32%, but alpha t=0.89, excess DSR 0.137 (hold) / 0.051 (SPY), SPY-hedged Sharpe 0.343. The drawdown edge was beta. DEAD in all forms; slot stays FROZEN.
- **H-MF-01/02 (MUTUAL_FUND)** - H-MF-01 excess CI [-0.71,+1.10] (ahead 43% of months); H-MF-02 on 3x universe only [-0.38,+1.18]. Underpowered; park unless the universe grows much more.
- **Funding carry (slot 5)** - IS +103.4 bps/mo, DSR 1.000 vs cash, but OOS +26.4 bps (~+16 after 20-30 bp RT), DSR vs BTC hold 0.000, N_eff ~1.4 (pairwise corr 0.53). WATCH forward-only to 12 marks.

## 3) Pipeline Integrity Issues

- Label mismatches corrupt coverage: MEMECOIN (27 writer sites) vs MEME (53), PENNY (36)/PENNY_STOCK (14)/CHEAP_STOCK (1) -> no audit3 buckets for MEME/PENNY_STOCK. A1 OPEN blocks every class conclusion for those two.
- Inverted PBO in gate evals (PBO is inverted: lower is better; repo standard <=0.10 T2 / <=0.05 T1). My consolidation gate had it inverted and is fixed locally.
- Split instability: BOND split-half unstable; EQUITY IS 1.229 vs OOS 0.597.
- Cost assumptions: FOREX recorded 2 bp is hurt by the uniform 5 bp; |delta PF| at 10 bp: FUTURES 0.0652, FOREX 0.0387, CRYPTO 0.0225, COMMODITY 0.0199. The "<=0.002 sensitivity" claim was not reproducible and was dropped (R2).
- Multiplicity: raw DSR 0.953 -> excess 0.123; without the fleet trial registry every DSR is optimistic.
- PF reported as a point estimate while its CI crosses zero (MA50/200) - PF is tail-driven and needs a CI every time.
- Duplicate task rows (R4, R6, R11...) reconciled by "marked, not deleted" markers keep anchors but make the board noisy.

## 4) Recommended Actions

- Priority 1: finish label unification (A1) and re-run audit3/audit4 - MEME and PENNY_STOCK verdicts are meaningless until then.
- Kill now: M_L252_k8 (all forms), DONCH20 COMMODITY, MA50/200 LS unless a new prereg exists. FOREX and BOND families already killed.
- Park: MUTUAL_FUND until a much larger universe; anything tuned on the 2025-2026 window only with a pre-registered hypothesis and fresh holdout.
- Keep running forward-only, no new spend: slot 4 FROZEN, slot 5 WATCH to 12 marks.
- Next hypothesis-generation priority: EQUITY and ETF (most data, best OOS retention); FOREX needs feed repair first (hourly dead since 2026-02-09); FUTURES needs a roll-adjusted series; COMMODITY needs n.
- Every future number must state population + cost + split; DSR only on excess returns with the registry N.

## 5) Data Hygiene Notes

- `review_date` mixes Excel epoch serials (46370) with date strings in the same column - normalize to ISO dates.
- "Q2 2027 Q3 2027 rolling" checkpoint labels on a 2026-12-14 workbook invite confusion.
- MEME and PENNY_STOCK each appear twice (trend row + LABEL AUDIT row) with different verdicts; give audit rows their own block.
- "DUPLICATE of R38" markers appear as task text of unrelated rows (rows 40, 44) - shifted-cell artifact.
- 30+ `.bak-N` workbook copies (bak-66..bak-97) plus a second copy in another workspace dir, with no retention rule - any analysis may be reading a stale copy. Pick one canonical file.
- First-mark cells show 0.0% where the value should be NULL ("no data yet" != "zero return").
- Status text pasted into data columns makes the sheet unparseable as a dataset; move it to a notes column.
