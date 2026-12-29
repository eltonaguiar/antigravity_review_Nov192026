#!/usr/bin/env python3
"""CI gate: a published DSR survivor count must print its basis.

Rule enforced (docs/DSR_PBO_CONTRACT.md, "Disclosure"):

    Every page that quotes a DSR survivor count -- a number of strategies
    clearing a deflated-Sharpe hurdle -- must print, beside that count,
    V, SD, N and the construction that produced it.

Why: published counts of 1 vs 23 vs 33 passers at the SAME N=296 differ only
because the dispersion term differs (V=0.0304 gives 1; V~0.0030 gives 33).
A count without its dispersion is not comparable across seats, so it is not a
measurement.

Detection (text a reader can see; comments/scripts/styles/attributes are
masked and cannot satisfy the rule):
  * prose: "N rows pass DSR ...", "DSR ... N passers", "N survivors", "zero survivors"
  * prose, the phrasings a reader actually published: "N of D rows reach DSR",
    "N/D rows pass DSR", "N/D pass DSR", "the pass count is N/D",
    "N rows clear .95 at their class count"
  * tables, both orientations (count columns and count rows)
  * KPI cells: <div class="v">24</div><div class="l">Pass DSR>=0.95 at N=296</div>

Disclosure: within +/-WINDOW characters of the claim the page must print
V=<num>, SD=<num>, N=<trials>, construction=<slug or alias>; V must equal SD^2
within 5%; an N the claim itself states ("at N=296") must appear in the disclosed
N set; and the printed V/SD must be the basis of the artifact the page NAMES --
each figure a correct rounding of that artifact's value at the precision printed
(tools/dsr_disclosure.py: citation_agrees_with_named_artifact).  A page that
cites a superseded basis of its own record now fails even when the stale figure
lands within a couple of percent of some other published measurement.

Ratchet: --baseline holds the current burn-down debt as per-file counts of
undisclosed claims.  The gate fails on any page not in the baseline and on any
page whose undisclosed count EXCEEDS its baseline, so new bare counts cannot
land while the existing ones are fixed page by page.  --strict ignores the
baseline and fails on every bare count (this is what the acceptance demo and the
post-burn-down CI run uses).  An empty baseline is PASS, so the ratchet can
reach its goal state.

Usage:
  python tools/check_dsr_disclosure.py                        # docs/**/*.html, strict
  python tools/check_dsr_disclosure.py --baseline docs/x.json # ratchet mode (CI)
  python tools/check_dsr_disclosure.py --paths a.html         # specific files
  python tools/check_dsr_disclosure.py --list                 # list every claim
  python tools/check_dsr_disclosure.py --write-baseline docs/x.json  # re-record debt
  python tools/check_dsr_disclosure.py --json out.json        # machine-readable report
Exit 0 = every count disclosed (or within baseline), 1 = a bare count, 2 = cannot run.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import html as htmllib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import dsr_disclosure as rule  # noqa: E402

DEFAULT_BASELINE = os.path.join("docs", "dsr_disclosure_baseline.json")

WINDOW = 1400

#: Dated records, generated mirrors and archives are not live claims.
SKIP_DIRS = ("archive", "code", "feedback", "review_2026-12-07")
SKIP_GLOBS = ("changelog-*.html",)

#: "reach" is included because "3 of 164 rows reach DSR >= 0.95 at their class N"
#: is a survivor count phrased without the word "pass".
PASS_WORD = r"(?:pass(?:es|ed|ing)?|clear(?:s|ed|ing)?|reach(?:es|ed|ing)?)"
#: \x01 = hard boundary (cell/row end): a claim may not span it.
#: \x02 = soft boundary (block end): a KPI value and its label may be split by it.
HARD, SOFT = "\x01", "\x02"

CLAIM_PATTERNS = [
    # "24 pass DSR>=0.95", "33 rows clear DSR", "1 strategy clears the deflated Sharpe"
    re.compile(r"(?<![\d(,./\x01])(?P<num>\d{1,6})\s+(?:of\s+\d+\s+)?(?:rows?|strateg(?:y|ies)|configs?)?\s*"
               + PASS_WORD + r"\b[^\x01/;]{0,60}?(?:DSR|deflated)\b", re.I),
    # "DSR >= 0.95 ... 33 passers", "deflated Sharpe: 13 survive"
    re.compile(r"(?:DSR|deflated[ -]Sharpe)\b[^\x01]{0,90}?(?P<num>\d{1,6})\s+"
               r"(?:rows?|strateg(?:y|ies))?\s*" + PASS_WORD + r"\b", re.I),
    # "33 DSR survivors", "1 survivor"
    re.compile(r"(?<![\d(,.N=])(?P<num>\d{1,6})\s+(?:DSR\s+)?survivors?\b", re.I),
    # "zero survivors", "no DSR survivors"
    re.compile(r"\b(?:zero|no|none)\s+(?:DSR\s+)?survivors?\b", re.I),
    # fraction form: "8/164 pass DSR>=0.95", "3/164 rows pass DSR", "8/97 clear DSR .95"
    # ("18/296 pass full realism" is deliberately NOT matched: the DSR word is required)
    re.compile(r"(?<![\d.,])(?P<num>\d{1,6})\s*/\s*(?P<den>\d{1,6})[\s\x02]{1,40}"
               r"(?:(?:rows?|strateg(?:y|ies)|configs?)[\s\x02]+)?"
               + PASS_WORD + r"\b[\s\x02][^\x01/;]{0,60}?(?:DSR|deflated)\b", re.I),
    # "the pass count is 8/164 at class N", "the pass count is 3"
    re.compile(r"pass(?:ing)?[\s\x02]+count[\s\x02]+(?:is|was|reads|sits[\s\x02]+at)[\s\x02]+"
               r"(?P<num>\d{1,6})(?:[\s\x02]*/[\s\x02]*(?P<den>\d{1,6}))?", re.I),
    # "8 rows clear 0.95 at their class count", "3 rows clearing .95 at N=110"
    re.compile(r"(?<![\d.])(?P<num>\d{1,6})[\s\x02]+(?:rows?|strateg(?:y|ies)|configs?)[\s\x02]+"
               r"clear(?:s|ed|ing)?[\s\x02]+(?:DSR[\s\x02]*[>=≤<]+[\s\x02]*)?(?:0?\.)?9[0-9]\b", re.I),
]

CLAIM_HEADER = re.compile(r"(?:pass|surviv|clear|survive).{0,32}(?:DSR|deflated)|"
                          r"(?:DSR|deflated).{0,32}(?:pass|surviv|clear|survive)", re.I)
N_LABEL = re.compile(r"^\s*N\b", re.I)
CELL_NUM = re.compile(r"^\s*([0-9][0-9,]{0,6})\s*$")


def mask_html(src):
    """Blank comments/scripts/styles/head and tags; preserve offsets exactly."""
    out = list(src)

    def blank(a, b, hard=False):
        for i in range(a, b):
            if out[i] in "\r\n":
                continue
            out[i] = HARD if hard else " "

    for pat, hard in ((r"<!--.*?-->", False), (r"<script\b[^>]*>.*?</script\s*>", False),
                      (r"<style\b[^>]*>.*?</style\s*>", False), (r"<head\b[^>]*>.*?</head\s*>", False)):
        for m in re.finditer(pat, src, re.I | re.S):
            blank(m.start(), m.end(), hard)

    text = "".join(out)
    # structural tags: hard boundary at a cell/row end, soft at a block end
    for m in re.finditer(r"</(td|th|tr)\s*>", text, re.I):
        for i in range(m.start(), m.end()):
            if text[i] not in "\r\n":
                out[i] = HARD
    for m in re.finditer(r"</(div|p|li|section|h[1-6]|table)\s*>|<br\b[^>]*>", text, re.I):
        for i in range(m.start(), m.end()):
            if text[i] not in "\r\n":
                out[i] = SOFT
    for m in re.finditer(r"<[^>]*>", "".join(out)):
        for i in range(m.start(), m.end()):
            if out[i] not in "\r\n" and out[i] not in (HARD, SOFT):
                out[i] = " "
    masked = "".join(out)
    # unescape WITHOUT shifting offsets: expand entities in place, pad if longer
    for ent, ch in (("&nbsp;", " "), ("&ge;", ">"), ("&le;", "<"), ("&amp;", "&"), ("&lt;", "<"),
                    ("&gt;", ">"), ("&minus;", "-"), ("&mdash;", "-"), ("&ndash;", "-"),
                    ("&times;", "x"), ("&rarr;", ">"), ("&#8805;", ">"), ("&#8804;", "<"),
                    ("&#8722;", "-"), ("&rsquo;", "'"), ("&ldquo;", '"'), ("&rdquo;", '"')):
        masked = masked.replace(ent, ch if len(ch) == len(ent) else ch + " " * (len(ent) - len(ch)))
    for m in re.finditer(r"&#(\d+);", masked):
        ch = chr(int(m.group(1)))
        pad = " " * (len(m.group(0)) - len(ch))
        masked = masked[:m.start()] + (ch + pad if len(ch) <= len(m.group(0)) else " " * len(m.group(0))) + masked[m.end():]
    masked = re.sub(r"&[a-z#0-9]+;", lambda m: " " * len(m.group(0)), masked)
    return masked


def line_of(src, offset):
    return src.count("\n", 0, max(0, offset)) + 1


def _cells(row_html):
    """[(text, raw_offset_within_row)] for each td/th, tags stripped."""
    out = []
    for m in re.finditer(r"<(td|th)\b[^>]*>(.*?)</\1\s*>", row_html, re.I | re.S):
        text = htmllib.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
        out.append((re.sub(r"\s+", " ", text).strip(), m.start(), m.end()))
    return out


def table_claims(src):
    claims = []
    for tbl in re.finditer(r"<table\b[^>]*>.*?</table\s*>", src, re.I | re.S):
        block = tbl.group(0)
        rows = [(m.start(), m.group(0))
                for m in re.finditer(r"<tr\b[^>]*>.*?</tr\s*>", block, re.I | re.S)]
        if len(rows) < 2:
            continue
        parsed = [(off, _cells(r)) for off, r in rows]
        # (a) count columns: a header cell names a DSR pass/survivor count
        head_off, head = parsed[0]
        want = [i for i, (t, _, _) in enumerate(head) if CLAIM_HEADER.search(t)]
        for i in want:
            for off, cells in parsed[1:]:
                if i >= len(cells):
                    continue
                m = CELL_NUM.match(cells[i][0])
                if not m:
                    continue
                n_assoc = None
                if cells and CELL_NUM.match(cells[0][0]):
                    n_assoc = int(cells[0][0].replace(",", ""))
                claims.append({"offset": tbl.start() + off + cells[i][1],
                               "span": (tbl.start() + off + cells[i][1],
                                        tbl.start() + off + cells[i][2]),
                               "num": int(m.group(1).replace(",", "")), "n_claim": n_assoc,
                               "claim": "table column %r = %s" % (head[i][0], m.group(1))})
        # (b) count rows: a row label names a DSR count, columns are indexed by an N row
        n_row = None
        for off, cells in parsed:
            if cells and N_LABEL.match(cells[0][0]):
                n_row = cells
                break
        for off, cells in parsed:
            if not cells or not CLAIM_HEADER.search(cells[0][0]):
                continue
            for j in range(1, len(cells)):
                m = CELL_NUM.match(cells[j][0])
                if not m:
                    continue
                n_assoc = None
                if n_row and j < len(n_row):
                    mm = CELL_NUM.match(n_row[j][0])
                    if mm:
                        n_assoc = int(mm.group(1).replace(",", ""))
                claims.append({"offset": tbl.start() + off + cells[j][1],
                               "span": (tbl.start() + off + cells[j][1],
                                        tbl.start() + off + cells[j][2]),
                               "num": int(m.group(1).replace(",", "")), "n_claim": n_assoc,
                               "claim": "table row %r = %s" % (cells[0][0][:40], m.group(1))})
    return claims


def prose_claims(masked):
    found = []
    for pat in CLAIM_PATTERNS:
        for m in pat.finditer(masked):
            num = m.groupdict().get("num")
            txt = m.group(0)
            if re.search(r"ineligib|\bPF\b|fail|%|\bPSR\b", txt, re.I):
                continue
            found.append({"offset": m.start(), "n_claim": None,
                          "span": (m.start(), m.end()),
                          "num": int(str(num).replace(",", "")) if num else 0,
                          "claim": re.sub(r"[\x01\x02\s]+", " ", m.group(0)).strip()[:160]})
    return found


#: Where a disclosure begins.  A claim's own span must never swallow the basis
#: printed beside it: "... leaves 1 rows clearing 0.95. DSR basis: V = ..." would
#: otherwise blank the very fields that disclose it.
BASIS_MARK = re.compile(r"(?:\bV\b|\bSD\b|\bconstruction\b|\bbasis\b)\s*(?:=|\u2014|:)", re.I)


def extend_span(masked, start, end, limit=320):
    """Stretch a claim's span to the end of its sentence/block.

    The qualifier that says WHICH N a count belongs to ("... at N=296") usually
    trails the count, so the span must cover it; otherwise that N would leak into
    the disclosure window and a page could satisfy the N rule with its own claim.
    """
    stop = min(len(masked), end + limit)
    j = end
    while j < stop:
        ch = masked[j]
        if ch in (HARD, SOFT):
            break
        if BASIS_MARK.match(masked, j):
            break
        if ch == "." and (j + 1 >= len(masked) or masked[j + 1] in " \n\r\t" + HARD + SOFT):
            break
        j += 1
    return (start, j)


def claim_n(masked, start, end):
    m = re.search(r"\bN\s*(?:=|≤|>=|≥|<=)\s*([0-9][0-9,]*)", masked[start:end])
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


def check_page(path, rel, repo=None, verbose=False):
    src = open(path, encoding="utf-8", errors="replace").read()
    masked = mask_html(src)
    claims = prose_claims(masked) + table_claims(src)
    claims.sort(key=lambda c: c["offset"])
    kept, seen = [], set()
    for c in claims:
        key = (c["offset"] // 40, c["num"])
        if key in seen:
            continue
        seen.add(key)
        kept.append(c)

    problems = []
    for c in kept:
        i = c["offset"]
        lo, hi = max(0, i - WINDOW), min(len(masked), i + WINDOW)
        window = masked[lo:hi]
        # The claim's own text ("... at N=296") is not a disclosure: blank it before
        # parsing, otherwise a page could satisfy the N requirement with the claim itself.
        a, b = c.get("span") or (i, i + 1)
        m_basis = BASIS_MARK.search(masked, a, min(b, len(masked)))
        if m_basis:                      # the match itself already reached the disclosure
            b = m_basis.start()
        else:
            a, b = extend_span(masked, a, b)
        kept_span = (a, b)
        if lo <= a < hi:
            window = window[:a - lo] + " " * (min(b, hi) - a) + window[min(b, hi) - lo:]
        basis, missing = rule.parse_text_basis(window)
        errs = list(missing)
        named = rule.named_artifacts(window)
        if not missing:
            errs = rule.check_basis(basis)
            n_claim = c.get("n_claim") or claim_n(masked, kept_span[0], kept_span[1])
            if n_claim is not None and isinstance(basis.get("n"), list) and n_claim not in basis["n"]:
                errs.append("the claim is at N=%d but the disclosure names N=%s"
                            % (n_claim, "/".join(str(x) for x in basis["n"])))
            # The cited figure must BE the basis of the record the page names.  The old rule
            # accepted any published measurement within 2%, which is how a superseded
            # V = 0.0273537 survived beside an artifact publishing V = 0.0272624.
            msg = rule.citation_agrees_with_named_artifact(
                basis, named, repo or os.path.dirname(os.path.dirname(os.path.abspath(path))))
            if msg:
                errs.append(msg)
        entry = {"file": rel, "line": line_of(src, i), "count": c["num"], "claim": c["claim"],
                 "basis": {k: basis.get(k) for k in ("v", "sd", "n", "construction")},
                 "artifacts": named, "errors": errs}
        if verbose:
            print("  %s:%d  count=%s  %s" % (rel, entry["line"], c["num"],
                                             "OK" if not errs else "FAIL: " + "; ".join(errs)))
        if errs:
            problems.append(entry)
    return kept, problems


def iter_pages(repo):
    docs = os.path.join(repo, "docs")
    for root, dirs, files in os.walk(docs):
        relroot = os.path.relpath(root, docs).replace("\\", "/")
        parts = [] if relroot == "." else relroot.split("/")
        if any(p in SKIP_DIRS for p in parts):
            continue
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in sorted(files):
            if not f.lower().endswith(".html"):
                continue
            if any(fnmatch.fnmatch(f, g) for g in SKIP_GLOBS):
                continue
            yield os.path.join(root, f), (f if relroot == "." else relroot + "/" + f)


def summarise(problems):
    counts = {}
    for p in problems:
        counts[p["file"]] = counts.get(p["file"], 0) + 1
    return counts


def artifact_staleness(repo):
    """Advisory: a count artifact that records its inputs must still match the files on disk.

    docs/dsr_cluster_neff.json carries build_hash = sha256(hub.sha256 + ':' +
    measurement.sha256 + ':' + tool_version).  Recomputing it from the CURRENT files
    turns "the page may be stale" into a machine-checkable line ("stale: rebuild from
    commit <hash>") instead of a prose notice.  It is a warning, not a failure: the hub
    is regenerated by a separate workflow, so staleness is a rebuild reminder, not a
    reason to turn every unrelated commit red.
    """
    p = os.path.join(repo, "docs", "dsr_cluster_neff.json")
    if not os.path.exists(p):
        return []
    try:
        with open(p, encoding="utf-8") as fh:
            art = json.load(fh)
    except (OSError, ValueError):
        return []
    if not isinstance(art, dict):
        return []
    build_hash, tool = art.get("build_hash"), art.get("tool_version")
    if not build_hash or not tool:
        return []          # older artifact schema: nothing recorded, nothing to verify
    cur = []
    for rel in ("docs/strategies_hub.json", "docs/dsr_dispersion_measurement.json"):
        fp = os.path.join(repo, rel)
        cur.append(rule.sha256_file(fp) if os.path.exists(fp) else "")
    live = hashlib.sha256(("%s:%s:%s" % (cur[0], cur[1], tool)).encode("utf-8")).hexdigest()
    if live == build_hash:
        return []
    return [{"file": "docs/dsr_cluster_neff.json", "line": 1, "sd": None,
             "msg": ("stale: rebuild from commit %s (the hub or the dispersion record changed "
                     "since this page was built; recorded %s)"
                     % (live[:12], str(build_hash)[:12]))}]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--paths", nargs="*", default=None)
    ap.add_argument("--baseline", nargs="?", const=DEFAULT_BASELINE, default=None,
                    help="ratchet mode: per-file allowances recorded by --write-baseline")
    ap.add_argument("--strict", action="store_true", help="ignore --baseline (default when no baseline given)")
    ap.add_argument("--write-baseline", default=None, help="record current per-file debt to this path")
    ap.add_argument("--list", action="store_true", help="print every claim, compliant or not")
    ap.add_argument("--warn-unmeasured", action="store_true", default=True,
                    help="warn when a disclosed SD matches no published dispersion measurement")
    ap.add_argument("--no-warn-unmeasured", dest="warn_unmeasured", action="store_false")
    ap.add_argument("--json", default=None, help="write a machine-readable report here")
    args = ap.parse_args(argv)

    repo = os.path.abspath(args.repo)
    if args.paths:
        pages = []
        for p in args.paths:
            full = p if os.path.isabs(p) else os.path.join(repo, p)
            if not os.path.exists(full):
                print("check_dsr_disclosure: no such page: %s" % full)
                return 2
            pages.append((full, os.path.relpath(full, repo).replace("\\", "/")))
    else:
        pages = list(iter_pages(repo))

    measurements = rule.load_measurements(repo)
    total, problems = 0, []
    for path, rel in pages:
        claims, bad = check_page(path, rel, repo=repo, verbose=args.list)
        total += len(claims)
        problems += bad
    warnings = []
    warnings.extend(artifact_staleness(repo))
    if args.warn_unmeasured:
        for path, rel in pages:
            src = open(path, encoding="utf-8", errors="replace").read()
            masked = mask_html(src)
            for c in prose_claims(masked) + table_claims(src):
                w = masked[max(0, c["offset"] - WINDOW):c["offset"] + WINDOW]
                basis, missing = rule.parse_text_basis(w)
                if missing:
                    continue
                name = rule.match_measurement(basis.get("sd"), measurements)
                if name is None:
                    warnings.append({"file": rel, "line": line_of(src, c["offset"]),
                                     "sd": basis.get("sd"),
                                     "msg": "disclosed SD %s matches no published dispersion measurement "
                                            "(%s)" % (basis.get("sd"),
                                                      ", ".join((measurements or {}).get("measurements", {}).keys())
                                                      or "none published")})

    by_file = summarise(problems)
    if args.write_baseline:
        payload = {
            "schema": "dsr-disclosure-baseline/v1",
            "generated_at": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "generator": "tools/check_dsr_disclosure.py --write-baseline",
            "rule": ("Per-file allowance of published DSR survivor counts that carry no V/SD/N/"
                     "construction. The gate fails on a page absent here and on any page whose "
                     "bare count exceeds its allowance. Regenerate ONLY when intentionally recording "
                     "current debt; every entry is a page that still has to be fixed."),
            "total": len(problems),
            "files": dict(sorted(by_file.items())),
        }
        p = args.write_baseline if os.path.isabs(args.write_baseline) else os.path.join(repo, args.write_baseline)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
        print("check_dsr_disclosure: wrote baseline %s (%d bare count(s) across %d page(s))"
              % (os.path.relpath(p, repo), len(problems), len(by_file)))
        return 0

    baseline = None
    if args.baseline and not args.strict:
        bp = args.baseline if os.path.isabs(args.baseline) else os.path.join(repo, args.baseline)
        if not os.path.exists(bp):
            print("check_dsr_disclosure: baseline %s does not exist - run --write-baseline "
                  "deliberately, or use --strict" % os.path.relpath(bp, repo))
            return 2
        baseline = json.load(open(bp, encoding="utf-8"))
        allow = baseline.get("files") or {}
        new, over = [], []
        for p in problems:
            if p["file"] not in allow:
                new.append(p)
            elif by_file.get(p["file"], 0) > int(allow[p["file"]]):
                over.append(p)
        failing = new + over
        tightened = {f: (allow[f], by_file.get(f, 0)) for f in allow
                     if by_file.get(f, 0) < int(allow[f])}
        report = {"pages_scanned": len(pages), "claims_found": total,
                  "undisclosed": problems, "by_file": by_file,
                  "baseline": {"path": os.path.relpath(bp, repo), "files": allow,
                               "new": new, "over_allowance": over,
                               "tightenable": tightened},
                  "warnings": warnings,
                  "result": "FAIL" if failing else "PASS"}
        if args.json:
            with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(report, fh, indent=2)
        for w in warnings:
            print("check_dsr_disclosure: WARN %s:%d %s" % (w["file"], w["line"], w["msg"]))
        if failing:
            print("check_dsr_disclosure: FAIL - %d undisclosed claim(s) beyond the recorded baseline"
                  % len(failing))
            for p in failing:
                print("  NEW/OVER %s:%d count=%d [%s]: %s"
                      % (p["file"], p["line"], p["count"], p["claim"], "; ".join(p["errors"])))
            print("\nFix: print beside the count -> V=<dispersion>; SD=<sd>; N=<trials>; "
                  "construction=<%s>" % "/".join(rule.CONSTRUCTION_SLUGS))
            return 1
        print("check_dsr_disclosure: PASS - %d bare count(s) remain, all inside the recorded "
              "baseline (%d page(s)); %d claim(s) scanned" % (len(problems), len(by_file), total))
        for f, (was, now) in sorted(tightened.items()):
            print("  baseline can be tightened: %s allowance %d -> %d (remedy landed)" % (f, was, now))
        return 0

    report = {"pages_scanned": len(pages), "claims_found": total,
              "undisclosed": problems, "by_file": by_file, "warnings": warnings,
              "result": "FAIL" if problems else "PASS"}
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, indent=2)
    for w in warnings:
        print("check_dsr_disclosure: WARN %s:%d %s" % (w["file"], w["line"], w["msg"]))
    if problems:
        print("check_dsr_disclosure: FAIL - %d of %d published DSR survivor count(s) carry no basis"
              % (len(problems), total))
        for p in problems:
            print("  %s:%d  count=%d  [%s]" % (p["file"], p["line"], p["count"], p["claim"]))
            for e in p["errors"]:
                print("      - %s" % e)
        print("\nFix: print beside the count -> V=<dispersion>; SD=<sd>; N=<trials>; "
              "construction=<%s>" % "/".join(rule.CONSTRUCTION_SLUGS))
        print("Rule: 1 vs 23 vs 33 passers at N=296 differ only by the dispersion term "
              "(V=0.0302 gives 1 at SD 0.1737; V~0.0030 gives 33). A count without V/SD/N/"
              "construction is not comparable across seats.")
        return 1
    print("check_dsr_disclosure: PASS - %d DSR survivor count(s) across %d page(s) all carry "
          "V, SD, N and construction" % (total, len(pages)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
