# 2026-12-14 — per-class portfolios: ensemble rules and a shift null

## What was wrong

Two defects in our own protocol, not in the market:

1. The per-class hunt picked **one** rule out of 21. One rule is a noisy estimate, and the pick was
   made on a 60 % select window, so the confirm number carried all the variance.
2. The random-entry null **cannot judge a weighting rule**. `voltarget15` has no entry days, so it
   was scored on Sharpe alone with no null at all. Volatility targeting was therefore never testable.

A third defect was found and fixed during this run: `stats_gate.dsr()` was given **annualised** trial
Sharpes and compared them with a **per-day** candidate Sharpe. The deflated Sharpe therefore read
0.0 for every class. It now receives per-day Sharpes for both, and the unit is recorded in the
output (`dsr.units`).

## What changed

New file `research/daily_rules_2026-12-13/portfolio_hunt.py`:

- The unit is the **class portfolio**, not one symbol. Gross exposure ≤ 1.0 for every rule.
- **7 pre-declared composites** per class (5 time-series, 2 cross-sectional); K = 5 when the class
  has fewer than 5 symbols. No cell was added after the run.
- New null: **circular shift of the whole weight matrix** (30..n−30 days), 300 draws, recomputed on
  the same confirm window. A shift keeps exposure, holding length and cross-asset correlation, and
  destroys only the alignment with returns. This is a valid null for continuous weights.
  p = (1 + #(null ≥ obs)) / (B + 1).
- Deflated Sharpe stays a **rejection device** (DSR ≤ 0.95 rejects, never promotes).
- 24-month seal (12 for meme), Benjamini-Hochberg across the classes, cost ladder at 1×, 2×, 4×.

## Result

| class | pick | confirm | basket | bar | shift p | DSR | BH | verdict |
|---|---|---|---|---|---|---|---|---|
| equity | `ens_trend6` | 1.558 | 1.336 | 0.880 | 0.0465 | 0.987 | no | CANDIDATE |
| etf | `xs_lowvol` | 0.925 | 0.815 | 0.699 | 0.0033 | 0.961 | yes | CANDIDATE |
| futures | `ens_trend6_vol25` | 0.866 | 0.807 | 0.576 | 0.0100 | 0.972 | yes | CANDIDATE |
| crypto | `xs_mom12` | 0.927 | 1.795 | 1.365 | 0.0797 | 0.588 | no | NOISE |
| bond_etf | `ens_all` | 0.428 | 0.233 | 0.742 | 0.9601 | 0.761 | no | NOISE |
| commodity | `ens_trend6_vol15` | 0.314 | 0.158 | 0.635 | 0.4219 | 0.642 | no | NOISE |
| fx | `ens_rev3` | −0.720 | 0.132 | 0.714 | 0.7708 | 0.002 | no | NOISE |
| meme | — | — | — | — | — | — | — | NOT TESTABLE |

BH across 7 testable classes: **2 rejections** (ETF, futures). Equity is a per-class candidate and
fails the cross-class correction (p 0.0465 against a 0.0214 threshold).

## How it was verified

- `python portfolio_hunt.py --cls <class> --seal-months 24 --null-draws 300` for 7 classes, then
  `--summary`. Logs: `_port.log`. Outputs: `results/portfolio/<class>.json` and `summary.{json,md}`.
- Cost ladder inside each JSON: equity 1.558 / 1.523 / 1.451 at 1×/2×/4×; ETF 0.925 / 0.908 / 0.875;
  futures 0.866 / 0.831 / 0.761. The edge is not a cost artifact.
- Stress test with the programme-wide trial count (K = 28 instead of 7) on the same years: bars
  1.152 / 0.914 / 0.829. All three clears, ETF by 0.011 only.
- Bootstrap 95 % CI on the confirm returns: equity 0.73..2.39, ETF 0.34..1.66, futures 0.30..1.40.

## What is not verified

- **No forward row exists.** Nothing here is a live pick, and both gates still read `insufficient`.
- The three candidates are **one long-trend exposure** (10 US mega-caps, 11 SPDR sector funds, ES+NQ),
  not three independent edges.
- The futures edge is +0.059 Sharpe on 2 symbols: "not refuted", not "found".
- Meme has no common window with 700 bars after the seal: unmeasured, not rejected.
- Cross-surface comparison with `/audit4` is in `docs/PER_CLASS_vs_AUDIT_SURFACES_2026-12-14.md`,
  including the mutual-fund selection result (all pairwise fund differences indistinguishable).

## Docs

- `docs/PORTFOLIO_ENSEMBLE_2026-12-14.md`
- `docs/PER_CLASS_vs_AUDIT_SURFACES_2026-12-14.md`
- `docs/STRATEGY_RESEARCH_INDEX.md` (new pointer)
