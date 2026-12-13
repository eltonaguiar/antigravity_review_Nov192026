# 2026-12-13 — Challenger battery v2 (E1/E2): both clean negatives; Hermes intrabar surface verified

## What was missing / broken

- Next-steps 1–2 of `docs/MEASURABLE_IMPROVEMENT_WALKFORWARD_RESULTS_2026-12-13.md`
  (confidence gating; ETH-180m multi-year) were pre-registered but not yet run.
- Hermes' relayed intrabar baselines (CRYPTO PF 1.028 n=3990 … `money_ready` 0/10)
  had no located source surface in the artifacts checked; peer claims were
  tracked as unverified, blocking any challenger-vs-bar comparison.

## What changed

- `docs/research/intraday-forecast-study/challengers_v2.py` (new): E1 top-quartile
  confidence gating on the 4 best cells (ETH15m HGB, BTC15m LogReg, ETH5m HGB,
  BTC5m LogReg) and E2 ETHUSDT-180m pooled 2024–2026 yearly expanding folds
  (HGB/XGB). Pass bars fixed in the docstring before the run.
- `docs/research/intraday-forecast-study/results_challengers_v2.json` (new):
  both verified baseline surfaces embedded + all cell numbers. Runtime 146.2 s.
  The 17 MB multi-year CSV is fetch-on-demand (`fetch_range`); its SHA-256
  (`4f18f270…cb9`) is recorded in the JSON and the CSV is not committed.
- Hermes surface located and pinned: `audit_dashboard/data/money_ready_verdict.json`
  (external repo, generated 2026-12-09T13:24:08Z, source
  `at_signal_outcomes.intrabar_*`): CRYPTO PF 0.9772 n=3952, EQUITY 1.1507 n=422,
  FUTURES 1.2623 n=100, COMMODITY 1.0498 n=251, FOREX 0.6231 n=702, ETF 0.0796
  n=75, BOND 0.2925 n=43; `summary.money_ready=[]`, `n_classes=10` (0/10 exact).
  Hermes' relayed numbers drift slightly (later snapshot); file values are the bar.
- Findings ledger: KF-2026-010 (E1 fail 0/4), KF-2026-011 (E2 fail 0/2, closes
  KF-2026-005 watch), KF-2026-012 (surface verified), KF-2026-013 (gate board
  re-run 2026-12-13 identical to 2026-12-09: REJECT, ledger still 482 rows).
  Index + entries updated in `docs/KEY_FINDINGS_LEDGER.md`.
- Results doc: "Challenger battery v2" section appended with verified-bar
  tables, E1/E2 outcomes, and the closure consequence for the plan.

## Verification

- `python challengers_v2.py` completed (146.2 s): E1 passes `[]`, E2 pass
  hgb/xgb `False/False`. One bug fixed during the run (`g.mean()` → 
  `g.gross_bps.mean()` on decile grouping) before any numbers were recorded.
- E1 gated gross: ETH15m +0.71, BTC15m +1.09, ETH5m +0.12, BTC5m +0.21 bp/dec;
  gated net@11bp −10.29/−9.91/−10.88/−10.79; folds net-positive 0/5 everywhere.
- E2 gross: HGB −2.10 (2025) / +0.72 (2026); XGB −4.33 / −0.03 bp/dec.
- Gate re-run (`copy_trading_validation_gate.py --by-asset-class`) on current
  `forward_observations.jsonl`: BOARD VERDICT REJECT, CRYPTO H-119 n=439
  (DSR 0.5905 < 0.95, maxDD 0.522645 > 0.35, Sharpe 0.5221 < 1.0) — unchanged.
- Ledger JSONL validated (all lines parse); MD index IDs == JSONL IDs.
- Paper/research only: no orders, no paper positions, nothing registered forward.
