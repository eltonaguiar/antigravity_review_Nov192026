# etf_xsmom: rules frozen, promote/kill gate pre-registered, beta-neutral check FAILS

**2026-12-14 EOD** · branch `feat/etf-xsmom-gate-freeze` · paper only.

## What changed

- `docs/PREREG_etf_xsmom_slot_20261214.md`: replaced the loose dominance rule with the frozen
  promote/kill gate: PROMOTE only if (a) beats hold net of 5 bps one-way, (b) beta-neutral alpha
  vs hold t > 2 AND top5-vs-bottom5 trailing-252d spread Sharpe > 0, (c) full-grid DSR > 0.5
  across the 11 pre-registered configs, at n >= 60 weekly marks. KILL if forward excess-vs-hold
  95% CI includes 0 after 2 quarters (>= 26 marks) or DD converges to hold (<= 3pp) or forward
  CAGR <= hold at n >= 60.
- `tools/risk_product_ledger.py` + `docs/risk_product_spec_etf_xsmom.json`: slot promotion/kill
  text updated to the frozen gate (code fingerprint now 747e4af4e318). No rule kwarg changed:
  universe, L=252, k=8, 1/8 each, weekly Monday, 5 bps, cash at DGS3MO stay as registered.
- New `tools/etf_xsmom_diagnostics.py` -> `docs/etf_xsmom_gate_checks.json`: measures the gate on
  the 2019-2026 OOS sample.

## Measurement (the point of the day: fix measurement first)

- Alpha vs hold (OLS of slot-rf on hold-rf, 1999 OOS days): **3.04%/yr, t = 0.89**, beta 0.84,
  R2 0.68. Beta-neutral alpha is not significant -> gate rule (b) FAILS. The 13.82% vs 12.28%
  headline is mostly 0.84 beta to a bull market plus a drawdown shaping difference.
- Beta-matched excess (slot - 0.84*hold + rf): CAGR 2.60%, Sharpe 0.315, maxDD -13.12%.
- Top5-vs-bottom5 spread, weekly, 5 bps both legs, OOS: CAGR 4.24%, Sharpe 0.29, maxDD -38.14%
  (top8/bottom8: 2.43% / 0.222). Positive but weak; sign check bottom-5 alone made +14.7% OOS.
- Full-grid DSR (N=11 pre-registered configs, OOS daily, skew -0.50, kurt 7.81): **0.8845** (>0.5
  -> rule (c) passes). SR_daily 0.0533 vs trial-dispersion benchmark 0.0261.
- Cost sensitivity OOS (CAGR / Sharpe): 0 bps 14.38/0.875; 5 bps 13.82/0.846; 10 bps
  13.27/0.818; 20 bps 12.17/0.761. Annual one-way turnover 9.74x.
- First forward mark re-verified: 2026-12-14, 25 marks, top-8 by trail252 = USO (+87.1%), XLE
  (+30.4%), XOP (+19.4%), XLV (+18.1%), XLP (+16.1%), IYR (+8.7%), EEM (+4.9%), MDY (+4.1%),
  1/8 each; next out XLK (+4.06%).

## Gate verdict

FAIL on rule (b) — beta/bottom-5 can explain most of the excess. Slot stays registered (no
edits), paper-only, zero forward weeks elapsed; no promotion claim and no capital. The tracker
Section 2 now carries the weekly excess-vs-hold fields, turnover/cost note and the
promote_kill_status row.

## Verification

`python tools/etf_xsmom_diagnostics.py --write` -> docs/etf_xsmom_gate_checks.json;
`python tests/test_risk_product_ledger.py` -> 7 checks, 0 failed.

## 2026-12-15 02:45Z addendum — KILOCODE round-3: DSR on EXCESS returns

The 0.885 DSR above was on RAW daily returns and credits market beta. Per the round-3 rule
(`docs/etf_xsmom_gate_checks.json` field `dsr_excess`), recomputed for all 11 pre-registered
configs on daily excess returns (config net of 5 bps minus benchmark), N = 11 trials with trial
dispersion from the 11 configs' daily excess SRs:

- Champion M_L252_k8 excess vs hold: mean CAGR 0.92%, SR 0.142, **DSR 0.137**
- Champion M_L252_k8 excess vs SPY: mean CAGR -2.66%, SR -0.141, **DSR 0.051**
- Best of 11 excess vs hold: M_L252_k5 DSR 0.277; best excess vs SPY: M_L252_k3 DSR 0.197.
- Gate dict now records dsr_raw_gt_0.5 = true, dsr_excess_vs_hold_gt_0.5 = false,
  dsr_excess_vs_spy_gt_0.5 = false -> gate FAIL on both (b) and (c); NO PROMOTION stands.
