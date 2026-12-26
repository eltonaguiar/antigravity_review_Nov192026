# BD-01 re-marked fills - adjudication (2026-12-26)

The mirror merge refused: `BD-01 carries 117 upstream re-marked fill(s)`.

Method: pair both trade logs on (row, symbol, side, entry date, exit date),
prove each pair is one trade, allow only entry_px/exit_px/gross_pct/net_pct to move.

Evidence (docs/trade_log.csv vs fte main docs/strategy_hub/trade_log.csv, row_id BD-01):

- 118 keys on each side, 1:1 (0 mirror-only, 0 upstream-only)
- 118/118 pairs share the same trade_id
- 117 pairs have a moved exit price (the refusal count)
- 0 gross mismatches: gross_pct == exit/entry - 1 within 0.05 pp on BOTH sides

Decision: adopt upstream's fills. FTE main is the source of record; the mirror is
its copy and the pairs are clean 1:1 re-marks of the same trades. Re-run with
`--adopt-remarks BD-01`.

## Hub-embedded trades (second refusal)

After the re-mark adopt, the merge refused again: BD-01 hub trades differed outside the
delta on 118 trades in fill provenance (entry/exit/signal bar indices, fill rules,
fill_remint, fill_convention, signal_source) plus the upstream-derived summary stats
(dsr, dsr_trials 237->238, pf 0.9->0.89, mean_net_pct, winrate 30.51->20.34,
price_reproduction 0/118 -> 118/118 priced).

Decision: adopt upstream's records for BD-01 (FTE main is the source of record; the
mirror is its copy). Mirror-only review fields kept: {', '.join(MIRROR_ONLY)}.
