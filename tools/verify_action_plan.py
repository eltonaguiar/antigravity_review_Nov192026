#!/usr/bin/env python3
"""Verify the 14-task action plan against artifacts on disk.

Each check answers one question with the artifact it names; nothing is inferred.
Exit 0 = report only; --strict exits 1 if any check FAILs, 3 if the only non-pass is a
PENDING check (MANUAL never fails). PENDING is a bounded wait, never a pass -- see
"docs/adr/0001-zero-closed-forward-trades.md".
    python tools/verify_action_plan.py [--strict]
"""
from __future__ import annotations
import argparse, datetime, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trial_registry_reconcile  # noqa: E402

ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
def _edge_dir():
    """Resolve the host-only inputs (round_runner.py, rounds/) independently of checkout location.

    EDGE was dirname(ROOT)/diag/edge, so a checkout that is not directly under the user's home
    (a worktree, a temp clone) silently turned a real PASS into MANUAL and pointed T5 at a
    non-existent rounds dir -- the same verdict-flips-with-location defect that made the static
    status disagree with CI. Order: explicit env, checkout sibling, home.
    """
    cands = [os.environ.get("EDGE_DIR"),
             os.path.join(os.path.dirname(ROOT), "diag", "edge"),
             os.path.join(os.path.expanduser("~"), "diag", "edge")]
    for c in cands:
        if not c:
            continue
        if (os.path.exists(os.path.join(c, "round_runner.py"))
                or os.path.exists(os.path.join(c, "rounds", "results.jsonl"))):
            return c
    return cands[1]

EDGE = _edge_dir()

def jload(rel):
    p = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None

def text(rel):
    p = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8", errors="ignore") as fh:
        return fh.read()

def _open_legs(t):
    """Open legs on one test. New artifacts carry the leg list; older ones carry only a count."""
    op = (t.get("realized") or {}).get("open_positions")
    if isinstance(op, list):
        return len(op)
    try:
        return int(op or 0)
    except (TypeError, ValueError):
        return 0


def _unserved(t):
    """An id whose own run reported a resolver error (no bars), with days open when known."""
    if not (t.get("errors") or []):
        return ""
    days = (t.get("progress") or {}).get("days_open")
    return str(t.get("id", "?")) + ("(%sd)" % days if isinstance(days, int) else "")

T1_DEADLINE_DAYS = 45   # ADR 0001: a PENDING window older than this is a FAIL, not a wait


def _day(value):
    """First ten characters as a date, or None when that is not a date."""
    try:
        return datetime.date.fromisoformat(str(value or "")[:10])
    except Exception:
        return None


