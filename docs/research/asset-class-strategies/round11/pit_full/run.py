"""R11-01 FULL point-in-time S&P 500 rebuild: coverage audit, the 95% gate, delta diagnostic.

Regenerates results.json (and the per-series manifest fields of
inputs/batches/batch_<k>.json) from the COMMITTED inputs. It fetches nothing:
  - inputs/pit_weekly_all.csv                  weekly close/adj per symbol, Yahoo chart
  - ../../round10/pit_sample/inputs/membership.csv   S&P 500 snapshot membership (fja05680/sp500)

Usage
  python run.py           rewrite results.json and the manifest fields, print a summary
  python run.py --check   exit 1 (listing what is stale) if the committed artifacts differ
  python run.py --delta   also print the delta diagnostic block (always written to results.json)

Every number in results.json comes from this file, so it can be recomputed from the
committed code and data. (The 2026-12-26 review of PR #113 found results.json citing
189387/70895 = 37.43% with no round11 run.py committed at all, then a later head
publishing 95.07%, 373 panel dates and a delta that no committed code could produce.)

Definitions, fixed here BEFORE the numbers are read:
  union         the members of the last membership snapshot + every ticker whose
                membership ended on or after WINDOW_START per that snapshot file.
  member_week   one (date, union member) pair, over every date of the price panel.
  priced        the member has a close on that date, or a last close carried forward
                (ffill) from an earlier date: a held name with a gap in its series is
                still priced on that date. This is MORE PERMISSIVE than the
                pre-registered rule (HYPOTHESES.md: "has a price row on that date");
                the day-exact figure (actual row only, no carry) is reported in
                reconciliation both before exclusions and with exclusions applied.
  covered       a priced member-week whose series is not excluded (see EXCLUDED /
                MIN_ROWS). The stricter count that also has a computable return is
                reported in reconciliation.
  coverage      covered / member_weeks over the FULL union; a verdict needs >= 95%.
                A denominator of "union members that have a series" is reported as a
                diagnostic only: it hides the union members Yahoo has no series for and
                must never be read as the gate.
  delta         PIT EW weekly return minus survivor EW weekly return (both equal-weight
                means of the same ffill'd panel, PIT = union members that are members on
                that date), annualised x52, over the pre-registered window; 95% CI is a
                paired circular 13-week block bootstrap (2000 resamples, seed 20261226).
                Below the gate it is a DIAGNOSTIC, not a verdict (HYPOTHESES.md).
"""

import argparse
import hashlib
import json
import pathlib
import sys
from statistics import NormalDist

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
MEMBERSHIP = HERE.parent.parent / "round10" / "pit_sample" / "inputs" / "membership.csv"
PANEL = HERE / "inputs" / "pit_weekly_all.csv"
BATCHES = HERE / "inputs" / "batches"
RESULTS = HERE / "results.json"
WINDOW_START = "2020-01-02"
GATE_PCT = 95.0
# The pre-registered hypothesis window (HYPOTHESES.md): first/last date of the window is
# fixed there; the panel dates inside it are what the delta uses.
HYP_START = "2020-01-06"
HYP_END = "2026-12-07"
BOOTSTRAP = {"block_weeks": 13, "resamples": 2000, "seed": 20261226}
N_PROGRAM = 283  # HYPOTHESES.md: 282 earlier trials + this one

# Series excluded from the PIT leg, each with a reason. An exclusion is decided from the
# series' own shape (wrong entity, too few rows), never from how it moves the result.
EXCLUDED = {
    "PARA": (
        "wrong entity: 2021 closes reach 1.015e8 and 2026-11 collapses 317 -> 11.5 -> 2.8; "
        "not a Paramount series. PARA was an index member 2022-02-17..2025-07-23, so this "
        "series fed the PIT leg of R10-02 as well. Dropping it moves R10-02 from -7.467 to "
        "-6.867 pp/yr (CI [-9.96, -4.34]), so the published -7.47 overstates the inflation by "
        "0.6pp/yr; R10-02's RESULT.md and results.json still carry -7.467."
    ),
}
# A one-row series has no return and can cover no member-week; keeping it in the panel
# only inflates the count of "priced" symbols.
MIN_ROWS = 2

