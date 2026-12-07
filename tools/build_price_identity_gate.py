#!/usr/bin/env python3
"""Build docs/price_identity_gate.json -- the price-identity pre-gate.

Rule: implied = (exit_px/entry_px - 1) * 100 * direction. A trade matches when
|implied - recorded_pct| <= max(0.10 pp, 10% of |recorded_pct|). A row PASSes at >=95% match,
is PRICE_INCONSISTENT below that, and is UNEVALUABLE when no trade carries both a price pair
and a pct return. UNEVALUABLE is not a pass: fail-closed, those rows are excluded from
DSR, PBO and survivor counts (enforced downstream by tools/gate_render.py rule 4).

A t-stat or DSR computed on a series that fails this gate measures the bug, not the market.

A row that declares it makes NO return claim -- a design/cost/safety GATE (data_kind CONTROL,
required_n 0, n 0, "gate, not a signal") -- is recorded NOT_APPLICABLE with the declaration it
read, not UNEVALUABLE. There is no price identity to fail: it has no trades by design, so calling
it unevaluable says a gate is a broken measurement. The exemption is narrow and it is recorded on
both sides: the artifact stamps the basis, and tools/gate_render.py rule 4 accepts
NOT_APPLICABLE only while the strategy row it is judging still claims no closed trades.
"""
from __future__ import annotations
import argparse, datetime, json, os, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
OUT = os.path.join(DOCS, "price_identity_gate.json")
PASS_SHARE = 95.0
TOL_FLOOR_PP = 0.10
TOL_REL = 0.10


def _px(t):
    e = t.get("entry_px", t.get("entry_price"))
    x = t.get("exit_px", t.get("exit_price"))
    return (e, x) if isinstance(e, (int, float)) and isinstance(x, (int, float)) and e else (None, None)


def _ret(t):
    for k in ("gross_pct", "gross_return", "net_pct", "net_return"):
        if isinstance(t.get(k), (int, float)):
            return float(t[k]), k
    return None, None


def _dir(t):
    s = str(t.get("side") or t.get("direction") or "LONG").upper()
    return -1.0 if s.startswith(("SHORT", "SELL")) else 1.0


def _design_gate(r):
    """The row's own declaration that it is a design gate with no trades, or None.

    Every clause must hold, so a row that merely looks empty is still UNEVALUABLE.
    """
    ev = r.get("evidence") or {}
    if str(r.get("status") or "").upper() != "GATE":
        return None
    if str(r.get("data_kind") or "").upper() != "CONTROL":
        return None
    if r.get("required_n") not in (0, "0"):
        return None
    if (ev.get("n") or 0) != 0 or (ev.get("trades") or []):
        return None
    text = " ".join(str(r.get(k) or "") for k in ("status_note", "blocked_reason", "falsifier_state")).lower()
    if "not a signal" not in text and "no trades by design" not in text:
        return None
    return {"status": r.get("status"), "data_kind": r.get("data_kind"),
            "required_n": r.get("required_n"), "n": ev.get("n"),
            "status_note": r.get("status_note"), "blocked_reason": r.get("blocked_reason")}


def audit(hub):
    rows_out = {}
    for r in hub.get("strategies") or []:
        trades = (r.get("evidence") or {}).get("trades") or []
        ok = tot = 0
        gaps, basis = [], set()
        for t in trades:
            if not isinstance(t, dict):
                continue
            e, x = _px(t)
            g, src = _ret(t)
            if e is None or x is None or g is None:
                continue
            tot += 1
            basis.add(src)
            implied = (x / e - 1.0) * 100.0 * _dir(t)
            tol = max(TOL_FLOOR_PP, TOL_REL * abs(g))
            if abs(implied - g) <= tol:
                ok += 1
            else:
                gaps.append(abs(implied - g))
        if tot == 0:
            gate = _design_gate(r)
            if gate:
                rows_out[r["id"]] = {
                    "status": "NOT_APPLICABLE", "n_trades": len(trades),
                    "basis": ("design gate: data_kind=%s, required_n=%s, n=%s; the row declares %r "
                              "-- it makes no return claim, so there is no price identity to test"
                              % (gate["data_kind"], gate["required_n"], gate["n"],
                                 (gate.get("status_note") or gate.get("blocked_reason") or "").strip())),
                    "declaration": gate}
            else:
                rows_out[r["id"]] = {"status": "UNEVALUABLE", "n_trades": len(trades),
                                     "reason": "no trade carries a usable entry/exit price pair and a pct return"}
        else:
            share = 100.0 * ok / tot
            rows_out[r["id"]] = {
                "status": "PASS" if share >= PASS_SHARE else "PRICE_INCONSISTENT",
                "n_testable": tot, "n_match": ok, "share_pct": round(share, 2),
                "median_gap_pp": round(st.median(gaps), 3) if gaps else 0.0,
                "return_basis": sorted(b for b in basis if b),
            }
    from collections import Counter
    counts = Counter(v["status"] for v in rows_out.values())
    return {
        "schema": "price-identity-gate/1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "tools/build_price_identity_gate.py",
        "rule": ("implied = (exit_px/entry_px - 1)*100*direction; match when |implied - recorded_pct| <= "
                 "max(0.10 pp, 10% of |recorded_pct|). PASS at >=95% match; PRICE_INCONSISTENT below; "
                 "UNEVALUABLE when untestable -- and UNEVALUABLE is not a pass. "
                 "NOT_APPLICABLE only for a declared design gate (data_kind CONTROL, required_n 0, "
                 "n 0, 'gate, not a signal'): no return claim, so no price identity to test."),
        "inputs": {"hub": "docs/strategies_hub.json", "hub_generated_at": hub.get("generated_at")},
        "counts": dict(counts),
        "rows": rows_out,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the price-identity pre-gate artifact.")
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true", help="exit 1 if the artifact is stale")
    a = ap.parse_args(argv)
    hub = json.load(open(a.hub, encoding="utf-8"))
    art = audit(hub)
    blob = json.dumps(art, indent=1)
    if a.check:
        old = open(a.out, encoding="utf-8").read() if os.path.exists(a.out) else ""
        same = json.loads(old).get("rows") == art["rows"] if old.strip() else False
        print("OK: artifact matches the hub" if same else "STALE: rerun without --check")
        return 0 if same else 1
    open(a.out, "w", encoding="utf-8").write(blob)
    print("counts:", art["counts"])
    print("wrote", a.out, len(blob), "B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
