"""R11-01 FULL point-in-time S&P 500 rebuild: coverage audit and the 95% gate.

Regenerates results.json (and the per-series manifest fields of
inputs/batches/batch_<k>.json) from the COMMITTED inputs. It fetches nothing:
  - inputs/pit_weekly_all.csv                  weekly close/adj per symbol, Yahoo chart
  - ../../round10/pit_sample/inputs/membership.csv   S&P 500 snapshot membership (fja05680/sp500)

Usage
  python run.py           rewrite results.json and the manifest fields, print a summary
  python run.py --check   exit 1 (listing what is stale) if the committed artifacts differ

Every number in results.json comes from this file, so it can be recomputed from the
committed code and data. (The 2026-12-26 review of PR #113 found results.json citing
189387/70895 = 37.43% with no round11 run.py committed at all.)

Definitions, fixed here BEFORE the numbers are read:
  union         the members of the last membership snapshot + every ticker whose
                membership ended on or after WINDOW_START per that snapshot file.
  member_week   one (date, union member) pair, over every date of the price panel.
  covered       that member has a price row on that date and its series is not excluded
                (see EXCLUDED / MIN_ROWS). A row is what "priced" means in HYPOTHESES.md;
                the stricter count that also has a computable return is reported too.
  coverage      covered / member_weeks over the FULL union; a verdict needs >= 95%.
                A denominator of "union members that have a series" is reported as a
                diagnostic only: it hides the union members Yahoo has no series for and
                must never be read as the gate.
"""

import argparse
import hashlib
import json
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
MEMBERSHIP = HERE.parent.parent / "round10" / "pit_sample" / "inputs" / "membership.csv"
PANEL = HERE / "inputs" / "pit_weekly_all.csv"
BATCHES = HERE / "inputs" / "batches"
RESULTS = HERE / "results.json"
WINDOW_START = "2020-01-02"
GATE_PCT = 95.0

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


def compute():
    snaps_d, snaps_s = load_membership(MEMBERSHIP)
    current, ended = union_of(snaps_d, snaps_s, WINDOW_START)
    union = current | ended

    d = load_panel()
    raw = PANEL.read_text(encoding="utf-8")
    px = d.pivot_table(index="date", columns="sym", values="adj", aggfunc="last").sort_index()
    ret = px.pct_change(fill_method=None)

    rows_per = d.groupby("sym").size()
    has_series = set(rows_per.index)
    # The membership matrix spans the WHOLE union: a member Yahoo has no series for still
    # owns its member-weeks, it just never covers them.
    syms = sorted(union | has_series)
    dates = px.index  # a member is "priced" on a date when it has a row there (HYPOTHESES)
    R = px.reindex(index=dates, columns=syms).notna().to_numpy()
    P = ret.reindex(index=dates, columns=syms).notna().to_numpy()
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
    covered_rows = int((M & R).sum())  # before exclusions: the review's "day-exact"
    covered_ret = int((M & P & elig).sum())  # strict: member also has a computable return
    covered_ret_all = int((M & P).sum())
    mw_series = int((M & present).sum())
    mw_series_eligible = int((M & (present & elig)).sum())
    iso_mw, iso_cv = iso_week_coverage(dates, M, R, elig, port_days)
    # Same gate over the pre-registered hypothesis window (HYPOTHESES.md), as a diagnostic:
    # the gate itself is measured over the whole panel, which is what the review recomputed.
    win = (dates >= pd.Timestamp("2020-01-06")) & (dates <= pd.Timestamp("2026-12-07"))
    win_mw = int((M[win] & port_days[win, None]).sum())
    win_cv = int((M[win] & R[win] & elig).sum())
    _, iso_cv_all = iso_week_coverage(dates, M, R, present, port_days)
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

    res = {
        "id": "R11-01",
        "status": "INCOMPLETE",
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
        "symbols_in_panel": int(len(rows_per)),
        "symbols_priced_total": int(len(eligible)),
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
            "coverage_pct_before_exclusions": round(100 * covered_rows / member_weeks, 2),
            "iso_week_covered_before_exclusions": iso_cv_all,
            "iso_week_coverage_pct_before_exclusions": round(100 * iso_cv_all / iso_mw, 2),
            "covered_strict_return": covered_ret,
            "covered_strict_return_before_exclusions": covered_ret_all,
            "coverage_pct_strict_return": round(100 * covered_ret / member_weeks, 2),
            "priced_member_weeks_without_return": {
                "no_prior_close_or_resume_after_gap": no_prior,
                "other": gap,
            },
            "note": (
                "the numbers above are this run's, on the committed panel. For the record, the "
                "2026-12-26 review measured the batch-1 panel at 189381/64593 = 34.11% day-exact "
                "and 34.95% ISO-week counting only the union members the membership snapshots "
                "know; the first publication (189387/70895 = 37.43%) could not be reproduced "
                "because no round11 run.py had been committed. The strict return-bearing count is "
                "the floor: a member's first date has no prior close."
            ),
        },
        "previous_publication": {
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
        "verdict_gate": ">= 95% coverage required (HYPOTHESES.md)",
        "delta_ann_pp": None,
        "note": "no verdict until the coverage gate is met",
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
    return res, man


def render(res, man):
    return json.dumps(res, indent=2), {f: json.dumps(m, indent=1) + "\n" for f, m in man.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="do not write; exit 1 if an artifact is stale")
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
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
