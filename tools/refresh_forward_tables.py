#!/usr/bin/env python3
"""Re-render the forward-test tables on the published hub page from this repo's artifact.

docs/strategies.html is a copy of upstream's hub render, so its two forward-test
tables are a render of UPSTREAM's docs/strategy_hub/prereg_forward.json. That copy
kept publishing a superseded duplicate (KYT-05R) as a live 0/100 registration and
KYT-05 as 0/100 after this repo's registry had corrected the universe and closed
nine forward trades, because upstream's artifact had not moved. A copied table is
only as fresh as the checkout it came from, so this tool re-renders exactly those
two tables from THIS repo's docs/forward_progress.json, in upstream's own markup.

What it owns (nothing else on the page):
  * the "Pre-registered forward tests" block: heading, provenance sentence, table and
    the caveat list under it;
  * the "Realized vs expected" table rows (the heading and its prose are left alone).

Where the t hurdle comes from. It is COMPUTED on every render from
docs/kyt_preregistrations.json -- the mirror of the forward source of record -- and
never inherited from docs/forward_progress.json:

    bar(family) = max(bonferroni_t(multiple_testing.family_trials[family]),
                      max filed gate.t_min of that family's registry rows)

That is the formula tools/hub_prereg_forward.py already uses. The caveat prints the
family bar; each row prints the gate the runner enforces for that row,
max(own filed t_min, bonferroni_t(family trials)).

The published bar used to be a fallback. Measured 2026-12-08: the page stated
z_fade's bar as 2.24 -- exactly bonferroni_t(2), the hurdle for TWO filed trials --
while the registry had five z_fade trials (bonferroni_t(5) = 2.58) and KYT-06 had
filed 2.87. Understating the bar flatters every z_fade row: a forward t = 2.30
reads as a pass against 2.24 and a fail against 2.58.

So a hurdle this tool cannot compute is never replaced by the last one it could.
If `multiple_testing` or `multiple_testing.family_trials[family]` is absent, the
caveat reads `z_fade UNKNOWN -- multiple_testing block absent from registry` and
the rows read `need UNKNOWN`; the page is written honestly and the run exits 1 so
the gate sees it. A number the code cannot derive is not published.

    python tools/refresh_forward_tables.py            # rewrite docs/strategies.html
    python tools/refresh_forward_tables.py --check    # exit 1 if the page is stale
    python tools/refresh_forward_tables.py --page PATH --registry PATH --check
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import sys
from statistics import NormalDist

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forward_horizon as FH  # noqa: E402  (the ONE horizon derivation)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
PAGE = os.path.join(DOCS, "strategies.html")
FP = os.path.join(DOCS, "forward_progress.json")
KPR = os.path.join(DOCS, "kyt_preregistrations.json")

BLOCK_START = "<h3 style='margin:18px 0 4px'>Pre-registered forward tests"
TABLE_A_HEAD = ("<table class='lbtab'><tr><th>test</th><th>start</th>"
                "<th>closed forward trades</th><th>open now</th><th>mean %</th><th>t</th>"
                "<th>PF</th><th>fixed horizon</th><th>verdict</th></tr>")
TABLE_B_MARK = "<th>closed / gate</th>"
UNKNOWN = "UNKNOWN"


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_registry(path=KPR):
    """The registry mirror, or {} when it cannot be read.

    An unreadable registry must degrade to UNKNOWN, not to an exception a caller
    could swallow into a stale page.
    """
    try:
        return load(path)
    except (OSError, ValueError):
        return {}


def bonferroni_t(trials, alpha=0.05):
    """Two-sided Bonferroni hurdle for a family of `trials` tests.

    Ported verbatim from tools/hub_variation_lab.py (same normal quantile, same
    two-decimal rounding) so this page cannot disagree with the runner about the
    number: k=2 -> 2.24, k=4 -> 2.50, k=5 -> 2.58, k=20 -> 3.02.
    """
    return round(NormalDist().inv_cdf(1 - alpha / (2.0 * max(1, int(trials)))), 2)


def filed_t_min(gate):
    """A filed gate's own hurdle, accepting both dialects (t_min canonical, min_t legacy).

    Returns None when the row filed no hurdle at all -- never 0.0, which would read
    as "free to pass".
    """
    g = gate or {}
    for key in ("t_min", "min_t"):
        if g.get(key) is not None:
            try:
                return float(g[key])
            except (TypeError, ValueError):
                continue
    return None


def superseded_ids(registry=None):
    reg = load_registry() if registry is None else registry
    return {e.get("id") for e in (reg.get("superseded_entries") or []) if e.get("id")}


def family_trials(registry):
    """multiple_testing.family_trials, which already counts retired trials.

    Empty when the block is absent: an empty mapping is what makes the bar
    UNKNOWN, so this function must not invent a denominator from the rows it can
    see.
    """
    mt = registry.get("multiple_testing") or {}
    trials = mt.get("family_trials") or {}
    return trials if isinstance(trials, dict) else {}


def family_bars(registry):
    """Per-family published hurdle: max(bonferroni_t(trials), max filed t_min).

    `status` is OK only when the denominator came from the registry. When
    multiple_testing (or this family's entry in it) is absent the family is
    UNKNOWN with a reason a reader can act on, and `bar` stays None.
    """
    trials = family_trials(registry)
    has_mt = bool(registry.get("multiple_testing"))
    out = {}
    for t in registry.get("tests") or []:
        fam = t.get("family")
        if not fam:
            continue
        rec = out.setdefault(fam, {"trials": None, "bonferroni": None,
                                   "filed": None, "bar": None,
                                   "status": UNKNOWN, "reason": None})
        tm = filed_t_min(t.get("gate"))
        if tm is not None:
            rec["filed"] = tm if rec["filed"] is None else max(rec["filed"], tm)
    for fam, rec in out.items():
        n = trials.get(fam)
        if not isinstance(n, int) or n <= 0:
            rec["reason"] = ("multiple_testing block absent from registry" if not has_mt
                             else "multiple_testing.family_trials.%s absent from registry" % fam)
            continue
        rec["trials"] = int(n)
        rec["bonferroni"] = bonferroni_t(n)
        floors = [v for v in (rec["bonferroni"], rec["filed"]) if v is not None]
        if not floors:
            rec["reason"] = "no bonferroni denominator and no filed t_min"
            continue
        rec["bar"] = round(max(floors), 2)
        rec["status"] = "OK"
    return out


def test_bar(test, bars):
    """(hurdle, why-not) for one row: the gate the runner enforces on that test.

    max(own filed t_min, bonferroni_t(family trials)). The family maximum is
    deliberately NOT applied here: KYT-06's filed 2.87 raises the family's
    published bar, not the gate on a test that filed 2.24.
    """
    fam = test.get("family")
    rec = bars.get(fam)
    if rec is None:
        return None, "family %s is not in the registry" % fam
    if rec["status"] != "OK":
        return None, rec["reason"]
    filed = filed_t_min(test.get("gate"))
    floors = [v for v in (filed, rec["bonferroni"]) if v is not None]
    return (round(max(floors), 2) if floors else None), None


def family_bar_text(fam, rec):
    """One family's published bar for the caveat, with its denominator stated."""
    if rec["status"] != "OK":
        return "%s %s - %s" % (fam, UNKNOWN, rec["reason"])
    if rec["filed"] is not None and rec["filed"] > rec["bonferroni"]:
        return ("%s %.2f at %d filed trials - bonferroni_t(%d) %.2f, and the %.2f filed by the "
                "family's own rows dominates"
                % (fam, rec["bar"], rec["trials"], rec["trials"], rec["bonferroni"], rec["filed"]))
    return ("%s %.2f at %d filed trials - bonferroni_t(%d) %.2f"
            % (fam, rec["bar"], rec["trials"], rec["trials"], rec["bonferroni"]))


def policy_warnings(registry):
    """Registry policy fields this page depends on, named when they are missing.

    `multiple_testing` is what makes the bar computable; a superseded trial that
    still counts in a denominator must say so (`counts_in_bonferroni_denominator`),
    or a reader cannot tell a retirement from a deletion.
    """
    out = []
    if not registry.get("multiple_testing"):
        out.append("registry has no multiple_testing block: every family's bar is UNKNOWN")
    for e in registry.get("superseded_entries") or []:
        if (e.get("counts_as_new_trial") is True
                and e.get("counts_in_bonferroni_denominator") is not True):
            out.append("%s carries counts_as_new_trial but counts_in_bonferroni_denominator is %r"
                       % (e.get("id"), e.get("counts_in_bonferroni_denominator")))
    return out


def _realized(t):
    return t.get("realized") or {}


def _iso_date(value):
    """A date, or None -- never a guess, so a bad stamp degrades to UNKNOWN."""
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def open_leg_age_days(leg):
    """Calendar days from a leg's entry to the bar it was marked on (None when unusable)."""
    entry = _iso_date(leg.get("entry_ts"))
    mark = _iso_date(leg.get("mark_date"))
    if entry is None or mark is None:
        return None
    return (mark - entry).days


def open_book(opens):
    """Aggregate the open book from fields the runner measured. Nothing is inferred.

    A leg that carries no `unrealized_pct` is counted as UNKNOWN, never as 0.0: the
    closed-trade gate is blind to open legs, so the whole point of this block is to
    show the reader what that blindness is holding.
    """
    opens = opens or []
    known = [float(o["unrealized_pct"]) for o in opens
             if isinstance(o.get("unrealized_pct"), (int, float))]
    ages = [a for a in (open_leg_age_days(o) for o in opens) if a is not None]
    marks = [str(o.get("mark_date"))[:10] for o in opens if o.get("mark_date")]
    return {
        "n": len(opens),
        "mean_unrealized_pct": (sum(known) / len(known)) if known else None,
        "worst_unrealized_pct": min(known) if known else None,
        "oldest_age_days": max(ages) if ages else None,
        "mark_date": max(marks) if marks else None,
        "incomplete": len(opens) - len(known),
    }


def _fmt_pct(value):
    return UNKNOWN if value is None else "%+.3f%%" % value


def _fmt_age(days):
    return UNKNOWN if days is None else "%dd" % days


def open_cell(tid, opens):
    """The 'open now' cell: the book in one line, then each leg with its return and age."""
    if not opens:
        return "flat"
    book = open_book(opens)
    summary = ("<span class='meta' data-open-book='%s'>%d legs &middot; mean %s &middot; "
               "worst %s &middot; oldest %s &middot; marked %s</span>"
               % (html.escape(str(tid)), book["n"], _fmt_pct(book["mean_unrealized_pct"]),
                  _fmt_pct(book["worst_unrealized_pct"]), _fmt_age(book["oldest_age_days"]),
                  html.escape(str(book["mark_date"] or UNKNOWN))))
    legs = "<br>".join(
        "%s %s %s (%s)" % (html.escape(str(o.get("symbol"))), html.escape(str(o.get("side"))),
                           _fmt_pct(o.get("unrealized_pct")), _fmt_age(open_leg_age_days(o)))
        for o in opens)
    return summary + "<br>" + legs


def open_book_warnings(tests):
    """Name any open leg whose mark the artifact does not carry, instead of printing 0."""
    out = []
    for t in tests:
        book = open_book(_realized(t).get("open_positions"))
        if book["n"] and book["incomplete"]:
            out.append("%s: %d of %d open leg(s) carry no unrealized_pct - printed %s, not 0"
                       % (t.get("id"), book["incomplete"], book["n"], UNKNOWN))
    return out


def horizon_cell(t):
    """The FROZEN horizon for one row, from its registry mirror block.

    The page used to carry only `progress.eta_date`, which is extrapolated from
    REALIZED pace: a stalling test pushes its own deadline out every time it stalls.
    The filed horizon below cannot move, so it is the date at which the claim must be
    withdrawn if the sample minimum is still unmet (an evidence kill).
    """
    hz = t.get("_horizon")
    if not hz or not hz.get("end_date"):
        return ("<span class='lag'>UNKNOWN</span><br><span class='meta'>no filed horizon "
                "block in docs/kyt_preregistrations.json</span>")
    n = _realized(t).get("n")
    if n is None:
        n = t.get("n") or 0
    st = FH.state(hz, t.get("_now") or "2100-01-01", n)
    tone = {"EVIDENCE_KILL": "lag", "N_MET": "beat"}.get(st, "")
    return ("%s<br><span class='meta'>%s d, %s &middot; <span class='%s'>%s</span></span>"
            % (html.escape(str(hz.get("end_date"))), hz.get("horizon_days"),
               html.escape(str(hz.get("method"))), tone, html.escape(st)))


def table_a_rows(tests, bars):
    out = []
    for t in tests:
        g = t.get("gate") or {}
        r = _realized(t)
        opentxt = open_cell(t.get("id"), r.get("open_positions") or [])
        verdict = str(t.get("verdict") or "?")
        tone = ("beat" if verdict.startswith("FORWARD_GATE_PASSED") else
                "lag" if verdict.startswith("FORWARD_FAILED") else "")
        p = t.get("params") or {}
        mean = r.get("mean_net_pct")
        if mean is None:
            mean = t.get("mean_net_pct")
        tstat = r.get("t")
        if tstat is None:
            tstat = t.get("t")
        pf = r.get("pf")
        if pf is None:
            pf = t.get("pf")
        n = r.get("n")
        if n is None:
            n = t.get("n") or 0
        hurdle, _why = test_bar(t, bars)
        need_t = ("%.2f" % hurdle) if hurdle is not None else UNKNOWN
        out.append(
            "<tr><td>%s<br><span class='meta'>%s lb %s / th %s</span></td>"
            "<td>%s</td><td class='num'>%d / %s</td><td>%s</td>"
            "<td class='num'>%s</td>"
            "<td class='num'>%s<br><span class='meta'>need %s</span></td>"
            "<td class='num'>%s<br><span class='meta'>need %.2f</span></td>"
            "<td>%s</td>"
            "<td class='%s'>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               html.escape(str(t.get("forward_start"))), n, g.get("min_n"), opentxt,
               ("%+.3f%%" % mean) if mean is not None else "&mdash;",
               tstat if tstat is not None else "&mdash;",
               need_t,
               ("%.2f" % pf) if pf is not None else "&mdash;",
               float(g.get("pf_min") or 0.0), horizon_cell(t), tone,
               html.escape(verdict)))
    return "".join(out)


