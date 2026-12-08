#!/usr/bin/env python3
"""Attribute no-symbol fills to an instrument by price containment / return identity.

2,714 fills were attributed in the previous cycle from a symbol-alias field. The
residual rows carry NO instrument field at all, so the only remaining evidence is
the fill's own prices. This tool tests every local daily panel against those
prices with two independent predicates:

  level containment  entry_px inside the entry bar's [low, high] and exit_px
                     inside the EXIT bar's band (an exit is not priced on the
                     entry bar - requiring that was a real bug in the prototype
                     and made 100%-matching rows read as 8% matches)
  return identity    the trade's own (exit_px/entry_px - 1) equals the panel's
                     close-to-close return over the same dates. This survives a
                     constant rescaling, which is how a total-return index level
                     or a proxy series (QQQ*40.88 for NQ) is identified as the
                     same underlying rather than as a foreign instrument.

A row is attributable only when exactly ONE symbol clears 95%: two symbols that
both explain the fills mean the test cannot separate them and the row must stay
unattributed. Nothing is invented - an unmatched row is reported as such.
"""
import argparse
import csv
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from symbol_attribution import resolve as _resolve  # noqa: E402  (same-directory tool)

TOL_LEVEL = 0.02      # 2%: adjusted-vs-raw drift inside a bar
RET_TOL = 0.0025      # 25 bp: same underlying, possibly rescaled
MIN_COVER = 0.95
PROBABLE = 0.80
MIN_FILLS = 8

# A row can be price-attributed and still NOT be safe to stamp yet. Stamping a
# symbol turns two rows that share fills into a measured ledger twin, and the
# publication gate then requires a disclosed `ledger_twin` block on the row AND a
# chip on the rendered page - and the page is an upstream-generator render. So a
# withheld row keeps its proof, is reported, and is NOT stamped until the
# disclosure travels with the data.
HOLD = {
    "FU_ES_TREND": ("its 11 ES=F fills are contained in FU_MULTI_TREND, so stamping makes it a "
                    "ledger twin (kind=contained) that the publication gate requires to be "
                    "disclosed on the rendered page; the disclosure is an upstream-generator "
                    "change, so the stamp waits for it"),
}

# panel file stems in data/cache/hub_scan -> trading symbol they hold
STEM2SYM = {
    "ES_F": "ES=F", "CLF": "CL=F", "GCF": "GC=F", "SIF": "SI=F", "NGF": "NG=F",
    "HGF": "HG=F", "EURUSDX": "EURUSD=X", "GBPUSDX": "GBPUSD=X", "USDJPYX": "USDJPY=X",
}


def load_views(path):
    raw, adj = {}, {}
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        rdr = csv.DictReader(f)
        c = {x.lower(): x for x in (rdr.fieldnames or [])}
        dk, hk, lk = c.get("date"), c.get("high"), c.get("low")
        ck = c.get("close")
        ak = c.get("adjclose") or c.get("adj close")
        if not dk or not ck:
            return None
        for row in rdr:
            try:
                cl = float(row[ck])
                h = float(row[hk]) if hk and row.get(hk) not in (None, "") else cl
                lo = float(row[lk]) if lk and row.get(lk) not in (None, "") else cl
            except (TypeError, ValueError):
                continue
            d = str(row[dk])[:10]
            raw[d] = (h, lo, cl)
            if ak and row.get(ak) not in (None, "", "null"):
                try:
                    a = float(row[ak])
                    fct = a / cl if cl else 1.0
                    adj[d] = (h * fct, lo * fct, a)
                except (TypeError, ValueError):
                    pass
    return {"raw": raw, "adj": (adj or None)}


def load_panels(roots):
    panels = {}
    for root in roots:
        if not os.path.isdir(root):
            continue
        for fn in sorted(os.listdir(root)):
            if fn.endswith("_1d.csv"):
                v = load_views(os.path.join(root, fn))
                if v:
                    panels[fn[:-7]] = v
    return panels


def date_key(trade, which):
    for key in ("%s_ts" % which, "%s_date" % which, "%s_utc" % which):
        if trade.get(key):
            return str(trade[key])[:10]
    return None


