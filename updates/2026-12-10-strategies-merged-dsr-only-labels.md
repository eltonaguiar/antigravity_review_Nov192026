# 2026-12-10 - strategies_merged.html called a DSR screen "VALIDATED"

## What was overclaimed (issue #51, point 1)

Eight chips on `docs/strategies_merged.html` read `VALIDATED` with the tooltip "Passed gate at N=110", and the page legend
said:

> Status: green = VALIDATED at N=110 (DSR>=0.95); amber/red = NOT_VALIDATED.

The repo's own gate ladder (README section 6) is DSR>=0.95 **plus** PBO<=0.10, WFE>=0.60, alpha-t>=3.0, breakeven>=4x,
capacity>=5x, MinTRL. On this page only DSR is measured; the other five are absent, and `VETTING/STATUS` records zero endorsed
alpha picks. Five of the passers also fall below 0.95 at N=296. Calling that "VALIDATED" is a claim the data does not support -
the exact failure mode this corpus exists to catch.

## What changed

| before | after |
|---|---|
| chip `VALIDATED`, title "Passed gate at N=110." | chip `DSR-ONLY`, title "DSR&gt;=0.95 at N=110 only. PBO, WFE, breakeven, capacity, MinTRL and costs-x2 are NOT measured, so this is a screen, not a validation, and not a pick." |
| legend "green = VALIDATED at N=110 (DSR>=0.95)" | legend "green = **DSR-only screen** passed at N=110 ... **not measured**, so this is not validation and not a pick; amber/red = NOT_VALIDATED (the DSR screen itself failed)" |
| `NOT_VALIDATED` title "Failed gate at N=110" | "... - the screen itself failed. Distinct from 'not yet measured'." |

## How it was verified

Mechanical counts before and after, because a text substitution across 165 KB of HTML is exactly where an over-eager replace
does damage:

| measure | before | after |
|---|---|---|
| `>VALIDATED<` chips | 8 | **0** |
| `>DSR-ONLY<` chips | 0 | **8** |
| `NOT_VALIDATED` occurrences | 90 | **90** (untouched) |
| `<tr>` rows | 153 | **153** |

`NOT_VALIDATED` contains the substring `VALIDATED`, so the replacement targeted the exact chip text rather than the word. No
Python, JS, JSON or Markdown file in the repo references `VALIDATED` (checked across 2,161 blobs), so nothing consumes the old
label.

## Not done - still open in #51
- point 2: pulse headlines quoting ~6 bp beside cost sections admitting ~30 bp still need recorded-cost caveats;
- point 3: the snapshot divergence (banner 106,790 vs gate-pane tail 106,781) is a stale generated pane, not a labelling fix -
  it needs the gate pane regenerated, which is a different pipeline.
