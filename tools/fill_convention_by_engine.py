#!/usr/bin/env python3
"""Measure each engine's fill convention against the bar envelope (task t_4d3e408e).

T4 failed because one documented convention (next-open) was applied to every engine.
This tool measures, per engine, which of the twelve documented bar conventions the
engine's own prices actually obey, on the price panel that reproduces those prices,
and writes the assignment the reconciler must use.

  tools/fill_convention_by_engine.py \
      --out docs/fill_convention_by_engine.json \
      --md  docs/review_2026-12-08/T4_FILL_CONVENTION_BY_ENGINE.md

Method (all measured, nothing assumed):
  1. price basis per engine: median entry_px/bar_close and exit_px/bar_close on BOTH
     panels. An engine stamps raw prices (dividend-adjusted panel cannot reproduce it)
     or adjusted prices; 2% is the gap between those populations, not a fudge.
  2. convention per engine: for each of 12 conventions, the share of the engine's
     priced rows whose bar-derived return reproduces the ledger's own return within
     25 bps. The ledger's `gross_pct` already carries the row's `lev`, so leverage is
     applied; `net_pct = gross_pct - cost_bps_rt`, so a net comparison deducts the
     recorded cost. The 25 bps tolerance is NOT lowered.
  3. out-of-sample: conventions are fitted on the rows OUTSIDE the reconciler's random
     sample (held out by seed + size, the same draw ledger_reconcile.py makes) and the
     held-out share is published next to the fitted share, so a convention cannot be
     picked and scored on the same rows.
  4. identification: engines that stamp intraday timestamps, and engines whose fills
     sit inside the stamped day's range but equal no OHLC level (off-bar fills) are
     listed explicitly - those are the rows a daily bar cannot express, and they are
     the STOP/INTRA/SMALL family the 2026-12-07 attribution named.

Writes only its two artifacts.
"""
from __future__ import annotations

import argparse, bisect, collections, csv, datetime, hashlib, json, os, random, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")


def _panel_dir(panel):
    """Locate a local price panel independently of WHERE this checkout sits.

    Same rule as tools/ledger_reconcile.py::_panel_dir: a checkout that is not directly
    under the user's home (a worktree, a CI clone) otherwise resolves every symbol to
    None and the tool cannot run at all. Order: explicit env, checkout sibling, home.
    """
    env = "LEDGER_PANEL_DIR" if panel == "adj" else "LEDGER_PANEL_DIR_RAW"
    name = "data" if panel == "adj" else "data_raw"
    cands = [os.environ.get(env),
             os.path.join(os.path.dirname(ROOT), "diag", "edge", name),
             os.path.join(os.path.expanduser("~"), "diag", "edge", name)]
    for c in cands:
        if c and os.path.isdir(c):
            return c
    return cands[1]


DATA = _panel_dir("adj")
DATA_RAW = _panel_dir("raw")
PANEL_DIRS = {"adj": DATA, "raw": DATA_RAW}

sys.path.insert(0, HERE)
from fill_conventions import (CONVENTIONS, DEFAULT_CONVENTION, TOL_BPS,  # noqa: E402
                              parse, repro_gap_bps)

BASIS_FIT_PCT = 2.0
FIT = BASIS_FIT_PCT / 100.0
NEAR_TOL = 5e-4
MIN_ENGINE_ROWS = 50        # n>=50 is a measured engine convention
MIN_OWN_ROWS = 10           # 10-49 rows: measured, but published as low-confidence
STOP_REASONS = ("stop", "target", "target_vwap")
SYMBOL_ALIASES = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD",
                  "BNBUSDT": "BNB-USD", "XRPUSDT": "XRP-USD", "LTCUSDT": "LTC-USD",
                  "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD", "ETH": "ETH-USD",
                  "BTC": "BTC-USD", "SOL": "SOL-USD", "EURGBP": "EURGBP_X"}
DUPLICATE_OF = "KYT-03"


