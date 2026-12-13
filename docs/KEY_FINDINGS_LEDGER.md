# Key Findings Ledger — trading strategies & research (antigravity_review)

**Purpose.** One tracked, append-only record of key findings: what was measured,
on what data, net or gross, against what bar — so improvements are judged by
movement in measured verdicts, not by prose. Companion machine-readable file:
`docs/key_findings_ledger.jsonl` (one JSON object per finding; this MD is the
human index — the JSONL is the detail of record for basis/evidence fields).

**Rules.**
- Append only. IDs `KF-YYYY-NNN` are never reused or edited in place; corrections
  are new entries that reference the old ID (see KF-2026-009's withdrawn claim).
- Every entry names its metric basis (per-decision / per-trade / per-year,
  gross or net and at which cost tier, venue class) — a number without a basis
  is not an entry.
- `status`: `measured` (produced by a run whose artifacts are in this repo),
  `cited-read` (read from an existing artifact this session; timestamp quoted),
  `watch` (interesting, below every actionable bar), `withdrawn` (superseded).
- This ledger does **not** replace `docs/trial_registry.jsonl` (hash-chained
  strategy-trial registry) or `trial_ledger.db` (system of record): findings
  here link to experiments; trial registration stays with those systems and
  only for pass-bar cells.
- Paper/research only. No entry is a trade recommendation.

## Index

| ID | Date | Area | Claim (short) | Status |
|---|---|---|---|---|
| KF-2026-001 | 2026-12-13 | crypto-ml | Exploratory Ridge baseline reproduces exactly (numerics identical) | measured |
| KF-2026-002 | 2026-12-13 | crypto-ml | Classifiers beat Ridge AUC 32/32 purged WF; ETH 15m HGB 0.5459 fold-stable | measured |
| KF-2026-003 | 2026-12-13 | crypto-ml | 0/40 ML cells pass net-of-cost bar; 15m break-even RT 0.39bp vs 11/25bp (28–64× gap) | measured |
| KF-2026-004 | 2026-12-13 | crypto-ml | Momentum anti-predictive 5m–3h (AUC .465–.484): reversal dominates | measured |
| KF-2026-005 | 2026-12-13 | crypto-ml | ETH 180m HGB watch cell +7.43bp gross (n=1,659); proof needs ~890d @maker — not actionable | watch |
| KF-2026-006 | 2026-12-13 | per-class-gate | Board @2026-12-09T13:18:47Z: overall reject; CRYPTO reject (461 rows, PBO uncomputable); ETF/commodity insufficient_data | cited-read |
| KF-2026-007 | 2026-11-19 | per-class-gate | audit3: 0 proven / 1 candidate (barred: single-source 98%, discovery); CRYPTO aggregate KILL | cited-read |
| KF-2026-008 | 2026-12-13 | crypto-ml | Prior ML inventory 0/60 gate passes; best GBM below base rate, −41.5pp @25bp | cited-read |
| KF-2026-009 | 2026-12-13 | ops | CPU freeze unattributed (no crash/OOM/hw evidence); AsusFanControlService spin is by-design polling — do not disable | measured |
| KF-2026-010 | 2026-12-13 | crypto-ml | E1 confidence gating (top-quartile) FAILS 0/4 cells: gated gross ≤+1.09bp, net@11 −9.91…−10.88, 0/5 folds positive | measured |
| KF-2026-011 | 2026-12-13 | crypto-ml | E2 ETH 180m multi-year FAILS 0/2 models (gross −4.33…+0.72bp/yr); KF-2026-005 watch CLOSED | measured |
| KF-2026-012 | 2026-12-13 | per-class-gate | Hermes intrabar surface verified in `money_ready_verdict.json` @2026-12-09T13:24:08Z; `money_ready=[]` 0/10 exact; relayed values drift slightly | cited-read |
| KF-2026-013 | 2026-12-13 | per-class-gate | Gate board re-run 2026-12-13 identical to 2026-12-09 (REJECT; CRYPTO H-119 n=439 DSR .59<.95, DD .52>.35, Sharpe .52<1) — ledger not grown (482 rows) | cited-read |

## Entries

Detail lives in `key_findings_ledger.jsonl` (same IDs). Headlines with evidence:

- **KF-2026-001** — `forecast.py --offline` re-run: git diff = 2 SHA lines only.
  Evidence: `docs/research/intraday-forecast-study/results.json`.
- **KF-2026-002/003/004/005** — purged walk-forward run (99,648 bars/symbol,
  5 folds, purge+embargo=H, costs @11/20/25bp). Evidence:
  `results_walkforward.json`; narrative:
  `docs/MEASURABLE_IMPROVEMENT_WALKFORWARD_RESULTS_2026-12-13.md`.
- **KF-2026-006** — `validation_gate_by_class.json` generated 2026-12-09T13:18:47Z
  (482-row forward ledger; trials policy `estimate`).
- **KF-2026-007** — `02_FINDINGS/measured_verdicts.md` (audit3 ledger
  2026-11-19T06:11Z).
- **KF-2026-008** — `docs/ML_ALGORITHMS_INVENTORY.md`.
- **KF-2026-009** — COMS notes `kilo-cpu-freeze-asusfan-2026-12-13` and its
  `-correction-` follow-up (broker-retained, read-back verified 2026-12-13).
- **KF-2026-010/011** — challenger battery v2 (`challengers_v2.py`,
  `results_challengers_v2.json`, runtime 146.2s): E1 top-quartile confidence
  gating and E2 ETH-180m pooled 2024–2026 yearly folds, both 0 passes vs the
  pre-registered bars in the script docstring. KF-2026-011 closes KF-2026-005.
- **KF-2026-012** — external-repo artifact `money_ready_verdict.json`
  (findtorontoevents_antigravity, generated 2026-12-09T13:24:08Z, read
  2026-12-13): intrabar PF/WR/n per class + `money_ready=[]` (0/10).
- **KF-2026-013** — validation gate re-run 2026-12-13 on the current
  482-row `forward_observations.jsonl`: board unchanged (REJECT).

## How to append

1. Add one JSON line to `key_findings_ledger.jsonl` (next ID, today's date).
2. Add a row to the index table above + one bullet under Entries.
3. Validate: `python -c "import json; [json.loads(l) for l in open('docs/key_findings_ledger.jsonl')]"` must pass, and IDs in MD == IDs in JSONL.
