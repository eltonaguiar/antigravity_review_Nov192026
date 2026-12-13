#!/usr/bin/env python3
"""Publication gate: refuse to publish a site whose evidence got weaker.

Two kinds of check:

1. HARD — registry integrity. Every entry's chain hash is recomputed from the
   published spec; a mismatch, a broken chain or a head-hash mismatch fails the
   build unconditionally. This is the tamper check, not a metric.
2. RATCHET — quality metrics may not regress beyond a tolerance against
   docs/quality_baseline.json. First run creates the baseline; later runs fail
   when a metric gets worse. Improving a metric updates nothing automatically, so
   the baseline must be re-recorded deliberately with --update.

    python tools/publish_gate.py            # check
    python tools/publish_gate.py --update   # re-record baseline (reviewed change)
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
BASELINE = os.path.join(DOCS, "quality_baseline.json")
TOL = 0.05  # 5% relative slack on every ratchet


def load(name):
    try:
        with open(os.path.join(DOCS, name), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fnum(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


failures = []

# ---------- 1. registry integrity (hard) ----------
reg = load("preregistry.json")
if reg:
    prev = "0" * 64
    broken = []
    for e in reg.get("entries") or []:
        spec_sha = sha(canon(e.get("spec")))
        if spec_sha != e.get("spec_sha256"):
            broken.append((e.get("id"), "spec hash mismatch"))
        chain = sha(prev + spec_sha + str(e.get("id")) + str(e.get("registered_at")))
        if chain != e.get("chain_hash"):
            broken.append((e.get("id"), "chain mismatch"))
        prev = chain
    if prev != reg.get("head_hash"):
        broken.append(("<head>", "head hash mismatch"))
    # authenticity: a fully rewritten registry is internally consistent, so the
    # only thing that catches it is a separately pinned map of id -> spec hash.
    try:
        with open(os.path.join(DOCS, "preregistry_pins.json"), "r", encoding="utf-8") as fh:
            pins = (json.load(fh) or {}).get("pins") or {}
    except (OSError, ValueError):
        pins = {}
    if pins:
        cur = {e.get("id"): e.get("spec_sha256") for e in (reg.get("entries") or [])}
        changed = [i for i, h in cur.items() if i in pins and pins[i] != h]
        removed = [i for i in pins if i not in cur]
        if changed:
            broken.append(("pins", "spec changed for " + ", ".join(changed[:3])))
        if removed:
            broken.append(("pins", "registered id removed: " + ", ".join(removed[:3])))
    if broken:
        failures.append("registry integrity: " + "; ".join(f"{i}: {w}" for i, w in broken[:5]))
else:
    failures.append("registry integrity: preregistry.json missing")

# ---------- 2. quality ratchet ----------
hub = load("strategies_hub.json")
sj = load("strategies.json")
audit = load("audit_summary.json")
ev = load("evidence_stats.json")

rows = hub.get("strategies") or []
srows = {r["id"]: r for r in (sj.get("rows") or []) if r.get("id")}
active = [r for r in rows if r.get("status") in ("CANDIDATE", "ACCUMULATING", "GATE", "OBSERVE")]

dsr_pass = 0
for r in active:
    s = srows.get(r["id"]) or {}
    t, n = fnum(s.get("t")), fnum(s.get("n_closed_trades"))
    if not (t and n and n >= 10):
        continue
    sr = t / math.sqrt(n)
    g = 0.5772156649
    ND = __import__("statistics").NormalDist()
    sr0 = math.sqrt(1.0 / n) * ((1 - g) * ND.inv_cdf(1 - 1 / 658) + g * ND.inv_cdf(1 - 1 / (658 * math.e)))
    d = ND.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(max(1e-9, 1 + 0.5 * sr * sr)))
    if d >= 0.95:
        dsr_pass += 1

with open(os.path.join(DOCS, "trade_log.csv"), "r", encoding="utf-8", newline="") as fh:
    trades = list(csv.DictReader(fh))
nets = [fnum(t.get("net_pct")) for t in trades]
nets = [x for x in nets if x is not None]
sig = set()
dup = 0
for t in trades:
    k = (t.get("row_id"), t.get("symbol"), t.get("entry_utc"), t.get("exit_utc"),
         t.get("side"), t.get("entry_px"), t.get("exit_px"), t.get("net_pct"))
    if k in sig:
        dup += 1
    else:
        sig.add(k)

metrics = {
    "rows": len(trades),
    "duplicate_share": round(100.0 * dup / max(1, len(trades)), 4),
    "null_exit_price_share": round(100.0 * sum(1 for t in trades if not (t.get("exit_px") or "").strip()) / max(1, len(trades)), 4),
    "date_only_share": round(100.0 * sum(1 for t in trades if (t.get("stamp_kind") or "") == "date_only") / max(1, len(trades)), 4),
    "active_rows": len(active),
    "active_without_code": sum(1 for r in active if not (r.get("code_path") or "").strip()),
    "unparsed_falsifiers": sum(1 for r in rows if str(r.get("falsifier_state") or "").startswith("unparsed")),
    "dsr_pass_at_658": dsr_pass,
    "unreconciled_price_share": round(100.0 * (audit.get("price_unreconciled") or 0) / max(1, audit.get("price_checked") or 1), 4),
    "cost_classes_clearing": (ev.get("cost_realism") or {}).get("classes_clearing_hurdle", 0),
    "registry_entries": len(reg.get("entries") or []),
}

LOWER_IS_BETTER = {
    "duplicate_share", "null_exit_price_share", "date_only_share",
    "active_without_code", "unparsed_falsifiers", "unreconciled_price_share",
}
HIGHER_IS_BETTER = {"dsr_pass_at_658", "cost_classes_clearing", "registry_entries"}

baseline = load("quality_baseline.json")
if not baseline or "--update" in sys.argv:
    payload = {"recorded_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "tolerance": TOL, "metrics": metrics}
    with open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=1)
    print("baseline recorded:", json.dumps(metrics))
else:
    base = baseline.get("metrics") or {}
    for k, v in metrics.items():
        b = base.get(k)
        if b is None or k == "rows":
            continue
        if k in LOWER_IS_BETTER:
            limit = b * (1 + TOL) + 1e-9
            if v > limit:
                failures.append(f"{k} regressed: {v} > {limit:.4f} (baseline {b})")
        elif k in HIGHER_IS_BETTER:
            floor = b * (1 - TOL)
            if v < floor:
                failures.append(f"{k} regressed: {v} < {floor:.4f} (baseline {b})")
    print("gate metrics:", json.dumps(metrics))

# ---------- 3. falsifier kill-switch integrity (hard) ----------
# A row at n>=100 whose written falsifier the board cannot evaluate has no kill
# switch: nothing but an owner edit can ever eliminate it. docs/unparsed_falsifiers_allow.json
# names the rows currently known to be in that state (owner action outstanding).
# Any OTHER n>=100 row in that state fails the build, so a stale-generator regen
# cannot silently re-blank the kill switches (observed 2026-12-06: a regen from a
# pre-falsifier-parser checkout reverted 8 parser-driven eliminations).
ALLOWLIST = os.path.join(DOCS, "unparsed_falsifiers_allow.json")


def _row_n(r):
    ev = r.get("evidence") or {}
    for key in ("n", "n_closed_trades", "closed_n"):
        v = fnum(ev.get(key))
        if v is not None:
            return v
    return None


_unparsed_big = {}
for _r in rows:
    if str(_r.get("falsifier_state") or "").startswith("unparsed"):
        _n = _row_n(_r)
        if _n is not None and _n >= 100:
            _unparsed_big[_r.get("id")] = _n
metrics["unparsed_falsifiers_n100"] = len(_unparsed_big)

# An EMPTY allowlist is the goal state, not an error: it means no n>=100 row has
# an unevaluable kill switch. The previous form failed on an empty list, so the
# gate could only ever pass while some hole existed - a guard that cannot reach
# its own best state. A missing FILE is likewise fine when there is nothing to
# declare; both cases still fail below if any row is actually unevaluable.
allow = {}
try:
    with open(ALLOWLIST, "r", encoding="utf-8") as fh:
        _allow_doc = json.load(fh) or {}
    allow = {e.get("id"): (e.get("reason") or "") for e in (_allow_doc.get("allow") or []) if e.get("id")}
except FileNotFoundError:
    allow = {}
except (OSError, ValueError) as exc:
    failures.append("falsifier kill-switch: docs/unparsed_falsifiers_allow.json unreadable (%s)"
                    % type(exc).__name__)
if allow is not None:
    _unexpected = sorted(i for i in _unparsed_big if i not in allow)
    if _unexpected:
        failures.append("falsifier kill-switch: n>=100 row(s) with an unevaluable falsifier: "
                        + ", ".join("%s (n=%d)" % (i, int(_unparsed_big[i])) for i in _unexpected))
    _stale = sorted(i for i in allow if i not in _unparsed_big)
    if _stale:
        print("falsifier allowlist note: entries no longer in the n>=100 unparsed set "
              "(remove them when verified): " + ", ".join(_stale))
    print("falsifier kill-switch: n>=100 unevaluable = %d, allowlisted = %d"
          % (len(_unparsed_big), len(_unparsed_big) - len(_unexpected)))

# ---------- 4. elimination provenance consistency (hard) ----------
# An ELIMINATED row's falsifier cell must name what killed it. The generator used
# to write the plain evaluation there even when the out-of-sample split or a
# withdrawn submission did the eliminating, so 16 rows read "evaluated - PF 2.69
# >= 0.80" or "evaluated - not triggered" beside an ELIMINATED chip - a cell that
# claims the row survived the test that killed it. 'unparsed' passes here on
# purpose: an unevaluable kill switch is a different defect, hard-failed at n>=100
# by section 3 and visibly labelled below that.
_elim_bad = {}
for _r in rows:
    if str(_r.get("status")) != "ELIMINATED":
        continue
    _st = str(_r.get("falsifier_state") or "")
    if not (_st.startswith("TRIGGERED") or _st.startswith("evaluated - eliminated via")
            or _st.startswith("unparsed")):
        _elim_bad[_r.get("id")] = _st or "(blank)"
metrics["eliminated_without_cause"] = len(_elim_bad)
if _elim_bad:
    _shown = sorted(_elim_bad.items())[:8]
    failures.append("elimination provenance: ELIMINATED row(s) whose falsifier cell does not "
                    "name the elimination cause: "
                    + ", ".join("%s (%s)" % (i, s[:60]) for i, s in _shown)
                    + (" ..." if len(_elim_bad) > len(_shown) else ""))
else:
    print("elimination provenance: %d ELIMINATED row(s), all name a cause"
          % sum(1 for _r in rows if str(_r.get("status")) == "ELIMINATED"))

# ---------- 5. declared window vs ledger span (hard) ----------
# evidence.window is a submission CLAIM ("2017-11 to 2026-12"); the ledger's first
# entry and last exit are the span the evidence actually covers. The generator now
# publishes the ledger span and moves a contradicting claim to declared_window.
# A shipped row that still repeats a contradicting claim has no declared_window
# marker - it was built by a pre-reconcile generator, so fail here rather than let
# a stale regen re-publish the mismatch (observed 2026-12-06: 15 rows claimed a
# window up to 1,400 days away from their own ledger).
_WIN_RE = re.compile(r"(\d{4})-(\d{2})(?:-(\d{2}))?")


def _window_span(w):
    ds = _WIN_RE.findall(str(w or ""))
    if len(ds) < 2:
        return None

    def _mk(x):
        try:
            return _dt.date(int(x[0]), int(x[1]), int(x[2] or 1))
        except ValueError:
            return None

    a, b = _mk(ds[0]), _mk(ds[-1])
    return (a, b) if a and b else None


def _entry_key(t):
    for k in ("entry_ts", "entry_date", "entry_utc"):
        if t.get(k):
            return str(t[k])[:10]
    return None


def _exit_key(t):
    for k in ("exit_ts", "exit_date", "exit_utc"):
        if t.get(k):
            return str(t[k])[:10]
    return None


_win_bad = {}
_win_checked = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    if _ev.get("declared_window"):
        continue
    _sp = _window_span(_ev.get("window"))
    if _sp is None:
        continue
    _tr = [t for t in (_ev.get("trades") or []) if isinstance(t.get("net_pct"), (int, float))]
    _ent = [_entry_key(t) for t in _tr if _entry_key(t)]
    _ext = [_exit_key(t) for t in _tr if _exit_key(t)]
    if not _ent:
        continue
    try:
        _a = _dt.date.fromisoformat(min(_ent))
        _b = _dt.date.fromisoformat(max(_ext) if _ext else max(_ent))
    except ValueError:
        continue
    _win_checked += 1
    _gap = max(abs((_sp[0] - _a).days), abs((_sp[1] - _b).days))
    if _gap > 31:
        _win_bad[_r.get("id")] = _gap
metrics["window_claim_mismatch"] = len(_win_bad)
if _win_bad:
    _shown = sorted(_win_bad.items(), key=lambda x: -x[1])[:8]
    failures.append("window claim: row(s) whose dated evidence.window contradicts the ledger span "
                    "by more than 31 days and was not reconciled: "
                    + ", ".join("%s (%dd)" % (i, g) for i, g in _shown)
                    + (" ..." if len(_win_bad) > len(_shown) else ""))
else:
    print("window claim vs ledger span: %d dated window(s) checked, all consistent" % _win_checked)

# ---------- 6. duplicate fills inside one row's ledger (hard) ----------
# A ledger that lists the same closed fill twice inflates that row's n, mean and
# PF; the entry-date-clustered t cannot catch it because every copy sits in one
# cluster (ET-06 published mean +1.00% / n 405 on a ledger whose distinct fills
# are mean -0.15% / n 292). The generator now drops exact repeats before any
# statistic reads the list and records evidence.duplicate_fills_removed; a row
# that still carries an exact duplicate was built by a pre-dedupe generator, so
# fail here instead of letting the ratchet's duplicate_share tolerance absorb it.
_fill_dup = {}
_fill_rows = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    _tr = [t for t in (_ev.get("trades") or []) if isinstance(t, dict)]
    if not _tr:
        continue
    _fill_rows += 1
    _seen = set()
    _dups = 0
    for _t in _tr:
        _k = (str(_t.get("symbol") or _t.get("ticker") or ""),
              str(_t.get("side") or ""),
              str(_t.get("entry_ts") or _t.get("entry_date") or _t.get("entry_utc") or ""),
              str(_t.get("exit_ts") or _t.get("exit_date") or _t.get("exit_utc") or ""),
              repr(_t.get("entry_px")), repr(_t.get("exit_px")), repr(_t.get("net_pct")))
        if _k in _seen:
            _dups += 1
        else:
            _seen.add(_k)
    if _dups:
        _fill_dup[_r.get("id")] = _dups
metrics["duplicate_fills"] = len(_fill_dup)
if _fill_dup:
    _shown = sorted(_fill_dup.items(), key=lambda x: -x[1])[:8]
    failures.append("duplicate fills: row(s) whose embedded ledger repeats a byte-identical "
                    "closed trade (n/mean/PF inflated; drop the repeats in the generator): "
                    + ", ".join("%s (%d)" % (i, c) for i, c in _shown)
                    + (" ..." if len(_fill_dup) > len(_shown) else ""))
else:
    print("duplicate fills: %d embedded ledger(s) checked, 0 exact duplicate fills" % _fill_rows)

# ---------- 7. side vs price-move sign reconciliation (hard) ----------
# A directional row's own fill prices and its own return must agree in sign:
# holding LONG through a -6% move cannot produce a positive gross_pct, and
# leverage cannot flip a sign. A row whose stamped side contradicts the gross
# sign on a material share of its trades is mislabelled. Observed 2026-12-05:
# HERMES-CRYPTO-VOLTREND20 stamped all 4,412 trades LONG while its engine
# shorted on down-trends (1,973 shorts; 43.7% of material moves contradicted).
# CORRECTED 2026-12-07: the shipped ledger carries 2,439 LONG / 1,973 SHORT for that
# strategy and the side-sign audit reads 1.3% contradictions. The 44.2% "all LONG"
# figure was published from a stale untracked canonical ledger; only this gate's own
# fill-price check is authoritative for the current ledger.
# Exempt surfaces whose price columns are not one instrument's price: pair /
# spread symbols (ratio legs) and rows that declare leverage_note or
# instrument_type in {spread, synthetic, pair}.
SIDE_CONTRA_SHARE = 0.20   # a correct row sits at ~0; slack for costs/timing
SIDE_CONTRA_MIN = 10       # never judge a row on a handful of trades
SIDE_MOVE_MIN_PCT = 2.0    # ignore moves too small to determine a sign
_side_bad = {}
_side_checked = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    if _r.get("leverage_note") or _ev.get("leverage_note"):
        continue
    if str(_r.get("instrument_type") or "").lower() in ("spread", "synthetic", "pair"):
        continue
    _chk = _contra = 0
    for _t in (_ev.get("trades") or []):
        if not isinstance(_t, dict):
            continue
        _sym = str(_t.get("symbol") or _t.get("ticker") or "")
        if "/" in _sym:
            continue
        _e, _x, _g = fnum(_t.get("entry_px")), fnum(_t.get("exit_px")), fnum(_t.get("gross_pct"))
        if not (_e and _x and _e > 0 and _x > 0) or _g is None:
            continue
        _pm = (_x / _e - 1.0) * 100.0
        if abs(_pm) < SIDE_MOVE_MIN_PCT:
            continue
        _sd = str(_t.get("side") or "").strip().upper()
        if _sd not in ("LONG", "BUY", "SHORT", "SELL"):
            continue
        _chk += 1
        _long_ok = (_g > 0) == (_pm > 0)
        if _sd in ("LONG", "BUY"):
            _contra += 0 if _long_ok else 1
        else:
            _contra += 0 if not _long_ok else 1
    if _chk:
        _side_checked += 1
        if _chk >= SIDE_CONTRA_MIN and _contra > _chk * SIDE_CONTRA_SHARE:
            _side_bad[_r.get("id")] = (_contra, _chk)
metrics["side_sign_contradictions"] = len(_side_bad)
if _side_bad:
    _shown = sorted(_side_bad.items(), key=lambda kv: -kv[1][0] / kv[1][1])[:6]
    failures.append("side/price sign contradiction: row(s) whose stamped side disagrees with the "
                    "sign of the price move behind the reported return (side label or fill prices wrong): "
                    + ", ".join("%s (%d/%d trades, %.0f%%)" % (i, c, n, 100.0 * c / n) for i, (c, n) in _shown)
                    + (" ..." if len(_side_bad) > len(_shown) else ""))
else:
    print("side sign: %d row(s) checked, 0 side/price sign contradictions" % _side_checked)


# ---------- 8. published win rate vs its own ledger (hard) ----------
# A win rate is the easiest headline to state without evidence: it can be computed
# on GROSS returns, over a different sample, or left over from a pre-dedupe ledger.
# Observed 2026-12-07: 3 of the 5 rows that shipped one contradicted their own
# trades by up to 7.1 pp, and R6_crypto_rp_mom_top3 published exactly its GROSS
# rate (55.42%) on a row whose every other statistic is net. The generator now
# derives winrate_pct from the deduped net ledger, so the invariant this gate
# enforces is simple: any published winrate_pct must equal the ledger's.
# Absence is not a failure (a row with no ledger cannot state a rate) - coverage
# is printed so the gap stays visible.
WR_TOL_PP = 0.5
_wr_bad = {}
_wr_checked = 0
_wr_missing = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    _nets = [fnum(t.get("net_pct")) for t in (_ev.get("trades") or []) if isinstance(t, dict)]
    _nets = [x for x in _nets if x is not None]
    if len(_nets) < 5:
        continue
    _published = fnum(_ev.get("winrate_pct"))
    if _published is None:
        _wr_missing += 1
        continue
    _wr_checked += 1
    _ledger = 100.0 * sum(1 for x in _nets if x > 0) / len(_nets)
    if abs(_ledger - _published) > WR_TOL_PP:
        _wr_bad[_r.get("id")] = (round(_published, 2), round(_ledger, 2))
metrics["winrate_claim_mismatch"] = len(_wr_bad)
metrics["winrate_published_rows"] = _wr_checked
if _wr_bad:
    _shown = sorted(_wr_bad.items(), key=lambda kv: -abs(kv[1][0] - kv[1][1]))[:6]
    failures.append("win rate contradicts the row's own ledger (published vs net ledger): "
                    + ", ".join("%s (%.2f%% vs %.2f%%)" % (i, a, b) for i, (a, b) in _shown)
                    + (" ..." if len(_wr_bad) > len(_shown) else ""))
else:
    print("win rate: %d published rate(s) match their ledger; %d row(s) with a ledger publish none"
          % (_wr_checked, _wr_missing))


# ---------- 9. holdout provenance: one authoritative OOS block per row (hard) ----------
# Two holdout blocks can coexist: the generator's gated chronological split
# (row["oos"]) and a submission-authored evidence.oos_* block computed over a
# different cut. Observed 2026-12-07: 21 rows published both and every one of them
# disagreed (n off by up to 2x, mean off by up to 3.9 pp) with no label anywhere,
# while the falsifier only ever read the gated block. A reader or a reviewer
# therefore could not tell which holdout "OOS" meant. The generator now stamps
# source/gated on the gated block and marks superseded submission blocks; this gate
# refuses an unlabelled duplicate.
_OOS_KEYS = ("oos_n", "oos_mean_net_pct", "oos_t")  # numbers only; a declared split date is not a competing holdout
_oos_bad = {}
_oos_checked = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    _has_sub = any(_ev.get(k) is not None for k in _OOS_KEYS)
    _g = _r.get("oos") if isinstance(_r.get("oos"), dict) else None
    if _g is not None:
        _oos_checked += 1
        if _g.get("gated") is not True or not _g.get("source"):
            _oos_bad[_r.get("id")] = "gated block lacks source/gated provenance"
        elif _has_sub and _g.get("supersedes_submitted") is not True:
            _oos_bad[_r.get("id")] = "submitted evidence.oos_* block is not marked superseded"
    elif _has_sub:
        # A submitted block with no gated split is allowed ONLY when labelled as
        # ungated, otherwise the page renders a holdout that no falsifier can use.
        if _ev.get("oos_gated") is not False:
            _oos_bad[_r.get("id")] = "submitted holdout is not labelled ungated"
metrics["oos_provenance_unlabelled"] = len(_oos_bad)
if _oos_bad:
    _shown = sorted(_oos_bad.items())[:8]
    failures.append("holdout provenance: row(s) with an unlabelled or duplicated OOS block: "
                    + ", ".join("%s (%s)" % (i, s) for i, s in _shown)
                    + (" ..." if len(_oos_bad) > len(_shown) else ""))
else:
    print("holdout provenance: %d gated holdout(s) labelled; 0 unlabelled duplicates"
          % _oos_checked)


# ---------- 10. per-class capital evidence (hard) ----------
# The class strip is the number a reader allocates across, and until 2026-12-07 it
# published only n / mean / pooled t: no profit factor and no drawdown, so a class
# whose mean came from three winners looked identical to one with a broad edge.
# The generator now publishes pooled_pf and one equal-weight daily capital book per
# class (capital_max_dd_pct, capital_avg_open_legs). It also deduplicates fills that
# several rows ship identically before pooling (measured: 7,459 extra copies across
# 6,839 fill identities, concentrated in CRYPTO 2,546 / FOREX 1,575 / FUTURES 1,473),
# so ledger_n may be below closed_n and duplicate_fills_removed records the gap.
_cp_bad = {}
_cp_checked = 0
for _cls, _d in (hub.get("class_performance") or {}).items():
    if not isinstance(_d, dict):
        _cp_bad[_cls] = "not a dict"
        continue
    _closed = fnum(_d.get("closed_n")) or 0
    if _closed <= 0:
        continue
    _cp_checked += 1
    _pf = fnum(_d.get("pooled_pf"))
    _dd = fnum(_d.get("capital_max_dd_pct"))
    _ln = fnum(_d.get("ledger_n"))
    _lm = fnum(_d.get("ledger_mean_net_pct"))
    _al = fnum(_d.get("capital_avg_open_legs"))
    _xl = fnum(_d.get("capital_max_open_legs"))
    _nav = fnum(_d.get("capital_nav_multiple"))
    _why = None
    if _pf is None or _pf <= 0:
        _why = "no pooled profit factor"
    elif _dd is None or _dd < 0 or _dd > 100:
        _why = "capital drawdown missing or outside 0-100 pct"
    elif _ln is None or _ln <= 0 or _ln > _closed:
        _why = "deduplicated ledger count missing or above the declared count"
    elif _lm is None:
        _why = "deduplicated ledger mean missing"
    elif _al is None or _al < 1 or _xl is None or _xl < _al:
        _why = "open-leg counts missing or inconsistent"
    elif _nav is None or _nav <= 0:
        _why = "capital NAV multiple missing"
    elif _lm > 0 and _pf <= 1.0:
        _why = "positive ledger mean with a profit factor at or below 1"
    elif _lm < 0 and _pf > 1.0:
        _why = "negative ledger mean with a profit factor above 1"
    elif not str(_d.get("capital_method") or "").strip():
        _why = "capital book published without its method label"
    elif (fnum(_d.get("duplicate_fills_removed")) or 0) > 0 and _ln >= _closed:
        _why = "duplicate fills reported but ledger_n not reduced"
    if _why:
        _cp_bad[_cls] = _why
metrics["class_capital_incomplete"] = len(_cp_bad)
if _cp_bad:
    _shown = sorted(_cp_bad.items())[:8]
    failures.append("class capital evidence: class(es) whose published block is missing or "
                    "internally inconsistent: "
                    + ", ".join("%s (%s)" % (c, w) for c, w in _shown)
                    + (" ..." if len(_cp_bad) > len(_shown) else ""))
else:
    print("class capital: %d class(es) publish profit factor, deduplicated ledger and a "
          "capital-scaled drawdown that agree" % _cp_checked)


# A cost-basis restatement moves the recomputed ledger away from the submission's
# published headline by construction: net_pct = gross_pct - declared_cost/100 at a
# cost the engine did not charge. That delta has a named cause and a before/after
# record on evidence.cost_basis, so it is accounted for here instead of being
# reported as an unexplained disagreement. Everything else still fails.
def _cost_basis_delta(ev):
    """before/after of the row's own declared-cost restatement, or None.

    The block records what the ledger said at the cost the engine charged
    (``before``) and at the declared cost (``after``). Undoing the restatement is
    therefore just reading ``before``: that is the number the submission's
    headline is comparable to.
    """
    cb = ev.get("cost_basis") if isinstance(ev.get("cost_basis"), dict) else None
    if not cb:
        return None
    out = {}
    for side in ("before", "after"):
        blk = cb.get(side) or {}
        if not isinstance(blk, dict):
            return None
        out[side + "_mean"] = fnum(blk.get("mean_pct"))
        out[side + "_pf"] = fnum(blk.get("pf"))
        out[side + "_winrate"] = fnum(blk.get("winrate_pct"))
    if out["before_mean"] is None or out["after_mean"] is None:
        return None
    out["mean"] = out["after_mean"] - out["before_mean"]
    return out


# ---------- 11. headline claim vs recomputed ledger (hard) ----------
# The hub publishes its own recompute (n / mean / PF from the deduplicated per-trade
# ledger) and keeps the submission's published numbers as evidence.headline. When the
# two disagree materially the reader must be told: measured 2026-12-07, 9 rows differed
# by more than 0.25 pp/trade on the mean and 20 by more than 0.10 on PF, and the page
# showed only the recompute with no sign that a different number had been published
# elsewhere. The generator now stamps row["headline_mismatch"] beyond the tolerance and
# renders a HEADLINE OFF chip plus a tooltip naming both numbers. This gate refuses a
# hub that carries a material disagreement without the flag, a flag that is spurious,
# or a rendered page with fewer chips than flagged rows (a silent drop).
HM_MEAN_TOL = 0.25   # percentage points per trade - same constant as tools/strategy_hub.py
HM_PF_TOL = 0.10     # profit-factor units
HM_SLACK = 0.01      # hysteresis: the gate never fights the generator over a boundary
_hm_bad = {}
_hm_flagged = 0
_hm_checked = 0
_hm_explained = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    _hl = _ev.get("headline") if isinstance(_ev.get("headline"), dict) else None
    _nets = [fnum(t.get("net_pct")) for t in (_ev.get("trades") or []) if isinstance(t, dict)]
    _nets = [x for x in _nets if x is not None]
    if not _hl or len(_nets) < 5:
        continue
    _claim_m = fnum(_hl.get("mean_net_pct"))
    if _claim_m is None:
        continue
    _hm_checked += 1
    _led_m = sum(_nets) / len(_nets)
    _w = sum(x for x in _nets if x > 0)
    _l = abs(sum(x for x in _nets if x <= 0))
    _led_pf = (_w / _l) if _l else None
    _claim_pf = fnum(_hl.get("pf"))
    _dm = _led_m - _claim_m
    _dp = ((_led_pf - _claim_pf)
           if (_led_pf is not None and _claim_pf is not None) else None)
    _flag = _r.get("headline_mismatch")
    _material = (abs(_dm) > HM_MEAN_TOL + HM_SLACK
                 or (_dp is not None and abs(_dp) > HM_PF_TOL + HM_SLACK))
    _inside = (abs(_dm) < HM_MEAN_TOL - HM_SLACK
               and (_dp is None or abs(_dp) < HM_PF_TOL - HM_SLACK))
    # Is the gap the declared-cost restatement? Undo the disclosed shift and ask
    # whether the two numbers would still disagree materially. If they would not,
    # the restatement is the whole cause and it is disclosed on the row
    # (cost_basis.before -> after) - not an unexplained headline claim.
    _cb = _cost_basis_delta(_ev)
    _material_after_shift = None
    if _cb is not None:
        _dm_ex = (_cb["before_mean"] if _cb["before_mean"] is not None else _led_m) - _claim_m
        _dp_ex = ((_cb["before_pf"] - _claim_pf)
                  if (_cb["before_pf"] is not None and _claim_pf is not None) else None)
        _material_after_shift = (abs(_dm_ex) > HM_MEAN_TOL + HM_SLACK
                                 or (_dp_ex is not None and abs(_dp_ex) > HM_PF_TOL + HM_SLACK))
    if _inside:
        if isinstance(_flag, dict):
            if _cb is not None:
                # the numbers now agree; the flag predates the restatement
                _r.pop("headline_mismatch", None)
                _hm_explained += 1
            else:
                _hm_bad[_r.get("id")] = ("carries a HEADLINE OFF flag but is inside the "
                                         "tolerance")
    elif _cb is not None and not _material_after_shift:
        _hm_explained += 1
    elif _material:
        _hm_flagged += 1
        if not isinstance(_flag, dict):
            _hm_bad[_r.get("id")] = ("headline differs by %+.3f pp/trade (PF %s) with "
                                     "no headline_mismatch flag"
                                     % (_dm, ("%+.2f" % _dp) if _dp is not None else "n/a"))

metrics["headline_mismatch_rows"] = _hm_flagged
metrics["headline_mismatch_unflagged"] = len(_hm_bad)
metrics["headline_moved_by_cost_basis"] = _hm_explained

_hm_page = ""
try:
    with open(os.path.join(DOCS, "strategies.html"), encoding="utf-8") as _fh:
        _hm_page = _fh.read()
except OSError:
    pass
_hm_chips = _hm_page.count("HEADLINE OFF") - (1 if "A <b>HEADLINE OFF</b> chip" in _hm_page else 0)
if _hm_page and _hm_chips < _hm_flagged:
    _hm_bad["rendered page"] = ("%d HEADLINE OFF chip(s) for %d flagged row(s) - the "
                                "flag did not reach the page" % (max(0, _hm_chips), _hm_flagged))
if _hm_bad:
    _shown = sorted(_hm_bad.items())[:8]
    failures.append("headline claim vs ledger: "
                    + ", ".join("%s (%s)" % (i, w) for i, w in _shown)
                    + (" ..." if len(_hm_bad) > len(_shown) else ""))
else:
    print("headline claim: %d row(s) checked against their ledger; %d flagged and "
          "rendered; %d moved by a disclosed cost-basis restatement; 0 unflagged "
          "disagreements" % (_hm_checked, _hm_flagged, _hm_explained))


# ---------- 12. win-rate claim vs recomputed ledger, unit-normalised (hard) ----------
# Same claim/evidence rule as section 11, applied to the win rate, with the unit trap
# this field actually has: 28 rows shipped a 0-1 FRACTION into a field the hub reads as
# a percentage (0.71 meaning 71%). A raw comparison called 29 rows disagreements; after
# normalising the unit only ONE is real (E1-MIMO 64.5% published vs 71.6% ledger over
# 169 trades). The generator normalises first, then stamps row["winrate_mismatch"] and
# renders a WINRATE OFF chip. This gate refuses a hub with a material disagreement and
# no flag, a spurious flag, or a page carrying fewer chips than flagged rows.
WRM_TOL_PP = 5.0    # same constant as tools/strategy_hub.py HEADLINE_WINRATE_TOL_PP
WRM_SLACK = 0.01    # hysteresis: never fight the generator over a boundary
_wrm_bad = {}
_wrm_flagged = 0
_wrm_checked = 0
_wrm_explained = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    _claim = fnum(_ev.get("winrate_claim_pct"))
    _led = fnum(_ev.get("winrate_pct"))
    if _claim is None or _led is None:
        continue
    _nets = [fnum(t.get("net_pct")) for t in (_ev.get("trades") or []) if isinstance(t, dict)]
    _nets = [x for x in _nets if x is not None]
    if len(_nets) < 5:
        continue
    _wr_led = 100.0 * sum(1 for x in _nets if x > 0) / len(_nets)
    if abs(_wr_led - _led) > 0.5:
        # the published rate itself must match the ledger (section 8 covers the rest)
        continue
    _wrm_checked += 1
    _norm = (_claim * 100.0) if (_claim <= 1.0 and _wr_led >= 5.0) else _claim
    _delta = _wr_led - _norm
    _flag = _r.get("winrate_mismatch")
    _cbw = _cost_basis_delta(_ev)
    _cb_wr = None
    if _cbw and _cbw.get("before_winrate") is not None and _cbw.get("after_winrate") is not None:
        _cb_wr = _cbw["after_winrate"] - _cbw["before_winrate"]
    _inside_w = abs(_delta) < WRM_TOL_PP - WRM_SLACK
    if _inside_w:
        if isinstance(_flag, dict):
            if _cb_wr is not None:
                _r.pop("winrate_mismatch", None)
                _wrm_explained += 1
            else:
                _wrm_bad[_r.get("id")] = ("carries a WINRATE OFF flag but is inside the "
                                          "tolerance")
    elif _cb_wr is not None and abs(_delta - _cb_wr) <= 0.5:
        _wrm_explained += 1
    elif abs(_delta) > WRM_TOL_PP + WRM_SLACK:
        _wrm_flagged += 1
        if not isinstance(_flag, dict):
            _wrm_bad[_r.get("id")] = ("win rate differs by %+.2f pp after unit "
                                      "normalisation with no winrate_mismatch flag" % _delta)

metrics["winrate_mismatch_rows"] = _wrm_flagged
metrics["winrate_mismatch_unflagged"] = len(_wrm_bad)
metrics["winrate_moved_by_cost_basis"] = _wrm_explained

_wrm_page = ""
try:
    with open(os.path.join(DOCS, "strategies.html"), encoding="utf-8") as _fh:
        _wrm_page = _fh.read()
except OSError:
    pass
_wrm_chips = _wrm_page.count("WINRATE OFF") - (1 if "A <b>WINRATE OFF</b> chip" in _wrm_page else 0)
if _wrm_page and _wrm_chips < _wrm_flagged:
    _wrm_bad["rendered page"] = ("%d WINRATE OFF chip(s) for %d flagged row(s) - the "
                                 "flag did not reach the page" % (max(0, _wrm_chips), _wrm_flagged))
if _wrm_bad:
    _shown = sorted(_wrm_bad.items())[:8]
    failures.append("win-rate claim vs ledger: "
                    + ", ".join("%s (%s)" % (i, w) for i, w in _shown)
                    + (" ..." if len(_wrm_bad) > len(_shown) else ""))
else:
    print("win-rate claim: %d row(s) checked in normalised units; %d flagged and "
          "rendered; 0 unflagged disagreements" % (_wrm_checked, _wrm_flagged))


# ---------- 13. fill prices: every ledger states whether it can be re-priced (hard) ----------
# 2026-12-07: 42 rows shipped 8,878 fills with no entry_px/exit_px, so neither a reader nor
# this gate could re-price one fill, and the site-wide null-exit ratchet carried the gap
# silently. The generator now (a) renames a single-instrument price family ONLY when the
# price move reproduces the row's recorded return on >=90% of its fills and (b) publishes
# evidence.price_coverage plus a per-row reason where it cannot. This section proves that
# block is honest and that the page shows it.
PX_MIN_N = 5            # mirrors tools/strategy_hub.py FILLS_PX_MIN_N
_px_bad = {}
_px_checked = 0
_px_unpriced_rows = 0
_px_unpriced_trades = 0
_px_total_trades = 0
_px_priced_trades = 0
for _r in rows:
    _ev = _r.get("evidence") or {}
    _tr = [t for t in (_ev.get("trades") or []) if isinstance(t, dict)]
    if len(_tr) < PX_MIN_N:
        continue
    _px_checked += 1
    _cov = _ev.get("price_coverage")
    _npx = sum(1 for t in _tr
               if fnum(t.get("entry_px")) not in (None, 0)
               and fnum(t.get("exit_px")) not in (None, 0))
    _px_total_trades += len(_tr)
    _px_priced_trades += _npx
    _px_unpriced_trades += len(_tr) - _npx
    if _npx < len(_tr):
        _px_unpriced_rows += 1
    if not isinstance(_cov, dict):
        _px_bad[_r.get("id")] = ("%d fill(s) but no evidence.price_coverage block - the row "
                                 "does not say whether it can be re-priced" % len(_tr))
        continue
    if _cov.get("n") != len(_tr):
        _px_bad[_r.get("id")] = ("price_coverage.n=%s but the ledger holds %d trade(s)"
                                 % (_cov.get("n"), len(_tr)))
    elif _cov.get("n_priced") != _npx:
        _px_bad[_r.get("id")] = ("price_coverage.n_priced=%s but the embedded ledger re-prices "
                                 "%d of %d fill(s)" % (_cov.get("n_priced"), _npx, len(_tr)))
    elif _npx < len(_tr) and not str(_cov.get("note") or "").strip():
        _px_bad[_r.get("id")] = ("%d of %d fill(s) cannot be re-priced and no note says why"
                                 % (len(_tr) - _npx, len(_tr)))
    elif _npx and _r.get("fills_unpriced"):
        # The flag is a dict (n / n_unpriced / note) and drives TWO chips: FILLS UNPRICED
        # when nothing can be re-priced, FILLS PARTIAL when only some fills cannot. The
        # old branch treated any flag over a partly-priced row as a lie, which was true
        # only while a partial row had zero priced fills; after a fill-model change a
        # partial row legitimately carries prices AND the flag. Judge the flag on its own
        # count instead of on its presence - a flag that understates the unpriced fills,
        # or claims all of them while prices exist, is still refused.
        _flagd = _r.get("fills_unpriced")
        _flagd = _flagd if isinstance(_flagd, dict) else {}
        _flag_unp = _flagd.get("n_unpriced")
        _ledger_unp = len(_tr) - _npx
        if not isinstance(_flag_unp, int):
            _px_bad[_r.get("id")] = ("carries a fills_unpriced flag with no n_unpriced "
                                     "count; the page cannot say how many fills are unpriced")
        elif _flag_unp != _ledger_unp:
            _px_bad[_r.get("id")] = ("fills_unpriced.n_unpriced=%d but the ledger leaves "
                                     "%d of %d fill(s) un-priced"
                                     % (_flag_unp, _ledger_unp, len(_tr)))
metrics["fills_unpriced_rows"] = _px_unpriced_rows
metrics["fills_unpriced_trades"] = _px_unpriced_trades
metrics["fills_priced_share_pct"] = (round(100.0 * _px_priced_trades / _px_total_trades, 2)
                                     if _px_total_trades else None)

_px_page = ""
try:
    with open(os.path.join(DOCS, "strategies.html"), encoding="utf-8") as _fh:
        _px_page = _fh.read()
except OSError:
    pass
_px_chips = 0
if _px_page:
    _px_chips = (_px_page.count("FILLS UNPRICED") + _px_page.count("FILLS PARTIAL"))
    if "A <b>FILLS UNPRICED</b>" in _px_page:
        _px_chips -= 2   # the prose definition names both chips
if _px_page and _px_chips < _px_unpriced_rows:
    _px_bad["rendered page"] = ("%d fill-price chip(s) for %d flagged row(s) - the flag did "
                                "not reach the page" % (max(0, _px_chips), _px_unpriced_rows))
if _px_bad:
    _shown = sorted(_px_bad.items())[:8]
    failures.append("fill-price coverage: " + ", ".join("%s (%s)" % (i, w) for i, w in _shown)
                    + (" ..." if len(_px_bad) > len(_shown) else ""))
else:
    print("fill prices: %d row(s) checked; %d row(s) / %d of %d fill(s) labelled unpriced; "
          "%.2f%% of fills re-priced"
          % (_px_checked, _px_unpriced_rows, _px_unpriced_trades, _px_total_trades,
             metrics["fills_priced_share_pct"] or 0.0))


# ---------- 14. bracket accounting: a stop-only exit is not an ambiguity (hard) ----------
# 2026-12-07: the page's audit flagged 29 rows for "STOP/TARGET exits with no tie_break"
# while 3,583 of those 3,601 exits were stop-only with no target barrier anywhere in the
# row - a design with one barrier has nothing to order, so the tie-break could not
# manufacture a win there. The real defects are different: 18 label-only TARGET exits and
# 3,583 stop exits with no level on the record, i.e. exits that cannot be re-derived at
# all. The generator now publishes evidence.bracket_coverage with five measured states
# per row and renders the two defects separately. This section recomputes the states from
# the shipped ledger and refuses a hub whose block disagrees with its own trades, a row
# that carries a bracket exit with no block, or a page still carrying the old heading.
_BR_STATES = ("reproducible", "ambiguous_no_tie_break", "stop_level_only",
              "stop_only_unlevelled", "label_only")


def _gate_bracket_state(t, has_tp):
    er = str(t.get("exit_reason") or "").upper()
    if er not in ("STOP", "TARGET"):
        return None
    sl = t.get("sl") if t.get("sl") is not None else t.get("sl_px")
    tp = t.get("tp") if t.get("tp") is not None else t.get("tp_px")
    tb = str(t.get("tie_break") or "")
    if tp is not None and sl is not None:
        return "reproducible" if tb else "ambiguous_no_tie_break"
    if tb == "stop_only" and sl is not None:
        return "reproducible"
    if sl is not None and tp is None and not has_tp:
        return "stop_level_only"
    if sl is None and tp is None:
        if er == "STOP" and not has_tp:
            return "stop_only_unlevelled"
        return "label_only"
    return "label_only" if tp is not None else "stop_only_unlevelled"


_br_bad = {}
_br_rows = 0
_br_exits = 0
_br_unlevelled_rows = 0
_br_agg = {k: 0 for k in _BR_STATES}
for _r in rows:
    _ev = _r.get("evidence") or {}
    _tr = [t for t in (_ev.get("trades") or []) if isinstance(t, dict)]
    _has_tp = any((t.get("tp") if t.get("tp") is not None else t.get("tp_px")) is not None
                  for t in _tr)
    _cnt = {}
    for _t in _tr:
        _st = _gate_bracket_state(_t, _has_tp)
        if _st:
            _cnt[_st] = _cnt.get(_st, 0) + 1
    if not _cnt:
        if _r.get("bracket_coverage"):
            _br_bad[_r.get("id")] = "carries a bracket_coverage block but no STOP/TARGET exit"
        continue
    _br_rows += 1
    _nb = sum(_cnt.values())
    _br_exits += _nb
    for k, v in _cnt.items():
        _br_agg[k] += v
    if _cnt.get("stop_only_unlevelled") or _cnt.get("label_only"):
        _br_unlevelled_rows += 1
    _blk = _r.get("bracket_coverage")
    if not isinstance(_blk, dict):
        _br_bad[_r.get("id")] = ("%d bracket exit(s) but no evidence.bracket_coverage block"
                                 % _nb)
        continue
    if _blk.get("n_bracket") != _nb:
        _br_bad[_r.get("id")] = ("bracket_coverage.n_bracket=%s but the ledger holds %d "
                                 "STOP/TARGET exit(s)" % (_blk.get("n_bracket"), _nb))
    elif (_blk.get("states") or {}) != _cnt:
        _br_bad[_r.get("id")] = ("bracket states %s disagree with the ledger's %s"
                                 % (_blk.get("states"), _cnt))
    elif bool(_blk.get("row_has_target")) != bool(_has_tp):
        _br_bad[_r.get("id")] = ("row_has_target=%s but the ledger %s a target level"
                                 % (_blk.get("row_has_target"),
                                    "carries" if _has_tp else "carries no"))
metrics["bracket_rows"] = _br_rows
metrics["bracket_exits"] = _br_exits
metrics["bracket_unlevelled_rows"] = _br_unlevelled_rows
for _k in _BR_STATES:
    metrics["bracket_" + _k] = _br_agg[_k]

_br_page = ""
try:
    with open(os.path.join(DOCS, "strategies.html"), encoding="utf-8") as _fh:
        _br_page = _fh.read()
except OSError:
    pass
if _br_page:
    if "Bracket exits with BOTH a stop and a target level" not in _br_page:
        _br_bad["rendered page"] = ("page does not report the ambiguous two-sided state "
                                    "separately from stop-only exits")
    if "STOP/TARGET exits with no tie_break declared" in _br_page:
        _br_bad["rendered page"] = ("page still carries the old heading that counts every "
                                    "unevidenced STOP as a missing tie_break")
    _br_chips = _br_page.count("BRACKET UNLEVELLED")
    if "A <b>BRACKET UNLEVELLED</b>" in _br_page:
        _br_chips -= 1
    if _br_chips < _br_unlevelled_rows:
        _br_bad["rendered page"] = ("%d BRACKET UNLEVELLED chip(s) for %d row(s) with "
                                    "unlevelled/re-labelled exits" % (_br_chips, _br_unlevelled_rows))
if _br_bad:
    _shown = sorted(_br_bad.items())[:8]
    failures.append("bracket accounting: " + ", ".join("%s (%s)" % (i, w) for i, w in _shown)
                    + (" ..." if len(_br_bad) > len(_shown) else ""))
else:
    print("bracket accounting: %d row(s) / %d exit(s) checked; %d re-derivable, %d two-sided "
          "without a policy, %d stop-level-only, %d stop-only unlevelled, %d label-only; "
          "%d row(s) carry an unlevelled/label-only exit"
          % (_br_rows, _br_exits, _br_agg["reproducible"], _br_agg["ambiguous_no_tie_break"],
             _br_agg["stop_level_only"], _br_agg["stop_only_unlevelled"],
             _br_agg["label_only"], _br_unlevelled_rows))


# ---------- 15. cross-row ledger twins must be disclosed (hard) ----------
# A row whose ledger is the same fills as another row is not independent evidence.
# The hub must say so on the row (ledger_twin) and on the page (audit sections +
# chips). Identical ledgers, containment and plain overlap are different findings;
# a blank symbol cannot pair two rows and is counted instead of paired.
_LT_MIN, _LT_SHARE, _LT_NEAR = 10, 0.60, 0.99


def _lt_triple(t):
    sym = str(t.get("symbol") or t.get("ticker") or "").strip()
    if not sym:
        return None
    e = t.get("entry_ts") or t.get("entry_date") or t.get("entry_utc")
    x = t.get("exit_ts") or t.get("exit_date") or t.get("exit_utc")
    if not e or not x:
        return None
    return (sym, str(e), str(x))


_lt_sets, _lt_cls = {}, {}
_lt_nosym = 0
for _r in rows:
    _tr = (_r.get("evidence") or {}).get("trades") or []
    if not _tr:
        continue
    _st, _drop = set(), False
    for _t in _tr:
        _k = _lt_triple(_t)
        if _k is None:
            _drop = True
            continue
        _st.add(_k)
    if _drop:
        _lt_nosym += 1
    if _st:
        _lt_sets[_r.get("id")] = _st
        _lt_cls[_r.get("id")] = _r.get("asset_class")
_lt_pairs = []
_lt_ids = sorted(_lt_sets)
for _i in range(len(_lt_ids)):
    _a = _lt_ids[_i]
    _A = _lt_sets[_a]
    if len(_A) < _LT_MIN:
        continue
    for _j in range(_i + 1, len(_lt_ids)):
        _b = _lt_ids[_j]
        _B = _lt_sets[_b]
        _inter = len(_A & _B)
        if _inter < _LT_MIN or _inter < _LT_SHARE * min(len(_A), len(_B)):
            continue
        if _A == _B:
            _ka = _kb = "identical"
        elif _inter >= _LT_NEAR * len(_A) and _inter >= _LT_NEAR * len(_B):
            _ka = _kb = "near_identical"
        elif _A > _B:
            _ka, _kb = "contains", "contained"
        elif _B > _A:
            _ka, _kb = "contained", "contains"
        else:
            _ka = _kb = "overlap"
        _lt_pairs.append((_a, _b, _ka, _kb, _inter, len(_A), len(_B)))

_lt_bad = {}
_rows_by = {_r.get("id"): _r for _r in rows}
for _a, _b, _ka, _kb, _inter, _na, _nb in _lt_pairs:
    for _rid, _other, _kind in ((_a, _b, _ka), (_b, _a, _kb)):
        _blk = (_rows_by.get(_rid) or {}).get("ledger_twin")
        if not isinstance(_blk, dict):
            _lt_bad[_rid] = ("shares %d fill(s) with %s (%s) but carries no ledger_twin "
                             "block" % (_inter, _other, _kind))
            continue
        # A row can have SEVERAL ledger siblings (e.g. KYT-02 is identical to
        # HEN-TAC-CRY-DONCH20 and overlaps HEN-TAC-CRY-RANGEBRK). The top-level
        # block names the strongest relation; the peers[] list carries the rest.
        _cands = [_blk] + [p for p in (_blk.get("peers") or []) if isinstance(p, dict)]
        _match = next((c for c in _cands
                       if c.get("peer") == _other and c.get("kind") == _kind
                       and int(c.get("shared") or 0) == _inter), None)
        if _match is None:
            _lt_bad[_rid] = ("no ledger_twin entry matches the measured relation to %s "
                             "(%s, %d fill(s) shared); top-level kind=%r peer=%r"
                             % (_other, _kind, _inter, _blk.get("kind"), _blk.get("peer")))

_lt_rows = {p[0] for p in _lt_pairs} | {p[1] for p in _lt_pairs}
metrics["ledger_twin_pairs"] = len(_lt_pairs)
metrics["ledger_twin_rows"] = len(_lt_rows)
metrics["ledger_twin_identical_pairs"] = sum(1 for p in _lt_pairs if p[2] == "identical")
metrics["ledger_twin_rows_without_symbol"] = _lt_nosym

_lt_page = ""
try:
    with open(os.path.join(DOCS, "strategies.html"), encoding="utf-8") as _fh:
        _lt_page = _fh.read()
except OSError:
    pass
if _lt_page:
    for _h in ("Identical ledgers", "Nearly identical ledgers",
               "entirely contained in another", "at least 60% of the smaller row"):
        if _h not in _lt_page:
            _lt_bad["rendered page"] = "page does not report %r" % _h
            break
    if "Duplicate ledgers (identical symbol + entry + exit across different rows)" in _lt_page:
        _lt_bad["rendered page"] = ("page still carries the old merged duplicate-ledger "
                                    "heading that mixed aliases with coincidental overlaps")
    _lt_chips = sum(_lt_page.count(x) for x in
                    ("SAME LEDGER", "CLASS CONFLICT", "SHARED LEDGER", "CLASS OVERLAP"))
    if _lt_chips < len(_lt_rows):
        _lt_bad["rendered page"] = ("%d ledger chip(s) for %d row(s) with a measured "
                                    "ledger twin" % (_lt_chips, len(_lt_rows)))
if _lt_bad:
    _shown = sorted(_lt_bad.items())[:8]
    failures.append("ledger twin disclosure: " + ", ".join("%s (%s)" % (i, w) for i, w in _shown)
                    + (" ..." if len(_lt_bad) > len(_shown) else ""))
else:
    print("ledger twins: %d pair(s) over %d row(s) disclosed and named on the page; %d row(s) "
          "without a symbol excluded from pairing"
          % (len(_lt_pairs), len(_lt_rows), _lt_nosym))


if failures:
    print("\nPUBLICATION GATE FAILED", file=sys.stderr)
    for x in failures:
        print(" -", x, file=sys.stderr)
    sys.exit(1)
print("PUBLICATION GATE PASSED")