def table_b_rows(tests):
    out = []
    for t in tests:
        pr = t.get("progress") or {}
        gs = t.get("gates") or {}
        r = _realized(t)
        p = t.get("params") or {}
        eta = pr.get("eta_date") or "no pace yet"
        if pr.get("pace_note"):
            eta = pr["pace_note"]
        out.append(
            "<tr><td>%s<br><span class='meta'>%s %s/%s</span></td>"
            "<td class='num'>%d / %d</td><td class='num'>%s</td>"
            "<td class='num'>%s</td><td>%s</td><td class='%s'>%s</td></tr>"
            % (html.escape(str(t.get("id"))), html.escape(str(t.get("family"))),
               p.get("lookback"), p.get("threshold"),
               pr.get("n") or 0, pr.get("min_n") or 0,
               ("%+.3f%%" % r["mean_net_pct"]) if r.get("mean_net_pct") is not None else "&mdash;",
               ("%.2f" % r["pf"]) if r.get("pf") is not None else "&mdash;",
               html.escape(str(eta)),
               "beat" if gs.get("n") else "lag",
               html.escape(str(t.get("verdict") or "?"))))
    return "".join(out)


def caveats_html(fp, tests, bars):
    """The artifact's caveats, with the family hurdles COMPUTED from the registry.

    The hurdle sentence is rebuilt rather than copied: a copied one outlives a gate
    change, and a computed-wrong one is worse than none, so an incomputable family
    prints UNKNOWN and names the missing field.
    """
    fams = sorted({t.get("family") for t in tests if t.get("family")})
    hurdles = ", ".join(
        family_bar_text(f, bars[f]) if f in bars else "%s %s - family not in registry" % (f, UNKNOWN)
        for f in fams)
    out = []
    for c in fp.get("caveats") or []:
        if "Bonferroni-corrected within each family" in c:
            c = ("The t gate is Bonferroni-corrected within each family (%s), computed from "
                 "docs/kyt_preregistrations.json's multiple_testing.family_trials, not across "
                 "the page: a FOREX z-fade test and a crypto breakout test are not competing "
                 "variants of one idea." % hurdles)
        out.append("<li>%s</li>" % html.escape(c))
    out.append("<li><b>Fixed horizon.</b> Each row's <code>fixed horizon</code> is filed in "
               "<code>docs/kyt_preregistrations.json</code> and frozen: it is derived once from "
               "the row's own in-sample trade rate (closed trades needed / trades per day), "
               "never from forward results, so it cannot slide. At that date an unmet sample "
               "minimum is an <b>evidence kill</b> &mdash; remain research-only, no extension "
               "(an extension after seeing the result is equivalent to adding trials). The "
               "pace projection elsewhere on this page is the opposite: it moves with realized "
               "progress. A rule needing more than 1825 days at its own filing rate is judged "
               "at the cap.</li>")
    out.append("<li>Open legs are marked to market at each leg's own <code>mark_date</code> and "
               "contribute <b>nothing</b> to the closed-trade counts. The gate has <b>no max-age "
               "clause</b>, so a rule with no time exit can carry a losing leg indefinitely and the "
               "closed count cannot see it - the open book above is the only place it shows.</li>")
    return "<ul class='meta'>%s</ul>" % "".join(out)


