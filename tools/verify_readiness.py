#!/usr/bin/env python3
"""Consistency validator for docs/readiness.html — the four verified contradictions (RD-1..RD-4).

docs/readiness_verification.json records four ways the hand-maintained readiness sheet
contradicted the repo's own artifacts.  A regeneration fixes them once; only a checker
stops them coming back.  This file parses the *rendered page* and compares every affected
cell against the artifact that owns it:

  RD-1  Row 1 (forward ledger) and the G1 row may not claim a better state than
        action_status.json (T1), gate_stamp.json (blocking) and forward_progress.json
        (registered tests, closed trades) support.  The page status must EQUAL the
        derived status, so a stale PASS and a stale "NOT WIRED" both fail.
        T1 may be PENDING as well as PASS/FAIL (docs/adr/0001-zero-closed-forward-trades.md):
        a fresh registry with runnable tests, an open position and no closed trade yet.  It
        derives row 1 = FAIL on purpose -- PENDING still blocks -- and the renderer carries the
        state, its opened_at and its deadline in the page's T1-state cell and row 1 evidence.
  RD-2  Every G8 "worse than -50%" figure must equal regime_drawdown.json
        (80 of 197 rows, worst CM-12 at -182.2%).  The stale 109 / -322.9% pair is
        named explicitly, and the page may not state both 109 and 80 for the same
        population.  (-50% itself stays legitimate: it is the gate's threshold, not a
        population count, so only counts are checked against the artifact.)
  RD-3  G10 prose and the interval table must agree.  An interval that is entirely
        positive may not be described as "entirely negative" (BOND +1.6% [+0.5,+2.7]
        is the case that shipped).  Intervals quoted in prose must also match the same
        class's table row within 0.25 pp, and each row's 'clears zero' must match its
        own interval.
  RD-4  Gate 2 / row 2 ann_method coverage must equal the count derived from
        strategies_hub.json (227 of 296 rows carry benchmark.ann_method); "null on all
        rows" is a failure.

Additionally the page's verified-issues banner (element id="readiness-verification")
must be PRESENT while any check fails and ABSENT once all four hold.  The banner's own
text is excluded from every numeric check, because it deliberately quotes the stale
values it describes.

PAGE CONTRACT — what the renderer must keep so this stays machine-checkable:
  * a scorecard <table> whose header row is <th>#</th><th>Criterion</th><th>Status</th>
    <th>Evidence (computed)</th><th>Next action</th>, one <tr> per gate, id in the first cell
    ("1", "G1", "G8", "G10") and the badge text PASS / FAIL / NOT WIRED in the Status cell;
  * one <table> with a "Class" and a "95% interval" column ("+0.48% .. +2.69%"), one row per
    asset class, plus a "Clears zero" column when it is rendered;
  * the verified-issues banner as an element with id="readiness-verification".
  Rows are found by id first and by criterion text second, and columns are mapped by header
  name first and by position second, so a re-render that keeps this shape needs no change here.
  A different shape fails loudly with "not found in the scorecard table" rather than passing.

Stdlib only, no network.  Exit 0 = every check passed, 1 = at least one failed.

    python tools/verify_readiness.py                      # live page
    python tools/verify_readiness.py --page some.html --docs DIR
    python tools/verify_readiness.py --json               # machine-readable summary
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from html.parser import HTMLParser

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PAGE = os.path.join(REPO, "docs", "readiness.html")
DEFAULT_DOCS = os.path.join(REPO, "docs")

BANNER_ID = "readiness-verification"
BADGES = ("PASS", "FAIL", "NOT WIRED")
MINUS = "\u2212"          # the page renders -50% with U+2212 in places
TOL_PP = 0.25             # prose rounds to 0.1 pp; allow one rounding step plus slack
VOID = {"br", "img", "meta", "link", "input", "hr", "source", "area", "base",
        "col", "embed", "param", "track", "wbr"}


# --------------------------------------------------------------------------- HTML model
class _Doc(HTMLParser):
    """Minimal DOM: tables of rows of cells, section text, element ids, flat text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.ids = set()
        self.sections = []
        self._text = []
        self._open = []                 # [(tag, is_banner)] - banner text is excluded
        self._table = None
        self._row = None
        self._cell = None
        self._section = None
        self._in_h2 = False
        self._h2 = []

    def _in_banner(self):
        return any(flag for _t, flag in self._open)

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        a = dict(attrs)
        banner = a.get("id") == BANNER_ID or a.get("data-verified-issues") is not None
        if banner:
            self.ids.add(BANNER_ID)
        self._open.append((tag, banner))
        if self._in_banner():
            return                      # nothing inside the banner is page data
        if tag == "section":
            self._section = {"heading": "", "text": [], "tables": []}
            self.sections.append(self._section)
        elif tag == "h2":
            self._in_h2, self._h2 = True, []
        elif tag == "table":
            self._table = {"rows": [], "section": self._section}
            self.tables.append(self._table)
            if self._section is not None:
                self._section["tables"].append(self._table)
        elif tag == "tr" and self._table is not None:
            self._row = []
            self._table["rows"].append(self._row)
        elif tag in ("td", "th") and self._row is not None:
            self._cell = {"tag": tag, "text": []}
            self._row.append(self._cell)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        for i in range(len(self._open) - 1, -1, -1):
            if self._open[i][0] == tag:
                del self._open[i:]
                break
        if self._in_banner():
            return
        if tag == "section":
            if self._section is not None:
                self._section["text"] = _norm("".join(self._section["text"]))
            self._section = None
        elif tag == "h2":
            self._in_h2 = False
            if self._section is not None:
                self._section["heading"] = _norm("".join(self._h2))
        elif tag == "table":
            self._table, self._row, self._cell = None, None, None
        elif tag == "tr":
            self._row, self._cell = None, None
        elif tag in ("td", "th"):
            self._cell = None

    def handle_data(self, data):
        if self._in_banner():
            return
        self._text.append(data)
        if self._in_h2:
            self._h2.append(data)
        if self._section is not None:
            self._section["text"].append(data)
        if self._cell is not None:
            self._cell["text"].append(data)

    @property
    def text(self):
        return _norm("".join(self._text))

    def rows(self):
        for t in self.tables:
            for r in t["rows"]:
                if r:
                    yield t, r


