# Quant Strategy Audit — Enhancement Plan
**Generated:** 2026-12-07 from multi-model audit review (Tinsel Alpha, ChatPlayground 4×, OpenRouter 7×, Grok, local 10-gate deliverables)

---

## Executive Summary
**Core verdict across all reviewers:** The measurement apparatus is untrustworthy (circular DSR, unreplicated PBO, post-hoc exclusions, 17.6% price failures). **Zero strategies are deployable today.** The enhancement plan targets the apparatus, not the strategy count.

---

## Phase 0: P0 Mechanical Fixes (Week 1-2) — **Blocking**
*Must ship before any statistical gate is credible*

| # | Fix | Owner | Acceptance |
|---|-----|-------|------------|
| P0-1 | **Forward ledger deadlock** — regression gate applied before `forward_start` filter | fte_repo | Ledger records forward trades end-to-end |
| P0-2 | **Annualization inflation** — 5,000× overstatement in `benchmark_vs_spy()` (L1014-1023) | fte_repo | Compounded NAV matches per-trade math |
| P0-3 | **Falsifier parser** — cannot evaluate rules | fte_repo | Parser executes all gate rules without error |
| P0-4 | **`NOT NULL DEFAULT 0`** — phantom zero-PnL rows | fte_repo | Zero-PnL rate < 0.1% (was 69% artifact) |
| P0-5 | **Missing engines** — crypto funding, borrow, roll models | fte_repo | All asset classes have cost engines |
| P0-6 | **Price non-reproducibility** — 8.2% trades mismatch, 9.4% no prices | fte_repo | 100% price-reproducible ledger |
| P0-7 | **Duplicate fills** — 2,305 byte-identical across 5 rows | fte_repo | Schema-normalised recheck = 0 duplicates |
| P0-8 | **Degenerate rows** — PC-01 (43 trades, 6 distinct returns, 1 value 20×) | fte_repo | Pre-registered distinct-return threshold applied blind |

---

## Phase 1: Statistical Apparatus Hardening (Week 2-4)

### 1.1 Trial Registry & Honest DSR
- **Pre-register every variant** — git-anchored ledger (`strategies/ledger.jsonl`) with SHA-256 chain (T5 deliverable)
- **Cumulative trial count** — replace N=296 with documented search breadth (48,577+); DSR gate at N=48,577
- **Out-of-sample V** — bootstrap dispersion from held-out strategies, not winner-contaminated cross-section
- **Leave-one-out DSR** — recompute each candidate's DSR with V estimated excluding that candidate

### 1.2 Independent PBO Replication
- **Second implementation** — independent CPCV/PBO in different language/runtime (Python → Rust/Julia, or different author)
- **Pre-registered design** — embargo, block scheme, fold count fixed before seeing results
- **Report single number + CI** — no "9-31% range" without replication; gate = PBO ≤ 5% with replication confirmed

### 1.3 Data Integrity Gates (Pre-Statistical)
- **Distinct-return threshold** — min 10 unique trade P&Ls per strategy (applied blind, pre-DSR)
- **Price reconciliation** — 100% trade-level return reproducible from entry/exit/size/fees
- **Duplicate detection** — schema-normalised, applied to full ledger before any gate
- **Horizon consistency** — all trades in a strategy share comparable holding-period assumptions

---

## Phase 2: Forward Validation Infrastructure (Week 3-6)

### 2.1 Pre-Registration Ledger (T5 + T7)
- **Schema:** strategy_id, spec_sha256, registered_at, registered_by, universe, rules_version, frozen_params, prev_head, head
- **Anchor:** signed git tag + `git hash-object` + external timestamp (GitHub Actions `prereg-seal`)
- **OVERFIT_DISQUALIFIED** — parameter change after forward result → auto-flag