def _as_int(value):
    """Integer from an artifact field, 0 when it is not one.

    A registry audit that carries runnable="n/a" must make the gate report FAIL, not
    raise ValueError inside the check: a traceback kills the whole 14-row report instead
    of scoring the one row whose input is malformed. Found by a local-model review of
    this function; the rest of the reviewers' crash claims did not survive checking
    (jload swallows its own errors and the timestamp parse is already guarded).
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _t1_opened_at(tests):
    """Earliest date the forward book held a position that could still close.

    The clock starts when a position exists, not when the registry row was written: before
    any position is open nothing can close, so there is no waiting window to bound. A test
    that never opened (KYT-05 has been registered since June with no position) therefore
    cannot grant PENDING to the whole gate. Returns None when nothing is open anywhere.
    """
    days = []
    for t in tests or []:
        op = ((t.get("realized") or {}).get("open_positions") or [])
        if not isinstance(op, list):
            continue  # older artifacts carry only a count; no entries, no opened date
        for p in op:
            d = _day(p.get("entry_ts"))
            if d:
                days.append(d)
    return min(days) if days else None


def check_T1():
    """A fresh progress file is not enough: the registry must be runnable at all.

    The PASS condition is unchanged - a forward trade must CLOSE. What the evidence string
    must also carry is what is RUNNING, because a bare "closed_tests=0" cannot distinguish
    "the harness never ran it" from "positions are open and marked, waiting to exit". On
    2026-12-08 that difference was 13 open legs across two tests, while KYT-05 - whose filed
    universe never resolved - had served zero bars in 171 days. open_legs= and unserved= are
    APPENDED after the fields downstream parsers require (tools/gen_readiness.py,
    tools/verify_readiness.py read closed_tests=N and runnable=A/B blocked=C).
    ADR 0001 adds a third REPORTED state: PENDING - predicate false merely because nothing has
    closed yet (fresh, at least one runnable test, at least one open position, wait inside the
    deadline). PENDING is not a pass and never softens the predicate: ok is still False and
    `--strict` exits 3. `closed == 0` on a stale file, on a metadata-only registry, or with
    no open position is FAIL -- "no data" must not cover for a defect.
    """
    audit = jload("docs/prereg_forward_audit.json") or {}
    summ = audit.get("summary") or {}
    if summ and summ.get("runnable") == 0:
        return False, ("registry metadata-only: %s/%s rows lack family+params, %s strategy_ids absent from hub"
                       % (summ.get("blocked"), summ.get("tests"), summ.get("rows_with_unknown_strategy_id"))), "FAIL"
    d = jload("docs/forward_progress.json")
    if not d:
        return False, "docs/forward_progress.json missing", "FAIL"
    gen = d.get("generated_at") or ""
    fresh = False
    try:
        ts = datetime.datetime.fromisoformat(gen.replace("Z", "+00:00"))
        fresh = (datetime.datetime.now(datetime.timezone.utc) - ts).total_seconds() < 86400
    except Exception:
        pass
    tests = d.get("tests") or []
    closed = sum(1 for t in tests if (t.get("realized") or {}).get("n"))
    open_legs = sum(_open_legs(t) for t in tests)
    unserved = [x for x in (_unserved(t) for t in tests) if x]
    reg = ""
    if summ:
        reg = "; registry runnable=%s/%s blocked=%s" % (summ.get("runnable"), summ.get("tests"), summ.get("blocked"))
    if fresh and closed > 0:
        return True, (f"fresh={fresh} closed_tests={closed} open_legs={open_legs} "
                      f"unserved={','.join(unserved) or 'none'}{reg}")
    runnable = _as_int(summ.get("runnable")) if summ else 0
    opened = _t1_opened_at(tests)
    if fresh and closed == 0 and runnable > 0 and opened is not None:
        today = datetime.datetime.now(datetime.timezone.utc).date()
        elapsed = (today - opened).days
        base = (f"fresh={fresh} closed_tests=0 open_legs={open_legs} "
                f"unserved={','.join(unserved) or 'none'} closes_required=1 opened_at={opened.isoformat()} "
                f"deadline_days={T1_DEADLINE_DAYS} days_elapsed={elapsed}")
        if elapsed > T1_DEADLINE_DAYS:
            return False, base + reg + "; reason=no_close_within_deadline"
        return False, "PENDING " + base + reg + "; reason=no_closed_forward_trades"
    return (fresh and closed > 0), (f"fresh={fresh} closed_tests={closed} open_legs={open_legs} "
                                   f"unserved={','.join(unserved) or 'none'}{reg}")

def check_T2():
    """Behaviour contract: expand() must not slice its result, and must return the full grid.

    A grep for one literal is defeated by `out[:20]` or `out[:LIMIT]`, so this parses the
    module and rejects ANY subscript slice on a return inside expand(); when the numpy/scipy
    interpreter is available it also executes a 30-combination grid.
    """
    p = os.path.join(EDGE, "round_runner.py")
    if not os.path.exists(p):
        return None, "round_runner.py not found at %s" % p
    import ast
    tree = ast.parse(open(p, encoding="utf-8", errors="ignore").read())
    slices = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "expand":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return) and isinstance(sub.value, ast.Subscript):
                    slices.append(getattr(sub, "lineno", "?"))
    if slices:
        return False, "expand() slices its return at line(s) %s" % slices
    venv = r"C:\Users\zerou\AppData\Local\hermes\installs\a8262fcfeeebccaf\environments\df2260b03aeb46dda7590c3f0e3d8a87\venv\Scripts\python.exe"
    if not os.path.exists(venv):
        return True, "AST clean (runtime grid check skipped: interpreter absent)"
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")}
    env["PYTHONNOUSERSITE"] = "1"
    code = ("import sys; sys.path.insert(0,'C:/Users/zerou/diag/edge'); import round_runner as rr;"
            "g={'a':[1,2,3,4,5,6],'b':[10,20,30,40,50]};v=rr.expand(g);"
            "assert len(v)==30, len(v);print('ok',len(v))")
    import subprocess
    r = subprocess.run([venv, "-c", code], capture_output=True, text=True, timeout=300, env=env,
                       cwd=EDGE)
    ok = r.returncode == 0 and "ok 30" in r.stdout
    return ok, "AST clean; runtime=%s" % (r.stdout.strip() or r.stderr.strip()[:80])

def check_T3():
    """Recompute from the raw ledger; never trust the report's own counts."""
    import collections
    raw = jload("docs/all_trades.json")
    if raw is None:
        return False, "docs/all_trades.json missing"
    rep = jload("docs/ledger_reconciliation.json") or {}
    dated = [x for x in raw if x.get("entry_ts") and x.get("exit_ts")]
    undated = len(raw) - len(dated)
    keys = collections.Counter((x["strategy_id"], x["symbol"], x.get("side"),
                                x["entry_ts"], x["exit_ts"], x["net_pct"]) for x in dated)
    dups = sum(c - 1 for c in keys.values() if c > 1)
    qdir = os.path.join(DOCS, "quarantine")
    q_und = jload(os.path.join(qdir, "undated_trades.json")) or {}
    q_dup = jload(os.path.join(qdir, "duplicate_trades.json")) or {}
    kept = (q_und.get("count"), q_dup.get("count"))
    rows = rep.get("rows", {})
    reported = (rows.get("undated"), rows.get("duplicates"))
    ok = (undated == kept[0] and dups == kept[1]
          and reported == (0, 0) if rep else False)
    return bool(ok), ("recomputed undated=%d dups=%d | quarantine=%s | report=%s"
                      % (undated, dups, kept, reported))

