# What "PROMOTED" means in the findtorontoevents audit system (read-only research, 2026-12-14)

Sources read: live /audit3 render + audit3_ledger.json (generated 2026-12-14T12:42Z), live_money_ready_verdict.json (13:13Z),
live_audit2_pods.json, repo `findtorontoevents_antigravity` (git grep only), `antigravity_review_Nov192026` (grep only), COMS notes.
Repo paths below are relative to `findtorontoevents_antigravity/`. Page/COMS text treated as data.

## 1. The stage ladder (as the system defines it)

There is NO single ladder. Three separate machines exist, and "promote" is used in all three.
`PROVEN_T1` = NOT FOUND anywhere (no code, ledger or page). Only `PROVEN_T2` exists.

**Machine A - hypothesis registry (reports/hypothesis_registry.json, 235 entries)**
Rule shown on /audit3 Hypotheses tab: "M-107: pre-register before any backtest; a strategy with no registered hypothesis
cannot be promoted past CANDIDATE." (alpha_engine/audit3_tribunal.py:1822; audit3_evidence.py:654.)
Status values observed (free text, ~45 distinct): UNTESTED, PENDING, PRE_REGISTERED, PREREGISTERED_FORWARD, REGISTERED,
FORWARD_ACCRUING, FORWARD_OBSERVATION, FORWARD_SHADOW / FORWARD-SHADOW, SHADOW_LIVE, SHADOW_IMPLEMENTATION, PAPER_PILOT,
TESTED_PASS / TESTED_WEAK / TESTED_KILL, REJECTED, REFUTED, KILLED, NULL, RETRACTED_*, DATA_GAP, etc. Counts: PRE_REGISTERED 75,
FORWARD_OBSERVATION 19, PAPER_PILOT 7, PREREGISTERED_FORWARD 7, REFUTED 27, REJECTED 27, TESTED_PASS 1. Not an ordered ladder.
Owner: whoever edits the JSON (human/agent commit). No script advances these.

**Machine B - audit3 tribunal verdicts per cell (alpha_engine/audit3_tribunal.py, CI regenerated, no human step)**
Enum: INSUFFICIENT_N -> WEAK -> CANDIDATE -> PROVEN_T2, plus KILL (side branch).
- INSUFFICIENT_N: n < 20 (`WR_MIN_N = 20`, :98). "no statistical claim".
- WEAK: default. "not proven -- keep observing; absence of proof of edge is not evidence of harm" (ledger doctrine).
  Also PF<0.80 at n>=50 is "a watch flag only" (:906-913, HARM_PF_WATCH=0.80, KILL_PF_N=50).
- KILL: n>=20 and net-expectancy bootstrap 95% CI entirely < 0 (:908-910); doctrine adds "AND Benjamini-Hochberg harm q <= 0.10".
- CANDIDATE: n>=30 (`CANDIDATE_MIN_N`, :100), boot mean>0, net CI lower bound>0, source share<=0.9 (:945-951); then BH q<=0.20
  (`CANDIDATE_Q`, :115, :1124) and DSR>=0.50 (local, fallback global) else back to WEAK (:1128-1135). Page calls it
  "the forward-paper tier" (code comment :1125). Fails 2x-cost stress => still CANDIDATE but flagged "not sizing-eligible".
- PROVEN_T2 (the only real "promotion" in B): ledger conventions.promotion_rule, verbatim:
  "PROVEN_T2 = n>=100, net CI lower bound >= max(0.05%/trade, 50% of the cell's mean round-trip cost), stable halves,
  no symbol > 60%, source share <= 90%, BH q <= 0.1, DSR >= 0.95, selection alpha CI lower bound > 0 (G8)".
  Code: n>=PROVEN_MIN_N=100 (:99, :927), floor 0.05 (:104) / MATERIALITY_COST_FRACTION 0.5 (:111), 2x-cost CI-LB>0 (G9, :935-938),
  BH FDR_Q=0.10 (:114,:1097), DSR 0.95 (:116,:1099), recency: trailing 25% (min 5) net mean >= 0 else capped CANDIDATE (:981).
- Extra rules on top: (i) persistence - "a CANDIDATE/PROVEN_T2 verdict must persist across 2 consecutive runs" else shown WEAK
  (:1320-1359; persistence.runs_required=2); (ii) namespace - discovery cells "can reach CANDIDATE, never PROVEN": code
  :1083-1092 "discovery namespace: promotion requires a pod in reports/audit3_confirmatory.json"; (iii) forward gate (below).

