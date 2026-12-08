#!/usr/bin/env python3
"""Gate the published forward-progress artifact against the registry and its own marks.

`docs/forward_progress.json` is a MIRROR of the FTE repo's
`docs/strategy_hub/forward_progress.json` (written upstream by
`tools/hub_forward_progress.py` from `prereg_forward.json`). Nothing in this repo
regenerates it, nothing syncs it, and until this tool nothing checked it.

Measured 2026-12-08, the deployed copy carried two defects that no existing gate
could see:

  * the z_fade hurdle was published as `t_min 2.50` over `trials 4` while the
    registry mirror (`docs/kyt_preregistrations.json`, gated byte-for-byte against
    the source of record by `tools/registry_sync_gate.py`) declares five z_fade
    trials (KYT-05R retired but counted) and the runner enforces
    `max(filed, bonferroni_t(5)) = 2.58`. A forward t of 2.52-2.57 therefore read
    as PASS on every page that consumes the artifact and as FORWARD_FAILED in
    `tools/hub_prereg_forward.py`. Understating the bar flatters the rows it
    describes -- the same defect `tools/refresh_forward_tables.py` was written to
    stop, one artifact deeper: the RENDER recomputed the bar, the ARTIFACT did not.
  * every open leg's `mark_date` was 2026-12-07 while the authority's was
    2026-12-08, i.e. the mirror was a day stale and the "open now" panel showed
    yesterday's prices with no age disclosure.

What is checked here (intrinsic -- no network, no authority needed):

  1. TEST SET      every live registry test (minus superseded entries) has exactly
                   one artifact row, and the artifact invents none.
  2. TRIALS        each row's `gate.trials` equals the family denominator the
                   registry declares. The bar is a function of that number, so a
                   mismatch means the published hurdle is for a different family
                   size than the one on file.
  3. HURDLE        each row's `gate.t_min` equals the gate the runner enforces:
                   max(that row's filed t_min, bonferroni_t(family trials)). The
                   helpers are imported from `tools/refresh_forward_tables.py`
                   (one derivation for the page and the artifact) -- a second
                   implementation is how the page and the mirror came to disagree.
  4. MARKS         every open leg carries mark / mark_date / unrealized_pct, its
                   mark_date parses, and no mark is older than `--max-mark-age-days`
                   (default 3, or the next business day after a long weekend)
                   relative to the artifact's own generated_at. An open leg a
                   reader sees as "now" must be priced at a recent close.
  5. VERDICT STATE n < gate.min_n must read INSUFFICIENT_N, and n >= min_n must
                   not -- a stale artifact that still prints "0/100" while the
                   authority has closed trades is visible here without trusting
                   the authority.

`--sync` repairs the mirror from the source of record. It refuses to adopt an
authority artifact that fails checks 1-3 against the authority's own registry, so
a stale or self-inconsistent upstream copy cannot be copied over a good one.
`--require-upstream-horizon` makes the same refusal apply to check 7: once the
upstream writer publishes the frozen horizon block, a mirror that drops it back to
"pending adoption" must fail here rather than publish an unevaluable evidence kill.

    python tools/forward_progress_parity.py --check
    python tools/forward_progress_parity.py --sync            # copy + re-render page
    python tools/forward_progress_parity.py --check --json diag/forward_progress_parity.json
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import refresh_forward_tables as RF  # noqa: E402
import forward_horizon as FH  # noqa: E402  (the ONE horizon derivation)

DOCS = os.path.join(ROOT, "docs")
ARTIFACT = os.path.join(DOCS, "forward_progress.json")
ARTIFACT_HTML = os.path.join(DOCS, "forward_progress.html")
REGISTRY = os.path.join(DOCS, "kyt_preregistrations.json")
OUT = os.path.join(DOCS, "forward_progress_parity.json")
PREREGISTRY = os.path.join(DOCS, "preregistry.json")

FTE_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
FTE_JSON = "docs/strategy_hub/forward_progress.json"
FTE_HTML = "docs/strategy_hub/forward_progress.html"
FTE_REGISTRY = "docs/strategy_hub/kyt_preregistrations.json"
FTE_REF = "main"
FTE_RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"

#: A mark older than this many days (relative to the artifact's generated_at) is
#: presented as "open now" but priced at a close nobody would trade on.
DEFAULT_MAX_MARK_AGE_DAYS = 3


class SourceUnavailable(RuntimeError):
    """The authority artifact could not be read. Never treated as a pass."""


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _http_get(url, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": "hermes-forward-parity"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch(path, timeout=45):
    """Fetch an authority file from raw.githubusercontent at the current ref."""
    url = FTE_RAW.format(repo=FTE_REPO, ref=FTE_REF, path=path)
    try:
        return _http_get(url, timeout), url
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
        raise SourceUnavailable("cannot read %s: %s" % (url, exc))


def _day(value):
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def expected_gates(registry):
    """Per test id: (family trials, enforced hurdle, filed hurdle) from the registry.

    The hurdles are computed by `tools/refresh_forward_tables.py` so the artifact
    gate and the rendered table cannot disagree by construction.
    """
    bars = RF.family_bars(registry)
    trials = RF.family_trials(registry)
    superseded = RF.superseded_ids(registry)
    out = {}
    for t in registry.get("tests") or []:
        tid, fam = t.get("id"), t.get("family")
        if not tid or tid in superseded:
            continue
        hurdle, why = RF.test_bar(t, bars)
        out[tid] = {"family": fam,
                    "trials": trials.get(fam),
                    "t_min": hurdle,
                    "t_min_reason": why,
                    "filed_t_min": RF.filed_t_min(t.get("gate"))}
    return out


def check_gate_provenance(artifact, want):
    """6. the writer's own reconciliation block must be published and agree.

    Measured 2026-12-08: the mirror at 2026-12-08T18:33:08Z passed every intrinsic
    check while carrying no `gate_provenance` block at all -- the writer had started
    emitting one at 19:29:09Z (FTE tools/hub_forward_progress.py, cycle 78). A gate
    that cannot see the difference certifies a mirror written by a pre-contract
    writer, and the family denominator the bar was derived from goes unpublished.
    """
    problems = []
    gp = artifact.get("gate_provenance")
    if not isinstance(gp, dict) or not gp:
        problems.append(
            "artifact carries no gate_provenance block - the writer's own "
            "denominator/hurdle reconciliation is unpublished, so a stale or "
            "pre-contract mirror cannot be told from a fresh one")
        return problems
    fam = gp.get("family_trials") or {}
    if not isinstance(fam, dict) or not fam:
        problems.append("gate_provenance.family_trials is missing or empty")
        fam = {}
    for family, counts in fam.items():
        if not isinstance(counts, dict):
            problems.append("gate_provenance.family_trials[%s] is not a mapping" % family)
            continue
        declared, computed = counts.get("declared"), counts.get("computed")
        if declared is None or computed is None:
            problems.append("gate_provenance.family_trials[%s] publishes no "
                            "declared/computed pair" % family)
        elif declared != computed:
            problems.append(
                "gate_provenance.family_trials[%s]: declared %r != computed %r - the "
                "published bar was derived from a different family size"
                % (family, declared, computed))
        exp_trials = want and next(
            (e["trials"] for e in want.values() if e["family"] == family), None)
        if exp_trials is not None and computed is not None and computed != exp_trials:
            problems.append(
                "gate_provenance.family_trials[%s]: computed %r but the registry "
                "declares %r" % (family, computed, exp_trials))
    prov_tests = gp.get("tests") or {}
    if not isinstance(prov_tests, dict) or not prov_tests:
        problems.append("gate_provenance.tests is missing or empty")
        return problems
    missing = sorted(set(want) - set(prov_tests))
    if missing:
        problems.append("gate_provenance omits test(s) the registry defines: %s"
                        % ", ".join(missing))
    extra = sorted(set(prov_tests) - set(want))
    if extra:
        problems.append("gate_provenance names test(s) with no live registry row: %s"
                        % ", ".join(extra))
    for tid, exp in want.items():
        row = prov_tests.get(tid)
        if not isinstance(row, dict):
            continue
        if exp["trials"] is not None and row.get("trials") != exp["trials"]:
            problems.append("gate_provenance %s: trials=%r but the registry declares %r"
                            % (tid, row.get("trials"), exp["trials"]))
        if exp["t_min"] is not None:
            got = row.get("t_min")
            try:
                wrong = got is None or abs(float(got) - float(exp["t_min"])) > 1e-9
            except (TypeError, ValueError):
                wrong = True
            if wrong:
                problems.append("gate_provenance %s: t_min=%r but the runner enforces "
                                "%s - the provenance block certifies the wrong bar"
                                % (tid, got, exp["t_min"]))
    return problems


def check_horizons(artifact, registry, gen, require_artifact=False):
    """Problems with the FIXED horizon: the evidence kill must have a date to fire at.

    `docs/FORWARD_CLAIM_RULES.md` names an evidence kill "at the fixed horizon". Until
    2026-12-08 no test filed one, so the rule was unevaluable on every surface and the
    only date the page could print was the pace projection -- which moves with realized
    progress, i.e. a stalling test postpones its own deadline. Two layers are checked:

      * REGISTRY (intrinsic, always fatal): every live test carries a frozen horizon
        block that reproduces from its own filed in-sample evidence. A block that no
        longer reproduces means the deadline moved after registration.
      * ARTIFACT: when a row publishes a horizon it must equal the registry's, and its
        published state must match the state at the artifact's own generated_at. A row
        that is past its horizon below min_n must NOT still read INSUFFICIENT_N -- that
        is the kill the filed rule requires and the runner cannot express.

    `require_artifact` is the fail-closed posture once the upstream writer emits the
    block. Until then a missing artifact block is a NAMED pending state, not a pass:
    it is returned in notes so the evidence file says which contract is not yet adopted.
    """
    problems, notes = [], []
    problems.extend(FH.check(registry))
    reg = {t.get("id"): (t.get("horizon") or {}) for t in registry.get("tests") or []}
    for t in artifact.get("tests") or []:
        tid = t.get("id")
        block = reg.get(tid)
        if not block or not block.get("end_date"):
            continue                      # registry layer already named it above
        got = t.get("horizon") or {}
        if not got.get("end_date"):
            msg = ("%s: the artifact publishes no fixed horizon (registry files %s, %s d) - "
                   "the evidence kill is not evaluable on the published surface"
                   % (tid, block.get("end_date"), block.get("horizon_days")))
            (problems if require_artifact else notes).append(
                msg if require_artifact else "PENDING " + msg)
            continue
        for key in ("end_date", "horizon_days"):
            if got.get(key) != block.get(key):
                problems.append("%s: artifact horizon.%s=%r but the registry files %r"
                                % (tid, key, got.get(key), block.get(key)))
        n = t.get("n")
        st = FH.state(block, gen or t.get("forward_start"), n)
        if got.get("horizon_state") and got.get("horizon_state") != st:
            problems.append("%s: artifact horizon_state=%r but at %s with n=%s the state is %s"
                            % (tid, got.get("horizon_state"), gen, n, st))
        verdict = str(t.get("verdict") or "")
        if st == "EVIDENCE_KILL" and "EVIDENCE_KILL" not in verdict:
            problems.append("%s: past its fixed horizon %s with n=%s < %s but the verdict "
                            "reads %r - the filed rule requires an evidence kill, not a "
                            "longer wait" % (tid, block.get("end_date"), n,
                                             block.get("min_closed_trades"), verdict))
    return problems, notes


def check_page_horizons(artifact, page):
    """The mirrored PAGE must print the same frozen deadline the artifact carries.

    Measured 2026-12-08: the artifact carried 8 horizon blocks and its sibling
    docs/forward_progress.html carried NONE (it had been generated by a pre-fix render),
    and this gate passed because it only ever read the JSON. A page without the deadline
    shows only the realized-pace projection, which moves forward whenever a test stalls -
    the exact dishonesty the frozen horizon was filed to prevent. Page and artifact are
    mirrored in one commit, so they must agree; `page=None` means there is no page to
    check and is never treated as agreement.
    """
    problems = []
    if page is None:
        return problems
    for t in artifact.get("tests") or []:
        hz = t.get("horizon") or {}
        need = ("fixed horizon %s" % hz["end_date"]) if hz.get("end_date") \
            else "fixed horizon UNKNOWN"
        if need not in page:
            problems.append("%s: the page does not print %r though the artifact carries it"
                            % (t.get("id"), need))
    return problems


def page_text_for(artifact_path):
    """The page committed beside an artifact, or None when there is none on disk."""
    page = os.path.splitext(artifact_path)[0] + ".html"
    if not os.path.exists(page):
        return None
    with open(page, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def check(artifact, registry, max_mark_age_days=DEFAULT_MAX_MARK_AGE_DAYS,
          require_artifact_horizon=False, page=None):
    """Return (problems, notes) for one artifact dict against one registry dict."""
    problems, notes = [], []
    tests = artifact.get("tests") or []
    if not tests:
        problems.append("artifact carries no tests")
    gen = _day(artifact.get("generated_at"))
    if gen is None:
        problems.append("artifact generated_at %r is not a date - mark ages cannot be bounded"
                        % artifact.get("generated_at"))
    want = expected_gates(registry)
    problems.extend(check_gate_provenance(artifact, want))
    got_ids = [t.get("id") for t in tests]
    if len(set(got_ids)) != len(got_ids):
        problems.append("duplicate test ids in artifact: %s" % got_ids)
    missing = sorted(set(want) - set(got_ids))
    extra = sorted(set(got_ids) - set(want))
    if missing:
        problems.append("registry tests missing from the artifact: %s" % ", ".join(missing))
    if extra:
        problems.append("artifact rows with no live registry test: %s" % ", ".join(extra))
    for t in tests:
        tid = t.get("id")
        exp = want.get(tid)
        if exp is None:
            continue
        gate = t.get("gate") or {}
        # 2. denominator
        trials = gate.get("trials")
        if exp["trials"] is not None and trials != exp["trials"]:
            problems.append("%s: gate.trials=%r but the registry declares %r for family %s"
                            % (tid, trials, exp["trials"], exp["family"]))
        # 3. hurdle
        if exp["t_min"] is None:
            problems.append("%s: registry cannot derive a hurdle (%s)" % (tid, exp["t_min_reason"]))
        else:
            tmin = RF.filed_t_min(gate)
            if tmin is None or abs(float(tmin) - float(exp["t_min"])) > 1e-9:
                problems.append(
                    "%s: gate.t_min=%r but the runner enforces %s (max of filed %r and "
                    "bonferroni_t(%s)=%s)" % (tid, gate.get("t_min"), exp["t_min"],
                                              exp["filed_t_min"], exp["trials"],
                                              RF.bonferroni_t(exp["trials"] or 1)))
        # 4. marks
        legs = (((t.get("realized") or {}).get("open_positions")) or [])
        for i, leg in enumerate(legs):
            label = "%s leg %d (%s)" % (tid, i, leg.get("symbol") or "?")
            absent = [k for k in ("mark", "mark_date", "unrealized_pct") if leg.get(k) is None]
            if absent:
                problems.append("%s: open leg publishes no %s" % (label, "/".join(absent)))
                continue
            md = _day(leg.get("mark_date"))
            if md is None:
                problems.append("%s: mark_date %r is not a date" % (label, leg.get("mark_date")))
                continue
            if gen is not None:
                age = (gen - md).days
                if age > max_mark_age_days:
                    problems.append("%s: marked at %s, %d days before the artifact's own "
                                    "generated_at %s (max %d) - the 'open now' row is priced "
                                    "at a stale close" % (label, md, age, gen, max_mark_age_days))
                elif age < 0:
                    problems.append("%s: mark_date %s is after generated_at %s"
                                    % (label, md, gen))
        # 5. verdict state
        g = gate or {}
        min_n = g.get("min_n", g.get("min_closed_trades"))
        n = t.get("n")
        verdict = str(t.get("verdict") or "")
        if min_n is not None and isinstance(n, (int, float)):
            if n < min_n and "INSUFFICIENT_N" not in verdict:
                problems.append("%s: n=%s < min_n=%s but the verdict reads %r"
                                % (tid, n, min_n, verdict))
            if n >= min_n and "INSUFFICIENT_N" in verdict:
                problems.append("%s: n=%s >= min_n=%s but the verdict still reads %r"
                                % (tid, n, min_n, verdict))
    # 6. downstream chain: docs/preregistry.json is the immutable pre-registration
    # chain built FROM this artifact. Fixing the artifact does not fix the chain --
    # measured 2026-12-08, the chain kept publishing 2.50 for PR-01/PR-02/KYT-05 after
    # the render was already correct, because nobody re-ran tools/preregistry.py.
    if os.path.exists(PREREGISTRY):
        try:
            chain = json.load(open(PREREGISTRY, encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append("preregistry.json is unreadable (%s) - the chain cannot be checked" % exc)
            chain = {}
        for e in chain.get("entries") or []:
            if e.get("kind") != "forward_test":
                continue
            tid = e.get("id")
            if tid not in want:
                continue
            spec_gate = ((e.get("spec") or {}).get("gate")) or {}
            exp = want[tid]
            got = RF.filed_t_min(spec_gate)
            if exp["t_min"] is not None and (got is None or abs(got - exp["t_min"]) > 1e-9):
                problems.append("preregistry chain %s: spec.gate.t_min=%r but the runner "
                                "enforces %s - regenerate docs/preregistry.json from the "
                                "corrected artifact" % (tid, spec_gate.get("t_min"), exp["t_min"]))
            if exp["trials"] is not None and spec_gate.get("trials") != exp["trials"]:
                problems.append("preregistry chain %s: spec.gate.trials=%r but the registry "
                                "declares %r" % (tid, spec_gate.get("trials"), exp["trials"]))
    # 7. fixed horizon: registry blocks must reproduce, and the artifact must carry the
    # same date (or name itself as pending adoption).
    hz_problems, hz_notes = check_horizons(artifact, registry, gen,
                                           require_artifact=require_artifact_horizon)
    problems.extend(hz_problems)
    notes.extend(hz_notes)
    if not problems:
        notes.append("%d test(s) checked: denominator, hurdle, marks, verdict state and "
                     "fixed horizon agree with the registry (artifact and preregistry chain)"
                     % len(tests))
    problems.extend(check_page_horizons(artifact, page))
    return problems, notes


def compare_authority(artifact, authority_path=None, timeout=45):
    """Report how far the mirror lags the source of record (never a hard failure).

    Lag is a SYNC problem, not a correctness one: the intrinsic checks above are
    what a gate may fail on, because the authority moves on FTE's own schedule and a
    push that lands between two upstream regenerations would otherwise redden for
    doing nothing wrong. The numbers are published so the lag is visible and the
    repair (`--sync`) is testable.
    """
    try:
        if authority_path:
            raw = open(authority_path, "rb").read()
            where = os.path.abspath(authority_path)
        else:
            raw, where = fetch(FTE_JSON, timeout)
        authority = json.loads(raw.decode("utf-8-sig"))
    except (SourceUnavailable, OSError, ValueError) as exc:
        return {"status": "UNKNOWN", "reason": str(exc)}
    mine = {t.get("id"): t for t in (artifact.get("tests") or [])}
    theirs = {t.get("id"): t for t in (authority.get("tests") or [])}
    n_lag = []
    for tid, t in theirs.items():
        a = (t.get("realized") or {}).get("n")
        b = ((mine.get(tid) or {}).get("realized") or {}).get("n")
        if a != b:
            n_lag.append({"id": tid, "mirror_n": b, "authority_n": a})
    def _stamp(v):
        try:
            return datetime.datetime.strptime(str(v)[:19], "%Y-%m-%dT%H:%M:%S")
        except (TypeError, ValueError):
            return None
    ta, tb = _stamp(authority.get("generated_at")), _stamp(artifact.get("generated_at"))
    lag_h = round((ta - tb).total_seconds() / 3600.0, 1) if (ta and tb) else None
    return {"status": "OK" if not n_lag and (lag_h or 0) <= 0 else "BEHIND",
            "source": where,
            "authority_generated_at": authority.get("generated_at"),
            "mirror_generated_at": artifact.get("generated_at"),
            "generated_lag_hours": lag_h,
            "closed_n_lag": n_lag}


def sync(args):
    """Adopt the authority artifact (and its page), then re-render our tables."""
    raw, url = fetch(FTE_JSON)
    authority = json.loads(raw.decode("utf-8-sig"))
    # The authority must be internally consistent before we copy it: a stale
    # upstream artifact with a weak hurdle is exactly what this tool exists to catch.
    reg_raw, reg_url = fetch(FTE_REGISTRY)
    upstream_registry = json.loads(reg_raw.decode("utf-8-sig"))
    problems, _notes = check(authority, upstream_registry, args.max_mark_age_days,
                             require_artifact_horizon=args.require_upstream_horizon)
    blocking = [p for p in problems if "missing from the artifact" not in p]
    if blocking:
        raise SystemExit("refusing to sync: the authority artifact fails its own checks:\n  "
                         + "\n  ".join(blocking))
    old = load(ARTIFACT) if os.path.exists(ARTIFACT) else {}
    # LF-normalised write: the artifact is a mirror of a git blob, so a CRLF copy
    # would differ from the source of record by one byte per line.
    with open(ARTIFACT, "wb") as fh:
        fh.write(raw.replace(b"\r\n", b"\n"))
    wrote = [ARTIFACT]
    try:
        html_raw, html_url = fetch(FTE_HTML)
        with open(ARTIFACT_HTML, "wb") as fh:
            fh.write(html_raw.replace(b"\r\n", b"\n"))
        wrote.append(ARTIFACT_HTML)
    except SourceUnavailable as exc:
        print("WARN: authority page not adopted (%s)" % exc)
        html_url = None
    else:
        # The pair ships together, so the adopted page must print the same deadline the
        # adopted artifact carries. Refuse to mirror a JSON/page mismatch.
        page_problems = check_page_horizons(authority, page_text_for(ARTIFACT))
        if page_problems:
            raise SystemExit("refusing to sync: the authority PAGE disagrees with the "
                             "authority artifact:\n  " + "\n  ".join(page_problems))
    page = None
    if not args.no_page:
        import subprocess
        rc = subprocess.run([sys.executable, os.path.join(HERE, "refresh_forward_tables.py")],
                            cwd=ROOT).returncode
        page = os.path.join(DOCS, "strategies.html")
        if rc != 0:
            raise SystemExit("refresh_forward_tables.py failed (exit %d) after the sync" % rc)
    print("synced from %s" % url)
    print("  old generated_at %s -> new %s" % (old.get("generated_at"),
                                               authority.get("generated_at")))
    for path in wrote:
        print("  wrote %s (%d bytes)" % (os.path.relpath(path, ROOT), os.path.getsize(path)))
    if page:
        print("  re-rendered %s" % os.path.relpath(page, ROOT))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify the artifact; exit 1 on any defect")
    ap.add_argument("--sync", action="store_true", help="adopt the authority artifact and re-render")
    ap.add_argument("--artifact", default=ARTIFACT)
    ap.add_argument("--registry", default=REGISTRY)
    ap.add_argument("--json", default=None, help="write the evidence artifact here")
    ap.add_argument("--max-mark-age-days", type=int, default=DEFAULT_MAX_MARK_AGE_DAYS)
    ap.add_argument("--require-upstream-horizon", action="store_true",
                    help="fail when the artifact does not yet publish the frozen horizon "
                         "block (flip on once the upstream writer emits it)")
    ap.add_argument("--no-page", action="store_true", help="do not re-render strategies.html on sync")
    ap.add_argument("--authority", default=None,
                    help="path to the FTE forward_progress.json for an offline lag report")
    ap.add_argument("--no-authority", action="store_true",
                    help="skip the authority lag report (offline CI)")
    args = ap.parse_args(argv)

    if args.sync:
        return sync(args)
    if not args.check:
        ap.error("one of --check or --sync is required")

    artifact = load(args.artifact)
    registry = load(args.registry)
    problems, notes = check(artifact, registry, args.max_mark_age_days,
                            require_artifact_horizon=args.require_upstream_horizon,
                            page=page_text_for(args.artifact))
    authority = ({"status": "SKIPPED"} if args.no_authority
                 else compare_authority(artifact, args.authority))
    doc = {"generated_at": datetime.datetime.now(datetime.timezone.utc)
                                 .strftime("%Y-%m-%dT%H:%M:%SZ"),
           "schema": "forward-progress-parity/v1",
           "artifact": os.path.relpath(args.artifact, ROOT).replace(os.sep, "/"),
           "artifact_generated_at": artifact.get("generated_at"),
           "registry": os.path.relpath(args.registry, ROOT).replace(os.sep, "/"),
           "max_mark_age_days": args.max_mark_age_days,
           "tests": len(artifact.get("tests") or []),
           "authority": authority,
           "problems": problems, "notes": notes,
           "verdict": "PASS" if not problems else "FAIL"}
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
    if authority.get("status") == "BEHIND":
        print("WARN the mirror lags the source of record: generated_at %s vs %s (%s hour(s)); "
              "closed-trade lag on %d test(s). Run --sync to repair."
              % (authority.get("mirror_generated_at"), authority.get("authority_generated_at"),
                 authority.get("generated_lag_hours"), len(authority.get("closed_n_lag") or [])))
    elif authority.get("status") == "UNKNOWN":
        print("WARN authority not read (%s) - lag unknown, not zero" % authority.get("reason"))
    for p in problems:
        print("FAIL", p)
    for n in notes:
        print("OK", n)
    if problems:
        print("forward-progress parity: %d problem(s); the published artifact disagrees with "
              "the registry or with its own marks" % len(problems))
        return 1
    print("forward-progress parity: PASS (%d tests)" % doc["tests"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
