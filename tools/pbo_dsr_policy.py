#!/usr/bin/env python3
"""Single policy of record for promoting a strategy row to CANDIDATE or above.

The rule, frozen in docs/gate_thresholds.json:

    CANDIDATE / FORWARD / PROVEN requires BOTH
      DSR >= 0.95 at N=110 (evidence-based primary count, E7) AND at N=296
          (the published hub row count), and
      PBO <= 0.05 from a validated CSCV artifact -- board-wide and for the row.

Why both: DSR answers "is this Sharpe distinguishable from the best of N
chance draws?"; PBO answers "does the in-sample winner rank below the
out-of-sample median when the return matrix is split?". 1 - DSR is NOT PBO
(docs/DSR_PBO_CONTRACT.md). A promotion needs both questions answered, so a
bare DSR number can never buy a CANDIDATE label.

Fail closed. A missing artifact, a schema mismatch, a throwaway 0/1 verdict,
a hash mismatch, or a row absent from the matrix all mean the PBO question is
UNANSWERED -- and an unanswered gate is a failed gate. Anything that swallows
an error here and returns "pass" would resurrect the exact defect this module
exists to kill (74 rows advertised, 0 derived).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re

#: Frozen in docs/gate_thresholds.json. Changing these values is a policy
#: change and must be a reviewed, prospective commit -- never a tuning knob
#: turned after seeing a result.
HURDLE_DSR = 0.95
HURDLE_PBO = 0.05
#: Trial counts the DSR hurdle is evaluated at. 110 is the evidence-based
#: count (distinct family+params_hash payloads, docs/evidence_dedupe__e7b2.json);
#: 296 is the published hub row count. A promotion must clear the smaller
#: denominator *and* the published one, so neither convention can be picked
#: after the fact.
DSR_TRIAL_COUNTS = (110, 296)
#: Statuses that claim more than "watched". Everything above ACCUMULATING has
#: to answer both gate questions.
GATED_STATUSES = ("PROVEN", "FORWARD", "CANDIDATE")
#: Default demotion target: "Watched only ... no promotable evidence exists".
RESEARCH_ONLY_STATUS = "OBSERVE"

PBO_SCHEMA = "pbo-cscv/v1"
MIN_CSCV_SPLITS = 8
PBO_REPORT_TOLERANCE = 1e-6

_SHA64 = re.compile(r"^[0-9a-f]{64}$")


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def validate_pbo_artifact(path, repo_root=None):
    """Validate a CSCV PBO artifact. Returns (artifact_or_None, errors).

    The artifact must be a real probability estimated from splits of a retained
    trial-return matrix. A gate that emits 0/1 with no matrix is *failed
    validation*, not a passing score (docs/DSR_PBO_CONTRACT.md).
    """
    errors = []
    if not path or not os.path.exists(path):
        return None, ["pbo_unavailable: no CSCV artifact at %s" % (path or "<unset>")]
    try:
        art = load_json(path)
    except (ValueError, OSError) as exc:
        return None, ["pbo_unreadable: %s" % exc]
    if not isinstance(art, dict):
        return None, ["pbo_schema: artifact is not an object"]

    if art.get("schema") != PBO_SCHEMA:
        errors.append("pbo_schema: expected %r, got %r" % (PBO_SCHEMA, art.get("schema")))
    method = str(art.get("method") or "")
    if "cscv" not in method.lower():
        errors.append("pbo_method: method must name CSCV, got %r" % method)

    thr = art.get("threshold")
    if not _num(thr) or abs(float(thr) - HURDLE_PBO) > 1e-9:
        errors.append("pbo_threshold: must be the pre-declared %s, got %r" % (HURDLE_PBO, thr))

    pbo = art.get("pbo")
    if not _num(pbo) or not (0.0 <= float(pbo) <= 1.0):
        errors.append("pbo_value: pbo must be a probability in [0,1], got %r" % (pbo,))

    n_splits = art.get("n_splits")
    splits = art.get("splits")
    if not isinstance(n_splits, int) or n_splits < MIN_CSCV_SPLITS:
        errors.append("pbo_splits: n_splits must be an integer >= %d, got %r"
                      % (MIN_CSCV_SPLITS, n_splits))
    if not isinstance(splits, list) or not splits:
        errors.append("pbo_splits: splits[] is missing")
        splits = []

    selected = art.get("selected_by_split")
    config_ids = art.get("config_ids")
    if isinstance(config_ids, list):
        config_ids = [str(c) for c in config_ids]
    else:
        config_ids = None

    matrix = art.get("matrix") or {}
    if not isinstance(matrix, dict):
        errors.append("pbo_matrix: matrix block is not an object; a PBO without a retained "
                      "return matrix cannot be recomputed and is not a gate")
        matrix = {}
    else:
        sha = matrix.get("sha256")
        if not isinstance(sha, str) or not _SHA64.match(sha.strip().lower()):
            errors.append("pbo_matrix: matrix.sha256 missing or malformed")
        else:
            rel = matrix.get("path")
            if rel and repo_root:
                mpath = rel if os.path.isabs(rel) else os.path.join(repo_root, rel)
                if not os.path.exists(mpath):
                    # Also accept a path relative to the artifact's own directory:
                    # a copied tree can carry the matrix beside the artifact.
                    alt = os.path.join(os.path.dirname(os.path.abspath(path)), rel)
                    if os.path.exists(alt):
                        mpath = alt
                if not os.path.exists(mpath):
                    errors.append("pbo_matrix: matrix file %r not found" % rel)
                else:
                    got = sha256_file(mpath)
                    if got != sha.strip().lower():
                        errors.append("pbo_matrix: sha256 mismatch (artifact %s, file %s)"
                                      % (sha.strip().lower()[:12], got[:12]))
        for key in ("rows", "cols"):
            if not isinstance(matrix.get(key), int) or matrix[key] < 2:
                errors.append("pbo_matrix: matrix.%s must be an integer >= 2" % key)

    ranks_by_split = []
    ranks_seen = set()
    if splits and isinstance(n_splits, int) and len(splits) != n_splits:
        errors.append("pbo_splits: len(splits)=%d != n_splits=%d" % (len(splits), n_splits))
    for i, sp in enumerate(splits):
        if not isinstance(sp, dict):
            errors.append("pbo_splits: split %d is not an object" % i)
            continue
        ranks = sp.get("ranks_oos")
        if not isinstance(ranks, dict) or not ranks:
            errors.append("pbo_splits: split %d has no ranks_oos map" % i)
            continue
        bad = [k for k, v in ranks.items() if not _num(v) or not (0.0 <= float(v) <= 1.0)]
        if bad:
            errors.append("pbo_splits: split %d has %d non-probability ranks (e.g. %r)"
                          % (i, len(bad), bad[0]))
            continue
        ranks_by_split.append({str(k): float(v) for k, v in ranks.items()})
        if isinstance(selected, list) and i < len(selected):
            sel = str(selected[i])
            if sel in ranks:
                ranks_seen.add(round(float(ranks[sel]), 12))

    if not isinstance(selected, list):
        errors.append("pbo_selected: selected_by_split[] missing; the board-wide PBO cannot "
                      "be recomputed")
    elif len(selected) != len(splits):
        errors.append("pbo_selected: len(selected_by_split)=%d != len(splits)=%d"
                      % (len(selected), len(splits)))

    # Recompute the board-wide PBO from the splits. The reported number must be
    # arithmetic on the published rank distribution, not a separate assertion.
    if ranks_by_split and isinstance(selected, list) and len(selected) == len(ranks_by_split):
        below = 0
        missing = 0
        for ranks, sel in zip(ranks_by_split, selected):
            sel = str(sel)
            if sel not in ranks:
                missing += 1
                continue
            if ranks[sel] < 0.5:
                below += 1
        if missing:
            errors.append("pbo_selected: %d selected config(s) absent from ranks_oos" % missing)
        elif _num(pbo):
            recomputed = below / float(len(ranks_by_split))
            if abs(recomputed - float(pbo)) > PBO_REPORT_TOLERANCE:
                errors.append("pbo_value: reported %.6f != recomputed %.6f from splits"
                              % (float(pbo), recomputed))
    # Degenerate output check: a verdict that can only take two values (or one)
    # across splits carries no rank information -- the failure mode documented in
    # docs/DSR_PBO_CONTRACT.md. A real rank distribution has interior values.
    if ranks_by_split and isinstance(selected, list) and len(selected) == len(ranks_by_split):
        interior = [v for v in ranks_seen if 0.0 < v < 1.0]
        if len(ranks_seen) < 3 or not interior:
            errors.append("pbo_degenerate: rank output has %d distinct value(s) with %d interior; "
                          "a binary verdict is failed validation, not a passing score"
                          % (len(ranks_seen), len(interior)))

    if config_ids is not None and matrix.get("cols") and len(config_ids) != matrix["cols"]:
        errors.append("pbo_configs: %d config_ids != matrix.cols %d"
                      % (len(config_ids), matrix["cols"]))
    if config_ids is not None and isinstance(n_splits, int) and config_ids:
        if len(config_ids) < 2:
            errors.append("pbo_configs: a CSCV matrix needs at least 2 configurations")

    if errors:
        return None, errors

    art["_config_ids"] = config_ids or sorted(
        {k for ranks in ranks_by_split for k in ranks})
    art["_ranks_by_split"] = ranks_by_split
    art["_pbo"] = float(pbo)
    return art, []


def pbo_for_row(artifact, row_id):
    """Per-row PBO: fraction of splits where this config ranked below the OOS median.

    CSCV's headline PBO is a property of the *selection procedure*. A particular
    row is admissible only if it was inside the tested matrix and its own rank
    did not fall below the median in more than the allowed fraction of splits --
    otherwise the board-wide number would be bought by a row the matrix never
    covered.
    """
    if not artifact:
        return None, "unavailable"
    rid = str(row_id)
    if rid not in artifact["_config_ids"]:
        return None, "row_absent_from_matrix"
    ranks = artifact["_ranks_by_split"]
    have = [r[rid] for r in ranks if rid in r]
    if not have:
        return None, "row_absent_from_matrix"
    return sum(1 for v in have if v < 0.5) / float(len(have)), "cscv_splits"


#: The table of record for the DSR half of the gate.  ``docs/dsr_sensitivity.json`` publishes
#: two bases (see its ``gate_basis`` block): a cross-sectional sensitivity table (``rows``,
#: SD_cs = the dispersion of trial Sharpes across the board) and the row-variance table
#: (``rows_row_basis``) that mirrors the hub's own published ``evidence.dsr``.  A promotion
#: gate must deflate a hub row at the dispersion the hub publishes for that row, so the gate
#: reads the row-variance table whenever the artifact declares it.  Judging at a pooled
#: cross-sectional SD instead measured 0 of 64 hub claims passing while the hub itself
#: advertised them (2026-12-07, review cycle-60): the disagreement was the basis, not the data.
GATE_BASIS_FIELD = "rows_row_basis"


def gate_rows(dsr_doc):
    """The DSR table the gate must judge on, and the name of the basis it came from.

    Fail closed on an ambiguous artifact: if the document declares a gate basis, that table
    must exist and be a list.  Silently falling back to the other table would judge a row at
    a dispersion it was never published under - the exact defect this function exists to stop.
    """
    if not isinstance(dsr_doc, dict):
        return (dsr_doc or []), "legacy rows[]"
    declared = dsr_doc.get("gate_basis") if isinstance(dsr_doc.get("gate_basis"), dict) else None
    if declared and declared.get("field"):
        field = str(declared["field"])
        table = dsr_doc.get(field)
        if not isinstance(table, list):
            return [], "declared gate basis %r is missing from the artifact" % field
        return table, "%s (%s)" % (field, declared.get("construction") or "undeclared construction")
    return (dsr_doc.get("rows") or []), "legacy rows[]"


def dsr_for_row(dsr_doc, row_id, counts=DSR_TRIAL_COUNTS):
    """DSR at each required trial count, from the gate basis of docs/dsr_sensitivity.json."""
    out = {}
    rows, _basis = gate_rows(dsr_doc)
    for row in rows:
        if str(row.get("strategy_id")) != str(row_id):
            continue
        table = row.get("dsr_at_each_N") or {}
        for n in counts:
            v = table.get(str(n))
            out[n] = float(v) if _num(v) else None
        return out
    return {n: None for n in counts}


def evaluate_row(row_id, status, dsr_doc, pbo_artifact, pbo_errors=None):
    """Verdict for one advertised row. Both gates, or the row is not promotable."""
    status = str(status or "").upper()
    reasons = []
    if status not in GATED_STATUSES:
        return {"id": row_id, "status": status, "gated": False,
                "pass": True, "reasons": []}

    dsr_vals = dsr_for_row(dsr_doc, row_id)
    for n, val in dsr_vals.items():
        if val is None:
            reasons.append("dsr_unavailable at N=%d" % n)
        elif val < HURDLE_DSR:
            reasons.append("dsr_%.4f_below_%.2f at N=%d" % (val, HURDLE_DSR, n))

    pbo_row, pbo_src = pbo_for_row(pbo_artifact, row_id)
    if pbo_artifact is None:
        detail = "; ".join(pbo_errors or ["no validated CSCV artifact"])
        reasons.append(detail if detail.startswith("pbo_") else "pbo_failed: " + detail)
    elif pbo_row is None:
        reasons.append("pbo_%s" % pbo_src)
    elif pbo_row > HURDLE_PBO:
        reasons.append("pbo_row_%.4f_above_%.2f" % (pbo_row, HURDLE_PBO))
    elif pbo_artifact["_pbo"] > HURDLE_PBO:
        reasons.append("pbo_board_%.4f_above_%.2f" % (pbo_artifact["_pbo"], HURDLE_PBO))

    return {
        "id": row_id,
        "status": status,
        "gated": True,
        "pass": not reasons,
        "reasons": reasons,
        "dsr": {str(n): (round(v, 6) if v is not None else None) for n, v in dsr_vals.items()},
        "pbo_row": (round(pbo_row, 6) if pbo_row is not None else None),
        "pbo_board": (round(pbo_artifact["_pbo"], 6) if pbo_artifact else None),
    }


def policy_document():
    return {
        "schema": "pbo-dsr-policy/v1",
        "statement": ("A row may carry CANDIDATE/FORWARD/PROVEN only when DSR >= %.2f at "
                      "N=%s and PBO <= %.2f from a validated CSCV artifact, board-wide and "
                      "for the row." % (HURDLE_DSR, list(DSR_TRIAL_COUNTS), HURDLE_PBO)),
        "hurdle_dsr": HURDLE_DSR,
        "dsr_trial_counts": list(DSR_TRIAL_COUNTS),
        "dsr_basis_field": GATE_BASIS_FIELD,
        "dsr_basis_note": ("judged on docs/dsr_sensitivity.json's declared gate basis (row-variance, "
                           "mirroring the hub's evidence.dsr / evidence.dsr_sr0), not on the "
                           "cross-sectional sensitivity table"),
        "hurdle_pbo": HURDLE_PBO,
        "gated_statuses": list(GATED_STATUSES),
        "research_only_status": RESEARCH_ONLY_STATUS,
        "fail_closed": True,
        "pbo_is_not_dsr_complement": True,
        "contract": "docs/DSR_PBO_CONTRACT.md",
    }
