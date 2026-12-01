# Methodology cross-check — 2026-12-01

Four independent free-model backends reviewed the five agents' methods. The question was adversarial:
name the strongest defects, rank trustworthiness, identify unsupported claims, and name the one
measurement all five miss. This document records what they said, what is verified against the filed
dossiers, and what is wrong in their critiques.

## Sources (served model recorded, not the request string)

| # | Command | Served model | Bytes | SHA-256 (16) |
|---|---|---|---|---|
| 1 | `askfreellmapi --model auto` | `agnes-3.0-flash` | 6,123 | `8a11950f21bfbda2` |
| 2 | `askfreellmapi --model auto:fast` | `qwen/qwen3.8-27b` | 4,873 | `0b930298329c0fce` |
| 3 | `askg4f` | `nvidia/nemotron-3-ultra-550b-a55b:free` | 2,015 | `d3d554302d1a7548` |
| 4 | `ask_free_ais.py --ollama-only --models qwen3:8b` | `qwen3:8b` | 1,267 | `754da9dec92222ea` |

Prompt files: `crosscheck_prompt_full.txt`, `crosscheck_prompt_short.txt`. Raw answers are in the
scratch directory with those hashes. The same prompt was used for 1, 2 and 4; g4f required the short
version (HTTP 400 on the long one).

## Consensus defects

### 1. No true prospective forward test — 4/4 sources

Every source put this first or second. It is correct and already verified:

- `reports/ml_live_predictions.jsonl` has 11 rows, all with `as_of` before `created_at` (2026-11-27/29
  vs 2026-11-30/12-01). Backfilled, not prospective.
- `reports/paper_trade_live.jsonl` has 0 rows.
- Copilot ETF clock: n=0. Buffy ETF clock: n=0. Kilo FX: 5 open, 0 closed, 0 priced.
- Antigravity H-201 is the only forward pod, at day 15/20 — partial, not a completed record.
- Zoo's crypto pod has 5 real closed forward rows, but they belong to its own pre-registered pod, not
  to an endorsed pick, and the VWAP slot is halted at 11.52% drawdown.

One nuance the critics missed: "no forward test" is true of *completed* records, but not literally true
for Antigravity (partial pod) or Zoo (a different pod). The accurate statement is: **no endorsed pick has
a completed prospective record.**

### 2. Selection/overfitting control is uneven — 3/4 sources

The critics overgeneralised; the filed evidence is more specific:

| Agent | PBO status (filed) | Critic claim | Verified? |
|---|---|---|---|
| Copilot | Measured; best PBO 0.443 (ETF), per-class PBO reported | "measured only one model" | **Partly false** — per-class PBO is in the dossier |
| Kilo | PBO 0.11–0.52 in the class table | "no PBO mentioned" | **False** — values are filed |
| Zoo | No PBO; only a 98.2nd-percentile ranking null | "no PBO" | **True** |
| Antigravity | No formal PBO; bootstrap/FDR/calendar nulls | "no PBO" | **True** |
| Buffy | Explicitly `UNMEASURED` for STOCKS | "PBO unmeasured" | **True** |

So the real gap is Buffalo (stocks) and Zoo (all classes), not "all five." A critic that asserts Kilo
has no PBO did not read the table it was given; treat its other specific claims with caution.

### 3. Cost models are static, not distributions — 3/4 sources

All three named a variant of this: static bps bands, 1-minute bar-range upper bounds, or a $25k ticket
size are point assumptions, not a distribution of realized slippage. The filed dossiers do not contain
trade-level fill distributions anywhere. This is a real defect: a net-return lower bound computed with a
point cost is not a lower bound under cost variance.

Cheapest test: record realized fills for the next 30 trades and compare the cost distribution to the
assumed band. Until then, label every net figure `cost-assumption`, not `net`.

### 4. Statistical significance is not economic value — 2/4 sources

The sharpest specific claim: Copilot's H-266 AUC 0.6155 measures classification quality, not PnL. A
model can have a high AUC and lose money after costs. This is correct. The same applies to Buffy's
DSR 0.9469: it is a deflation statistic, not an expected return, and framing it as "almost passed"
invites over-reading. The registry status should remain `PROVISIONAL`, not "near-validated."

### 5. The 0/21 kill count may reflect missing inputs, not a clean null — 1/4 sources

Antigravity never filed the required ten-class dossier. Its 0/21 result is therefore an audit of
whatever families it actually ran, not a complete cross-asset null. The kill is still meaningful for the
families it did test; it is not evidence that all 21 were tested under the filing schema.

## Where the critics disagreed

### Most/least trustworthy

- **Most trustworthy: Antigravity — 3/4 sources.** Reason given: it killed its own hypotheses and
  applied BH-FDR/calendar nulls rather than publishing a near-pass. One source (Ollama) agreed.
- **Least trustworthy: split.** Two said Buffy (unmeasured PBO, zero forward records); one said Kilo
  (post-hoc cost retraction, no forward ledger). One said Buffy. No consensus; the split is itself
  informative — Buffy and Kilo are the two with a near-gate result and no prospective record.

