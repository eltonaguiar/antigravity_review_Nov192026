#!/usr/bin/env python3
"""DSR / PBO hard gate for the strategy hub."""
from __future__ import annotations

import hashlib
import json
import math
import sys

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

from multiple_testing import deflated_sharpe  # noqa: E402
import dsr_disclosure as rule_dsr  # noqa: E402

HURDLE_DSR = 0.95
GATED_STATUSES = {"CANDIDATE", "ACCUMULATING", "OBSERVE", "GATE"}


def resolve_trials(hub: dict, override: int | None) -> tuple[int, str]:
    """N must be the number of trials EVER evaluated, not the number of rows currently in the table.

    freebuff measured this exact defect in the sibling repo (sharpe_metrics.py took no trial count at all,
    so its "canonical" DSR could not deflate) and it applies here: len(strategies) is a snapshot of the
    hub, while the audit trail of what was actually run lives in docs/trial_registry.jsonl.
    """
    if override:
        return override, "cli --trials"
    # N must count INDEPENDENT evidence, not log rows. docs/evidence_dedupe__e7b2.json collapses the
    # 536 registry rows onto distinct (family, params_hash) payloads; using rows over-penalises every
    # candidate (4.87x inflated denominator on 2026-12-07).
    dedupe = REPO / "docs" / "evidence_dedupe__e7b2.json"
    if dedupe.exists():
        try:
            d = json.loads(dedupe.read_text(encoding="utf-8"))
            n = d.get("n_distinct_family_params")
            reg = REPO / "docs" / "trial_registry.jsonl"
            rows_now = sum(1 for _ in reg.open(encoding="utf-8")) if reg.exists() else None
            stale = d.get("n_rows") is not None and rows_now is not None and d["n_rows"] != rows_now
            if stale:
                print("gate_dsr_pbo: WARNING dedupe snapshot is stale (%s rows in snapshot, %s in registry) - "
                      "regenerate docs/evidence_dedupe__e7b2.json; falling back"
                      % (d.get("n_rows"), rows_now))
            elif isinstance(n, int) and n > 0:
                return n, "docs/evidence_dedupe__e7b2.json:n_distinct_family_params (evidence-based, rows match registry)"
        except (ValueError, OSError):
            pass
    summary = REPO / "docs" / "trial_registry_summary.json"
    if summary.exists():
        try:
            d = json.loads(summary.read_text(encoding="utf-8"))
            n = d.get("n_enumerated")
            if isinstance(n, int) and n > 0:
                return n, "docs/trial_registry_summary.json:n_enumerated"
        except (ValueError, OSError):
            pass
    n = len(hub.get("strategies") or []) or 1
    print("gate_dsr_pbo: WARNING no trial registry; falling back to hub row count - "
          "this understates N and inflates DSR")
    return n, "hub row count (fallback)"