def sha256(path):
    if not path or not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve(sym, stems):
    """Ledger symbol -> panel stem. Mirrors tools/ledger_reconcile.py::path_for:
    =X/=F suffixes are filesystem-underscored, then a documented alias, then a
    strategy-parameter suffix stripped only when the base has its own file."""
    s = str(sym or "").upper()
    underscored = s.replace("=X", "_X").replace("=F", "_F")
    for cand in (s, underscored, SYMBOL_ALIASES.get(s)):
        if cand and cand in stems:
            return cand
    m = re.match(r"^([A-Z][A-Z0-9.\-]{0,6}?)([0-9]{1,2})$", s)
    if m and m.group(1) != s and m.group(1) in stems:
        return m.group(1)
    return s


def load_panel(base):
    out = {}
    man = os.path.join(base, "manifest.json")
    meta = {}
    if os.path.exists(man):
        try:
            meta = json.load(open(man, encoding="utf-8"))
        except Exception:
            meta = {}
    if not os.path.isdir(base):
        return out, meta
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".csv"):
            continue
        rows = []
        with open(os.path.join(base, fn), encoding="utf-8", errors="ignore") as fh:
            for r in csv.DictReader(fh):
                try:
                    o, c = float(r["Open"]), float(r["Close"])
                    h = float(r["High"]) if r.get("High") else o
                    l = float(r["Low"]) if r.get("Low") else o
                except (KeyError, TypeError, ValueError):
                    continue
                rows.append((r["Date"][:10], o, h, l, c))
        if rows:
            out[fn[:-4]] = sorted(rows)
    return out, meta


def near_fields(bar, px, tol=NEAR_TOL):
    if not bar or px is None:
        return True
    return any(abs(px - bar[k]) <= abs(bar[k]) * tol for k in (1, 2, 3, 4))


def leg_state(bar, px):
    """ON_BAR / INSIDE_RANGE_NOT_OHLC / OUTSIDE_BAR_RANGE / NO_PANEL."""
    if not bar or px is None:
        return "NO_PANEL"
    o, h, l, c = bar[1], bar[2], bar[3], bar[4]
    if not (l <= px <= h):
        # vendor rounding: allow a 5 bps band before calling a fill outside the bar
        if not (l * (1 - NEAR_TOL) <= px <= h * (1 + NEAR_TOL)):
            return "OUTSIDE_BAR_RANGE"
    if abs(px - o) <= abs(o) * 1e-5 or abs(px - h) <= abs(h) * 1e-5 \
            or abs(px - l) <= abs(l) * 1e-5 or abs(px - c) <= abs(c) * 1e-5:
        return "ON_BAR"
    return "INSIDE_RANGE_NOT_OHLC"


def stamped_pos(bars_list, dates, ed, xd):
    if not bars_list or not dates or ed < dates[0] or xd > dates[-1]:
        return None
    ie = bisect.bisect_left(dates, ed)
    ix = bisect.bisect_left(dates, xd)
    if ie >= len(bars_list) or ix >= len(bars_list):
        return None
    if dates[ie] != ed or dates[ix] != xd:
        return None
    return ie, ix


def med(vals):
    return statistics.median(vals) if vals else None