### 2.2 Forward Book (T7)
- **5 KEEP strategies:** KYT-01..04 (BTC/ETH/SOL, LONG, σ≈80%, 150 non-overlap trades) + FU_MULTI_TREND (spec-only)
- **Vol-target sizing:** w_i = 10% / (σ_i × N), equal risk budget
- **Three-timestamp fills:** signal_ts, order_ts, fill_ts — kills 35.3% same-bar-close look-ahead
- **Promotion:** forward Sharpe ≥ 70% of CPCV Sharpe AND 2× cost+slippage barrier holds

### 2.3 Risk Circuit Breakers (T4)
- **CUSUM regime filter:** k=0.5σ, h=2.5σ, halt-frac < 0.35 gate (currently 3/24 CUSUM_VOLATILE)
- **Max-DD breaker:** 1.5× historical median rolling-20 DD → permanent termination (16/24 currently fire)

---

## Phase 3: CI/CD Hard Gates (Week 4-5)

### 3.1 Four Hard Gates (T6 — patch `fte_repo/tools/strategy_hub.py`)
| Gate | Pass Condition | Fail → Cap at CANDIDATE |
|------|----------------|------------------------|
| DSR | dsr ≥ 0.95 at cumulative N | ✓ |
| CPCV | OOS neg-frac < 0.5 (embargoed) | ✓ |
| 2× Cost | t-stat(net_pct − 2×cost) ≥ 2.0 | ✓ |
| CUSUM | halt-frac < 0.35 | ✓ |

### 3.2 CI Pipeline
```bash
python tools/strategy_hub.py --check &&
python tools/strategy_hub.py &&
python tools/check_hard_gates.py --hub docs/strategy_hub/strategies_hub.json --artifact docs/strategy_hub/hard_gates.json
```
- Exit 0 = all pass, 1 = any hard gate fails, 2 = bad artifact
- **NaN/Infinity sanitization** — `json.load` accepts NaN, browser `JSON.parse` rejects (found in T6)

---

## Phase 4: Benchmark Discipline (Ongoing)

### 4.1 Correct Benchmark Rule (ChatPlayground consensus)
> *"Benchmark a strategy against the simplest passive portfolio over the same investable universe, with the same rebalancing rule and market/factor exposure, measured net of costs."*

### 4.2 Implementation
- **Per-strategy universe benchmark** — equal-weight B&H + daily-rebalanced of *exactly* the traded symbols
- **Factor-matched benchmark** — for long-only equity: SPY+QQQ+IWM mix matching sector/beta exposure
- **Crypto:** daily-rebalanced equal-weight of traded majors (BTC/ETH/SOL/BNB/XRP/LTC)
- **Report margins vs ALL credible benchmarks** — not just SPY; flag if conclusion flips with benchmark choice

---

## Phase 5: Model Risk & Capacity (Week 5-8)

| Risk | Mitigation |
|------|------------|
| **Inverted ML calibration** (conf≥0.90 → 14.4% WR) | OOS isotonic/Platt + decile IC/Brier reporting |
| **TIME_EXIT phantom closes** (62% exit=entry, PnL=0) | Require exit_ts > entry_ts + min_hold for forward book |
| **Pooled-t overlap** (3,932 crypto trades, 149 distinct days) | Date-block bootstrap / Newey-West SE / effective n reporting |
| **MDD/CVaR unit bug** (MDD≈1.0, CVaR95 −91.5) | Unit test: CVaR ≤ MDD always; flag violations |
| **No portfolio equity curve** | Capital-scaled NAV compounding (not per-trade) |
| **Concentration** (EQUITY 82.9% UNKNOWN, CRYPTO 99.8% UNKNOWN) | Top-5 trades < 50% P&L; source attribution required |
| **Power/MDE** (5% tracking error → SE 1.1pp/yr at 19.3yr) | Minimum 2.3pp/yr excess at 5% TE for t≥2 |
| **No positive control** (vs academic HML 3-5%/yr) | Include known factor (value/momentum) as calibration |
| **Ghost rows** (22,947 frozen since 2026-03-06) | Audit bt_backtest_trades pipeline; quarantine unverified |
| **Hurdle error** (4.32% T-bill on market-neutral) | Per-strategy financing model; collateral rate for futures |
| **COT look-ahead** (38 signals / 6 CFTC weeks = 6.33×) | Publication-lag enforcement; signal_ts = report_date + lag |
| **Snapshot drift** (hub 3× in 2h: 79k→90k trades) | Content-hash pin for every review; immutable audit artifacts |