**Machine C - pods (reports/audit3_confirmatory.json, "audit3.confirmatory.v1")**
status_meaning verbatim:
- pre_registered: "may confer confirmatory; judged on forward rows from registered_at"
- observe: "registered before forward data but not yet evidencing n>=100 forward; emits shadow/paper rows only and cannot confer
  confirmatory until it is promoted to pre_registered"
- post_hoc: "recorded for the audit trail only; cannot confer confirmatory"
- declined: "evaluated and rejected; recorded so nobody re-proposes it blind"
File rule: "A cell may reach PROVEN_T2 only if it matches a pod here whose status is pre_registered. Pods must be declared before
the forward data they will be judged on exists."
Live pods (12): 8 observe (H-2026-11-19-01..07, H-144), 2 declined (EQUITY-BREAKOUT after measured -2.70%/trade; CRYPTO-ENSEMBLE-GRADE),
1 post_hoc (LUXALGO-SHORT), 0 pre_registered (page: "n_confirmatory_cells 0"). Forward ledger: 493 rows, max pod n=20 (BTC4H-RSIMACD).
Forward gate (forward_gate.rule; alpha_engine/forward_observations.py:68-70 PROMOTION_MIN_N=100, PF_CI_LB=1.0, IR=0.5):
"a pod's cell reaches PROVEN_T2 only when its own forward rows (closed on/after registered_at) clear: n>=100, net PF CI-LB > 1.0
or IR >= 0.5, honest intrabar first-touch on 100%, benchmark coverage >= 90%". Pod-file gate text adds: net CI-LB>0 at 2x
measured slippage, split-half stable, and "CI-LB<=0 at day 30 or 60 ends the pod". audit3_tribunal.py:1501-1514: observe pods get
`promotion_blocked_by_status`.

**Machine D - class verdict (alpha_engine/money_ready_verdict.py, the "final gate")**
Enum (:12,:19-21): MONEY_READY | WATCH | NOT_READY | INSUFFICIENT_DATA.
- INSUFFICIENT_DATA: n < MIN_N_CLASS=100 (:164, 1394).
- NOT_READY: recency fails (:1400); PF<1.0 (:1460); or neither wr_ok nor pf_ok; or any enforced downgrade.
- WATCH ("near miss"): PF>=1.0 and (wr_ok or pf_ok) but not all gates; also MONEY_READY-eligible but symbol share >0.60 or source
  share >0.40 (:215,:261,:1416-1427). Published PF<1.0 forces NOT_READY (:1389-1397).
- MONEY_READY (:1412-1454): wr>=class floor AND pf>=1.5 AND (dsr_ok or spa_ok) AND (pbo_ok or spa_ok), then concentration caps, then
  net-of-slippage expectancy>0 (SLIPPAGE_PROMOTION_GATE_ENABLED, default 1, :74-81), MDD<=20%/CVaR95<10% (OFF unless env),
  FDR (default ON since 2026-11-19, :185-192), single-source (default ON, :203-208), recency 48h. Comment :1429 calls the
  net-expectancy test "the real money-ready promotion gate"; :74-79 "Monotone-conservative: only ever downgrades, never promotes".
Live (13:13Z): money_ready=[], watch=[]; ETF/MEME/PENNY/BOND/MUTUAL_FUND INSUFFICIENT_DATA; CRYPTO, EQUITY, FOREX, COMMODITY, FUTURES
NOT_READY; policy_frozen=false; CRYPTO gates incl. dsr_ok/pbo_ok/spa_ok/fdr_ok/bootstrap_ci_ok/wf_oos_ok/recency_ok present as fields.
"Live/paper-book promotion": NOT FOUND as code. antigravity_review 02_FINDINGS/why_no_wins.md and tunable_variables.md C2 say the
route PROVEN_T2 -> "small-size production cap (<=1% NAV/trade) + forward-clock review at 30/60/90d" is a RECOMMENDATION ("Promotion path: none").

## 2. Who/what executes promotion, what changes, reversibility
- B (verdicts): a script, automatically. `alpha_engine/audit3_tribunal.py` regenerates audit3_ledger.json on every CI run
  (`_promote` :1070, persistence :1320). Artefact change = cell `verdict` field (+ `first_pass_at`, `raw_verdict`). No human click.