def ledger_fingerprint(trades):
    """Identity of a row's ledger, stable under symbol stamping.

    A consumer (tools/symbol_attribution.py) stamps this symbol onto the fills that
    still carry none. That changes `symbol` but must NOT change the fingerprint, or
    the second run would silently drop the attribution. So the digest covers the
    economic identity of every fill and never `symbol` itself.
    """
    items = []
    for t in trades or []:
        items.append("|".join([
            str(date_key(t, "entry")), str(date_key(t, "exit")),
            "" if t.get("entry_px") is None else "%.6f" % float(t["entry_px"]),
            "" if t.get("exit_px") is None else "%.6f" % float(t["exit_px"]),
            "" if t.get("net_pct") is None else "%.4f" % float(t["net_pct"]),
        ]))
    items.sort()
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()


def score_row(priced, panels):
    per_sym = {}
    for stem, views in panels.items():
        sym = STEM2SYM.get(stem, stem)
        for basis in ("raw", "adj"):
            panel = views.get(basis)
            if not panel:
                continue
            tested = lvl = ret = 0
            for t in priced:
                de, dx = date_key(t, "entry"), date_key(t, "exit")
                if de not in panel or dx not in panel:
                    continue
                tested += 1
                he, le, ce = panel[de]
                hx, lx, cx = panel[dx]
                ep, xp = float(t["entry_px"]), float(t["exit_px"])
                if le * (1 - TOL_LEVEL) <= ep <= he * (1 + TOL_LEVEL) and \
                        lx * (1 - TOL_LEVEL) <= xp <= hx * (1 + TOL_LEVEL):
                    lvl += 1
                if ce and cx and abs((xp / ep - 1.0) - (cx / ce - 1.0)) <= RET_TOL:
                    ret += 1
            if tested >= max(MIN_FILLS, 0.9 * len(priced)):
                rec = {"symbol": sym, "panel": stem, "basis": basis,
                       "tested": tested,
                       "level_share": round(lvl / tested, 4),
                       "return_share": round(ret / tested, 4),
                       "score": round(max(lvl, ret) / tested, 4)}
                prev = per_sym.get(sym)
                if not prev or rec["score"] > prev["score"]:
                    per_sym[sym] = rec
    return sorted(per_sym.values(), key=lambda r: (-r["score"], -r["tested"]))