def block_a(fp, tests, bars):
    gen = str(fp.get("generated_at") or "unknown")[:19]
    block = (
        BLOCK_START + " &mdash; the clock started before the result</h3>"
        "<div class='meta'>The variation lab above is <b>in-sample</b> &mdash; its shortlist "
        "was picked on the same bars it was scored on, so those numbers are the best case, "
        f"not a forecast. These {len(tests)} rows are that shortlist filed "
        "<b>before</b> any forward bar existed, with the gate fixed in "
        "<code>docs/strategy_hub/kyt_preregistrations.json</code>. Only entries strictly "
        "after <code>forward_start</code> count, and the runner refuses a forward_start "
        f"earlier than its registration. Generated {html.escape(gen)} from this repo's "
        "<code>docs/forward_progress.json</code> (rows measured by "
        "<code>tools/hub_prereg_forward.py</code>), re-rendered into this page by "
        "<code>tools/refresh_forward_tables.py</code>.</div>"
        + TABLE_A_HEAD + table_a_rows(tests, bars) + "</table>"
        + caveats_html(fp, tests, bars)
    )
    want = sum(1 for t in tests if _realized(t).get("open_positions"))
    got = block.count("data-open-book=")
    if got != want:
        raise SystemExit(
            "open-book disclosure missing: %d row(s) hold open legs but the block carries "
            "%d open-book line(s). An open leg that contributes nothing to the closed count "
            "must still be shown, or the page hides a losing position the gate cannot see."
            % (want, got))
    return block


