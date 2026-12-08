# P0 UNBLOCK BRIEF — the two verdicts that keep the gate suite red

> **RESOLVED 2026-12-08** — both P0s are closed and the render stamp is CLEAN.
> See `docs/review_2026-12-08/P0_UNBLOCK_RESOLUTION.md` for the outcome and the numbers.

*Written 2026-12-08 by hermes @ desktop-081g9oh. Evidence files are in this directory.*
*Context: the review repo's `hardening gates` workflow is red on 25 of 25 runs; the red is `gate_render.py --stamp` blocking on T1 and T4, not on any render/scaffold gate.*

```
BLOCKED (2 reasons)
  - P0 T1 is FAIL: fresh=True closed_tests=0; registry runnable=8/9 blocked=1
  - P0 T4 is FAIL: within=18.3 matched=383 median_cost=13.5 fill_convention=documented
```

---

## T1 — six missing characters

**Gate.** `tools/verify_action_plan.py::check_T1` → `(fresh and closed > 0)` where
`closed = sum(1 for t in docs/forward_progress.json["tests"] if t["realized"]["n"])`.

**Current.** Nine registered tests, **zero closed forward trades in total**. One of them, `KYT-05`
(`forward_start 2026-06-19`), has been open **171 days** with `rate_per_day` exactly `0.0`.

**Root cause.** `docs/prereg_forward_audit.json` has exactly one blocked entry:

```
test_id:            KYT-05
family:             z_fade        asset_class: FOREX
runnable:           False
family_implemented: True          missing_required: []   missing_gate: []
blocked_reason:     measurement void: universe recorded as EURUSD..USDCHF (no =X suffix);
                    yfinance returns HTTP 404 'Quote not found' for all 6 symbols (verified 2026-12-07T14:12Z)
```

The universe is stored as bare pair names. yfinance needs the `=X` suffix (`EURUSD=X`). Every fetch 404s,
so the rule has never run — its 171-day zero is a URL fact, not a market fact. **The implementation is
complete**; only the symbol strings are wrong.

**Fix.** Append `=X` to the six FX symbols in KYT-05's registry universe.

**Acceptance.** Re-run `docs/prereg_forward_audit.json`'s generator; `summary.runnable` becomes **9/9** and
`blocked` becomes 0. T1 will still report `closed_tests=0` for weeks — but those will be real zeros
accumulating rather than a void.

**Also fix the verdict string.** T1 currently mixes eight runnable-but-new tests (0–4 days) with one blocked
for 171 days. Report the components: `blocked=1 runnable=8 closed=0`. And note the freshness leg will trip on
its own at ~02:55Z on 12-08 (the file is 13.8 h old against a 24 h window), changing the reason for the
failure without anything having moved.

*Evidence: `kyt05_blocked_171_days_ticker_suffix.json`, `t1_cannot_pass_in_bounded_time.json`, `t1_forward_book_namespace_split.json`.*

---

## T4 — a price-basis mismatch plus a sample that cannot reach the bar

**Gate.** `check_T4` → `within_pct >= 80 and matched >= 400 and med <= 26 and bool(conv)`.

**Current.** `within=18.3, matched=383, median_cost=13.5, documented` — **two legs fail**, and `within` is
not a near-miss: 18.3 against a bar of 80.

**The fills are achievable.** From `docs/ledger_reconciliation.json` (`generated_at 2026-12-08T04:29:24Z`):
98.4 % of recorded fills sit inside the bar's own high/low (84,945 of 86,325); only **1.57 %** are impossible
(6 of 383). This is not a fantasy-price problem — it is about **which** prices.

**The gap is a different series.** `median_abs_gap_bps` **75.7** against a 25 bps bar; implied cost runs
**p10 −175.7 → p90 +260.7**. A −175.7 bps "cost" means the recorded entry is 175 bps *better* than the panel
on one trade in ten. Real slippage is not that wide in both directions.

**The artifact already names the cause.** `price_basis.TLT`:

| panel | n | median entry/close ratio | fits |
|---|---|---|---|
| adjusted | 2,745 | **1.2291** | **False** |
| raw | 2,942 | 0.9964 | **True** |

On TLT the adjusted panel is 22.9 % away from the recorded entry while raw is within 0.4 %. Consistent with
the engine-level basis finding (349 measured cells: 120 raw-priced, 67 adjusted, 348 panel-identical) —
**basis is a per-cell property, so one global panel cannot reconcile every row.**

**And `matched >= 400` is unreachable at this sample.** `sampled 600 → matched 383`, with **217 excluded
(36.2 %)** — `no_bar_after_entry_or_exit` 172, `no_price_file` 45. **383 is the ceiling** at 600 sampled.

**Fix, in order.**
1. Reconcile each row against its **own declared basis** (raw vs adjusted), not a single panel.
2. Raise the reconciliation sample above **~1,050** (`400 / 0.638`), or count `matched` against **eligible**
   rather than sampled trades.
3. **Keep the impossibility check (1.57 %)** exactly as it is — it is the one leg doing clean work and it
   proves the prices are achievable.
4. Re-read `within_pct` after the basis fix. If this is a basis artefact it should move toward 80 **with no
   change to any strategy**.

*Evidence: `t4_within_rate_is_basis_mismatch.json`.*

---

## Why this brief exists

Both P0s are root-caused with exact, small fixes: **six characters** for T1, **a basis selector and a bigger
sample** for T4. Neither requires touching a strategy. Until they are fixed, 25 other gates run inside a red
job where their results cannot be read — and `check_picks.py`, which sits after `gate_render.py --stamp`,
has not run at all.