def classify(hub, panels):
    out = []
    resolved_by_field = 0
    for s in hub["strategies"]:
        nosym = [t for t in (s.get("evidence") or {}).get("trades") or [] if not t.get("symbol")]
        if not nosym:
            continue
        # Rule 6 is LAST: a fill whose own dict names the instrument under ticker /
        # instrument / proxy / a single-token position is already resolved by the
        # applier, so proving it from prices would double-account it. Measured
        # 2026-12-08: 195 of the 376 fills in four TLT rows carried `long_tlt`, so the
        # unscoped artifact claimed 376 price-proven fills when rule 6 could only ever
        # stamp 181. Scope with the SAME resolver the applier uses, so the two cannot drift.
        unresolved = []
        for t in nosym:
            symbol, source, _role, _pair, _reason = _resolve(t)
            if symbol and source != "price_containment":
                continue
            unresolved.append(t)
        if not unresolved:
            resolved_by_field += 1
            continue
        nosym = unresolved
        priced = [t for t in nosym if t.get("entry_px") is not None and t.get("exit_px") is not None]
        e = {"id": s["id"], "asset_class": s.get("asset_class"), "code_path": s.get("code_path"),
             "fills": len(nosym), "priced_fills": len(priced),
             "ledger_sha256": ledger_fingerprint((s.get("evidence") or {}).get("trades") or [])}
        if len(priced) < MIN_FILLS:
            e.update(verdict="no_prices",
                     reason="fewer than %d priced fills - no price evidence exists" % MIN_FILLS)
            out.append(e)
            continue
        cands = score_row(priced, panels)
        e["candidates"] = cands[:5]
        clear = [c for c in cands if c["score"] >= MIN_COVER]
        if len(clear) == 1:
            c = clear[0]
            e.update(verdict="attributable", symbol=c["symbol"],
                     proof="price_containment" if c["level_share"] >= MIN_COVER else "return_identity",
                     score=c["score"], basis=c["basis"])
            if s["id"] in HOLD:
                e.update(stamp=False, hold_reason=HOLD[s["id"]])
        elif len(clear) > 1:
            e.update(verdict="ambiguous",
                     reason="%d symbols explain the fills: %s" % (
                         len(clear), ", ".join("%s=%.0f%%" % (c["symbol"], 100 * c["score"]) for c in clear)))
        elif cands and cands[0]["score"] >= PROBABLE:
            # Strong but not sufficient: named as evidence for the reader, never stamped.
            best = cands[0]
            e.update(verdict="probable", symbol=best["symbol"], score=best["score"],
                     reason="best %s explains %.0f%% of fills (level %.0f%% / return %.0f%%); "
                            "below the %.0f%% bar - reported, not stamped" % (
                                best["symbol"], 100 * best["score"], 100 * best["level_share"],
                                100 * best["return_share"], 100 * MIN_COVER))
        else:
            best = cands[0] if cands else None
            e.update(verdict="not_attributable",
                     reason=("no symbol reaches %.0f%%: best %s level %.0f%% / return %.0f%%" % (
                         100 * MIN_COVER, best["symbol"], 100 * best["level_share"], 100 * best["return_share"]))
                     if best else "no local panel covers the fill dates")
        out.append(e)
    return {"rows": out, "resolved_by_field": resolved_by_field}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=os.path.join("docs", "strategies_hub.json"))
    ap.add_argument("--panels", nargs="*", default=[])
    ap.add_argument("--out", default=None)
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if a row marked attributable has <2 observations or an ambiguous row exists")
    args = ap.parse_args(argv)

    panel_roots = args.panels or [os.path.join("data", "cache", "hub_scan")]
    panels = load_panels(panel_roots)
    if not panels:
        print("ERROR no price panels found under %s" % panel_roots, file=sys.stderr)
        return 2
    hub = json.load(open(args.hub, encoding="utf-8"))
    _classified = classify(hub, panels)
    rows = _classified["rows"] if isinstance(_classified, dict) else _classified
    resolved_by_field = _classified.get("resolved_by_field", 0) if isinstance(_classified, dict) else 0
    attributable = [r for r in rows if r["verdict"] == "attributable"]
    doc = {
        "schema": "engine-symbol-attribution/v1",
        "method": ("price containment (entry in entry bar, exit in exit bar) or return identity "
                   "against local daily panels; exactly one symbol must clear the bar"),
        "tolerance": {"level": TOL_LEVEL, "return": RET_TOL},
        "min_cover": MIN_COVER, "min_fills": MIN_FILLS,
        "hub": args.hub, "panels": len(panels),
        "summary": {
            "rows": len(rows),
            "attributable_rows": len(attributable),
            "attributable_fills": sum(r["priced_fills"] for r in attributable),
            "stamped_rows": sum(1 for r in attributable if r.get("stamp", True)),
            "stamped_fills": sum(r["priced_fills"] for r in attributable if r.get("stamp", True)),
            "held_rows": sum(1 for r in attributable if not r.get("stamp", True)),
            "ambiguous": sum(1 for r in rows if r["verdict"] == "ambiguous"),
            "probable_rows": sum(1 for r in rows if r["verdict"] == "probable"),
            "probable_fills": sum(r["priced_fills"] for r in rows if r["verdict"] == "probable"),
            "not_attributable": sum(1 for r in rows if r["verdict"] == "not_attributable"),
            "no_prices": sum(1 for r in rows if r["verdict"] == "no_prices"),
            "resolved_by_field_rows": resolved_by_field,
            "unpriced_fills": sum(r["fills"] - r["priced_fills"] for r in rows),
        },
        "rows": rows,
        # ONLY proven rows, with the ledger fingerprint that lets
        # tools/symbol_attribution.py re-apply the stamp safely on a later run.
        "attributions": {r["id"]: {"symbol": r["symbol"], "proof": r["proof"],
                                   "score": r["score"], "ledger_sha256": r["ledger_sha256"]}
                         for r in rows if r["verdict"] == "attributable" and r.get("stamp", True)},
        "held": {r["id"]: {"symbol": r["symbol"], "reason": r["hold_reason"]}
                 for r in rows if r["verdict"] == "attributable" and not r.get("stamp", True)},
    }
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
    print(json.dumps(doc["summary"], indent=2))
    for r in sorted(rows, key=lambda r: -r["fills"]):
        print("%-34s %-9s %5d/%-5d %-17s %s" % (
            r["id"], str(r["asset_class"]), r["fills"], r["priced_fills"], r["verdict"],
            ("%s %s" % (r.get("symbol"), r.get("proof")) if r["verdict"] == "attributable"
             else r.get("reason", ""))))
    if args.check:
        bad = [r["id"] for r in rows if r["verdict"] == "ambiguous"]
        if bad:
            print("CHECK FAILED ambiguous rows: %s" % ", ".join(bad), file=sys.stderr)
            return 1
        if not attributable:
            print("CHECK FAILED no attributable rows", file=sys.stderr)
            return 1
        print("CHECK OK %d rows attributable, %d fills" % (len(attributable),
                                                          sum(r["priced_fills"] for r in attributable)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
