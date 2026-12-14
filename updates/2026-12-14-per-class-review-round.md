# Per-class review round: 7 reviewer agents, best-per-class board

**2026-12-14** · paper only · repo `eltonaguiar/antigravity_review_Nov192026` (main)

COMS check: no live traffic; newest note was the Round 8 per-class DSR (06:44 EST); no replies to
the critique-round-2 post. A fleet dispatch ("per-class review request + current best board") was
posted to `mentions/all` and verified retained.

Seven reviewer subagents (KILO route) ran one per class against `reports/agent_reviews/BRIEF.md`:
IS fit <= 2019-12-31, OOS 2020-01-01.., real FRED rf, class round-trip costs, no new data, write only
inside `reports/agent_reviews/<CLASS>/`. Each swept a finer grid (caps 1.0-2.0, targets 0.05-0.30,
floors 0-1.0) and alternative vol families (OLS full/reduced, trailing 20/60, EWMA 0.94, 50/50 blend,
regime halving above IS p90), cost stress x2, matched-vol static blend.

## Board (OOS 2020-2026: CAGR / maxDD / Sharpe; real rf)

| class | hold (EW) | baseline best-Sharpe vol-target | reviewer winner | dominates hold? | trust |
|---|---|---|---|---|---|
| BOND | -0.08% / -25.4% / 0.035 | -0.35% / -25.5% / 0.002 | trail60 cap1.0 t0.05 f0.25: **1.15% / -11.3% / 0.283** | yes (point) | NO — static blend 0.379 beats it; cash dilution at rf |
| COMMODITY | 14.18% / -48.6% / 0.631 | 9.37% / -16.8% / 0.857 | EWMA0.94+regime cap1.25 t0.15 f0.75: **14.99% / -25.2% / 0.863**; x2 costs 14.47/-25.6/0.838 | yes; bootstrap P=0.576, DD-diff CI [+4.5,+25.5]pp | drawdown gain credible; CAGR edge (CI spans 0) is grid-selected; selected over ~2,800 configs |
| CRYPTO | 48.16% / -76.5% / 0.952 | 10.88% / -18.7% / 1.068 | invvol trail60 cap1.0 t0.05: 7.28% / -8.2% / **1.544** | no (CAGR << hold) | NO — static blend 1.552 >= it: cash yield, not timing |
| EQUITY | 23.63% / -30.8% / 1.092 | 13.45% / -16.8% / 1.210 | portfolio trail20 cap1.0 t0.10 f0.25: **14.23% / -15.1% / 1.267** | no (CAGR < hold; a pt20 cap2/t0.20/f0.75 point dominates: 25.75/-29.6/1.116, P=0.46) | modest: beats its matched static blend (1.226) by +0.041 — portfolio-level timing adds; bootstrap P=0.48 |
| ETF | 14.17% / -38.1% / 0.720 | 7.49% / -14.6% / 0.812 | OLS cap1.25 t0.30 f0.5: **14.98% / -33.5% / 0.738** (replicated independently: exact) | yes (point), also at x2 costs 14.65/-33.6/0.725 | NO — bootstrap P(dominates)=0.36, DD-diff CI includes 0; 91 grid dominators is a grid artefact |
| FOREX | 0.37% / -5.3% / 0.149 | 0.45% / -5.3% / 0.181 | trail60 cap1.0 t0.05: **0.81% / -2.3% / 0.555** | yes (point) | NO — static blend 1.08 beats it: ~30% cash at rf; USDJPY carries hold (+5.49%), 6/8 symbols negative |
| FUTURES | 15.81% / -26.4% / 0.913 | 7.87% / -10.2% / 1.288 | trail20+regime t0.05: 5.64% / -4.1% / **2.012** (naive 20d 1.426) | no (CAGR 5.64 vs 15.81) | modest: regime helps across families and subperiods; Sharpe inflated by ~85% cash (static blend 1.836); a dominating config exists in finer grid: trail20+regime cap2 t0.25 f0.5 16.54/-22.2/1.118 |

## Recurring pattern (the honest reading)

- Fine grids produce "dominating" configs in 5 of 7 classes, but the reviewer scripts themselves
  show most winners are **cash-dilution artefacts**: a matched-vol static blend `w~*hold + (1-w~)*rf`
  with no timing at all matches or beats the winner in BOND, CRYPTO, FOREX and nearly so in ETF.
- Genuine timing contribution (winner beats its matched static blend) survives only in
  EQUITY (+0.041), FUTURES (+0.18) and COMMODITY (+0.146 Sharpe vs best dominating; +0.006 vs best
  Sharpe point). COMMODITY is the only class where the timed strategy's drawdown gain is robust
  to the block bootstrap (P(DD smaller)=0.9996, DD-diff CI [+4.45,+25.53]).
- The return-discovery champions from Round 8 remain unproven (best DSR 0.76 EQUITY, COMMODITY
  0.21; none >= 0.95).
- Baseline note: `USO.csv` is absent from the data directory, so COMMODITY = GLD+SLV (matches the
  published frontier, which also reported 14.18/‑48.6 hold).

## Files

- `reports/agent_reviews/{BOND,COMMODITY,CRYPTO,EQUITY,ETF,FOREX,FUTURES}/{result.json,notes.md,script.py}`
- `reports/agent_reviews/BRIEF.md`
- `tools/best_per_class.py`, `docs/best_per_class.json`, `docs/best_per_class.html`