def main() -> int:
    argv = sys.argv[1:]
    # accept "--trials N" as well as "--trials=N": the space form used to hit argparse and exit 2,
    # which silently fell back to the default N and made every N look identical
    if "--trials" in argv:
        i = argv.index("--trials")
        if i + 1 < len(argv):
            argv = argv[:i] + ["--trials=" + argv[i + 1]] + argv[i + 2:]
        else:
            argv = argv[:i]
    args = [a for a in argv if not a.startswith("--")]
    override = None
    for a in argv:
        if a.startswith("--trials="):
            raw = a.split("=", 1)[1]
            try:
                override = int(raw)
            except ValueError:
                print("gate_dsr_pbo: --trials=%r is not an integer" % raw)
                return 2
            if override < 1:
                print("gate_dsr_pbo: --trials must be >= 1 (got %d)" % override)
                return 2
    hub_path = Path(args[0]) if args else REPO / "docs" / "strategies_hub.json"
    if not hub_path.exists():
        print(f"gate_dsr_pbo: hub not found: {hub_path}")
        return 2

    hub = json.loads(hub_path.read_text(encoding="utf-8"))
    ledger_path = REPO / "docs" / "all_trades_canonical.json"
    ledger_name = ledger_path.name if ledger_path.exists() else None
    ledger_sha = hashlib.sha256(ledger_path.read_bytes()).hexdigest() if ledger_path.exists() else None
    strategies = hub.get("strategies") or []
    n_trials, n_source = resolve_trials(hub, override)
    leaderboard = hub.get("class_baseline_leaderboard") or []

    failures = []
    evaluated = 0
    per_row_var = []   # the V each row's DSR was actually deflated with
    for row in leaderboard:
        status = (row.get("status") or "").strip()
        if status not in GATED_STATUSES:
            continue
        t = row.get("t")
        n = row.get("n")
        if not isinstance(t, (int, float)) or not isinstance(n, (int, float)) or n < 2:
            continue
        t, n = float(t), float(n)
        sr = t / math.sqrt(n)
        try:
            dsr = deflated_sharpe(sr, n_trials, n)
        except ValueError:
            continue
        evaluated += 1
        # deflated_sharpe(sr, N, n) with the default skew=0/kurt=3 uses
        # var_sr = (1 - skew*sr + (kurt-1)/4*sr^2)/(n-1) = 1/(n-1) as the
        # dispersion of trial Sharpes.  Record it: that V, not some other
        # seat's, is what this gate's count is conditional on.
        per_row_var.append(1.0 / (n - 1.0))
        # 1 - DSR is NOT PBO. PBO is estimated from the relative out-of-sample ranks of the selected
        # strategy across CSCV splits of the trial-return matrix, which this gate does not have.
        dsr_complement = 1.0 - dsr
        pbo, pbo_status = None, "unavailable: needs CSCV on the trial-return matrix"
        if dsr < HURDLE_DSR:
            failures.append({
                "id": row.get("id"),
                "name": row.get("name"),
                "status": status,
                "n": n,
                "t": round(t, 3),
                "sr_obs": round(sr, 4),
                "dsr": round(dsr, 4),
                "dsr_complement": round(dsr_complement, 4),
                "pbo": pbo,
                "pbo_status": pbo_status,
                "hurdle": HURDLE_DSR,
            })

    # A survivor count is only emitted with the dispersion, trial count and construction
    # that produced it.  With zero evaluated rows there is no basis, so there is no count.
    survivor_count = None
    survivor_basis = None
    if evaluated == 0:
        print("gate_dsr_pbo: survivor_count NOT EMITTED - 0 gated rows evaluated, so no basis "
              "(V, SD, N, construction) exists for a count")
    else:
        per_row_var.sort()
        v_med = per_row_var[len(per_row_var) // 2] if len(per_row_var) % 2 else (
            per_row_var[len(per_row_var) // 2 - 1] + per_row_var[len(per_row_var) // 2]) / 2.0
        survivor_basis = {
            "v": v_med,
            "sd": math.sqrt(v_med),
            "n": [n_trials],
            "construction": "row-variance",
            "construction_text": ("SR0(N) = sqrt(V_row) * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))]; "
                                  "V_row = (1 - skew*sr + (kurt-1)/4*sr^2)/(n-1) = 1/(n-1) at the "
                                  "default skew=0, kurt=3; DSR = Phi((sr-SR0)*sqrt(n-1)/denom)"),
            "v_definition": ("per-row variance of the Sharpe estimator, median across the %d evaluated "
                             "rows (range %.6g .. %.6g); NOT a cross-sectional dispersion of trial "
                             "Sharpes" % (evaluated, per_row_var[0], per_row_var[-1])),
        }
        rule_dsr.require_basis(survivor_basis, context="DSR survivor count (gate_dsr_pbo)")
        survivor_count = evaluated - len(failures)
        print(rule_dsr.basis_line(survivor_basis))
    print(f"gate_dsr_pbo: N trials = {n_trials} ({n_source}), gated rows evaluated = {evaluated}, "
          f"failures = {len(failures)}"
          + ("" if survivor_count is None else f", survivor_count = {survivor_count}"))
    print("gate_dsr_pbo: PBO unavailable here - 1-DSR is reported as dsr_complement, not as PBO")
    for f in failures:
        print(
            f"  GATE_FAIL {f['id']} ({f['name']}) status={f['status']} "
            f"n={f['n']} t={f['t']} sr={f['sr_obs']} DSR={f['dsr']} 1-DSR={f['dsr_complement']}"
        )
    if True:  # always write: a missing report must not be readable as "all passed"
        out = hub_path.with_name("dsr_pbo_gate_report.json")
        out.write_text(
            json.dumps({
                "generated_at": hub.get("generated_at"),
                "n_trials": n_trials,
                "n_source": n_source,
                "inputs": {
                    "hub": str(hub_path.name),
                    "hub_generated_at": hub.get("generated_at"),
                    "hub_rows": len(strategies),
                    "hub_sha256": hashlib.sha256(hub_path.read_bytes()).hexdigest(),
                    "ledger": ledger_name,
                    "ledger_sha256": ledger_sha,
                },
                "pbo_is_not_dsr_complement": True,
                "note": "dsr_complement is 1-DSR. It is NOT PBO. PBO needs CSCV on the full trial-return matrix and is unavailable here.",
                "hurdle_dsr": HURDLE_DSR,
                "evaluated": evaluated,
                "survivor_count": survivor_count,
                "survivor_count_basis": survivor_basis,
                "failures": failures,
            }, indent=2),
            encoding="utf-8",
        )
        print(f"gate_dsr_pbo: report written to {out}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