def refresh(page_html, fp, tests, bars, registry=None):
    """Return the page with both forward tables re-rendered. Raises if a block is missing.

    The FROZEN horizon is read from the registry mirror here (not from the artifact),
    because the artifact is a copy of upstream's and may not carry it yet; the page must
    show the filed deadline either way. `registry=None` loads this repo's mirror, so a
    caller that re-renders for comparison gets the identical bytes.
    """
    if registry is None:
        registry = load_registry()
    reg_tests = {t.get("id"): t for t in registry.get("tests") or []}
    for t in tests:
        t["_horizon"] = (reg_tests.get(t.get("id")) or {}).get("horizon")
        t["_now"] = str(fp.get("generated_at") or "")[:10] or None
    start = page_html.find(BLOCK_START)
    if start < 0:
        raise SystemExit("forward block not found: %r" % BLOCK_START[:40])
    head_end = page_html.find("<table", start)
    if head_end < 0:
        raise SystemExit("forward table not found after the block heading")
    close = page_html.find("</table>", head_end)
    if close < 0:
        raise SystemExit("forward table is not closed")
    after = close + len("</table>")
    tail_ul = re.match(r"\s*<ul class=['\"]meta['\"]>.*?</ul>", page_html[after:], re.S)
    if tail_ul:
        after += tail_ul.end()          # the caveat list is part of the block this tool owns
    page_html = page_html[:start] + block_a(fp, tests, bars) + page_html[after:]

    mark = page_html.find(TABLE_B_MARK)
    if mark < 0:
        raise SystemExit("progress table not found (marker %r)" % TABLE_B_MARK)
    tstart = page_html.rfind("<table", 0, mark)
    tend = page_html.find("</table>", mark)
    if tstart < 0 or tend < 0:
        raise SystemExit("progress table bounds not found")
    hdr_start = page_html.find("<tr>", tstart)
    hdr_end = page_html.find("</tr>", hdr_start) + len("</tr>")
    if hdr_start < 0 or hdr_end <= len("</tr>"):
        raise SystemExit("progress table header row not found")
    head = page_html[tstart:hdr_end]
    page_html = page_html[:tstart] + head + table_b_rows(tests) + "</table>" + page_html[tend + len("</table>"):]
    return page_html


