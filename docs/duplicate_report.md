# Duplicate-ledger report

Generated 2026-12-07.

Keyed on ECONOMIC fields (symbol, entry_ts, exit_ts, entry_px, exit_px, net_pct), because whole-dict hashing misses duplicates that differ only by schema drift (`exit_reason` case, `side` vs `direction`).

- Ledgers scanned: 188
- Duplicate sets: 4
- Redundant ledgers: 4
- Duplicate trades: 965
- Same trades re-priced under a different cost model: 1 set(s)

| Canonical | Members | Trades each | Exact economic matches | Non-economic fields that differ |
|---|---|---|---|---|
| HEN-TAC-CRY-BBBREAK | HEN-TAC-CRY-BBBREAK, KYT-03 | [246, 246] | 246 | exit_reason, side, sl_px, tie_break |
| HEN-TAC-CRY-DONCH20 | HEN-TAC-CRY-DONCH20, KYT-02 | [273, 273] | 273 | exit_reason, side, sl_px, tie_break |
| HEN-TAC-CRY-KELTNER | HEN-TAC-CRY-KELTNER, KYT-01 | [289, 289] | 289 | exit_reason, side, sl_px, tie_break |
| HEN-TAC-CRY-VOLBRK | HEN-TAC-CRY-VOLBRK, KYT-04 | [157, 157] | 157 | exit_reason, side, sl_px, tie_break |