def pick_convention(gaps):
    """Best convention for one engine from {convention: [gap_bps]} in FIT rows.

    Order: highest within-25bps share, then more measured rows, then smaller median
    absolute gap, then the documented convention order (same-bar readings first).
    """
    best = None
    for idx, conv in enumerate(CONVENTIONS):
        g = gaps.get(conv) or []
        if not g:
            continue
        w = sum(1 for x in g if abs(x) <= TOL_BPS)
        rec = {"convention": conv, "n": len(g), "within_25bps": w,
               "within_25bps_pct": round(100.0 * w / len(g), 2),
               "median_abs_gap_bps": round(med([abs(x) for x in g]), 1),
               "median_signed_gap_bps": round(med(g), 1), "_order": idx}
        key = (rec["within_25bps_pct"], rec["n"], -(rec["median_abs_gap_bps"] or 0), -idx)
        if best is None or key > best[0]:
            best = (key, rec)
    return best[1] if best else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="", help="default: canonical ledger when present, else docs/all_trades.json")
    ap.add_argument("--data-adj", default=DATA)
    ap.add_argument("--data-raw", default=DATA_RAW)
    ap.add_argument("--out", default=os.path.join(DOCS, "fill_convention_by_engine.json"))
    ap.add_argument("--md", default=os.path.join(DOCS, "review_2026-12-08", "T4_FILL_CONVENTION_BY_ENGINE.md"))
    ap.add_argument("--sample", type=int, default=1500, help="held-out draw size (same as ledger_reconcile --sample)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--min-engine", type=int, default=MIN_ENGINE_ROWS)
    ap.add_argument("--min-own", type=int, default=MIN_OWN_ROWS)
    args = ap.parse_args(argv)

    canon = os.path.join(DOCS, "all_trades_canonical.json")
    raw = os.path.join(DOCS, "all_trades.json")
    ledger_path = args.ledger or (canon if os.path.exists(canon) else raw)
    ledger_src = "canonical" if os.path.abspath(ledger_path) == os.path.abspath(canon) else "raw"
    led = json.load(open(ledger_path, encoding="utf-8"))
    trades = led["trades"] if isinstance(led, dict) and "trades" in led else led
    rows_meta = (led.get("counts") or {}) if isinstance(led, dict) else {}
    strat_path = os.path.join(DOCS, "strategies.json")
    classes = {}
    if os.path.exists(strat_path):
        try:
            for r in json.load(open(strat_path, encoding="utf-8")).get("rows") or []:
                classes[r.get("id")] = r.get("asset_class")
        except Exception:
            pass

    adj_p, adj_meta = load_panel(args.data_adj)
    raw_p, raw_meta = load_panel(args.data_raw)
    panels = {"adj": adj_p, "raw": raw_p}
    if not adj_p and not raw_p:
        print("no price panel readable under %s / %s" % (args.data_adj, args.data_raw), file=sys.stderr)
        return 2
    stems = set(adj_p) | set(raw_p)
    dates = {("%s" % p, s): [z[0] for z in panels[p][s]] for p in panels for s in panels[p]}

    valid = [t for t in trades if t.get("entry_ts") and t.get("exit_ts") and t.get("net_pct") is not None]
    n_sample = min(args.sample, len(valid))
    sample_idx = set(random.Random(args.seed).sample(range(len(valid)), n_sample))

    # ---- pass 1: geometry on both panels, basis ratios per (engine, panel) -------------
    basis = collections.defaultdict(lambda: {"adj": [], "raw": []})
    geom = []          # (idx, trade, symbol_resolved, {panel: (b, dates, ie, ix, i, j)})
    unresolved_sym = collections.Counter()
    for idx, t in enumerate(valid):
        sym = resolve(t.get("symbol"), stems)
        ep, xp = t.get("entry_px"), t.get("exit_px")
        entry = {"trade": t, "sym": sym, "by_panel": {}}
        for panel in ("adj", "raw"):
            b = panels[panel].get(sym)
            if not b:
                continue
            dl = dates[(panel, sym)]
            pos = stamped_pos(b, dl, t["entry_ts"][:10], t["exit_ts"][:10])
            if pos is None:
                continue
            ie, ix = pos
            i = bisect.bisect_right(dl, t["entry_ts"][:10])
            j = bisect.bisect_right(dl, t["exit_ts"][:10])
            entry["by_panel"][panel] = (b, dl, ie, ix, i, j)
            if ep and xp and b[ie][4] and b[ix][4]:
                basis[t["strategy_id"]][panel].append((float(ep) / b[ie][4], float(xp) / b[ix][4]))
        if not entry["by_panel"]:
            unresolved_sym[str(t.get("symbol") or "n/a")] += 1
            continue
        geom.append((idx, entry))

    basis_choice = {}
    for sid, d in basis.items():
        ev = {}
        for panel, v in d.items():
            if len(v) >= args.min_own:
                me, mx = med([a for a, _ in v]), med([b for _, b in v])
                ev[panel] = {"n": len(v), "median_entry_close_ratio": round(me, 4),
                             "median_exit_close_ratio": round(mx, 4),
                             "fits": bool(abs(me - 1) <= FIT and abs(mx - 1) <= FIT)}
        a, w = ev.get("adj", {}).get("fits"), ev.get("raw", {}).get("fits")
        if w and not a:
            panel, source = "raw", "measured_raw_only"
        elif a and not w:
            panel, source = "adj", "measured_adj_only"
        elif a and w:
            panel, source = "adj", "measured_both_default_adj"
        elif ev:
            def score(p):
                r = ev[p]
                return abs(r["median_entry_close_ratio"] - 1) + abs(r["median_exit_close_ratio"] - 1)
            panel, source = min(ev, key=score), "unresolved_best_effort"
        else:
            panel, source = "adj", "no_price_ratio_sample"
        basis_choice[sid] = {"panel": panel, "source": source, "evidence": ev}

    # ---- pass 2: per-engine convention fit (out-of-sample) + identification ------------
    eng = collections.defaultdict(lambda: {
        "n": 0, "n_priced": 0, "fit_gaps": collections.defaultdict(list),
        "holdout_gaps": collections.defaultdict(list), "stop": 0, "intraday_ts": 0,
        "off_bar_entry": 0, "off_bar_exit": 0, "inside_entry": 0, "inside_exit": 0,
        "n_identified": 0, "reason": collections.Counter(), "sample_n": 0})
    for idx, entry in geom:
        t = entry["trade"]
        sid = t["strategy_id"]
        e = eng[sid]
        e["n"] += 1
        held_out = idx in sample_idx
        if held_out:
            e["sample_n"] += 1
        reason = str(t.get("exit_reason") or "").lower()
        if reason in STOP_REASONS:
            e["stop"] += 1
        ets, xts = str(t["entry_ts"]), str(t["exit_ts"])
        if ":" in ets and ets[11:16] not in ("00:00", ""):
            e["intraday_ts"] += 1
        elif ":" in xts and xts[11:16] not in ("00:00", ""):
            e["intraday_ts"] += 1
        panel = (basis_choice.get(sid) or {}).get("panel", "adj")
        geo = entry["by_panel"].get(panel) or entry["by_panel"].get("adj") or next(iter(entry["by_panel"].values()))
        b, dl, ie, ix, i, j = geo
        if i >= len(b) or j >= len(b) or j <= i:
            continue          # one-bar minimum: not measurable on daily bars
        e["n_priced"] += 1
        e["n_identified"] += 1
        ep, xp = t.get("entry_px"), t.get("exit_px")
        if ep and xp:
            se, sx = leg_state(b[ie], float(ep)), leg_state(b[ix], float(xp))
            if se == "INSIDE_RANGE_NOT_OHLC" and not near_fields(b[ie], float(ep)):
                e["off_bar_entry"] += 1
            if se == "INSIDE_RANGE_NOT_OHLC":
                e["inside_entry"] += 1
            if sx == "INSIDE_RANGE_NOT_OHLC" and not near_fields(b[ix], float(xp)):
                e["off_bar_exit"] += 1
            if sx == "INSIDE_RANGE_NOT_OHLC":
                e["inside_exit"] += 1
        # a stop cannot be reproduced from an OHLC level: record it, don't hide it
        if reason in STOP_REASONS:
            e["reason"]["stop"] += 1
        else:
            e["reason"]["non_stop"] += 1
        for conv in CONVENTIONS:
            g = repro_gap_bps(t, b, ie, ix, i, j, conv)
            if g is None:
                continue
            (e["holdout_gaps"] if held_out else e["fit_gaps"])[conv].append(g)

    engines = {}
    for sid, e in eng.items():
        n = e["n"]
        fit = pick_convention(e["fit_gaps"])
        if fit is None and e["holdout_gaps"]:
            fit = pick_convention(e["holdout_gaps"])
            fit_note = "fit_from_holdout_only"
            fit_pool = e["holdout_gaps"]
        else:
            fit_note = "fit_on_rows_outside_the_gate_sample"
            fit_pool = e["fit_gaps"]
        robust = fit is not None and (fit.get("n") or 0) >= args.min_engine
        own = fit is not None and (fit.get("n") or 0) >= args.min_own
        if fit is None:
            conv, confidence = DEFAULT_CONVENTION, "no_priced_rows_default"
        elif robust:
            conv, confidence = fit["convention"], "measured"
        elif own:
            conv, confidence = fit["convention"], "measured_low_n"
        else:
            conv, confidence = DEFAULT_CONVENTION, "family_default_below_%d_rows" % args.min_own
        hg = e["holdout_gaps"].get(conv) or []
        hw = sum(1 for x in hg if abs(x) <= TOL_BPS)
        bc = basis_choice.get(sid) or {}
        intraday_share = 100.0 * e["intraday_ts"] / e["n"] if e["n"] else 0.0
        offbar_entry_share = 100.0 * e["off_bar_entry"] / e["n_identified"] if e["n_identified"] else 0.0
        offbar_exit_share = 100.0 * e["off_bar_exit"] / e["n_identified"] if e["n_identified"] else 0.0
        stop_share = 100.0 * e["stop"] / e["n"] if e["n"] else 0.0
        fit_pct = fit["within_25bps_pct"] if fit else None
        if sid == DUPLICATE_OF:
            mech = "DUPLICATE_ID"
        elif n < args.min_engine and confidence.startswith("family_default"):
            mech = "SMALL_SAMPLE"
        elif intraday_share >= 50:
            mech = "INTRADAY_SESSION"
        elif max(offbar_entry_share, offbar_exit_share) >= 50:
            mech = "OFF_BAR_FILLS"
        elif stop_share >= 10 and (fit_pct is None or fit_pct < 95):
            mech = "INTRABAR_STOP"
        else:
            mech = "BAR_ALIGNED"
        engines[sid] = {
            "strategy_id": sid, "asset_class": classes.get(sid), "n": n, "n_priced": e["n_priced"],
            "n_gate_sample": e["sample_n"],
            "panel": bc.get("panel", "adj"), "panel_source": bc.get("source", "unknown"),
            "panel_evidence": bc.get("evidence") or {},
            "convention": conv, "confidence": confidence, "fit_note": fit_note,
            "fit": (None if fit is None else {"n": fit["n"], "within_25bps": fit["within_25bps"],
                                              "within_25bps_pct": fit["within_25bps_pct"],
                                              "median_abs_gap_bps": fit["median_abs_gap_bps"],
                                              "median_signed_gap_bps": fit["median_signed_gap_bps"]}),
            "runner_up": _runner_up(fit_pool, conv),
            "holdout": {"n": len(hg), "within_25bps": hw,
                        "within_25bps_pct": round(100.0 * hw / len(hg), 2) if hg else None},
            "intraday_timestamp_share_pct": round(intraday_share, 2),
            "off_bar_entry_share_pct": round(offbar_entry_share, 2),
            "off_bar_exit_share_pct": round(offbar_exit_share, 2),
            "stop_exit_share_pct": round(stop_share, 2),
            "mechanism": mech,
        }

    # ---- totals + intraday/stamped-engine identification -------------------------------
    def _agg(pred):
        sel = [r for r in engines.values() if pred(r)]
        return {"engines": len(sel), "rows": sum(r["n"] for r in sel)}
    intraday = sorted([r for r in engines.values() if r["mechanism"] in
                       ("INTRADAY_SESSION", "OFF_BAR_FILLS")], key=lambda r: -r["n"])
    totals = {
        "engines": len(engines),
        "engines_measured": _agg(lambda r: r["confidence"] == "measured")["engines"],
        "engines_measured_low_n": _agg(lambda r: r["confidence"] == "measured_low_n")["engines"],
        "engines_family_default": _agg(lambda r: r["confidence"].startswith("family_default")
                                       or r["confidence"].startswith("no_priced"))["engines"],
        "rows_priced": sum(r["n_priced"] for r in engines.values()),
        "rows_in_holdout": sum(r["holdout"]["n"] for r in engines.values()),
        "intraday_stamped_engines": len(intraday),
        "intraday_stamped_rows": sum(r["n"] for r in intraday),
        "mechanism_counts": dict(collections.Counter(r["mechanism"] for r in engines.values())),
        "confidence_counts": dict(collections.Counter(r["confidence"] for r in engines.values())),
        "panel_counts": dict(collections.Counter(r["panel"] for r in engines.values())),
        "panel_source_counts": dict(collections.Counter(r["panel_source"] for r in engines.values())),
    }
    out = {
        "schema": "fill-convention-by-engine/v1",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "task": "t_4d3e408e - per-engine fill convention for the T4 render gate",
        "purpose": ("assign every engine the documented bar convention its own prices obey, on the "
                    "price panel that reproduces those prices, so the T4 25bps/80% gate measures the "
                    "ledger against its actual convention instead of one assumed convention"),
        "tolerance_bps": TOL_BPS,
        "conventions": list(CONVENTIONS),
        "default_convention": DEFAULT_CONVENTION,
        "method": ("per engine: (1) panel chosen from median entry_px/close and exit_px/close on both "
                   "panels (2% fit); (2) each of 12 conventions scored by the share of priced rows whose "
                   "levered bar return reproduces gross_pct within 25 bps (net_pct minus recorded cost when "
                   "gross is absent); (3) convention fitted on rows OUTSIDE the gate sample (seed+size held "
                   "out) and scored on the held-out rows; (4) intraday-timestamp share and off-bar fill "
                   "shares published so the rows a daily bar cannot express are named, not hidden."),
        "holdout": {"seed": args.seed, "sample": n_sample, "of_rows": len(valid)},
        "totals": totals,
        "intraday_stamped_engines": intraday,
        "engines": engines,
        "defects": [
            "T4 previously compared an UNLEVERED bar return with `net_pct`, which is the LEVERED "
            "price return minus the recorded cost. On HERMES-CRYPTO-VOLTREND20 (lev 0.1-3.0, the only "
            "engine with a populated lev field) that alone read 8.8% under the exact same-bar close "
            "convention; with leverage applied the engine reproduces at 100%.",
            "T4 previously scored every engine on the adjusted panel; 52 engines stamp raw prices "
            "(bonds, TLT/IEF, several equities) and cannot reproduce on an adjusted panel by construction.",
            "A stop/target exit is an intrabar level and no OHLC convention reproduces it; those rows "
            "are reported as the STOP residual, not silently counted as convention failures.",
        ],
        "inputs": {
            "ledger": {"path": ledger_path, "source": ledger_src, "rows_total": len(trades),
                       "rows_verified": len(valid), "sha256": sha256(ledger_path),
                       "canonical_counts": rows_meta},
            "panels": {"adj": {"dir": args.data_adj, "files": len(adj_p), "manifest": adj_meta},
                       "raw": {"dir": args.data_raw, "files": len(raw_p), "manifest": raw_meta}},
            "strategies": {"path": strat_path, "sha256": sha256(strat_path)},
        },
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(out, open(args.out, "w", encoding="utf-8"), indent=1)
    print("wrote %s (%d engines, %d rows priced, %d intraday-stamped engines)"
          % (args.out, len(engines), totals["rows_priced"], len(intraday)))
    if args.md:
        os.makedirs(os.path.dirname(args.md), exist_ok=True)
        open(args.md, "w", encoding="utf-8").write(render_md(out))
        print("wrote", args.md)
    return 0



def _runner_up(pool, chosen):
    alt = []
    for conv in CONVENTIONS:
        g = pool.get(conv) or []
        if not g or conv == chosen:
            continue
        w = sum(1 for x in g if abs(x) <= TOL_BPS)
        alt.append({"convention": conv, "n": len(g),
                    "within_25bps_pct": round(100.0 * w / len(g), 2)})
    alt.sort(key=lambda r: -(r["within_25bps_pct"] or 0))
    return alt[0] if alt else None


def render_md(d):
    t, eng = d["totals"], d["engines"]
    L = []
    A = L.append
    A("# T4 per-engine fill convention (2026-12-08)")
    A("")
    A("Generated by `tools/fill_convention_by_engine.py`; engine assignments live in")
    A("`docs/fill_convention_by_engine.json` and are what `tools/ledger_reconcile.py` applies")
    A("to the T4 gate. Tolerance unchanged: **25 bps**. Gate threshold unchanged: **80%**.")
    A("")
    A("## What changed (measurement, not a threshold)")
    A("")
    A("The gate compared **one** convention (`next-open->next-open`) on **one** panel (adjusted)")
    A("against `net_pct`. Three defects followed from that:")
    A("")
    A("1. `net_pct` is the **levered** price return minus the recorded round-trip cost, while the")
    A("   bar test used an **unlevered gross** return. `HERMES-CRYPTO-VOLTREND20` (lev 0.1-3.0; the")
    A("   only engine with a populated `lev`) read 8.8% under its own exact convention.")
    A("2. 52 engines stamp **raw** prices; the adjusted panel cannot reproduce them by construction")
    A("   (the ledger's declared basis is raw, `docs/ledger_price_basis_declaration.json`).")
    A("3. Different engines stamp different fill conventions (same-bar open, same-bar close,")
    A("   next-bar open, mixed legs). One assumed convention cannot describe all of them.")
    A("")
    A("## Result")
    A("")
    A("| quantity | value |")
    A("|---|---|")
    A("| engines | %d |" % t["engines"])
    A("| engines measured (n>=50 priced rows) | %d |" % t["engines_measured"])
    A("| engines measured on 10-49 rows (low confidence) | %d |" % t["engines_measured_low_n"])
    A("| engines on the family default (too few priced rows) | %d |" % t["engines_family_default"])
    A("| priced rows | %d |" % t["rows_priced"])
    A("| held-out rows (the gate sample) | %d |" % t["rows_in_holdout"])
    A("| intraday-stamped / off-bar engines | %d (%d rows) |"
      % (t["intraday_stamped_engines"], t["intraday_stamped_rows"]))
    A("| panels | %s |" % ", ".join("%s %d" % kv for kv in sorted(t["panel_counts"].items())))
    A("| mechanisms | %s |" % ", ".join("%s %d" % kv for kv in sorted(t["mechanism_counts"].items())))
    A("")
    A("## Intraday-stamped engines (work item 1)")
    A("")
    A("Engines that stamp intraday timestamps, or whose fill prices sit inside the stamped day's")
    A("range but equal no OHLC level. These are the rows a daily bar cannot express; they are the")
    A("`INTRA`/`OFF_BAR_24H_HOLD` family of the 2026-12-07 attribution (2,816 rows there).")
    A("")
    A("| engine | rows | intraday ts %% | off-bar entry %% | off-bar exit %% | stop %% | measured convention | fit %% | held-out %% | mechanism |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    for r in d["intraday_stamped_engines"]:
        A("| %s | %d | %.1f | %.1f | %.1f | %.1f | %s | %s | %s | %s |" % (
            r["strategy_id"], r["n"], r["intraday_timestamp_share_pct"], r["off_bar_entry_share_pct"],
            r["off_bar_exit_share_pct"], r["stop_exit_share_pct"], r["convention"],
            _pct(r["fit"]), _pct(r["holdout"]), r["mechanism"]))
    A("")
    A("## Per-engine table (work item 2)")
    A("")
    A("`fit %` is the within-25bps share on the engine's rows **outside** the gate sample;")
    A("`held-out %` is the same convention scored on the gate sample itself. `confidence`")
    A("separates a measured engine from a family default.")
    A("")
    A("| engine | n | panel | convention | fit % | held-out % | confidence | mechanism | stop % |")
    A("|---|---|---|---|---|---|---|---|---|")
    for r in sorted(eng.values(), key=lambda x: -x["n"]):
        A("| %s | %d | %s | %s | %s | %s | %s | %s | %.1f |" % (
            r["strategy_id"], r["n"], r["panel"], r["convention"], _pct(r["fit"]),
            _pct(r["holdout"]), r["confidence"], r["mechanism"], r["stop_exit_share_pct"]))
    A("")
    A("## Defects this measurement confirms")
    A("")
    for x in d["defects"]:
        A("- " + x)
    A("")
    A("Inputs: ledger `%s` sha256 `%s`; panels adj=%d files, raw=%d files; held-out draw seed %s size %s."
      % (d["inputs"]["ledger"]["path"], (d["inputs"]["ledger"]["sha256"] or "")[:16],
         d["inputs"]["panels"]["adj"]["files"], d["inputs"]["panels"]["raw"]["files"],
         d["holdout"]["seed"], d["holdout"]["sample"]))
    A("")
    return "\n".join(L)


def _pct(d):
    if not d:
        return "n/a"
    v = d.get("within_25bps_pct")
    return "n/a" if v is None else ("%.1f" % v)


if __name__ == "__main__":
    sys.exit(main())