def unknown_families(tests, bars):
    """Families whose published bar could not be computed, with the reason."""
    out = []
    for fam in sorted({t.get("family") for t in tests if t.get("family")}):
        rec = bars.get(fam)
        if rec is None:
            out.append((fam, "family not in registry"))
        elif rec["status"] != "OK":
            out.append((fam, rec["reason"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Re-render the hub page's forward-test tables.")
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--registry", default=KPR, help="registry mirror the bar is computed from")
    ap.add_argument("--check", action="store_true", help="exit 1 if the page differs from a fresh render")
    a = ap.parse_args(argv)

    fp = load(FP)
    registry = load_registry(a.registry)
    skip = superseded_ids(registry)
    tests = [t for t in (fp.get("tests") or []) if t.get("id") not in skip]
    if not tests:
        raise SystemExit("docs/forward_progress.json carries no live forward tests")
    bars = family_bars(registry)
    reg_tests = {t.get("id"): t for t in registry.get("tests") or []}
    missing_horizon = []
    for t in tests:
        rt = reg_tests.get(t.get("id")) or {}
        t["_horizon"] = rt.get("horizon")
        t["_now"] = str(fp.get("generated_at") or "")[:10] or None
        if not (t["_horizon"] or {}).get("end_date"):
            missing_horizon.append(t.get("id"))
    with open(a.page, encoding="utf-8") as fh:
        page = fh.read()
    fresh = refresh(page, fp, tests, bars, registry=registry)
    leftover = [sid for sid in sorted(skip) if sid in fresh]
    unknown = unknown_families(tests, bars)

    rc = 0
    if a.check:
        if fresh != page:
            print("STALE: %s does not match a fresh render from docs/forward_progress.json" % a.page,
                  file=sys.stderr)
            rc = 1
        else:
            print("OK: %s renders %d forward tests (%s)" % (
                os.path.basename(a.page), len(tests), ", ".join(t["id"] for t in tests)))
    else:
        with open(a.page, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(fresh)
        print("wrote %s: %d forward tests (%s)" % (
            a.page, len(tests), ", ".join(t["id"] for t in tests)))
    for fam, why in unknown:
        print("UNKNOWN: %s bar not published -- %s" % (fam, why), file=sys.stderr)
        rc = 1
    for w in policy_warnings(registry):
        print("POLICY: %s" % w, file=sys.stderr)
        rc = 1
    for w in open_book_warnings(tests):
        print("OPEN BOOK: %s" % w, file=sys.stderr)
        rc = 1
    if leftover:
        print("WARNING: superseded id(s) still printed on the page: " + ", ".join(leftover),
              file=sys.stderr)
        rc = 1
    if missing_horizon:
        print("HORIZON: no filed horizon block for %s - the evidence kill has no date to "
              "fire at (run tools/forward_horizon.py --stamp upstream and mirror it)"
              % ", ".join(missing_horizon), file=sys.stderr)
        rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