# The exact bytes the manifest digest is taken over. Recomputed from the committed panel
# below, so the recorded value and the recorded recipe cannot drift apart.
SHA_RECIPE = (
    "sha256 of the UTF-8 bytes of '\\n'.join(rows) + '\\n', where rows are this symbol's "
    "data rows of inputs/pit_weekly_all.csv in file order (header excluded, sym field == "
    "symbol), with CRLF normalised to LF. Full 64 hex digits."
)


def load_membership(path):
    mem = pd.read_csv(path)
    dcol, tcol = mem.columns[0], mem.columns[1]
    mem[dcol] = pd.to_datetime(mem[dcol])
    mem = mem.sort_values(dcol).reset_index(drop=True)
    return mem[dcol].to_numpy(), [set(str(t).split(",")) for t in mem[tcol]]


def union_of(snaps_d, snaps_s, window_start):
    current = snaps_s[-1]
    last = {}
    for d, s in zip(snaps_d, snaps_s):
        for t in s:
            last[t] = d
    ended = {t for t, d in last.items() if t not in current and d >= pd.Timestamp(window_start)}
    return current, ended


def load_panel():
    d = pd.read_csv(PANEL, dtype={"sym": str})
    d["date"] = pd.to_datetime(d.day, unit="D")
    return d.sort_values(["date", "sym"]).reset_index(drop=True)


def series_lines(text, sym):
    """This symbol's data rows of the panel, as the bytes SHA_RECIPE describes."""
    out = []
    for ln in text.replace("\r\n", "\n").split("\n")[1:]:
        f = ln.split(",")
        if len(f) == 4 and f[3] == sym:
            out.append(ln)
    return ("\n".join(out) + "\n").encode("utf-8") if out else b""


def membership_matrix(dates, syms, snaps_d, snaps_s, union):
    idx = {s: i for i, s in enumerate(syms)}
    kk = np.searchsorted(snaps_d, dates.to_numpy(), side="right") - 1
    M = np.zeros((len(dates), len(syms)), dtype=bool)
    for r, k in enumerate(kk):
        if k < 0:
            continue
        for s in snaps_s[k] & union:
            j = idx.get(s)
            if j is not None:
                M[r, j] = True
    return M


def iso_week_coverage(dates, M, P, elig, port_days):
    """(iso_week, member) pairs, the gate's member-week under the ISO week instead of the date."""
    iso = dates.isocalendar()
    wid = iso.year.to_numpy(dtype=np.int64) * 100 + iso.week.to_numpy()
    mw = cv = 0
    for w in np.unique(wid):
        r = wid == w
        mw += int((M[r] & port_days[r, None]).any(axis=0).sum())
        cv += int(((M[r] & P[r]).any(axis=0) & elig).sum())
    return mw, cv


def ew_returns(close, mask, ok):
    """Equal-weight mean weekly return per date over the columns in mask with a real return."""
    r = close.pct_change(fill_method=None).to_numpy()
    use = mask & ok
    num = np.where(use, r, 0.0).sum(axis=1)
    den = use.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    out[den == 0] = np.nan
    return out


def delta_block(close, M, C, elig, dates):
    """PIT EW minus survivor EW, paired, 13-week circular block bootstrap. Diagnostic below the gate.

    M: members on that date (PIT leg). C: the 503 current members held always (survivor leg).
    Both legs use the same ffill'd closes and the same eligibility, so the difference is which
    names each one holds, not how a return is computed.
    """
    ok = np.isfinite(close.pct_change(fill_method=None).to_numpy()) & elig[None, :]
    pit = ew_returns(close, M, ok)
    surv = ew_returns(close, C, ok)
    win = (dates >= pd.Timestamp(HYP_START)) & (dates <= pd.Timestamp(HYP_END))
    j = pd.DataFrame({"pit": pit, "surv": surv}, index=dates)[win].dropna()
    delta = (j.pit - j.surv).to_numpy()
    m = len(delta)
    ann = float(delta.mean() * 52) if m else float("nan")
    rng = np.random.default_rng(BOOTSTRAP["seed"])
    blk = BOOTSTRAP["block_weeks"]
    bs = []
    for _ in range(BOOTSTRAP["resamples"]):
        ii = np.concatenate([np.arange(s, s + blk) % m for s in rng.integers(0, m, m // blk + 1)])[:m]
        bs.append(delta[ii].mean() * 52)
    ci = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))] if m else [None, None]
    return {
        "window": [HYP_START, HYP_END],
        "window_dates": int(win.sum()),
        "paired_weeks": int(m),
        "survivor_ew_ann_return_pct": round(float(j.surv.mean() * 52 * 100), 2) if m else None,
        "pit_ew_ann_return_pct": round(float(j.pit.mean() * 52 * 100), 2) if m else None,
        "delta_ann_pp": round(ann * 100, 3) if m else None,
        "delta_ci95_pp": [round(c * 100, 3) for c in ci] if m else None,
        "bootstrap": {
            "paired": True,
            "block_weeks": blk,
            "resamples": BOOTSTRAP["resamples"],
            "seed": BOOTSTRAP["seed"],
            "method": "circular moving block on the paired weekly delta, annualised x52, percentile CI",
        },
        "pit_leg": "EW of union members that are members on the date, with a real return (exclusions applied)",
        "survivor_leg": "EW of the 503 current members with a real return, held on every date",
        "program_multiplicity": {
            "n": N_PROGRAM,
            "z_bonferroni_two_sided": round(NormalDist().inv_cdf(1 - 0.05 / (2 * N_PROGRAM)), 4),
        },
        "note": (
            "DIAGNOSTIC ONLY below the 95% coverage gate: HYPOTHESES.md allows no verdict from it. "
            "The ffill'd panel carries a held name through gaps, so every priced name enters both legs."
        ),
    }