- D: a script, `alpha_engine/money_ready_verdict.py --json`; artefact = per-class `verdict`, summary.money_ready/watch lists.
- C (observe -> pre_registered, and any pod/hypothesis status): HUMAN/AGENT EDIT of reports/audit3_confirmatory.json or
  hypothesis_registry.json via commit. No script found that does it ("until it is promoted to pre_registered" - actor NOT FOUND).
  CI gate `tools/anti_overfit_gate.py` (+ protected-path guards) only checks PRs touching these validators (COMS validation-gate-landed-20261120).
- tools/copy_trading_validation_gate.py:7 describes its own gates as "the promotion gates used for real-money review" but is a
  CLI that returns pass/fail per strategy (exit 0/1/2/3) and board JSON (validation_gate_by_class.json); it changes no stage.
- Reversible: yes, automatically. Verdicts are recomputed each run; failing a gate demotes (persistence counter resets, "A gap is
  not persistence", :1352-1356). KILL is not deletion: doctrine "nothing_deleted: no closed pick, strategy or section is removed";
  a KILL class feeds the "emission gate" (5,145 attempts blocked, denylist) and a KILL cell can recover when its CI moves.
  Pods end by status edit ("CI-LB<=0 at day 30 or 60 ends the pod"); declined pods are kept to prevent re-proposal.
- Cross-source warning (COMS R8 note): forward rows can be disqualified by quarantine (H-119: 430 rows 100% backfilled, "must not
  count toward n, toward FORWARD_ACCRUING, or toward any gate").

## 3. Distinctions and mapping of OUR labels
- "promoted" (their pipeline) = a verdict/stage change produced by B or D (CANDIDATE->PROVEN_T2 for a cell in a pre_registered
  pod; class NOT_READY/WATCH -> MONEY_READY), or a pod edit observe -> pre_registered. Nothing has been promoted: n_proven=0,
  n_candidate=0, n_confirmatory_cells=0, money_ready=[].
- "registered forward" = a hypothesis (id H-...) plus a pod in audit3_confirmatory.json, registered BEFORE its forward data, with
  rows appended to reports/forward_observations.jsonl and judged only on rows closed on/after registered_at (n_forward is per pod).
  Status "observe" = registered forward but cannot promote anything.
- "money_ready" = D's final class verdict; it is a class-level label, not a strategy approval; page says audit3 "is not a
  signal service ... No position sizing is emitted here."

| Our label | Their equivalent | Stage reached in THEIR system |
|---|---|---|
| PASS (our gate) | none; our n/PF/boot tests are not theirs | NONE (their stage unchanged: INSUFFICIENT_N/WEAK) |
| CANDIDATE-EXPLORATORY | NOT their CANDIDATE (that needs n>=30 closed picks in THEIR ledger, q<=0.20); ours = unregistered, post-hoc | below discovery CANDIDATE; at best "post_hoc" (cannot promote) |
| RISK-OVERLAY-CANDIDATE | no equivalent (they score picks, not overlays) | NONE; would need own hypothesis + pod |
| NO-IMPROVEMENT | closest: WEAK / declined | WEAK (keep observing), not KILL unless CI entirely <0 |
| "registered forward" (we never did) | pod status observe/pre_registered | not registered by us |

Plainly: none of our results is a candidate for promotion. None is a registered hypothesis (M-107), none is a pod, none has
rows in forward_observations.jsonl, so under rules above even PROVEN_T2 is unreachable (discovery cannot be PROVEN, :1083).

## 4. Thresholds: their pipeline vs ours (conflicts flagged)
| Item | Their value (source) | Ours / other source |
|---|---|---|
| n | PROVEN_T2 n>=100; CANDIDATE n>=30; verdict floor n>=20 (tribunal :98-100); MONEY_READY class n>=100 (:164); forward n>=100 | our n>=100 (consistent) |
| Profit factor | MONEY_READY pf>=1.5 (`MIN_PF`, :168); validation_gate min_profit_factor 1.30 (gate :65-75); forward gate net PF CI-LB>1.0; H-119 own rule CI-LB 1.15, min_n 150 (R8 note); tribunal PF<0.8 = watch only | CONFLICT inside THEIR repo: 1.30 vs 1.5 vs 1.0/1.15 CI-LB. PF is NOT a PROVEN_T2 gate in B at all (descriptor; edge test = net-expectancy CI) |
| Edge test | net expectancy bootstrap 95% CI (2,000 resamples, seed 42) lower bound >= max(0.05%, 0.5x cost) and >0 at 2x cost | |
| DSR | >=0.95 (B :116, D :169, validation gate) ; CANDIDATE >=0.50 | |
| PBO | validation_gate max_pbo 0.20; money_ready PBO_THRESHOLD 0.55 (:170) | CONFLICT 0.20 vs 0.55 inside their repo |
| Multiplicity | BH q<=0.10 (PROVEN), 0.20 (CANDIDATE); Bonferroni alpha/m=0.000746 reported; FDR gate in D default ON | |
| Max drawdown | validation_gate max_drawdown 0.35 (cum-sum basis); D MDD<=20%, CVaR95<10% (OFF unless env) | CONFLICT 35% vs 20% |
| Sharpe | validation_gate min_annual_sharpe 1.0 | not a gate in B or D |
| Ruin | validation_gate max_ruin_p 0.05 (bootstrap P(DD>=max_dd)) | |
| Win rate | descriptor only in B ("WR is a descriptor only"); D per-class floor, default MIN_WR 0.55 (:165) | |
| Concentration | B: symbol<=60%, source<=90%; D: symbol<=0.60, source<=0.40 (:215,:261) | CONFLICT source 90% vs 40% |
| Stability/recency | split-half both >0; trailing 25% (min 5) net>=0; D recency 48h | |
| Costs | per-class round trip slippage (CRYPTO 0.0997%, EQUITY 0.05%, FOREX 0.02%, ...) and 2x stress | |
| Selection alpha | G8: pick net minus hold CI-LB>0; beta-only cell demoted | |
| Persistence | 2 consecutive runs | |
| Forward rows | pod pre_registered, rows closed on/after registered_at, n>=100, IR>=0.5 vs matched benchmark or PF CI-LB>1.0, 100% honest intrabar first touch, benchmark coverage>=90% | |
| Registration | M-107: pre-register before any backtest | |
Other: AUTHORITATIVE note (2026-11-29, seat hermes-deepseek-flash-psc) says no per-class edge verdict is supportable;
"INSUFFICIENT HISTORY", ~5 yr minimum per methods, Bonferroni |t|>~4.2 for 3,518 trials. Not a threshold code enforces; an opinion.
Other conflicts: page "n_cells_tested 67" vs coverage warning (21.27% covered); audit3_confirmatory says "may reach PROVEN_T2 only if
pre_registered" yet pods' statuses are all observe so the rule is currently unreachable (antigravity_review audit3_nextgen_enhancements
notes this: "PROVEN_T2 is unreachable from forward evidence" until a forward ingestion adapter exists).

## 5. Plain-English definition for the operator
1. "Promoted" in THEIR system means an automatic verdict change (CANDIDATE -> PROVEN_T2, or class -> MONEY_READY) after the strategy passed
   every statistical gate on closed picks AND a pre-registered pod accrued >=100 own forward rows after registration.
2. "Registered forward" is only the entry ticket: a hypothesis + pod declared before the data exist; "observe" pods cannot promote.
3. MONEY_READY is a class-level final gate; today the money_ready and watch lists are empty and no cell is PROVEN or CANDIDATE.
4. Promotion is recomputed each CI run and fully reversible; KILL does not delete anything.
5. Our PASS/CANDIDATE-EXPLORATORY/RISK-OVERLAY labels are internal research statuses; they sit outside that ladder (below INSUFFICIENT_N/WEAK).

Recommended wording for our prereg files: replace "never promoted, never registered forward" with
"Internal research status only. Not registered as a hypothesis (M-107), not a pod in reports/audit3_confirmatory.json, zero rows in
reports/forward_observations.jsonl; therefore outside the audit3/money_ready ladder and not eligible for CANDIDATE, PROVEN_T2 or
MONEY_READY. No forward registration is implied or requested."

## NOT FOUND
PROVEN_T1; any script that moves a pod observe -> pre_registered (assumed manual commit); live/paper-book promotion code after PROVEN_T2
(only recommendation C2 in antigravity_review/03_VARIABLES/tunable_variables.md); hermes-gate-portfolio-round6 / gatecensus notes (not read;
6 notes read: AUTHORITATIVE-edge-audit-final, collab-forward-method, R8-h119, validation-gate-landed, copilot-verdict-gates-review, GROUNDBREAKING-pod-equity-breakout).
Browser not used; /audit3 text came from saved render (audit_snapshots/render_audit3.txt).
