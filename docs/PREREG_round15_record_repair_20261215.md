# PREREG round 15 — record repair of round 14 + deterministic cross-verification (2026-12-15)

Cheapest unrun items from the honest backlog (post round 14):
- The round-14 log section was committed in a5c0656 as ONE escaped line (literal backslash-n
  sequences, no real newlines, appended at the file bottom instead of under the "newest
  section on top" header rule). The script and JSON artifact that section names
  (compute_round14_accumulated_dsr.py) were never generated or committed.
- FUTURES baseline 1.2858 (n=101, live intrabar ledger) remains the only research backlog item
  and needs live data; a state check determines whether it has unblocked.

Rules (fixed before computing):
1. Repair: unescape the round-14 section verbatim (literal \n -> real newline). No content is
   deleted. Append a "Round 15 post-hoc correction" block enumerating every change. Move the
   repaired section to its proper position (under the header, above round 13) per the file's
   own "newest section on top" rule.
2. Cross-verification against stored artifacts only (no re-running the sweep, no OOS tuning),
   exact JSON equality:
   - round8_perclass_dsr_20261214.json: equities dsr 0.7593, N=48, champion SPY
     trend_pullback 20/50/50, active_bars 16, T=300
   - round10_uniform5bps_dsr_20261214.json: equities dsr 0.7026, obs 1.972 @5bps,
     sr0 1.7739, original-cost obs 2.05, trial mean/std -0.1115/0.7847
   - round13_exact_fullgrid_dsr_20261214.json: equities N_exact 352, dsr_exact 0.2193,
     sr0_exact 2.2604, verdict string unchanged
3. Convention audit: the round-14 table cells "OOS SR 2.050", "trial SR mean/std
   -0.095 / 0.786", "sr0 (null max) 1.777" are checked against the values in rule 2; any cell
   matching neither the @5bps nor the original-cost convention is recorded as an unreproducible
   transcription defect (the round-14 script is lost), never silently corrected in place.
4. Live-ledger state check: mtimes of C:/Users/zerou/diag/strategy_lane/live_audit/*.json;
   if any intrabar futures data is newer than 2026-12-13 06:29 EST the FUTURES baseline item
   unblocks and a challenger pre-registration is queued (not run this round); otherwise the
   item is recorded as still blocked.

Pass rule: the repair is valid iff (a) no literal-escape sequences remain in the log, (b) the
section order is newest-on-top, (c) all corroborating checks (rules 2 + 4) pass. The round-14
headline (equities DSR @5bps = 0.7026, NOT_PROVEN) stands iff the rule-2 check against the
round-10 artifact passes; defect cells are documented, not edited.

No new hypothesis is computed; nothing is tuned on OOS data; paper only, zero capital.
