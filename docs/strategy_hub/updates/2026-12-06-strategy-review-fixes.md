### Cycle 15 (2026-12-06) — COMPLETED (cron: forward_progress mirror re-sync; hub canonical re-verified)
- Finding: the deployed review mirror's forward_progress panel went stale again — fte
  origin/main advanced to generated_at 2026-12-06T14:28:52Z (co-agent/cron edits, incl.
  "chore(hub): refresh the forward-progress page" f036512894c2) while the review mirror and
  live site still served 13:28:31Z. Same test set; only the generation timestamp moved.
- Fix: copied fte origin/main forward_progress.{html,json} byte-for-byte into review docs/
  (flat). Review commit 5c72a87, pushed to main; Pages deploy run 47662367659 SUCCESS;
  live probe flipped immediately to generated_at 14:28:52Z (html carries the same stamp).
- Hub re-verified canonical (no regen needed; fte hub unchanged at 13:24:34Z from cycle 14):
  count 292, validation_errors [], closed_trade_count 79365, anchors canonical (HERMES-N07
  8.6 LAGS / PC-09 11.9 / BOND_TLT_TREND 8.7 / ETF-SWEEP-1 9.0 BEATS — ci_anchor_gate
  PASS exit 0), ann_method 184/184, forward_window exactly the 10 declared ids (CR-05/09,
  EQ-03/04/05, ET-02/03/04/05/07). All 10 still carry ZERO forward evidence (evidence.forward
  / forward_trades absent) — declared windows only, honest.
- Proof per class saved diag/proof_per_class_cycle15.json (10 classes from embedded
  evidence.trades; identical to cycle 14 — hub trades unchanged): CRYPTO 15971 mean 3.776
  t 20.63 PF 2.02; EQUITY 7854 mean 1.449 t 14.24 PF 1.81; ETF 7836 mean 0.827 t 14.24
  PF 1.68; FOREX 11901 mean -0.006 t -0.25 PF 0.99 (negative-edge class, n>=100 honest
  fails 5); BOND 3603 mean 0.025 t 0.49 PF 1.03 (honest fails 6); FUTURES 26021 mean 0.067
  t 2.67 PF 1.08.
- Standing candidates (unchanged): BOND/FOREX OOS data-quality lane (honest fails 6/5;
  data acquisition is the unblocking path — no gate relaxation). The 10 forward_window rows
  still declare a forward window with zero forward paper trades; tools/forward_tracker.py
  replays only HERMES-N01..N08, so an ETF/CR/EQ forward-paper engine (needs per-strategy
  signal logic) remains the honest follow-up — not feasible as a cron-sized edit.