def check_T4():
    """Ledger convention FIT - self-consistency, NOT reconciliation of tradeable fills.

    The gate went green on 2026-12-08 while 154 of its 196 engines filled at the close of the
    very daily bar their signal was read from. That number was published as "price
    reconciliation", which a reader takes to mean "the fills reproduce". It does not: on a
    daily bar the close is knowable only at that bar's end, so a same-bar fit is a
    close-to-close IDENTITY. The name and the claim now agree, and three publications are
    required with every pass - without them a green here is a badge, not a measurement:

      * the metric is named `convention_fit_of_the_ledger` and says what it does NOT certify;
      * a per-engine floor is declared, and below it a verdict is UNSCORED (never a pass);
      * the executable reading is published beside it (T4T gates it separately).
    """
    d = jload("docs/ledger_reconciliation.json")
    if not d:
        return False, "missing reconciliation"
    p = d.get("price_reconciliation") or {}
    w, matched = p.get("within_pct") or 0, p.get("matched") or 0
    med = (p.get("implied_cost_bps") or {}).get("median")
    conv = d.get("fill_convention") or ""
    metric = p.get("metric")
    floor = (p.get("per_engine") or {}).get("gate_floor")
    trad = p.get("tradeable_fill_reconciliation") or {}
    ok = (w >= 80 and matched >= 400 and (med is not None and med <= 26) and bool(conv)
          and metric == "convention_fit_of_the_ledger"
          and bool(p.get("does_not_certify"))
          and isinstance(floor, int) and floor > 0
          and trad.get("within_25bps_pct") is not None)
    return bool(ok), ("within=%s matched=%s median_cost=%s metric=%s (NOT tradeability) floor=%s "
                      "unscored_engines=%s non_tradeable_fill_engines=%s tradeable_row=%s%%"
                      % (w, matched, med, metric or "missing", floor,
                         (p.get("per_engine") or {}).get("engines_unscored_below_floor"),
                         (p.get("per_engine") or {}).get("engines_on_non_tradeable_fill"),
                         trad.get("within_25bps_pct")))


