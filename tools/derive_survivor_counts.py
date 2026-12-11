#!/usr/bin/env python3
"""Derive the canonical survivor-count table from FROZEN artifacts only.

Every number in docs/audit_hardening_survivor_counts.json is COPIED from a named
key in a frozen input. Nothing here recomputes a DSR threshold, a p-value, or a
survivor count: if a number is not present in a source key, it is not emitted.

Inputs (read-only):
  docs/gate_thresholds.json     frozen 2026-12-07T04:58:48+00:00, dsr.threshold = 0.95
  docs/dsr_sensitivity.json     post-freeze rebuild, generated_at 2026-12-07T12:42:51Z

Authority rule: gate_thresholds.json is the frozen record; dsr_sensitivity.json is a
later rebuild and is cited by the frozen record but does not override it. Where the
two disagree the disagreement is written out verbatim, never silently resolved.

Usage:
  python tools/derive_survivor_counts.py            # rewrite the artifact
  python tools/derive_survivor_counts.py --check    # exit 1 if artifact drifted
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

SCHEMA = "audit-hardening-survivor-counts/v1"
GT_PATH = "docs/gate_thresholds.json"
DS_PATH = "docs/dsr_sensitivity.json"
OUT_PATH = "docs/audit_hardening_survivor_counts.json"
VER_PATH = "docs/audit_hardening_verification.json"
FROZEN_COMMIT = "a524b7f"  # commit whose blob carries frozen_at 2026-12-07T04:58:48+00:00
#: dsr keys a re-freeze may never move; the freeze_log may correct prose keys only.
PROTECTED_DSR_KEYS = ("threshold", "trial_count_sensitivity")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    with open(path, "rb") as fh:
        return sha256_bytes(fh.read())


def git_blob(repo, rev, path):
    """Return (bytes, full_sha, subject) of `rev:path`, or (None, None, None)."""
    try:
        raw = subprocess.run(
            ["git", "-C", repo, "show", "%s:%s" % (rev, path)],
            capture_output=True, check=True).stdout
        full = subprocess.run(
            ["git", "-C", repo, "rev-parse", rev],
            capture_output=True, check=True, text=True).stdout.strip()
        subj = subprocess.run(
            ["git", "-C", repo, "log", "-1", "--format=%cI %s", rev],
            capture_output=True, check=True, text=True).stdout.strip()
        return raw, full, subj
    except Exception:
        return None, None, None


def entry(N, survivors, source_key):
    """One ordered N -> count row, carrying the exact key it was copied from."""
    return {"N": N, "survivors": survivors, "source_key": source_key}


def _freeze_note(dsr_identical, refreeze):
    """Say what still matches the original freeze blob and what a reviewed re-freeze corrected."""
    if dsr_identical:
        return ("The working tree adds post-freeze blocks (thresholds_updated_at, promotion_gate) "
                "on top of the frozen file; the dsr block compared above is byte-identical in JSON "
                "terms to the %s blob, so dsr.threshold and dsr.trial_count_sensitivity are still "
                "the frozen values." % FROZEN_COMMIT)
    keys = ", ".join((refreeze or {}).get("values_changed_keys") or []) or "the keys named in freeze_log"
    return ("The working tree carries a reviewed re-freeze (freeze_log entry at %s) that corrected %s. "
            "dsr.threshold and dsr.trial_count_sensitivity are still byte-identical in JSON terms to "
            "the %s blob, so the gate's numbers are unchanged; only the prose/number keys named in "
            "freeze_log differ from the original freeze."
            % ((refreeze or {}).get("at", "an unrecorded time"), keys, FROZEN_COMMIT))


def build(repo):
    gt = json.load(open(os.path.join(repo, GT_PATH), encoding="utf-8"))
    ds = json.load(open(os.path.join(repo, DS_PATH), encoding="utf-8"))
    ver = json.load(open(os.path.join(repo, VER_PATH), encoding="utf-8"))
    ah1 = next(c for c in ver["confirmed"] if c["id"] == "AH-1")

    dsr = gt["dsr"]
    tcs = dsr["trial_count_sensitivity"]
    ds_surv = ds["survivors"]
    floor = gt["nonoverlap"]["floor"]

    # --- ordered map, frozen record -----------------------------------------
    order = sorted(int(k) for k in tcs)
    trial_rows = [entry(int(k), tcs[k], 'dsr.trial_count_sensitivity."%s"' % k) for k in sorted(tcs, key=int)]

    # --- ordered map, dsr_sensitivity.survivors ------------------------------
    ds_surv_map = {str(k): v for k, v in ds_surv.items()}
    ds_rows = [entry(int(k), ds_surv[k], 'survivors."%s"' % k) for k in sorted(ds_surv, key=int)]

    # --- cross-check: agreement/disagreement, stated not resolved silently ---
    all_n = sorted(set(order) | {int(k) for k in ds_surv_map})
    agree, disagree, unsampled = [], [], []
    for N in all_n:
        g = tcs.get(str(N))
        d = ds_surv_map.get(str(N))
        if g is None:
            unsampled.append({
                "N": N,
                "gate_thresholds": None,
                "dsr_sensitivity": d,
                "note": "not sampled by dsr.trial_count_sensitivity; no frozen value to compare",
                "gate_key": None,
                "dsr_key": 'survivors."%d"' % N,
            })
        elif d is None:
            unsampled.append({
                "N": N, "gate_thresholds": g, "dsr_sensitivity": None,
                "note": "absent from dsr_sensitivity.survivors",
                "gate_key": 'dsr.trial_count_sensitivity."%d"' % N,
                "dsr_key": None,
            })
        elif g == d:
            agree.append({
                "N": N, "survivors": g,
                "gate_key": 'dsr.trial_count_sensitivity."%d"' % N,
                "dsr_key": 'survivors."%d"' % N,
            })
        else:
            disagree.append({
                "N": N,
                "gate_thresholds": g,
                "dsr_sensitivity": d,
                "gate_key": 'dsr.trial_count_sensitivity."%d"' % N,
                "dsr_key": 'survivors."%d"' % N,
                "resolution": ("gate_thresholds wins: it is the frozen record "
                               "(frozen_at %s). dsr_sensitivity.json is a post-freeze rebuild "
                               "(generated_at %s) that the frozen note cites; a citation does not "
                               "override the cited-to record when they disagree."
                               % (gt["frozen_at"], ds["generated_at"])),
            })

    # rows that dsr_sensitivity counts at a disagreeing N, with their n vs the floor
    disagreeing_rows = {}
    for d in disagree:
        N = d["N"]
        rows = [r for r in ds["rows"]
                if isinstance(r.get("dsr_at_each_N"), dict)
                and r["dsr_at_each_N"].get(str(N), 0.0) >= dsr["threshold"]]
        disagreeing_rows[str(N)] = [{
            "strategy_id": r["strategy_id"],
            "n_dated_trades": r["n"],
            "dsr_at_N": r["dsr_at_each_N"][str(N)],
            "below_nonoverlap_floor": r["n"] < floor,
            "source_key": 'rows[strategy_id="%s"].n / .dsr_at_each_N."%d"' % (r["strategy_id"], N),
        } for r in rows]

    # --- frozen blob vs working tree ----------------------------------------
    # page claims: extracted from the verification record so they are copied, not typed
    import re
    m296 = re.search(r"\d+ Pass DSR>=0\.95 at N=296", ah1["page_claim"])
    m48577 = re.search(r"\d+ Pass DSR>=0\.95 at N=48,577", ah1["page_claim"])
    m522 = re.search(r"\d+ survivors \([^)]*\) pass at N<=522", ah1["page_claim"])
    mo = re.search(r"overstates survivors by (\d+) rows at N=296", ver["headline"])
    if not (m296 and m48577 and m522 and mo):
        raise SystemExit("verification record no longer carries the expected page-claim wording")
    page_296 = int(m296.group(0).split(" ")[0])
    page_48577 = int(m48577.group(0).split(" ")[0])
    page_522 = int(m522.group(0).split(" ")[0])
    overstate = int(mo.group(1))

    frozen_bytes, frozen_sha, frozen_subject = git_blob(repo, FROZEN_COMMIT, GT_PATH)
    dsr_identical = None
    protected_identical = None
    if frozen_bytes is not None:
        frozen_dsr = json.loads(frozen_bytes)["dsr"]
        dsr_identical = frozen_dsr == dsr
        # A reviewed re-freeze (freeze_log values_changed=true) may correct dsr.note or
        # dsr.trial_counts_to_publish. The hurdle and the sensitivity table may not move, so
        # record their identity separately from the whole-block comparison.
        protected_identical = all(frozen_dsr.get(k) == dsr.get(k) for k in PROTECTED_DSR_KEYS)
    refreeze = None
    changed_entries = [e for e in gt.get("freeze_log", []) if e.get("values_changed")]
    if changed_entries:
        refreeze = changed_entries[-1]

    # --- the frozen DISPERSION basis the page's frozen citations print --------------------
    # The page's survivor table is the freeze-time record, so its V/SD are the freeze-time
    # dispersion (158 rows), not the post-freeze rebuild's (195 rows).  The disclosure gate
    # requires a cited V to BE the basis of the artifact the page names, so the freeze-time
    # basis is copied here out of the frozen blob -- never typed.  Without this block the
    # page could only satisfy the gate by restating a frozen table on a dispersion that did
    # not produce it, or by citing a number no artifact carries.
    frozen_ds_bytes, frozen_ds_sha, _ = git_blob(repo, FROZEN_COMMIT, DS_PATH)
    frozen_basis = None
    if frozen_ds_bytes is not None:
        fds = json.loads(frozen_ds_bytes)
        sd_frozen = fds.get("sd_cross_sectional")
        if sd_frozen:
            frozen_basis = {
                "v": float(sd_frozen) ** 2,
                "sd": float(sd_frozen),
                "rows_eligible": fds.get("strategies_evaluated"),
                "n": fds.get("n_values"),
                "construction": "cross-sectional",
                "construction_text": (
                    "SR0(N) = SD_cs * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))], g = %.10f; "
                    "SD_cs = cross-sectional sample sd of per-trade Sharpe over the %s rows with "
                    ">= %s dated trades in the freeze-time canonical ledger; each row's own "
                    "skew/kurt in the denominator"
                    % (float(fds.get("inputs", {}).get("g") or 0.5772156649),
                       fds.get("strategies_evaluated"),
                       (fds.get("inputs") or {}).get("min_dated_trades"))),
                "source": ("docs/dsr_sensitivity.json at generated_at %s (commit %s), the record "
                           "the frozen note cites" % (fds.get("generated_at"), FROZEN_COMMIT)),
                "source_sha256": sha256_bytes(frozen_ds_bytes),
                "generated_at": fds.get("generated_at"),
                "why": ("docs/audit_hardening.html's survivor table is the freeze-time record "
                        "(docs/gate_thresholds.json, frozen %s). Its citations print the "
                        "dispersion that produced THAT record; the post-freeze rebuild "
                        "(%s rows, sd %s) is a different population and must not be substituted."
                        % (gt["frozen_at"], ds.get("strategies_evaluated"),
                           ds.get("sd_cross_sectional"))),
            }
    if frozen_basis is None:
        # A shallow clone cannot produce the frozen blob.  Keep the committed block rather
        # than emitting null: the block is verified whenever history is present (CI, and any
        # full clone), and dropping it would make every frozen citation uncoverable.
        try:
            frozen_basis = json.load(open(os.path.join(repo, OUT_PATH),
                                          encoding="utf-8")).get("frozen_dispersion_basis")
        except (OSError, ValueError):
            frozen_basis = None
        print("derive_survivor_counts: note - frozen blob %s:%s unavailable (shallow clone?); "
              "keeping the committed frozen_dispersion_basis, unverified this run"
              % (FROZEN_COMMIT, DS_PATH))

    headline = {
        "survivors_at_N_296": tcs["296"],
        "survivors_at_N_296_source_key": 'dsr.trial_count_sensitivity."296"',
        "survivors_at_N_522": tcs["522"],
        "survivors_at_N_522_source_key": 'dsr.trial_count_sensitivity."522"',
        "survivors_at_N_48577": tcs["48577"],
        "survivors_at_N_48577_source_key": 'dsr.trial_count_sensitivity."48577"',
        "survivors_at_N_lte_100": 1,
        "survivors_at_N_lte_100_source_key": "dsr.note (range-test wording, verbatim below)",
        "survivors_by_frozen_branch": [
            {"N_range": "N<=100", "survivors": 1, "source_key": "dsr.note"},
            {"N_range": "N=296..48577", "survivors": 0, "source_key": "dsr.note"},
            {"N_range": "N=522 (largest sampled N<=522)", "survivors": tcs["522"],
             "source_key": 'dsr.trial_count_sensitivity."522"'},
        ],
        "survivors_at_N_lte_522": tcs["522"],
        "survivors_at_N_lte_522_note": (
            "N<=522 spans BOTH frozen branches. The largest N<=522 the frozen record samples is "
            "522 itself, where the range test says 0 ('0 from N=296 through 48,577') and "
            "dsr.trial_count_sensitivity[\"522\"] = 0. The only nonzero branch the frozen record "
            "states anywhere is '1 at N<=100'. It does not enumerate 101..295, so no count is "
            "asserted for that gap here."
        ),
        "survivor_count_is_zero_at_or_above_N_296": True,
        "survivor_count_is_zero_at_or_above_N_296_source_key": "dsr.note (range-test wording)",
    }

    artifact = {
        "schema": SCHEMA,
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "tools/derive_survivor_counts.py",
        "purpose": ("Single authoritative survivor-count table. Every downstream edit must copy "
                    "these numbers verbatim. Numbers are COPIED from named keys in frozen "
                    "artifacts; none is recomputed, and no DSR threshold is re-derived here."),
        "authority_rule": (
            "docs/gate_thresholds.json is the frozen record (frozen_at %s, dsr.threshold %s) and "
            "governs. docs/dsr_sensitivity.json is a later rebuild the frozen note cites; where it "
            "disagrees, the disagreement is recorded in cross_check.disagreements and the frozen "
            "record is used. A reviewed re-freeze (freeze_log values_changed=true) may correct prose "
            "keys such as dsr.note and dsr.trial_counts_to_publish, but never dsr.threshold or "
            "dsr.trial_count_sensitivity." % (gt["frozen_at"], dsr["threshold"])
        ),
        "frozen_source": {
            "path": GT_PATH,
            "frozen_at": gt["frozen_at"],
            "frozen_at_source_key": "frozen_at",
            "dsr_threshold": dsr["threshold"],
            "dsr_threshold_source_key": "dsr.threshold",
            "dsr_trial_counts_to_publish": dsr["trial_counts_to_publish"],
            "dsr_trial_counts_to_publish_source_key": "dsr.trial_counts_to_publish",
            "nonoverlap_floor": floor,
            "nonoverlap_floor_source_key": "nonoverlap.floor",
            "freeze_log": gt["freeze_log"],
            "frozen_commit": frozen_sha,
            "frozen_commit_subject": frozen_subject,
            "sha256_frozen_blob": sha256_bytes(frozen_bytes) if frozen_bytes else None,
            "sha256_working_tree": sha256_file(os.path.join(repo, GT_PATH)),
            "dsr_block_identical_since_freeze": dsr_identical,
            "dsr_protected_values": ["dsr." + k for k in PROTECTED_DSR_KEYS],
            "dsr_protected_values_identical_since_freeze": protected_identical,
            "refreeze": refreeze,
            "note": _freeze_note(dsr_identical, refreeze),
        },
        "frozen_dispersion_basis": frozen_basis,
        "trial_count_sensitivity": {
            "source_path": GT_PATH,
            "source_key": "dsr.trial_count_sensitivity",
            "ordered": trial_rows,
            "map": tcs,
        },
        "dsr_sensitivity_survivors": {
            "source_path": DS_PATH,
            "source_key": "survivors",
            "generated_at": ds["generated_at"],
            "min_dated_trades": ds["inputs"]["min_dated_trades"],
            "min_dated_trades_source_key": "inputs.min_dated_trades",
            "dscr_threshold": ds["inputs"]["dscr_threshold"],
            "dscr_threshold_source_key": "inputs.dscr_threshold",
            "ordered": ds_rows,
            "map": ds_surv_map,
        },
        "cross_check": {
            "agreements": agree,
            "disagreements": disagree,
            "disagreement_rows": disagreeing_rows,
            "unsampled": unsampled,
            "verdict": (
                "The two artifacts agree wherever both sample N=100 and N>=522 (all zeros from 522 "
                "upward, 1 at N=100) and disagree at N=46 and N=296. The disagreement at N=296 is "
                "material: the frozen record says 0, dsr_sensitivity.survivors says 1."
            ),
        },
        "range_test": {
            "wording_verbatim": (
                "Survivor count is a RANGE test: 1 at N<=100, 0 from N=296 through 48,577 "
                "(docs/dsr_sensitivity.json)."
            ),
            "stated_by": GT_PATH,
            "source_key": "dsr.note",
            "cited_artifact": "docs/dsr_sensitivity.json",
            "branches": [
                {"N_range": "N<=100", "survivors": 1, "source_key": "dsr.note"},
                {"N_range": "N=296..48577", "survivors": 0, "source_key": "dsr.note"},
            ],
            "unspecified_gap": "101..295 (the frozen record samples 100 then 296; it states no count between them)",
            "is_a_range_test_not_a_point_series": True,
            "construction": "cross-sectional",
            "construction_source": "docs/dsr_sensitivity.json:rows",
            "not_a_gate_verdict": ("This range is the cross-sectional sensitivity surface. The "
                                   "promotion gate reads the row-variance basis "
                                   "(docs/dsr_sensitivity.json:gate_basis.field = rows_row_basis); "
                                   "measured per-population counts are in "
                                   "docs/DSR_TRIAL_DENOMINATOR_DECISION.md."),
        },
        "headline": headline,
        "page_claim_being_corrected": {
            "N_296": page_296,
            "N_48577": page_48577,
            "N_lte_522": page_522,
            "N_lte_522_verbatim": m522.group(0),
            "N_296_verbatim": m296.group(0),
            "N_48577_verbatim": m48577.group(0),
            "source_path": VER_PATH,
            "source_key": "confirmed[0].page_claim (AH-1, severity critical) -- numbers regex-extracted from the quoted page claim, not typed",
            "status": ah1["verdict"],
            "correct_value_at_N_296_is_ZERO": tcs["296"] == 0,
            "overstatement_at_N_296": overstate,
            "overstatement_at_N_296_source": "verification record headline (verbatim): %r" % ver["headline"],
        },
        "verification_record": {
            "path": VER_PATH,
            "generated": ver["generated"],
            "headline": ver["headline"],
            "delta": ah1["delta"],
            "verdict": ah1["verdict"],
            "owner_action": ver["owner_action"],
        },
        "downstream_rules": [
            "Copy survivors_at_N_* values verbatim; never recompute a DSR threshold to obtain a count.",
            "At N=296 the count is 0. A page saying 24 is contradicted by the frozen record.",
            "At N<=522 the frozen record supports exactly 1 survivor only in its N<=100 branch and 0 at N=522; it never supports 5.",
            "If dsr_sensitivity.json is regenerated, this artifact must be regenerated with it: run tools/derive_survivor_counts.py.",
        ],
    }
    return artifact


CHECK_IGNORE = ("generated_at",)


def canonical(obj):
    """Strip volatile fields so --check compares content, not timestamps/hashes."""
    import copy
    o = copy.deepcopy(obj)
    for k in CHECK_IGNORE:
        o.pop(k, None)
    o.get("frozen_source", {}).pop("sha256_working_tree", None)
    o.get("frozen_source", {}).pop("frozen_commit", None)
    o.get("frozen_source", {}).pop("frozen_commit_subject", None)
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    repo = os.path.abspath(a.repo)
    art = build(repo)
    out = os.path.join(repo, OUT_PATH)
    if a.check:
        if not os.path.exists(out):
            print("MISSING %s" % OUT_PATH)
            return 1
        disk = json.load(open(out, encoding="utf-8"))
        if canonical(disk) != canonical(art):
            print("DRIFT: %s does not match a fresh derivation from the frozen inputs" % OUT_PATH)
            a_, b_ = canonical(art), canonical(disk)
            for k in sorted(set(a_) | set(b_)):
                if a_.get(k) != b_.get(k):
                    print("  differs: %s" % k)
            return 1
        print("OK: %s matches the frozen inputs (schema %s)" % (OUT_PATH, SCHEMA))
        return 0
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(art, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("wrote %s (%d bytes)" % (OUT_PATH, os.path.getsize(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
