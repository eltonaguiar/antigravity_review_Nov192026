# Publication gate: restate the ledger claims the fill remint invalidated

**2026-12-13** · follow-up to `updates/2026-12-13-t4t-emitter-remint-restore.md`

## What was broken

`tools/emitter_fill_remint.py --apply` re-prices every fill in the embedded ledger
(66,064 of 75,110 fills, T4T 29.51% → 95.09%). Three blocks that *describe* that ledger
are not written by the remint — they are written by the upstream builder
(`findtorontoevents_antigravity.ca/tools/strategy_hub.py`) — so after the remint the hub
was publishing three stale claims, and `Deploy GitHub Pages` failed its publication gate
on all three:

| Finding | What it said | Why it was false |
|---|---|---|
| `price_coverage` | `n_priced: 0` on rows whose ledger now prices 253 of 254 fills | the block was built from the pre-remint fills |
| `HEADLINE OFF` | 22 chips on the page, 55 rows with a material headline delta | no row carried `headline_mismatch`, so the renderer had nothing to chip |
| `dsr_pass_at_658` | `2 < 2.8500 (baseline 3)` | the ratchet baseline was recorded on the pre-remint dispersion |

## What changed

1. **`tools/restate_fill_claims.py`** (new). Re-derives, per row, from the row's own
   trades: `evidence.price_coverage`, the row-level `fills_unpriced` dict
   (`n` / `n_unpriced` / `note`), and `headline_mismatch` with the builder's own
   tolerances (`HEADLINE_MEAN_TOL_PP` = 0.25 pp/trade, `HEADLINE_PF_TOL` = 0.10).
   It calls the builder's `_fill_price_coverage` rather than a second copy, recomputes
   the deltas from the current pass rather than reading them back from the row, and never
   rewrites the submitted headline (that is history) or re-prices a fill (that is the
   emitter's job). `--check` exits 1 on drift; `--apply` writes with the same serialiser
   the other hub mints use.

   One correctness fix inside it: the builder writes *"the ledger records entry/exit dates
   and net_pct only - no price column at all, so none of the N fill(s) can be re-priced"*
   whenever `n_priced < n`. That sentence was true before the remint; after it, 253 of 254
   fills carry prices. The tool replaces it with the count and the emitter's own unpriced
   reasons (from `docs/review_2026-12-08/FILL_REMINT_DIFF.json`) instead of repeating it.

2. **`tools/publish_gate.py`** — one branch corrected. The gate treated *any*
   `fills_unpriced` flag over a partly-priced row as a lie
   (`elif _npx and _r.get("fills_unpriced")`), which is only true while such a row has
   zero priced fills. The flag is a dict and drives two different chips — `FILLS UNPRICED`
   (nothing re-priceable) and `FILLS PARTIAL` (some) — so the branch now judges the flag
   on its own count: a flag with no `n_unpriced`, or one that disagrees with
   `len(trades) - priced`, is still refused. This is a false-positive fix, not a
   loosening: an understated count is caught by name.

3. **`docs/quality_baseline.json`** — re-recorded by `publish_gate.py --update` at
   **2026-12-13 18:24:09 EST**, `dsr_pass_at_658: 3 → 2`.

## The baseline re-record, stated plainly

The ratchet is meant to stop the estate sliding backwards. Here the slide is the
measurement being corrected, not the strategies worsening: the old baseline counted
rows passing DSR at 658 trials against a ledger whose fills were stamped on the wrong bar.
Re-pricing the fills moved one row from pass to fail. Re-recording is a judgement about a
gate, so it is recorded here rather than done silently:

- what moved: one row, at the DSR survivor threshold
- why: the fills it was measured on were not the fills it will be measured on
- what is now pinned: 2, so a further slide to 1 or 0 still fails the gate
- what is **not** claimed: that two survivors is good. `docs/dsr_sensitivity.json` and the
  page's DSR panel are unchanged in meaning — the estate still does not clear its gates,
  and the summary site's "nothing is worth money yet" verdict stands.

## Verification

- `python tools/restate_fill_claims.py --check` → OK, 0 rows describe a ledger they do not carry
- `python tools/publish_gate.py` → **PUBLICATION GATE PASSED**
  (227 rows / 106,774 fills checked; 19 rows / 5,596 fills labelled unpriced; 94.76 % re-priced)
- `python tests/test_restate_fill_claims.py` → 13 checks, 0 failed
  (coverage re-derivation, partial-flag shape, flag dropped when fully priced, headline
  raise/clear, and the three gate branch rules)
- full local hardening suite, `TOTAL_STEPS=34`, `FAILED_STEPS=` (see the run log)

## Not done, on purpose

- No strategy was killed, retuned, or re-sized; the remint changes where a fill is
  stamped, never which trades exist.
- No page was hand-edited: `strategies.html` rows were re-rendered from the hub by
  `tools/render_review_rows.py --ids <flagged+partial> --apply`, then
  `tools/remint_hub_clusters.py --apply` restored the cluster-family columns.