def check_T4T():
    """Tradeable fill reconciliation: the executable reading, gated separately from T4.

    This is the number that would catch a regression back to look-ahead, and it is red. It is
    NOT allowed to borrow T4's green: each engine is scored at the convention it would have to
    use to be executable (its own next-bar convention, or its same-bar convention only where
    the ledger's fill is an intraday/off-bar execution), leverage applied, gross-to-gross, on
    the panel that reproduces its prices, 25 bps tolerance. The failing global sweep is kept
    in the artifact beside it.
    """
    d = jload("docs/ledger_reconciliation.json")
    if not d:
        return False, "missing reconciliation"
    p = d.get("price_reconciliation") or {}
    t = p.get("tradeable_fill_reconciliation") or {}
    pct, n = t.get("within_25bps_pct"), (t.get("rows_scored") or 0)
    sweep = {c.get("name"): c for c in (p.get("convention_sweep") or [])}
    legacy = (sweep.get("tradeable_next_open") or {}).get("within_25bps_pct")
    ok = pct is not None and pct >= 80 and n >= 400
    tail = ("the emitter stamps signal_bar/entry_fill_bar and fills at the open of the bar after the "
            "signal; 0 engines remain on a NON_TRADEABLE_FILL"
            if ok else
            "fills at their own bar are NOT executable at this rate - the fix belongs at the emitter")
    return bool(ok), ("tradeable rows=%s within=%s pct=%s (80 required) | legacy tradeable_next_open "
                      "sweep=%s%% | %s" % (n, t.get("within_25bps"), pct, legacy, tail))

def check_T5():
    """Unicity + recomputed chain + reconciliation against results.jsonl."""
    import hashlib
    p = os.path.join(DOCS, "trial_registry.jsonl")
    if not os.path.exists(p):
        return False, "docs/trial_registry.jsonl missing"
    rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    if not rows:
        return False, "registry is empty"
    keys = [(r.get("round_id"), r.get("family"), r.get("variant")) for r in rows]
    if len(keys) != len(set(keys)):
        return False, "duplicate (round_id, family, variant) rows: %d of %d unique" % (
            len(set(keys)), len(keys))
    prev = "0" * 64
    for n, r in enumerate(rows):
        if r.get("prev_hash") != prev:
            return False, "prev_hash mismatch at row %d" % n
        body = {k: v for k, v in r.items() if k not in ("hash", "prev_hash")}
        body["prev_hash"] = prev
        want = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if r.get("hash") != want:
            return False, "hash mismatch at row %d (%s)" % (n, r.get("family"))
        prev = r["hash"]
    summary = jload("docs/trial_registry_summary.json") or {}
    if summary.get("rows") != len(rows) or not summary.get("chain_valid"):
        return False, "summary disagrees: rows=%s chain_valid=%s" % (
            summary.get("rows"), summary.get("chain_valid"))
    def _sum(path):
        res = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
        return (sum(int(r.get("trials_total") or 0) for r in res),
                len({(r.get("round_id"), r.get("family")) for r in res}), len(res))

    # Reconcile against the COMMITTED snapshot, not the host's live rounds dir.  Reading only the
    # host path meant the check silently PASSED wherever it was absent (CI) and FAILED wherever it
    # was present and had advanced -- the same status flipping verdict depending on which machine
    # generated it.  A missing snapshot is now a FAIL, so CI genuinely reconciles the number.
    snap = os.path.join(ROOT, "data", "edge_rounds", "results.jsonl")
    if not os.path.exists(snap):
        return False, ("data/edge_rounds/results.jsonl (committed rounds snapshot) missing - the "
                       "registry cannot be reconciled by any reader; run tools/build_trial_registry.py --from-live")
    # The comparison itself lives in tools/trial_registry_reconcile.py so the render path
    # (tools/gate_render.py::condition_breakdown) publishes the SAME answer this gate judges.
    counts_ok, counts_why, sums = trial_registry_reconcile.reconcile(summary, snap)
    if not counts_ok:
        return False, counts_why
    want_trials, want_pairs, _ = sums
    # The counts reconciling says nothing about the digest that attributes them to this snapshot.
    # Until now nothing compared inputs.results_sha256 to the committed bytes, which is how the
    # summary kept citing f934f2c7... (its CRLF working copy) for an LF blob hashing 7211dfdb...
    digest_ok, digest_why = trial_registry_reconcile.digest_matches(summary, ROOT, snap)
    if not digest_ok:
        return False, digest_why
    # Live drift is EVIDENCE, not a fail.  The exploration rounds ledger is appended continuously
    # (measured +4.3k trials in ~10 minutes), so a drift-fails rule is permanently red and would
    # repeat the chronic-third-reason defect this gate was fixed for.  Staleness is surfaced in the
    # evidence line and refreshed by the review loop; the reproduce-anywhere claim rests on the
    # committed snapshot.
    live = os.environ.get("EDGE_ROUNDS_DIR") or os.path.join(EDGE, "rounds")
    lp = os.path.join(live, "results.jsonl")
    drift = ""
    if os.path.exists(lp):
        live_trials, live_pairs, live_rows = _sum(lp)
        if live_trials != want_trials:
            drift = ("; live ledger has advanced to %d trials over %d pairs (+%d trials, +%d pairs) "
                     "since the committed snapshot - refresh with tools/build_trial_registry.py --from-live"
                     % (live_trials, live_pairs, live_trials - want_trials, live_pairs - want_pairs))
    sha = (summary.get("inputs") or {}).get("results_sha256") or ""
    return True, ("rows=%d chain=recomputed n_enumerated=%s trials_reported=%s snapshot=%s "
                  "blob-verified%s"
                  % (len(rows), summary.get("n_enumerated"), summary.get("trials_reported"), sha[:12], drift))