def _norm(s):
    return " ".join((s or "").split())


def _num(raw):
    """'+0.48%' / '-182.2' / '1,234' / unicode minus -> float."""
    s = (raw or "").replace(MINUS, "-").replace("\u2013", "-").replace("\u2014", "-")
    s = s.replace("%", "").replace(",", "").replace("+", "").strip()
    return float(s)


def _cell(cell):
    return _norm("".join(cell["text"]))


def _cells(row):
    return [_cell(c) for c in row]


def _header_map(table):
    """Column-name -> index, when the table's first row is a <th> header row."""
    if not table or not table["rows"]:
        return None
    head = table["rows"][0]
    if not head or any(c["tag"] != "th" for c in head):
        return None
    m = {}
    for i, c in enumerate(head):
        n = _cell(c).lower()
        if not n:
            continue
        if "status" in n:
            m.setdefault("status", i)
        elif "evidence" in n:
            m.setdefault("evidence", i)
        elif "criterion" in n:
            m.setdefault("criterion", i)
        elif n.startswith("#") or n in ("id", "gate"):
            m.setdefault("id", i)
        elif "next" in n:
            m.setdefault("next", i)
    return m or None


def _row_fields(table, row):
    """Cells of one row as a dict, by header name when available, else positionally."""
    cs = _cells(row)
    hm = _header_map(table)
    if hm and "id" in hm:
        get = lambda k, d="": cs[hm[k]] if k in hm and hm[k] < len(cs) else d
        return {"id": get("id"), "criterion": get("criterion"),
                "status": get("status"), "evidence": get("evidence"),
                "next": get("next"), "cells": cs}
    return {"id": cs[0] if cs else "", "criterion": cs[1] if len(cs) > 1 else "",
            "status": cs[2] if len(cs) > 2 else "",
            "evidence": cs[3] if len(cs) > 3 else "",
            "next": cs[4] if len(cs) > 4 else "", "cells": cs}


def _badge(field_value, cells):
    v = (field_value or "").strip().upper()
    if v in BADGES:
        return v
    for c in cells:
        if c.strip().upper() in BADGES:
            return c.strip().upper()
    m = re.search(r"\bNOT WIRED\b|\bPASS\b|\bFAIL\b", (field_value or ""), re.I)
    return m.group(0).upper() if m else ""