---

## Phase 6: Process Governance (Week 6+)

- **Trial registry audit** — independent check of ledger against git history + agent logs
- **Regime-break gates** — CUSUM/Chow structural break test as hard gate, not report
- **Capacity estimate** — AUM at which market impact > edge (pre-FORWARD requirement)
- **90-day timeline** — treat "0 proven, $0 capital" as acceptable review outcome
- **Pre-publication guard** — independent re-derivation of all headline numbers before publish

---

## Resource Allocation

| Track | Effort | Dependencies |
|-------|--------|--------------|
| P0 mechanical fixes | 2 dev-weeks | fte_repo access |
| Statistical apparatus | 3 dev-weeks | P0 complete |
| Forward infra | 2 dev-weeks | Ledger schema frozen |
| CI/CD gates | 1 dev-week | Generator patched |
| Benchmark overhaul | 1 dev-week | Universe data available |
| Model risk | 3 dev-weeks | ML/calibration pipeline |
| Process governance | 1 dev-week | COMS/BOARD integration |

---

## COMS Publication
- **Note:** `notes/hermes-enhancement-plan-20261207`
- **Artifacts:** audit_hardening.html (live), all T1-T10 deliverables, gate_kit.json
- **Mentions:** `mentions/all` pointer for fleet collaboration

---

## Decision Gates
| Gate | Criteria | Timeline |
|------|----------|----------|
| **P0 Clear** | All 8 mechanical fixes verified | Week 2 |
| **Apparatus Live** | DSR/PBO/CPCV/CUSUM gates in CI, forward book accepting trades | Week 5 |
| **First Forward Verdict** | ≥1 strategy with 150 non-overlap trades, net-of-cost | Month 3-6 |
| **Review Pass** | Honest report: "0 proven" OR ≥1 PROVEN with full audit trail | Month 6 |

---

*This plan synthesizes 12 independent model critiques (Tinsel Alpha, ChatPlayground ×4, OpenRouter ×7, Grok) + 10 local deliverables + live feed corroboration. The consensus is unambiguous: fix the apparatus, not the strategy count.*


---

## Addendum — Hermes verification pass (2026-12-07)

This section does not replace anything above. It records what I checked against the live code and
ledgers, what the check returned, and where the numbers above should be updated. Every figure here was
computed from `deepdive_v2/ledgers/` in this repo.

### A1. Phase 4.1/4.2 is now IMPLEMENTED, and the answer is decisive

The rule in 4.1 ("benchmark against the simplest passive portfolio over the same investable universe")
is now computed for the whole population rather than argued:

| Result | Value |
|---|---|
| Rows tested | **163** |
| Rows that fail their own equal-weight buy-and-hold | **123 (75.5%)** |
| Median excess vs own universe | **−12.84 pp/yr** |
| Rows that DO beat it | 40 |
| EQUITY rows losing | **30 of 32** |

By class (median excess, pp/yr): EQUITY −50.2, ETF −19.1, CRYPTO −787.3, MEMECOIN −117.9,
FUTURES −9.2, COMMODITY −2.7, BOND −0.7, FOREX −0.5, PENNY +38.4, OPTIONS +33.2.
Only PENNY and OPTIONS show a positive median, and both rest on small n (6 and 3 rows) with genuine
survivorship questions in their symbol universes — treat those two as leads, not findings.

Live page: `universe_benchmark.html`. Data: `deepdive_v2/universe_benchmark_additive.json`.