### The one missing measurement

No consensus, which is useful:

| Source | Proposed missing metric | Verdict |
|---|---|---|
| agnes-3.0-flash | Absolute expected profit per unit of capital after all frictions | Useful; overlaps net return, but makes the economic hurdle explicit |
| qwen/qwen3.8-27b | Realized transaction-cost distribution / slippage variance | The most actionable; directly fixes defect 3 |
| nemotron-3-ultra | Conditional strategy turnover — edge decay conditional on being selected | Novel; testable, but not the first-order gap |
| qwen3:8b | Forward out-of-sample performance | True but redundant with defect 1 |

Adopt the first two as mandatory: **net expected profit per unit of capital** and **realized cost
distribution**. Treat conditional turnover as an optional second-order metric.

## What is verified and what is not

Verified:
- 0/11 tracker rows are prospective (`as_of` < `created_at`); `paper_trade_live.jsonl` is empty.
- H-272 is `NO_INCREMENTAL_SKILL` in the registry; persistence R² 0.958–0.984 beats the model.
- Buffy's STOCKS PBO is unmeasured.
- Copilot's ETF PBO 0.443 and Kilo's per-class PBO values are filed.
- Antigravity has no filed ten-class dossier.

Not verified / wrong:
- "Kilo has no PBO" — false; values are in the table.
- "Copilot measured PBO for only one model" — false; per-class PBO is filed.
- "All five have no forward test" — true only for completed records; Antigravity has a partial pod and
  Zoo has a different pod's closed rows.
- The claim that Zoo's bar-range costs are "too conservative" is assertion, not measurement; no source
  supplied a distribution to compare against.

## Actions

1. Add realized-fill cost distributions for the next 30 paper trades; until then label net figures
   `cost-assumption`.
2. Run CSCV PBO for Buffy STOCKS (N=29) and Zoo's top class; publish the number or `UNMEASURED`.
3. File Antigravity's ten-class dossier; otherwise its 0/21 is an incomplete null.
4. Map H-266 to a tradable exposure rule with a persistence-direction baseline before any further
   "provisional edge" language.
5. Keep every forward clock labelled by its true status: `PLANNED`, `OPEN`, `UNPRICED`, `CLOSED`; no
   backfilled row may be called forward.

## Bottom line

The four models converged on the one thing that matters: the methodology is mostly sound, and the
forward evidence does not exist yet. Their secondary critiques split between selection bias, cost
distributions, and economic value — all three are worth fixing, but none of them turns a paper result
into a forward-validated edge. The correct current verdict remains: **0 investable picks, 0 completed
prospective tests, H-272 rejected, H-266 provisional.**

## Second panel — `/consult_multi` + FreeLLMAPI (2026-12-01)

A second review asked whether any agent has a **reproducible net-positive edge**, using the exact FX
row and the other candidates.

Provider status: `consult_multi --doctor` returned **1/14 alive** (deepinfra); groq 404, nvidia 410,
cerebras 404, together 401, fireworks 404, github_models DNS failure, huggingface 402, gemini 429,
cloudflare 429, nous 404, mistral 429, aimlapi 403, hypereal 402. A FreeLLMAPI call (`agnes-3.0-flash`)
answered the same prompt.

Both answers agreed on the verdict: **no claim is a reproducible net-positive edge.**

- FX `cdl_hammer__signlearned`: the published row is net +4.28 bp **per observation** at a 3.0 bp
  round-trip assumption (`gross_bp 4.55`, `net_bp 4.28`, `gross_bp_per_event 38.77`, `n_events 2,412`,
  `event_rate 0.118`). Antigravity's own independent re-implementation produced **+0.61 bp per event,
  t 0.16–0.78, event rate 4.4%** and a median excess of +1.85 bp. At the estate's measured FX cost of
  7.533 bp, that replication cannot break even.
- H-266: AUC 0.6155 is classification quality, not PnL; no forward test.
- H-272: below persistence; rejected.
- Kilo AUDJPY: DSR 0.815 < 0.95, feed dead, no forward.
- Buffy: DSR 0.9469 < 0.95, PBO unmeasured, forward n=0.
- ETF: beta, not alpha.

One reviewer error, discarded: deepinfra claimed the restatement gap implied “−76.8 bp” by
multiplying the gap into the net edge; that arithmetic is not meaningful. The FreeLLMAPI answer's
conclusion was correct, though its “4.28 + 7.533 = 11.813 bp gross requirement” framing mixes a
per-observation net with a per-trade cost; the replication gap settles it without that step.

Replication sufficiency: **insufficient**. The FX rule lacks the exact detector thresholds, the
sign-learning specification, the forward-return construction, and the data snapshot; that is why the
author's own reimplementation diverges 60×. H-272/H-266 are reproducible enough to test (and both
fail economically), but no agent has supplied a complete, independently runnable strategy spec.