def check_T6():
    d = jload("docs/dsr_sensitivity.json")
    if not d:
        return False, "docs/dsr_sensitivity.json missing"
    ns = d.get("n_values") or d.get("N_values")
    return bool(ns), "n_values=%s" % (ns if ns else "none")

def check_T7():
    """Read the artifact this build owns (docs/nonoverlap.json) and recompute a sample from the ledger.

    Reading n_nonoverlap fields out of docs/strategies.json was wrong: that file is generated by the
    hub builder, which overwrites any field it does not know about, so the check silently regressed.
    """
    import collections
    d = jload("docs/nonoverlap.json") or {}
    rows = d.get("rows") or []
    canon = jload("docs/all_trades_canonical.json") or {}
    trades = canon.get("trades") or []
    if not rows or not trades:
        return False, "docs/nonoverlap.json or canonical ledger missing"
    by = collections.defaultdict(list)
    for x in trades:
        by[x["strategy_id"]].append((x["entry_ts"], x["exit_ts"]))
    def greedy(iv):
        iv.sort()
        last, keep = None, 0
        for a, b in iv:
            if last is None or a >= last:
                keep += 1
                last = b
        return keep
    missing = [r["strategy_id"] for r in rows if "n_nonoverlap" not in r]
    if missing:
        return False, "%d rows lack n_nonoverlap (e.g. %s)" % (len(missing), missing[:3])
    sampled = rows[:3] + rows[len(rows) // 2:len(rows) // 2 + 2]
    bad = [(r["strategy_id"], r["n_nonoverlap"], greedy(list(by[r["strategy_id"]])))
           for r in sampled if r["n_nonoverlap"] != greedy(list(by[r["strategy_id"]]))]
    if bad:
        return False, "mismatch vs recompute: %s" % bad[:3]
    return True, "%d rows in nonoverlap.json; %d sampled recompute exactly" % (len(rows), len(sampled))

def check_T8():
    """Presence is not evidence: the table must be internally consistent and CI-gated."""
    p = os.path.join(DOCS, "regime_table.json")
    if not os.path.exists(p):
        return False, "docs/regime_table.json missing"
    d = jload(p) or {}
    rows = d.get("rows") or []
    gate = str((d.get("regime_definitions") or {}).get("gate") or "")
    if not rows:
        return False, "no rows"
    allowed = {"trend_up_vol_lo", "trend_up_vol_hi", "trend_dn_vol_lo", "trend_dn_vol_hi"}
    problems = []
    for r in rows:
        cells = r.get("states") or {}
        if sum(c.get("n", 0) for c in cells.values()) != r.get("n_total"):
            problems.append((r.get("strategy_id"), "state counts do not sum to n_total"))
        for s, c in cells.items():
            if s not in allowed:
                problems.append((r.get("strategy_id"), "unknown state %s" % s))
            lo, hi, m = c.get("ci_lo"), c.get("ci_hi"), c.get("mean")
            if lo is not None and hi is not None and not (lo <= m <= hi):
                problems.append((r.get("strategy_id"), "ci does not bracket mean"))
    passing = sum(1 for r in rows if r.get("passes_two_state_gate"))
    inflate = [r.get("strategy_id") for r in rows
               if r.get("passes_two_state_gate") and (r.get("positive_states") or 0) < 2]
    ok = (not problems and not inflate and passing == (d.get("summary") or {}).get("passing")
          and "ci" in gate.lower())
    return bool(ok), ("rows=%d passing=%d %s%s" % (len(rows), passing,
                      "consistent" if not problems and not inflate else problems[:2],
                      "" if "ci" in gate.lower() else " | gate is not CI-based: %r" % gate[:40]))

def check_T9():
    """Behaviour: a covered-field edit must disqualify; a reformat must not. Never grep for a string."""
    import importlib.util
    mod_path = os.path.join(ROOT, "tools", "prereg_immutability.py")
    if not os.path.exists(mod_path):
        return False, "tools/prereg_immutability.py missing"
    spec = importlib.util.spec_from_file_location("prereg_immutability", mod_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    base = mod.placeholder("T-PROBE", 0)
    row = mod.register(base)
    reformatted = json.loads(json.dumps(base, indent=4))
    changed = json.loads(json.dumps(base))
    changed["params"]["look"] = 7
    gone = json.loads(json.dumps(base))
    gone.pop("stop")
    st_ok, _ = mod.verify(row, reformatted)
    st_bad, why = mod.verify(row, changed)
    st_gone, _ = mod.verify(row, gone)
    reg = jload("docs/prereg_registry.json") or {}
    denom_ok = bool((jload("docs/gate_thresholds.json") or {})
                    .get("dsr", {}).get("disqualified_trials_count_toward_N"))
    ok = (st_ok == "OK" and st_bad == "OVERFIT_DISQUALIFIED"
          and st_gone in ("INCOMPLETE", "OVERFIT_DISQUALIFIED")
          and reg.get("n_trials_in_denominator") == len(reg.get("rows") or []) and denom_ok)
    return bool(ok), ("reformat=%s param_change=%s(%s) removed_field=%s registry_n=%s denom_rule=%s"
                      % (st_ok, st_bad, ",".join(why), st_gone,
                         reg.get("n_trials_in_denominator"), denom_ok))

def check_T10():
    """Fail closed at render time AND in CI, proven by running the gate's own tests."""
    import subprocess
    wf = os.path.join(ROOT, ".github", "workflows", "gates.yml")
    gate = os.path.join(ROOT, "tools", "gate_render.py")
    tests = os.path.join(ROOT, "tests", "test_gate_render.py")
    missing = [p for p in (wf, gate, tests) if not os.path.exists(p)]
    if missing:
        return False, "missing: %s" % [os.path.basename(p) for p in missing]
    yml = open(wf, encoding="utf-8").read()
    wired = ("verify_action_plan.py" in yml and "gate_render.py" in yml
             and "permissions:" in yml)
    r = subprocess.run([sys.executable, tests], capture_output=True, text=True, timeout=300)
    ok = wired and r.returncode == 0
    return bool(ok), "workflow_wired=%s tests=%s" % (wired, "pass" if r.returncode == 0 else r.stdout[-80:])

def check_T11():
    """Quality page + data must exist AND be self-consistent (tiers account for every row)."""
    readme = os.path.exists(os.path.join(DOCS, "readiness.json"))
    qp = os.path.join(DOCS, "strategies_quality.json")
    hp = os.path.join(DOCS, "strategies_quality.html")
    if not os.path.exists(qp):
        return False, "readiness_json=%s strategies_quality.json=False" % readme
    q = jload(qp) or {}
    rows = q.get("rows") or []
    tiers = q.get("tiers") or {}
    counts = sum((t.get("count") if isinstance(t, dict) else 0) or 0 for t in tiers.values()) \
        if isinstance(tiers, dict) else 0
    html = open(hp, encoding="utf-8", errors="ignore").read() if os.path.exists(hp) else ""
    ok = readme and len(rows) > 0 and counts == len(rows) and "PAPER ONLY" in html
    return bool(ok), ("rows=%d tier_sum=%d html=%s disclaimer=%s"
                      % (len(rows), counts, bool(html), "PAPER ONLY" in html))

def check_T12():
    """Status must be derived, and the derivation must be internally consistent."""
    p = os.path.join(DOCS, "status_derivation.json")
    if not os.path.exists(p):
        return False, "docs/status_derivation.json missing"
    d = jload(p) or {}
    rows = d.get("rows") or []
    summ = d.get("summary") or {}
    strat = (jload("docs/strategies.json") or {}).get("rows") or []
    if not rows or len(rows) != len(strat):
        return False, "rows=%d but strategies=%d" % (len(rows), len(strat))
    live = {"CANDIDATE", "PROVEN", "FORWARD"}
    adv = sum(1 for r in rows if str(r.get("label_current")).upper() in live)
    surv = sum(1 for r in rows if str(r.get("label_current")).upper() in live
               and str(r.get("label_derived")).upper() in live)
    ok = adv == summ.get("advertised_live") and surv == summ.get("surviving_derivation")
    return bool(ok), "derived=%d advertised=%d surviving=%d demoted=%d" % (
        len(rows), adv, surv, adv - surv)

def check_T13():
    d = os.path.join(DOCS, "universe_snapshots")
    n = len(os.listdir(d)) if os.path.isdir(d) else 0
    return n > 0, "snapshot_files=%d" % n

def check_T14():
    return os.path.exists(os.path.join(ROOT, "tools", "execution_sim.py")), "tools/execution_sim.py present=%s" % os.path.exists(os.path.join(ROOT, "tools", "execution_sim.py"))

def thresholds_stamp():
    """Revision + sha256 of the thresholds this status was judged against.

    gate_render.py compares these to the CURRENT docs/gate_thresholds.json. A wall-clock
    comparison cannot hold: generated_at is build time, so a regenerated status is always
    newer than any policy revision and the gate fired on every run without saying anything
    about the board. Like-for-like (sha256 + declared revision) is the durable comparison.
    """
    import hashlib
    p = os.path.join(DOCS, "gate_thresholds.json")
    if not os.path.exists(p):
        return None, None
    raw = open(p, "rb").read()
    # Hash the LF-normalised bytes: a Windows checkout (core.autocrlf=true) rewrites the file to
    # CRLF while the committed blob and the CI checkout are LF, so hashing the working bytes made
    # the stamp machine-dependent (2db0f98 here vs 38387eb4 on the runner for the same file).
    vals = []
    try:
        thr = json.loads(raw.decode("utf-8"))
        for k in ("thresholds_updated_at", "frozen_at"):
            try:
                vals.append(datetime.datetime.fromisoformat(str(thr.get(k)).replace("Z", "+00:00")))
            except Exception:
                pass
    except Exception:
        pass
    return (max(vals).isoformat() if vals else None), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()

CHECKS = {k.replace("check_", ""): v for k, v in list(globals().items()) if k.startswith("check_")}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", default="docs/action_status.json")
    ap.add_argument("--stamp-existing", action="store_true",
                    help="mint the thresholds stamp onto the EXISTING status without re-running the "
                         "checks; refuses when that status was computed before the current thresholds "
                         "revision (then the checks must be re-run, not re-stamped)")
    args = ap.parse_args()
    if args.stamp_existing:
        path = os.path.join(ROOT, args.json)
        prev = jload(path)
        if not prev:
            print("REFUSED: %s missing; run the checks instead of stamping" % args.json)
            return 2
        th_rev, th_sha = thresholds_stamp()
        if not th_sha:
            print("REFUSED: docs/gate_thresholds.json missing; nothing to stamp")
            return 2
        try:
            import datetime as _dt
            asof = _dt.datetime.fromisoformat(str(prev.get("generated_at")).replace("Z", "+00:00"))
        except Exception:
            asof = None
        rev_ts = None
        try:
            import datetime as _dt
            rev_ts = _dt.datetime.fromisoformat(str(th_rev).replace("Z", "+00:00")) if th_rev else None
        except Exception:
            rev_ts = None
        if asof is None or rev_ts is None or asof < rev_ts:
            print("REFUSED: status generated_at %s predates thresholds revision %s - re-run the checks"
                  % (prev.get("generated_at"), th_rev))
            return 2
        prev["thresholds_revision"] = th_rev
        prev["thresholds_sha256"] = th_sha
        prev["thresholds_stamped_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        prev["thresholds_stamp_note"] = ("stamped without re-running the checks: the status was generated "
                                         "after the current thresholds revision, so it was judged against them")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(prev, fh, indent=1)
        print("stamped %s: thresholds revision %s sha256 %s..." % (args.json, th_rev, th_sha[:12]))
        return 0
    plan = json.load(open(os.path.join(DOCS, "action_plan.json"), encoding="utf-8"))
    out = []
    print("%-4s %-7s %-6s %s" % ("ID", "PRI", "STATE", "EVIDENCE"))
    print("-" * 78)
    for t in plan["tasks"]:
        fn = CHECKS.get(t["id"])
        res = (None, "no check implemented") if fn is None else fn()
        ok, ev = res[0], res[1]
        # A check may name its own non-PASS state (ADR 0001: T1 PENDING). `ok` still decides
        # PASS/FAIL, so a stated state can only replace FAIL -- never turn it into a pass.
        declared = str(res[2]).upper() if len(res) > 2 and res[2] else None
        if declared is not None and ok:
            declared = None
        state = "MANUAL" if ok is None else ("PASS" if ok else "FAIL")
        if declared in ("FAIL", "PENDING"):
            state = declared
        out.append({"id": t["id"], "priority": t["priority"], "state": state, "evidence": ev})
        print("%-4s %-7s %-7s %s" % (t["id"], t["priority"], state, ev[:80]))
    fails = sum(1 for o in out if o["state"] == "FAIL")
    passes = sum(1 for o in out if o["state"] == "PASS")
    manual = sum(1 for o in out if o["state"] == "MANUAL")
    pending = sum(1 for o in out if o["state"] == "PENDING")
    print("-" * 78)
    print("PASS %d | FAIL %d | MANUAL %d | PENDING %d" % (passes, fails, manual, pending))
    if args.json:
        th_rev, th_sha = thresholds_stamp()
        json.dump({"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                   "thresholds_revision": th_rev, "thresholds_sha256": th_sha,
                   "summary": {"pass": passes, "fail": fails, "manual": manual, "pending": pending}, "checks": out},
                  open(os.path.join(ROOT, args.json), "w", encoding="utf-8"), indent=1)
        print("wrote", args.json)
    # Strict exit: a defect (1) outranks a bounded wait (3). PENDING never exits 0.
    if args.strict and fails:
        return 1
    if args.strict and pending:
        return 3
    return 0

if __name__ == "__main__":
    sys.exit(main())
