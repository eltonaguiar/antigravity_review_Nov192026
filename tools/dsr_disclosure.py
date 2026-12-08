#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The DSR survivor-count disclosure rule: one vocabulary, one validator.

A *DSR survivor count* is a number of strategies that clear a deflated-Sharpe
hurdle.  It is NOT comparable across seats unless the page also prints the four
things that produced it:

    V             the dispersion of trial Sharpes that sets the hurdle
    SD            the same dispersion as a standard deviation (V = SD^2)
    N             the trial count the hurdle was evaluated at
    construction  how the hurdle was derived (which variance, which bracket,
                  which denominator)

Measured example (2026-12-07): the same 296-row hub gives 1 passer at V=0.0302
(SD 0.1737, tracked flat ledger, 201 eligible rows) and 1 passer at V=0.0274
(SD 0.1654, canonical deduped ledger, 195 rows).  A count of 33 at N=296 implies
V ~ 0.0030 -- 10x smaller than either measurement -- and 23 implies V ~ 0.0018.
The count alone cannot tell a reader which dispersion produced it, so the count
alone is not a measurement.  Hence this rule.

This module is the single source of truth shared by
  * tools/check_dsr_disclosure.py   (CI gate over published pages)
  * tools/build_dsr_sensitivity.py  (emits the survivor table)
  * tools/gate_dsr_pbo.py           (emits the promotion gate's survivor count)
  * tools/derive_survivor_counts.py (copies counts out of frozen artifacts)
  * tools/measure_dsr_dispersion.py (publishes the measured dispersion)

A citation is checked against the artifact the page NAMES.  "Any published
measurement within 2%" is how a superseded basis kept passing the gate: the pages
printed V = 0.0273537 / SD = 0.165411 for a record that publishes V = 0.0272624 /
SD = 0.1651132 (a 0.34% gap in V, 0.18% in SD).  The cited figure must therefore be
a correct ROUNDING of the named artifact's value at the precision the page prints.

Changing the vocabulary, the V = SD^2 tolerance or the artifact rule is a policy
change: update docs/DSR_PBO_CONTRACT.md in the same commit.
"""
from __future__ import annotations

import html as _html
import json
import math
import os
import re

#: Controlled vocabulary for ``construction``.  A page must name one of these
#: slugs (or an alias the regex recognises) so the disclosure is auditable.
CONSTRUCTIONS = {
    # SR0 = sqrt(V_row) * bracket(N); V_row = (1 - skew*sr + (kurt-1)/4 sr^2)/(n-1)
    "row-variance": r"row'?s?-?\s*own\s+skew|own\s+skew\s*/\s*kurt|skew\s*/\s*kurt\s*/\s*n|per-row\s+variance",
    # SR0 = SD_cs * bracket(N); SD_cs = cross-sectional sample sd of trial Sharpes
    "cross-sectional": r"cross[-\s]sectional",
    # SR0 = SD_cs * bracket(N) with a denominator of 1 (normal-returns shortcut)
    "cross-sectional-denom1": r"denom(?:inator)?\s*(?:=|of\s*)?1\b",
    # SR0 = bracket(N) / sqrt(n) (the hub bar)
    "bracket-over-sqrt-n": r"bracket\s*(?:/|over|div|÷)\s*(?:√|sqrt)?\s*\(?\s*n",
}
CONSTRUCTION_SLUGS = tuple(CONSTRUCTIONS)

#: V and SD must agree to this relative tolerance, or the page contradicts itself.
V_SD_TOL = 0.05

#: The reproducible measurement of the hub's cross-sectional Sharpe dispersion
#: (docs/dsr_dispersion_measurement.json), used only for the advisory
#: "SD matches no published measurement" warning.
MEASUREMENT_PATH = "docs/dsr_dispersion_measurement.json"

#: An artifact publishes its dispersion under one of these keys.  ``survivor_count_basis``
#: is the current schema; ``dispersion_basis`` / ``frozen_dispersion_basis`` are the pinned
#: variants; a pre-disclosure artifact published only ``sd_cross_sectional``.
BASIS_KEYS = ("survivor_count_basis", "dispersion_basis", "frozen_dispersion_basis",
              "row_variance")

#: The record a citation is checked against is the one the page NAMES (a path in the
#: disclosure window), not "any measurement the repo happens to publish".
ARTIFACT_RE = re.compile(r"(docs/[A-Za-z0-9_./-]+\.json)")

#: A cited figure must be a correct ROUNDING of the artifact's value at the precision it
#: prints: |cited - artifact| <= ROUNDING_SLACK * 10^-decimals.  Precision-adaptive, with
#: no invented percentage: 0.0273 is a correct 4-dp rounding of 0.0272624, the superseded
#: 0.0273537 is not a rounding of it at any precision, and 0.0272624 is exact at 7 dp.
ROUNDING_SLACK = 0.51


def sha256_file(path):
    """Content hash for provenance stamps (inputs recorded beside a published count)."""
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def check_basis(basis):
    """Validate a basis dict.  Returns a list of errors ([] = ok).

    ``basis`` keys: v (number), sd (number), n (int or list of ints),
    construction (slug), construction_text (the formula/denominator in words).
    """
    errs = []
    if not isinstance(basis, dict):
        return ["basis is not an object"]
    v = _num(basis.get("v"))
    sd = _num(basis.get("sd"))
    if v is None:
        errs.append("V (dispersion of trial Sharpes) missing or non-numeric: %r" % (basis.get("v"),))
    elif not math.isfinite(v) or v <= 0:
        errs.append("V must be a finite positive number, got %r" % (basis.get("v"),))
    if sd is None:
        errs.append("SD (the same dispersion as a standard deviation) missing or non-numeric: %r"
                    % (basis.get("sd"),))
    elif not math.isfinite(sd) or sd <= 0:
        errs.append("SD must be a finite positive number, got %r" % (basis.get("sd"),))
    if v is not None and sd is not None and math.isfinite(v) and math.isfinite(sd) and v > 0 and sd > 0:
        rel = abs(v - sd * sd) / max(v, sd * sd)
        if rel > V_SD_TOL:
            errs.append("V (%g) and SD (%g) disagree: V = SD^2 would be %g (relative gap %.1f%% > %.0f%%)"
                        % (v, sd, sd * sd, 100 * rel, 100 * V_SD_TOL))
    n = basis.get("n")
    ns = n if isinstance(n, (list, tuple, set)) else [n]
    ns = list(ns)
    if not ns or any(not isinstance(x, int) or isinstance(x, bool) or x < 1 for x in ns):
        errs.append("N (trial count) missing or not a positive integer: %r" % (n,))
    c = str(basis.get("construction") or "").strip().lower()
    if c not in CONSTRUCTIONS:
        errs.append("construction missing or outside the vocabulary %s: %r"
                    % (list(CONSTRUCTION_SLUGS), basis.get("construction")))
    elif not str(basis.get("construction_text") or "").strip():
        errs.append("construction_text missing: name the formula and denominator, not just the slug")
    return errs


def require_basis(basis, context="survivor count", exit_code=2):
    """Refuse to emit a survivor count when its basis is incomplete.

    Prints the refusal to stdout (so a CI log shows it) and raises SystemExit.
    Exit code 2 matches the repo convention: "cannot evaluate" is never a pass.
    """
    errs = check_basis(basis)
    if errs:
        print("REFUSING TO EMIT %s: the count has no publishable basis." % context.upper())
        for e in errs:
            print("  - %s" % e)
        print("  A count without V, SD, N and the construction is not comparable across "
              "seats; see docs/DSR_PBO_CONTRACT.md (Disclosure).")
        raise SystemExit(exit_code)
    return basis


def basis_line(basis):
    """One-line plain-text disclosure, for stdout/reports."""
    n = basis.get("n")
    ns = n if isinstance(n, (list, tuple, set)) else [n]
    return ("DSR basis: V = %g; SD = %g; N = %s; construction = %s (%s)"
            % (_num(basis.get("v")), _num(basis.get("sd")),
               "/".join(str(x) for x in ns), basis.get("construction"),
               str(basis.get("construction_text") or "").strip()))


def html_basis_note(basis, extra="", cls="sub"):
    """A visible, machine-checkable disclosure line for a page.

    The four fields are printed as `V = ...`, `SD = ...`, `N = ...`,
    `construction = ...` so tools/check_dsr_disclosure.py can parse them and so
    a reader sees exactly which dispersion produced the count beside it.
    Comments and attributes do not count: the gate masks both.
    """
    n = basis.get("n")
    ns = n if isinstance(n, (list, tuple, set)) else [n]
    text = ("DSR basis &mdash; V = %g &middot; SD = %g &middot; N = %s &middot; "
            "construction = %s (%s)"
            % (_num(basis.get("v")), _num(basis.get("sd")),
               "/".join(str(x) for x in ns), _html.escape(str(basis.get("construction"))),
               _html.escape(str(basis.get("construction_text") or "").strip())))
    if basis.get("v_definition"):
        text += ". " + _html.escape(str(basis["v_definition"]))
    if extra:
        text += ". " + extra
    return '<p class="%s">%s</p>' % (cls, text)


def load_measurements(repo_root):
    """Published reproducible measurements of the hub dispersion, or None."""
    p = os.path.join(repo_root, MEASUREMENT_PATH)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (ValueError, OSError):
        return None


def match_measurement(sd, measurements, tol=0.02):
    """Which published measurement (if any) does this SD agree with?"""
    if not measurements:
        return None
    sd = _num(sd)
    if sd is None or sd <= 0:
        return None
    for name, m in (measurements.get("measurements") or {}).items():
        try:
            cand = float(m.get("sd"))
        except (TypeError, ValueError):
            continue
        if cand > 0 and abs(sd - cand) / cand <= tol:
            return name
    return None


def decimals(text):
    """How many decimal places a cited figure prints."""
    s = str(text).strip()
    if not s or "e" in s.lower() or "." not in s:
        return 0
    return len(s.split(".", 1)[1])


def value_is_a_rounding_of(cited, artifact_value):
    """Is ``cited`` a correct rounding of ``artifact_value`` at the precision it prints?"""
    c, want = _num(cited), _num(artifact_value)
    if c is None or want is None:
        return False
    return abs(c - want) <= ROUNDING_SLACK * 10.0 ** (-decimals(cited))


def named_artifacts(text):
    """Every repo-relative JSON artifact a disclosure window names, in order."""
    out = []
    for m in ARTIFACT_RE.finditer(text or ""):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out


def artifact_bases(path):
    """[(basis, where)] the dispersion bases an artifact publishes; ([], reason) if none.

    ``where`` names the key the basis was read from so an error can point at it.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        return [], "unreadable (%s)" % exc.__class__.__name__
    if not isinstance(doc, dict):
        return [], "not a JSON object"
    out = []
    for key in BASIS_KEYS:
        b = doc.get(key)
        if isinstance(b, dict) and _num(b.get("v")) and _num(b.get("sd")):
            out.append((b, key))
    for name, m in (doc.get("measurements") or {}).items():
        if isinstance(m, dict) and _num(m.get("v")) and _num(m.get("sd")):
            out.append((m, "measurements." + str(name)))
    sd = _num(doc.get("sd_cross_sectional"))
    if sd and sd > 0:   # pre-disclosure schema: the sd was published without a basis block
        out.append(({"v": sd * sd, "sd": sd, "construction": "cross-sectional",
                     "construction_text": "sd_cross_sectional, published without a basis block"},
                    "sd_cross_sectional"))
    if not out:
        return [], "publishes no dispersion basis"
    return out, None


def citation_agrees_with_named_artifact(basis, named, repo_root):
    """None when the cited V/SD is the basis of an artifact the page names, else the error."""
    if not named:
        return ("the disclosure names no artifact record: say which JSON carries these numbers "
                "(e.g. docs/dsr_sensitivity.json)")
    checked, closest = [], None
    for rel in named:
        bases, reason = artifact_bases(os.path.join(repo_root, rel))
        if reason:
            checked.append("%s: %s" % (rel, reason))
            continue
        for b, where in bases:
            bcon = str(b.get("construction") or "").strip().lower()
            ccon = str(basis.get("construction") or "").strip().lower()
            if bcon and ccon and bcon != ccon:
                checked.append("%s:%s is %s, not %s" % (rel, where, bcon, ccon))
                continue
            if (value_is_a_rounding_of(basis.get("v"), b.get("v"))
                    and value_is_a_rounding_of(basis.get("sd"), b.get("sd"))):
                return None
            gap = abs(_num(basis.get("v")) - _num(b.get("v")))
            if closest is None or gap < closest[0]:
                closest = (gap, rel, where, b)
    msg = ("cited V = %s / SD = %s is not the basis of the artifact this page names (%s)"
           % (basis.get("v"), basis.get("sd"), ", ".join(named)))
    if closest:
        _, rel, where, b = closest
        msg += ("; %s:%s publishes V = %.10g, SD = %.10g -- restate from the artifact, do not "
                "re-round a superseded one" % (rel, where, _num(b.get("v")), _num(b.get("sd"))))
    elif checked:
        msg += "; " + "; ".join(checked)
    return msg


# --- text-level parsing (used by the HTML checker) ---------------------------
V_RE = re.compile(r"\bV\b\s*(?:=|≈|~|:)\s*([0-9]*\.?[0-9]+)")
SD_RE = re.compile(r"\bSD\b\s*(?:=|≈|~|:)\s*([0-9]*\.?[0-9]+)")
N_RE = re.compile(r"\bN\b\s*(?:=|∈|:)\s*\{?\s*([0-9][0-9,;/\s–—-]*)")
CONSTR_RE = re.compile(r"\bconstruction\b\s*(?:=|:)\s*([A-Za-z0-9 _/().√÷×*^+-]{3,160})")


def parse_text_basis(text):
    """Parse the four fields out of a prose disclosure window.

    Returns (basis, missing) where missing lists the field names not found.
    """
    basis, missing = {}, []
    m = V_RE.search(text)
    basis["v"] = m.group(1) if m else None
    m = SD_RE.search(text)
    basis["sd"] = m.group(1) if m else None
    ns = []
    for m in N_RE.finditer(text):
        for tok in re.findall(r"[0-9][0-9,]*", m.group(1)):
            try:
                ns.append(int(tok.replace(",", "")))
            except ValueError:
                pass
    basis["n"] = sorted(set(ns)) or None
    m = CONSTR_RE.search(text)
    raw = m.group(1).strip() if m else ""
    slug = None
    low = raw.lower()
    for s in CONSTRUCTION_SLUGS:
        if s in low:
            slug = s
            break
    if slug is None and raw:
        for s, alias in CONSTRUCTIONS.items():
            if re.search(alias, raw, re.I):
                slug = s
                break
    basis["construction"] = slug or (raw.lower() or None)
    basis["construction_text"] = raw or None
    for k in ("v", "sd", "n", "construction"):
        if not basis.get(k):
            missing.append(k)
    return basis, missing
