#!/usr/bin/env python3
"""Which strategies can be price-verified at all?

Reads the per-strategy convention recompute and reports the strategies with zero matched price rows.
Their symbols are n/a labels, pairs or composites with no CSV, so their returns cannot be checked
against any market series. Every "our ledger reconciles" claim must carry this denominator.
"""
from __future__ import annotations
import datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

def main():
    conv = json.load(open(os.path.join(DOCS, "convention_recompute__paid.json"), encoding="utf-8"))
    strat = conv.get("strategies") or {}
    zero = sorted(k for k, v in strat.items() if not v.get("n_matched"))
    payload = {
        "schema": "price-coverage/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "strategies_total": len(strat),
        "with_zero_matched": len(zero),
        "verifiable": len(strat) - len(zero),
        "pct_unverifiable": round(100.0 * len(zero) / len(strat), 1) if strat else None,
        "ids": zero[:80],
        "note": "no price CSV exists for these symbols (n/a labels, pair/composite symbols); their returns cannot be verified against any market series",
        "consequence": "the fill-convention reconciliation is measured on the verifiable subset only; the rest is UNVERIFIED, not passed",
    }
    json.dump(payload, open(os.path.join(DOCS, "price_coverage.json"), "w", encoding="utf-8"), indent=1)
    print("verifiable %d of %d | unverifiable %d (%.1f%%)"
          % (payload["verifiable"], len(strat), len(zero), payload["pct_unverifiable"]))
    return 0

if __name__ == "__main__":
    sys.exit(main())