def _find_row(doc, rid, criterion_needles=()):
    """Locate a scorecard row by its id cell, falling back to criterion text."""
    for t, row in doc.rows():
        f = _row_fields(t, row)
        if f["id"].strip().upper() == rid.upper() and len(f["cells"]) >= 4:
            return f
    for t, row in doc.rows():
        f = _row_fields(t, row)
        if len(f["cells"]) >= 4 and any(n.lower() in (f["criterion"] or "").lower()
                                       for n in criterion_needles):
            return f
    return None


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+", text or "") if s.strip()]


def _parse_interval(text):
    """'[+0.5, +2.7]' or '+0.48% .. +2.69%' -> (lo, hi) in percent units."""
    t = (text or "").replace(MINUS, "-").replace("\u2013", "-").replace("\u2014", "-")
    m = re.search(r"\[\s*([+-]?\d+(?:\.\d+)?)\s*%?\s*,\s*([+-]?\d+(?:\.\d+)?)\s*%?\s*\]", t)
    if m:
        return _num(m.group(1)), _num(m.group(2))
    m = re.search(r"([+-]?\d+(?:\.\d+)?)\s*%\s*(?:\.\.|…|to|\.\.\.)\s*([+-]?\d+(?:\.\d+)?)\s*%", t)
    if m:
        return _num(m.group(1)), _num(m.group(2))
    return None


def _sign(lo, hi):
    if lo > 0:
        return "positive"
    if hi < 0:
        return "negative"
    return "straddles"