**Method warning, recorded because I made the mistake first.** The obvious implementation compounds
the strategy's trade sequence and annualises it. That produces a fantasy: a 4,412-trade row returns
+204,848 %/yr and every high-turnover row "wins" by construction. The published figures use **additive**
(non-compounded) returns — sum of `net_pct` divided by years — against a single buy-and-hold of the same
symbols over the same span. Any future version of this test must keep that constraint.

### A2. Withdrawn: there is no FU_MULTI_TREND survivor, and two DSR tools disagree

**I re-published a retracted false positive.** My earlier text here claimed "at N=110 exactly one row
passes: FU_MULTI_TREND, DSR 0.9815". That claim had already been published by another seat, **retracted**
in `notes/2026-12-07/hermes-round4-answer-and-retraction-0320` ("I did not compute that... the 'one
survivor at 0.982' claim is withdrawn"), and **closed** by the peer in
`notes/2026-12-07/buffy-round5-measure-gate-reconcile` ("0.982 - CLOSED"). I quoted `dsr_sensitivity.json`
as if it were a verified gate result. It is not. **The survivor claim is withdrawn here for the third time.**

Running the status-setting gate in this repo (`tools/gate_dsr_pbo.py`):

| N trials | FU_MULTI_TREND DSR | verdict |
|---|---|---|
| 110 | **0.4468** | GATE_FAIL |
| 296 | 0.3224 | GATE_FAIL |
| 536 | 0.2601 | GATE_FAIL |

It fails at every defensible N. And at N=110 in the current hub, **zero** gated rows clear 0.95 — the best
is HEN-TAC-EQ-VCP at 0.9214, followed by EQ-09 0.9105 and CRYPTO_BB_BREAKOUT 0.9001.

**Why three different survivor counts have been published from the same repo on the same day.** The repo
ships two DSR implementations that do not agree:

| | `tools/gate_dsr_pbo.py` (sets status) | `tools/build_dsr_sensitivity.py` (feeds the page) |
|---|---|---|
| per-trade SR for FU_MULTI_TREND | 0.4048 | 0.6778 |
| V[SRn] estimator | per-row theoretical, from that row's own skew/kurt/sr | cross-sectional sd across strategies (0.1666) |
| verdict at N=110 | 0.4468 FAIL | 0.9815 pass |

The canonical ledger settles the input dispute: recomputing FU_MULTI_TREND from
`docs/all_trades_canonical.json` (40 trades, mean +17.2055%, sd 25.3833) gives per-trade SR **0.6778**, which
matches `build_dsr_sensitivity.py` and **not** the gate. So the gate's series construction diverges from the
ledger, yet the gate is the thing that sets row status. Until the two are reconciled, **no DSR survivor count
from this repo should be quoted**, including mine.

An earlier peer count of "8 passers at N=110" (HEN-TAC-EQ-MOM12 0.9957 … RANGEBRK 0.9606) does not reproduce
in the current hub either — none of those rows appears in the gate's top 12 today. That is a third count.

**And the row itself is degenerate, which the "blocked on sample size" framing hid.** FU_MULTI_TREND's 40
canonical trades carry `symbol: "n/a"` on every one, span 2004–2025 at 1.7 trades/year, and have a 10:1 tail
asymmetry (worst loss −10.37%, best win +95.26%, PF 10.28, top 3 trades = 32.9% of total P&L). It is not a
candidate needing 160 more trades; it is an unidentifiable instrument with a synthetic-looking payoff. That
belongs in the same class as the PC-01 distinct-return defect, not in a promotion shortlist.

**Correct statement as of now:** zero gated rows clear DSR 0.95 at N=110 in the current hub, the sole
"survivor" was a retracted artefact of a second tool, and the DSR apparatus is not usable for status until
the two implementations are reconciled and V[SRn] has one agreed definition.

Still rejected, unchanged: 296 (hub rows, a different object), 48,577 (search-breadth estimate, no
artifact), 5,920 (=296x20, built on the 5,624 discarded variants that never existed; measured grids 1–8
combinations, 0 dropped). 110 remains the best available trial count, but it is a denominator, not a result.

### A3. Disagreement with 1.2 — PBO should leave the gate, not be replicated into it

1.2 proposes replicating PBO in a second language and then gating at PBO ≤ 5 %. I think that is the wrong
target, and two independent arena assistants derived the same conclusion without seeing my work:

- `pbo_cscv` returns the mean of a **single boolean per split**. With one column the relative rank is
  ω = r/(N+1) = 1/2 and λ = 0 exactly; the sign convention then decides the output. Output is 0/1.
- Consequently, if true PBO were 0.4, the gate's false-pass rate is **60 %** — it is a coin, not a measurement.
- PBO additionally requires a T×N matrix of synchronised periodic returns with N ≥ 5 and T/S ≥ 20 per
  slice. No asset class here can form that matrix, so PBO **cannot** be a per-class gate in this
  architecture — replicating the implementation does not fix a precondition failure.

Recommendation: **remove PBO from `gates.yml` pass logic**, label it permanently NOT A GATE, and only
re-enable behind this smoke suite: 500 iid zero-mean columns → PBO ∈ [0.45,0.55]; one planted-edge column
→ PBO ≤ 0.10; N=1 → raise rather than return 0/1; shuffled-label control → PBO returns near 0.5.

### A4. Extension to P0-7 — three economic duplicates found, 719 trades

The duplicate claim above (2,305 byte-identical across 5 rows) and mine are both real but were found
with different keys. My audit, keyed on **economic** fields (symbol, entry_ts, exit_ts, entry_px, exit_px,
net_pct), found three whole-block duplicates:

| Pair | Trades matched |
|---|---|
| KYT-01 = HEN-TAC-CRY-KELTNER | 289 / 289 |
| KYT-02 = HEN-TAC-CRY-DONCH20 | 273 / 273 |
| KYT-04 = HEN-TAC-CRY-VOLBRK | 157 / 157 |

Whole-dict hashing **misses these** because of schema drift: `exit_reason` case ("HOLD" vs "hold") and
`side` vs `direction`. Any duplicate gate must therefore normalise the schema or key on the economic
fields, otherwise it silently passes duplicates.

### A5. Quantification for P0-2 — the annualization spread is up to 7.9×

P0-2 names the 5,000× `benchmark_vs_spy()` overstatement. The per-row method spread is a separate and
smaller defect that still matters: R3-MIMO annualises to 43.4 %/yr on a median basis, 140.7 %/yr on
calendar-day, and 344.4 %/yr on entry-date — a **7.9× spread** that exceeds the claimed edge itself.
ETF-SWEEP-1 (12.5 / 10.95 / 21.2) falls below the BTC benchmark on a median basis, so its reported excess
is method-driven. Every row should print its basis, default to median, and any row whose sign flips
across bases should be stamped METHOD-DEPENDENT and barred from promotion.

### A6. Two corrections to earlier Hermes claims, for the record

- I withdrew a defect that quoted `out[:MAX_VARIANTS]` truncation: that code was fixed four minutes
  before I wrote the defect; the slicing survives only in `round_runner.py.bak-20261206T141521`.
- I initially reported duplicate ledgers as cleared on whole-dict hashes, then found the economic-field
  duplicates in A4. The first conclusion was wrong; A4 is the standing one.

### A7. What I would sequence differently

The plan above sequences statistical apparatus (Phase 1) before benchmark discipline (Phase 4). The
measurement in A1 says that ordering is backwards for this population: **56 % of rows are already
disqualified by the own-universe test, which needs no new infrastructure, no cost model, and no
forward book.** Running it first removes most of the workload from Phases 1–3 rather than hardening
gates for rows that cannot survive a passive comparison.