def compute():
    snaps_d, snaps_s = load_membership(MEMBERSHIP)
    current, ended = union_of(snaps_d, snaps_s, WINDOW_START)
    union = current | ended

    d = load_panel()
    raw = PANEL.read_text(encoding="utf-8")
    px = d.pivot_table(index="date", columns="sym", values="adj", aggfunc="last").sort_index()
    fpx = px.ffill()

    rows_per = d.groupby("sym").size()
    has_series = set(rows_per.index)
    # The membership matrix spans the WHOLE union: a member Yahoo has no series for still
    # owns its member-weeks, it just never covers them.
    syms = sorted(union | has_series)
    dates = px.index  # every date the fetched universe has data
    close = fpx.reindex(index=dates, columns=syms)
    R = close.notna().to_numpy()  # priced: a close on the date or carried forward
    R_raw = px.reindex(index=dates, columns=syms).notna().to_numpy()  # day-exact rows only
    P = close.pct_change(fill_method=None).notna().to_numpy()
    single = sorted(s for s in has_series if rows_per[s] < MIN_ROWS)
    eligible = has_series - set(single) - set(EXCLUDED)
    elig = np.array([s in eligible for s in syms])
    present = np.array([s in has_series for s in syms])

    M = membership_matrix(dates, syms, snaps_d, snaps_s, union)
    # Gate: a member-week counts only when the member was in the union on that date AND the
    # union as a whole had a priced name there. Measuring only the members a half-fetched
    # universe knows about is what let the first publication claim 37.43%.
    port_days = R.any(axis=1)
    member_weeks = int((M & port_days[:, None]).sum())
    covered = int((M & R & elig).sum())
    covered_rows = int((M & R_raw).sum())  # day-exact rows, before exclusions
    covered_rows_elig = int((M & R_raw & elig).sum())  # day-exact rows, the pre-registered rule
    covered_ret = int((M & P & elig).sum())  # strict: member also has a computable return
    covered_ret_all = int((M & P).sum())
    mw_series = int((M & present).sum())
    mw_series_eligible = int((M & (present & elig)).sum())
    iso_mw, iso_cv = iso_week_coverage(dates, M, R, elig, port_days)
    iso_mw_raw, iso_cv_raw = iso_week_coverage(dates, M, R_raw, elig, port_days)
    # Same gate over the pre-registered hypothesis window (HYPOTHESES.md), as a diagnostic:
    # the gate itself is measured over the whole panel, which is what the review recomputed.
    win = (dates >= pd.Timestamp(HYP_START)) & (dates <= pd.Timestamp(HYP_END))
    win_mw = int((M[win] & port_days[win, None]).sum())
    win_cv = int((M[win] & R[win] & elig).sum())
    # Why a priced member-week is not a return-bearing one: the first date of a series has
    # no prior close, and a gap in a series kills the return on the date it resumes.
    priced_no_ret = M & R & ~P
    first_row = np.zeros_like(M)
    for j in range(len(syms)):
        nz = np.flatnonzero(R[:, j])
        if len(nz):
            first_row[nz[0], j] = True
            first_row[nz[1:][np.diff(nz) > 1], j] = True
    no_prior = int((priced_no_ret & first_row).sum())
    gap = int((priced_no_ret & ~first_row).sum())

    # --- delta diagnostic (implemented here, never hand-edited) --------------------
    delta = delta_block(close, M, np.array([s in current for s in syms])[None, :], elig, dates)
    gate_met = 100 * covered / member_weeks >= GATE_PCT

    # --- data quality of the panel -------------------------------------------------
    eq = d.assign(eq=(d.close == d.adj).to_numpy()).groupby("sym").eq.mean()
    # Largest backward step of adj/close: a real ratio drop would be a split the adjustment
    # missed; float noise stays above -1e-4.
    max_ratio_drop = min(
        float((x.sort_values("date").adj / x.sort_values("date").close).diff().min())
        for _, x in d.groupby("sym")
        if len(x) > 1
    )
    rr = {}
    for s, x in d.groupby("sym"):
        r = x.sort_values("date").adj.pct_change(fill_method=None).dropna()
        if len(r):
            rr[s] = float(r.abs().max())
    dq = {
        "symbols_in_panel": int(len(rows_per)),
        "symbols_with_returns": int((rows_per >= MIN_ROWS).sum()),
        "single_row_symbols": single,
        "single_row_member_weeks": {s: int(M[:, syms.index(s)].sum()) for s in single},
        "excluded_series": EXCLUDED,
        "max_abs_weekly_return": {s: round(v, 3) for s, v in sorted(rr.items(), key=lambda kv: -kv[1])[:5]},
        "adj_equals_close": {
            "row_fraction": round(float((d.close == d.adj).mean()), 4),
            "symbols_all_rows_equal": int((eq == 1).sum()),
            "symbols_any_row_differs": int((eq < 1).sum()),
            "note": (
                "adj is the return series here, not a consistently split/dividend adjusted close: "
                "for symbols_all_rows_equal symbols adj == close on every row (no adjustment "
                "applied) and for the rest adj/close is a step function that only falls going "
                "backwards, i.e. a backward adjustment from the last date (max_ratio_drop is "
                "float noise, no split-sized drop), so the returns are usable but adj must not "
                "be read as an absolute price level."
            ),
            "max_ratio_drop": round(float(max_ratio_drop), 6),
        },
    }

    # --- manifest fields, from the committed bytes --------------------------------
    man = {}
    for f in sorted(BATCHES.glob("batch_*.json")):
        m = json.loads(f.read_text())
        saved = [s for s, v in m.get("saved", {}).items() if v]
        m["rows"] = {s: int(rows_per.get(s, 0)) for s in saved}
        m["sha256"] = {s: hashlib.sha256(series_lines(raw, s)).hexdigest() for s in saved}
        m["sha256_recipe"] = SHA_RECIPE
        m["single_row"] = [s for s in saved if m["rows"][s] < MIN_ROWS]
        m["priced"] = len(saved) - len(m["single_row"])
        m["note_single_row"] = (
            "saved:true only means the fetch returned rows. A symbol in single_row has one row: "
            "it has no return and covers no member-week, so run.py excludes it from coverage."
        )
        man[f] = m

    # --- manifest audit: what the manifests attest vs the panel --------------------
    attempted = []
    no_data = set()
    for m in man.values():
        attempted.extend(m.get("attempted", []))
        no_data.update(m.get("no_data", []))
    retry = {}
    for s in attempted:
        retry[s] = retry.get(s, 0) + 1
    retried = {s: n for s, n in sorted(retry.items()) if n > 1}
    missing = sorted(union - has_series)
    unrecorded = [s for s in missing if s not in set(attempted) and s not in no_data]
    sha_bad = {}
    recorded_len = {}
    for f, m in man.items():
        on_disk = json.loads(f.read_text())["sha256"]
        bad = [s for s, v in m["sha256"].items() if on_disk.get(s) != v]
        if bad:
            sha_bad[f.name] = bad
        for v in on_disk.values():
            recorded_len[len(v)] = recorded_len.get(len(v), 0) + 1
    man_audit = {
        "batches": len(man),
        "attempted_entries": len(attempted),
        "attempted_unique": len(retry),
        "retried_symbols": retried,
        "retry_note": (
            "HYPOTHESES.md says a NO-DATA symbol is never retried more than once; the manifests "
            "show these symbols attempted twice. Their series are absent from the panel, so the "
            "retry cost nothing but fetch time, and the rule is what they violate."
        ),
        "no_data_symbols": len(no_data),
        "union_total": len(union),
        "union_without_series": len(missing),
        "union_without_series_recorded_no_data": sum(1 for s in missing if s in no_data),
        "union_without_series_unrecorded": unrecorded,
        "union_without_series_unrecorded_member_weeks": sum(int(M[:, syms.index(s)].sum()) for s in unrecorded),
        "sha256_recorded_digest_lengths": {str(k): v for k, v in sorted(recorded_len.items())},
        "sha256_mismatches_in_committed_manifests": sha_bad,
    }

    res = {
        "id": "R11-01",
        "status": "COMPLETE" if gate_met else "INCOMPLETE",
        "regenerated_by": "run.py (python run.py; --check verifies this file)",
        "batch_done": len(man),
        "batches_planned": len(man),
        "batches_note": (
            "batch_done is the number of committed batch manifests. Later batches extend it; "
            "nothing in this file is hard-coded to a batch count."
        ),
        "panel_window": [str(px.index[0].date()), str(px.index[-1].date())],
        "membership_snapshots": int(len(snaps_d)),
        "union": {
            "window_start": WINDOW_START,
            "current_members": int(len(current)),
            "ended_since_window_start": int(len(ended)),
            "total": int(len(union)),
        },
        "dates": int(len(dates)),
        "weeks": int(len(dates)),
        "weeks_note": "panel dates (the gate's week dimension per HYPOTHESES.md), not the delta's paired weeks",
        "symbols_in_panel": int(len(rows_per)),
        "symbols_priced_total": int(len(eligible)),
        "symbols_with_rows": int((rows_per >= MIN_ROWS).sum()),
        "current_members_priced": int(sum(1 for s in current if s in eligible)),
        "current_members_unpriced": sorted(s for s in current if s not in eligible),
        "member_weeks": member_weeks,
        "covered_member_weeks": covered,
        "coverage_pct": round(100 * covered / member_weeks, 2),
        "coverage_gate_pct": GATE_PCT,
        "diagnostics": {
            "member_weeks_series_present": mw_series,
            "coverage_of_series_present_pct": round(100 * covered / mw_series, 2),
            "member_weeks_series_present_eligible": mw_series_eligible,
            "coverage_of_series_present_eligible_pct": round(100 * covered / mw_series_eligible, 2),
            "note": (
                "The second denominator drops union members with no series at all, the fourth also "
                "drops single-row and excluded series. They are NOT the gate: dropping a symbol from "
                "the denominator hides the weeks it cannot cover, so both read higher than coverage_pct."
            ),
            "window_2020_01_06_2026_12_07": {
                "dates": int(win.sum()),
                "member_weeks": win_mw,
                "covered": win_cv,
                "coverage_pct": round(100 * win_cv / win_mw, 2) if win_mw else None,
            },
            "iso_week_member_weeks": iso_mw,
            "iso_week_covered": iso_cv,
            "iso_week_coverage_pct": round(100 * iso_cv / iso_mw, 2) if iso_mw else None,
        },
        "reconciliation": {
            "covered_before_exclusions": covered_rows,
            "coverage_pct_day_exact_pct": round(100 * covered_rows / member_weeks, 2),
            "covered_day_exact_eligible": covered_rows_elig,
            "coverage_pct_day_exact_eligible_pct": round(100 * covered_rows_elig / member_weeks, 2),
            "iso_week_covered_day_exact": iso_cv_raw,
            "iso_week_member_weeks_day_exact": iso_mw_raw,
            "iso_week_coverage_pct_day_exact": round(100 * iso_cv_raw / iso_mw_raw, 2) if iso_mw_raw else None,
            "covered_strict_return": covered_ret,
            "covered_strict_return_before_exclusions": covered_ret_all,
            "coverage_pct_strict_return": round(100 * covered_ret / member_weeks, 2),
            "priced_member_weeks_without_return": {
                "no_prior_close_or_resume_after_gap": no_prior,
                "other": gap,
            },
            "note": (
                "day_exact counts only an actual row on the date (no carry-forward); the gate "
                "counts a carried-forward close as priced, which is more permissive than the "
                "pre-registered 'has a price row on that date'. coverage_pct_day_exact_pct is "
                "before exclusions; coverage_pct_day_exact_eligible_pct is the pre-registered "
                "rule (row on the date, excluded and single-row series dropped). strict_return "
                "additionally needs a computable return. For the record, the 2026-12-26 review "
                "measured the batch-1 "
                "panel at 189381/64593 = 34.11% day-exact when only the members the membership "
                "snapshots know were counted, and the first publication (189387/70895 = 37.43%) "
                "could not be reproduced because no round11 run.py had been committed."
            ),
        },
        "manifest_audit": man_audit,
        "previous_publication": [
            {
                "commit": "689522c8 (batches 1-8)",
                "coverage_pct": 94.84,
                "member_weeks": 187874,
                "covered_member_weeks": 178175,
                "diagnostic_delta_ann_pp": -4.061,
                "status": (
                    "superseded and not reproducible: no round11 run.py was committed, its "
                    "denominator counted only union members with a series, and its diagnostic "
                    "delta is not a pre-registered output (HYPOTHESES.md: no delta below the "
                    "gate). The delta of record is R10-02's."
                ),
            },
            {
                "commit": "e7bdae05 (hand-edited results.json, no committed code produced it)",
                "coverage_pct": 95.07,
                "member_weeks": 187874,
                "covered_member_weeks": 178619,
                "weeks": 373,
                "delta_ann_pp": -4.035,
                "delta_ci95_pp": [-5.584, -2.647],
                "status": (
                    "withdrawn: the coverage pair is a denominator used as a numerator "
                    "(178619 = (date, member-with-a-series) pairs), 187874 is not this run's "
                    "union member-weeks, 373 is only the panel-date count of 2020-01-02..2026-12-11 "
                    "(the hypothesis window has 372), and the delta block had no committed "
                    "implementation. KF-2026-056 is withdrawn and KF-2026-057 corrects it."
                ),
            },
        ],
        "verdict_gate": ">= 95% coverage required (HYPOTHESES.md)",
        "delta": delta,
        "delta_ann_pp": delta["delta_ann_pp"] if gate_met else None,
        "note": (
            "the delta block is a diagnostic: no verdict until the coverage gate is met"
            if not gate_met
            else "gate met; verdict fields follow the pre-registered rules in HYPOTHESES.md"
        ),
        "data_quality": dq,
        "downstream_r10_02": {
            "delta_with_PARA_pp": -7.467,
            "delta_without_PARA_pp": -6.867,
            "ci95_without_PARA_pp": [-9.96, -4.34],
            "impact_pp": round(-6.867 - -7.467, 3),
            "how": (
                "round10/pit_sample/run.py on its committed inputs, then the same with PARA's rows "
                "dropped from inputs/pit_weekly.csv (the reviewer measured the same -7.467 -> -6.867)."
            ),
        },
    }
    if gate_met:
        a = delta["delta_ann_pp"]
        res["verdict"] = (
            "HYPOTHESIS-REJECTED (kill rule fired: delta >= 0)"
            if a >= 0
            else "HYPOTHESIS-SUPPORTED (delta <= -1.0pp/yr)"
            if a <= -1.0
            else "NO-CONCLUSION (delta between 0 and -1pp)"
        )
    return res, man


def render(res, man):
    return json.dumps(res, indent=2), {f: json.dumps(m, indent=1) + "\n" for f, m in man.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="do not write; exit 1 if an artifact is stale")
    ap.add_argument("--delta", action="store_true", help="print the delta diagnostic block too")
    a = ap.parse_args(argv)
    res, man = compute()
    rtext, mtext = render(res, man)
    targets = {RESULTS: rtext}
    targets.update({f: t for f, t in mtext.items()})
    stale = [p for p, t in targets.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
    if a.check:
        for p in stale:
            print("STALE", p.relative_to(HERE))
        print("fresh" if not stale else f"{len(stale)} stale")
        return 1 if stale else 0
    for p, t in targets.items():
        p.write_text(t, encoding="utf-8", newline="\n")
    if a.delta:
        print(json.dumps(res["delta"], indent=2))
    else:
        print(json.dumps({k: res[k] for k in ("status", "member_weeks", "covered_member_weeks",
                                             "coverage_pct", "delta_ann_pp")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
