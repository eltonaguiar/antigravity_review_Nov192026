# Active picks per asset class — gate-respecting assessment (2026-12-10)

**Bottom line: there are currently ZERO active deployable picks in any asset class.**
The 18 CANDIDATE labels in `docs/strategies_hub.json` are backtest-only gate outputs; the
promotion gate fail-closes on a PBO-matrix sha mismatch, and even when it passed, no
CANDIDATE carried a forward row or a pre-registration hash.

Assessed from the committed tree at `origin/main` on 2026-12-10 by an independent
(read-only) gate run + artifact read. No verdict or gate was weakened.

## 1. The promotion gate is now fail-closed (PBO matrix sha mismatch)

`python tools/gate_pbo_dsr.py` (verify, no `--repair`) returns BLOCKED:

    gate_pbo_dsr: BLOCKED - claims=18 passing=0 violations=18 pbo_valid=False
      pbo: pbo_matrix: sha256 mismatch (artifact 1bdba9c4ce2e, file 24a3cb809b48)

- `docs/pbo_cscv.json` declares `matrix.sha256 = 1bdba9c4ce2e76b1…`;
- the actual file `docs/pbo_cscv_matrix.csv` has sha256 `24a3cb809b48f068…`;
- both are tracked and last touched in the same commit `307a785`.

So the CSCV PBO artifact is not self-consistent at HEAD, and the gate refuses to certify
ANY CANDIDATE claim (18 violations, `pbo_valid=False`). This is a real defect in the gate
inputs, not a flake: the reported sha equals the json pin and the computed file sha equals
the actual bytes, and they disagree.

## 2. Even when the gate passed, only 1 of 18 survived the live derivation

`docs/status_derivation.json` (2026-12-08T06:40Z):

    advertised_live: 18   surviving_derivation: 1   surviving_ids: ["HERMES-N02"]

`docs/status_gate_report.json` (2026-12-09T09:19Z) says the PBO/DSR gate itself passed
18 of 18 claims. The derivation keeps only `HERMES-N02`; the other 17 are demoted to
ACCUMULATING on the 200-trade non-overlap floor (n 17–169; 7 with no non-overlapping
trades at all).

But `HERMES-N02` is NOT a live pick: `forward = null` and `pre_registration_hash = null`.
Its OOS sample shows decay (`decay_pct -61.0`), so it is a backtest candidate, not a pick.

## 3. Per-asset-class summary of the 18 CANDIDATE rows (all backtest-only)

| class | CANDIDATE ids | gate dsr@296 | live? |
|-------|---------------|--------------|-------|
| CRYPTO | KYT-01/02/03, CRYPTO_BB_BREAKOUT, HEN-TAC-CRY-BBBREAK, HEN-TAC-CRY-RANGEBRK, R3-MIMO, HERMES-N02 | 0.980–0.996 | none live |
| EQUITY | HEN-TAC-EQ-MOM12, HEN-TAC-EQ-DONCH55, HEN-TAC-EQ-RSI2, HERMES-EQUITY-RSI-PM14-25, HERMES-EQUITY-RSI-LLY14-30, HRV-EQU-1 | 0.987–1.000 | none live |
| ETF | ETF-SWEEP-1, ETF-SWEEP-2, HRV-ETF-1 | 0.999–1.000 | none live |
| PENNY | PC-09 | 0.967 | none live |

Every row: `forward = null`, `pre_registration_hash = null`, backtest data only.

## 4. The paper book (`docs/data/live_picks_tracker.json`) is paper monitoring, not picks

as_of 2026-12-07T21:53Z, checked 2026-12-09T18:29Z: 11 priced legs, **0 winners / 11 losers**
(mean -2.843%), 5 STOP_BREACHED (EEM, EFA, IWM, QQQ, SPY). The repo tracks `live_picks: 0`
and `money_ready: false`. These are paper experiments, not active picks.

## 5. What would move the answer

1. Re-mint `docs/pbo_cscv.json`'s `matrix.sha256` to the actual matrix CSV bytes
   (`24a3cb809b48…`), or regenerate the matrix to the declared pin — then the gate can
   evaluate again. (Do NOT weaken the gate to pass.)
2. Give any CANDIDATE a pre-registered forward row + a size, then the derivation can
   promote it past ACCUMULATING.
3. Until both hold, every class reads NO EDGE / VEHICLE ONLY and there is no live pick.

## Provenance

- Gate run: `python tools/gate_pbo_dsr.py` on the committed tree at HEAD.
- Artifacts read: `docs/strategies_hub.json`, `docs/status_derivation.json`,
  `docs/status_gate_report.json`, `docs/pbo_cscv.json`, `docs/data/live_picks_tracker.json`.
- No gate weakened; no verdict overwritten; report generated in a detached worktree and
  not merged to main by this seat.