# --------------------------------------------------------------------------- sources
def _load(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def derive_t1(action_path):
    """T1 state + the closed-test count its own evidence states."""
    j = _load(action_path)
    checks = {c.get("id"): c for c in (j.get("checks") or [])}
    t1 = checks.get("T1") or {}
    ev = t1.get("evidence") or ""
    m = re.search(r"closed_tests\s*=\s*(-?\d+)", ev)
    return {"state": (t1.get("state") or "MISSING"),
            "closed_tests": int(m.group(1)) if m else None,
            "evidence": ev}


def derive_gate(gate_path):
    j = _load(gate_path)
    return {"status": j.get("status"), "blocking": list(j.get("blocking") or [])}


def derive_forward(fp_path):
    j = _load(fp_path)
    tests = j.get("tests") or []
    closed = sum(int((t.get("realized") or {}).get("n") or 0) for t in tests)
    progress = [t.get("progress") for t in tests]
    wired = bool(tests) and all(
        isinstance(p, dict) and "eta_days" in p and "pace_note" in p for p in progress)
    etas = [p.get("eta_days") for p in progress if isinstance(p, dict)]
    if not wired:
        g1 = "NOT WIRED"                       # the artifact has no time-to-verdict slot
    elif tests and all(e is not None for e in etas):
        g1 = "PASS"                            # every test publishes a date
    else:
        g1 = "FAIL"                            # wired, but no test can be scheduled yet
    return {"tests": len(tests), "closed": closed, "wired": wired,
            "etas": sum(1 for e in etas if e is not None), "g1": g1}


def derive_drawdown(dd_path):
    j = _load(dd_path)
    s = j.get("drawdown_summary") or {}
    worst = (j.get("worst_ten_strategies") or [{}])[0]
    return {"total": s.get("total_strategies"), "m25": s.get("exceed_minus_25_percent"),
            "m50": s.get("exceed_minus_50_percent"),
            "m100": s.get("exceed_minus_100_percent"),
            "worst_id": worst.get("row_id"),
            "worst_pct": round(100.0 * float(worst["max_drawdown"]), 1)
            if worst.get("max_drawdown") is not None else None}


def derive_ann(hub_path):
    j = _load(hub_path)
    rows = j.get("strategies") or []
    cov = sum(1 for r in rows
              if isinstance(r.get("benchmark"), dict)
              and _norm(str(r["benchmark"].get("ann_method") or "")))
    return {"coverage": cov, "total": int(j.get("count") or len(rows))}


# --------------------------------------------------------------------------- RD-1
def check_rd1(doc, docs):
    problems = []
    try:
        t1 = derive_t1(os.path.join(docs, "action_status.json"))
        gate = derive_gate(os.path.join(docs, "gate_stamp.json"))
        fwd = derive_forward(os.path.join(docs, "forward_progress.json"))
    except (OSError, ValueError) as exc:
        return ["a source file for RD-1 is missing or unparseable (action_status.json / "
                "gate_stamp.json / forward_progress.json): %s" % exc], {}
    derived = {"t1": t1, "gate": gate, "forward": fwd}

    reasons = []
    if t1["state"] != "PASS":
        reasons.append("action_status.json T1=%s (closed_tests=%s)"
                       % (t1["state"], t1["closed_tests"]))
    if str(gate["status"] or "").upper() in ("BLOCKED", "FAIL", "HOLD") or "T1" in gate["blocking"]:
        reasons.append("gate_stamp.json status=%s blocking=%s"
                       % (gate["status"], gate["blocking"]))
    if fwd["tests"] and fwd["closed"] == 0:
        reasons.append("forward_progress.json %d tests / %d closed trades"
                       % (fwd["tests"], fwd["closed"]))
    derived["row1"] = "FAIL" if reasons else "PASS"

    row = _find_row(doc, "1", ("forward ledger",))
    if row is None:
        problems.append("row 1 (forward ledger) not found in the scorecard table")
    else:
        got = _badge(row["status"], row["cells"])
        if got != derived["row1"]:
            problems.append(
                "row 1 status cell = %r but the sources derive %r: %s"
                % (got or "<empty>", derived["row1"],
                   "; ".join(reasons) or "all sources pass"))

    g1 = _find_row(doc, "G1", ("time-to-verdict", "time to verdict"))
    if g1 is None:
        problems.append("G1 row (time-to-verdict) not found in the scorecard table")
    else:
        got = _badge(g1["status"], g1["cells"])
        if got != fwd["g1"]:
            problems.append(
                "G1 status cell = %r but forward_progress.json derives %r: %d of %d tests "
                "carry progress.eta_days/pace_note, %d have a computable ETA, %d closed trades"
                % (got or "<empty>", fwd["g1"], fwd["tests"], fwd["tests"], fwd["etas"],
                   fwd["closed"]))
    return problems, derived


# --------------------------------------------------------------------------- RD-2
def check_rd2(doc, docs):
    problems = []
    try:
        dd = derive_drawdown(os.path.join(docs, "regime_drawdown.json"))
    except (OSError, ValueError) as exc:
        return ["regime_drawdown.json missing or unparseable: %s" % exc], {}
    if dd["m50"] is None or dd["worst_pct"] is None:
        return ["regime_drawdown.json has no drawdown_summary/worst_ten_strategies"], dd

    row = _find_row(doc, "G8", ("drawdown circuit breaker",))
    if row is None:
        problems.append("G8 row (drawdown circuit breaker) not found in the scorecard table")
        ev = ""
    else:
        ev = row["evidence"]
        count = None
        for s in _sentences(ev):
            if "50%" not in s and "-50" not in s and MINUS + "50" not in s:
                continue
            m = re.search(r"(\d[\d,]*)\s+(?:of\s+(\d[\d,]*)\s+)?strateg", s)
            if m:
                count = int(m.group(1).replace(",", ""))
                break
        if count is None:
            problems.append("G8 evidence does not state how many strategies exceed -50%%; "
                            "regime_drawdown.json: %s of %s"
                            % (dd["m50"], dd["total"]))
        elif count != dd["m50"]:
            stale = " (stale literal 109 - it must not come back)" if count == 109 else ""
            problems.append("G8 evidence cell states %d strategies worse than -50%%%s; "
                            "regime_drawdown.json: %s of %s"
                            % (count, stale, dd["m50"], dd["total"]))

        # a percentage is the normal render; fall back to a signed number right after
        # "worst is/at" so "worst is -182.2" without a %% sign still parses
        m = re.search(r"worst[^.]{0,80}?([-%s]?\d+(?:\.\d+)?)\s*%%" % MINUS, ev)
        if not m:
            m = re.search(r"worst\s+(?:is|at|drawdown of)\s+([-%s]?\d+(?:\.\d+)?)" % MINUS, ev)
        if not m:
            problems.append("G8 evidence does not state a worst drawdown; "
                            "regime_drawdown.json: %s at %s%%"
                            % (dd["worst_id"], dd["worst_pct"]))
        else:
            got = _num(m.group(1))
            if abs(got - dd["worst_pct"]) > 0.05:
                stale = " (stale literal -322.9% - it must not come back)" if abs(got + 322.9) < 0.1 else ""
                problems.append("G8 evidence cell worst = %s%%%s; regime_drawdown.json: "
                                "%s at %s%%" % (got, stale, dd["worst_id"], dd["worst_pct"]))
        m = re.search(r"worst\s+(?:is\s+)?([A-Za-z][\w\-]{1,})\s+at\b", ev)
        if m and m.group(1).upper() != str(dd["worst_id"]).upper():
            problems.append("G8 evidence names %s as the worst row; regime_drawdown.json: %s"
                            % (m.group(1), dd["worst_id"]))

    # the page may not state both 109 and 80 for the same population
    for s in _sentences(doc.text):
        if re.search(r"\b109\b", s) and re.search(r"(strateg|drawdown|exceed|50\s*%)", s, re.I):
            problems.append("page states 109 in a drawdown sentence (%r) while also stating "
                            "%s; regime_drawdown.json: %s of %s"
                            % (s[:90], dd["m50"], dd["m50"], dd["total"]))
            break

    # the standalone drawdown paragraph, when present, must match the artifact too
    m = re.search(r"(\d[\d,]*)\s+strategies with trades\s*:\s*([\d,]+)\s+exceed\s*[-%s]\s*25\s*%%"
                  r"\s*,?\s*([\d,]+)\s+exceed\s*[-%s]\s*50\s*%%\s*,?\s*([\d,]+)\s+exceed\s*[-%s]\s*100\s*%%"
                  % (MINUS, MINUS, MINUS), doc.text)
    if m:
        got = tuple(int(m.group(i).replace(",", "")) for i in (1, 2, 3, 4))
        want = (dd["total"], dd["m25"], dd["m50"], dd["m100"])
        if got != want:
            problems.append("drawdown paragraph states total/25/50/100 = %s; "
                            "regime_drawdown.json: %s" % (got, want))
    return problems, dd


# --------------------------------------------------------------------------- RD-3
NEG_STRONG = re.compile(r"entirely negative|entirely below zero|all negative|"
                        r"all below zero|negative across", re.I)
POS_STRONG = re.compile(r"entirely positive|entirely above zero|all positive|"
                        r"all above zero|positive across", re.I)
BELOW = re.compile(r"below zero", re.I)
ABOVE = re.compile(r"above zero", re.I)
NEG_WORD = re.compile(r"\bnegative\b", re.I)
POS_WORD = re.compile(r"\bpositive\b", re.I)


def _bench_table(doc):
    for t in doc.tables:
        head = [_cell(c).lower() for c in (t["rows"][0] if t["rows"] else [])]
        if any("interval" in h for h in head) and any("class" in h for h in head):
            return t
    return None


def _col(table, *needles):
    """Index of the first header cell containing one of the needles."""
    if not table or not table["rows"]:
        return None
    for i, c in enumerate(table["rows"][0]):
        n = _cell(c).lower()
        if any(k in n for k in needles):
            return i
    return None


def _bench_rows(doc):
    """{CLASS: {mean, lo, hi, clears}} read from the page's own interval table."""
    t = _bench_table(doc)
    if t is None:
        return {}, None
    i_cls = _col(t, "class") or 0
    i_mean = _col(t, "mean")
    i_iv = _col(t, "interval")
    i_clr = _col(t, "clear")
    out = {}
    for row in t["rows"][1:]:
        cs = _cells(row)
        if len(cs) < 4:
            continue
        iv = _parse_interval(cs[i_iv] if i_iv is not None and i_iv < len(cs) else " ".join(cs))
        if iv is None:
            continue
        mean = None
        if i_mean is not None and i_mean < len(cs):
            try:
                mean = _num(cs[i_mean])
            except ValueError:
                mean = None
        out[cs[i_cls].upper()] = {"mean": mean, "lo": iv[0], "hi": iv[1],
                                  "clears": cs[i_clr] if i_clr is not None and i_clr < len(cs) else ""}
    return out, t


def check_rd3(doc, docs):
    problems = []
    rows, table = _bench_rows(doc)
    if not rows:
        return ["the class-interval table (Class … 95% interval) is missing or unparseable"], {}

    # 1) the table must agree with itself: interval sign vs the 'clears zero' column
    for cls, r in sorted(rows.items()):
        sign = _sign(r["lo"], r["hi"])
        want = "no" if sign == "straddles" else "yes"
        got = (r["clears"] or "").strip().lower()
        if got in ("yes", "no") and got != want:
            problems.append("%s row: interval %+.2f%%..%+.2f%% implies clears-zero=%s but "
                            "the cell says %r" % (cls, r["lo"], r["hi"], want, r["clears"]))

    # 2) prose next to the numbers must not put a class on the wrong side of zero
    scope = []
    g10 = _find_row(doc, "G10", ("beats its benchmark",))
    if g10 is None:
        problems.append("G10 row (class beats benchmark) not found in the scorecard table")
        cell = ""
    else:
        cell = g10["evidence"]
        scope.append(("G10 evidence", cell))
    if table is not None and table.get("section"):
        scope.append(("benchmark-excess section", table["section"]["text"]))

    for where, text in scope:
        for s in _sentences(text):
            named = [c for c in rows
                     if re.search(r"(?<![A-Z0-9])%s(?![A-Z0-9])" % re.escape(c), s)]
            if not named:
                continue
            neg_m = NEG_STRONG.search(s) or BELOW.search(s)
            pos_m = POS_STRONG.search(s) or ABOVE.search(s)
            for c in named:
                r = rows[c]
                sign = _sign(r["lo"], r["hi"])
                iv = "%+.2f%% .. %+.2f%%" % (r["lo"], r["hi"])
                if neg_m and sign != "negative":
                    problems.append("%s: prose says %r about %s, but the interval cell for "
                                    "%s is %s (%s)" % (where, neg_m.group(0), c, c, iv, sign))
                elif pos_m and sign != "positive":
                    problems.append("%s: prose says %r about %s, but the interval cell for "
                                    "%s is %s (%s)" % (where, pos_m.group(0), c, c, iv, sign))
                elif not (neg_m or pos_m):
                    if NEG_WORD.search(s) and r["mean"] is not None and r["mean"] > 0:
                        problems.append("%s: prose calls %s negative, but its mean excess "
                                        "cell is %+.2f%%" % (where, c, r["mean"]))
                    elif POS_WORD.search(s) and r["mean"] is not None and r["mean"] < 0:
                        problems.append("%s: prose calls %s positive, but its mean excess "
                                        "cell is %+.2f%%" % (where, c, r["mean"]))

    # 3) intervals quoted in prose must equal the same class's table row (within rounding)
    flat = (cell or "").replace(MINUS, "-")
    for c, r in sorted(rows.items()):
        for m in re.finditer(r"(?<![A-Z0-9])%s(?![A-Z0-9])\s*([+-]?\d+(?:\.\d+)?)\s*%%?\s*"
                             r"(\[[^\]]{3,40}\])" % re.escape(c), flat):
            iv = _parse_interval(m.group(2))
            if iv is None:
                continue
            pm = _num(m.group(1))
            if abs(pm - r["mean"]) > TOL_PP:
                problems.append("G10 evidence: prose mean for %s is %+.2f%%; its table row "
                                "says %+.2f%%" % (c, pm, r["mean"]))
            if abs(iv[0] - r["lo"]) > TOL_PP or abs(iv[1] - r["hi"]) > TOL_PP:
                problems.append("G10 evidence: prose interval for %s is [%+.1f,%+.1f]; its "
                                "table row says [%+.2f,%+.2f]"
                                % (c, iv[0], iv[1], r["lo"], r["hi"]))
    return problems, rows


# --------------------------------------------------------------------------- RD-4
def check_rd4(doc, docs):
    problems = []
    try:
        ann = derive_ann(os.path.join(docs, "strategies_hub.json"))
    except (OSError, ValueError) as exc:
        return ["strategies_hub.json missing or unparseable: %s" % exc], {}
    cov, total = ann["coverage"], ann["total"]
    txt = doc.text

    if re.search(r"ann_method\s+(?:is\s+|are\s+)?(?:null|missing|absent|not present)"
                 r"\s+(?:on|in|for)\s+(?:all|every)", txt, re.I) or \
       re.search(r"(?:null|missing)\s+on\s+all\s+%d\s+(?:hub\s+)?rows" % total, txt, re.I):
        problems.append("page claims ann_method is null on all rows; strategies_hub.json: "
                        "%d of %d rows carry benchmark.ann_method" % (cov, total))

    pairs = []
    for m in re.finditer(r"ann_method", txt, re.I):
        win = txt[max(0, m.start() - 260):m.end() + 260]
        for p in re.finditer(r"(\d[\d,]*)\s+of\s+(\d[\d,]*)", win):
            pairs.append((int(p.group(1).replace(",", "")), int(p.group(2).replace(",", ""))))
        for p in re.finditer(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)", win):
            pairs.append((int(p.group(1).replace(",", "")), int(p.group(2).replace(",", ""))))
    # only pairs that talk about the same population (the hub's row count) are coverage claims
    claims = sorted({p for p in pairs if p[1] == total})
    if (cov, total) in claims:
        pass
    elif claims:
        problems.append("page states ann_method coverage %s; strategies_hub.json: %d of %d"
                        % (claims, cov, total))
    elif not problems:
        problems.append("page states no ann_method coverage figure; strategies_hub.json: "
                        "%d of %d rows carry benchmark.ann_method" % (cov, total))
    return problems, ann


# --------------------------------------------------------------------------- banner
def check_banner(doc, failed_checks):
    present = BANNER_ID in doc.ids
    if failed_checks and not present:
        return ["the verified-issues banner (id=%r) is not on the page while %d check(s) "
                "fail: %s" % (BANNER_ID, len(failed_checks), ", ".join(failed_checks))]
    if not failed_checks and present:
        return ["the verified-issues banner (id=%r) is still on the page but RD-1..RD-4 all "
                "pass; drop it only after the regeneration is verified" % BANNER_ID]
    return []


# --------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description="Verify docs/readiness.html against its sources.")
    ap.add_argument("--page", default=DEFAULT_PAGE)
    ap.add_argument("--docs", default=None,
                    help="directory holding the source JSON (default: the page's directory)")
    ap.add_argument("--json", action="store_true", help="emit a JSON summary instead of text")
    args = ap.parse_args(argv)

    page = os.path.abspath(args.page)
    docs = os.path.abspath(args.docs or os.path.dirname(page))
    if not os.path.exists(page):
        print("FAIL: page not found: %s" % page)
        return 1

    with open(page, "r", encoding="utf-8", errors="replace") as fh:
        doc = _Doc()
        doc.feed(fh.read())
    doc.close()

    checks = [("RD-1", check_rd1), ("RD-2", check_rd2), ("RD-3", check_rd3), ("RD-4", check_rd4)]
    results, derived = [], {}
    for name, fn in checks:
        try:
            problems, d = fn(doc, docs)
        except Exception as exc:                # a checker bug must never read as a pass
            problems, d = ["validator error: %s: %s" % (type(exc).__name__, exc)], {}
        derived[name] = d
        results.append({"check": name, "ok": not problems, "problems": problems})

    failed = [r["check"] for r in results if not r["ok"]]
    banner = check_banner(doc, failed)
    results.append({"check": "RD-BANNER", "ok": not banner, "problems": banner})
    failed_all = [r["check"] for r in results if not r["ok"]]

    if args.json:
        print(json.dumps({"page": page, "docs": docs, "results": results,
                          "passed": not failed_all, "derived": derived}, indent=1, default=str))
    else:
        print("readiness validator: %s" % page)
        d1 = derived.get("RD-1") or {}
        d2 = derived.get("RD-2") or {}
        d4 = derived.get("RD-4") or {}
        if d1:
            print("sources: action_status.json T1=%s | gate_stamp.json %s blocking=%s | "
                  "forward_progress.json %s tests / %s closed | regime_drawdown.json %s of %s "
                  "over -50%% (worst %s at %s%%) | strategies_hub.json ann_method %s of %s"
                  % (d1["t1"]["state"], d1["gate"]["status"], d1["gate"]["blocking"],
                     d1["forward"]["tests"], d1["forward"]["closed"], d2.get("m50"),
                     d2.get("total"), d2.get("worst_id"), d2.get("worst_pct"),
                     d4.get("coverage"), d4.get("total")))
        print()
        for r in results:
            print("%-10s %s" % (r["check"], "PASS" if r["ok"] else "FAIL"))
            for p in r["problems"]:
                print("           - %s" % p)
        print()
        if failed_all:
            print("FAIL: %d of %d checks failed (%s) -> exit 1"
                  % (len(failed_all), len(results), ", ".join(failed_all)))
        else:
            print("OK: RD-1..RD-4 and the banner are all consistent -> exit 0")

    return 1 if failed_all else 0


if __name__ == "__main__":
    sys.exit(main())
