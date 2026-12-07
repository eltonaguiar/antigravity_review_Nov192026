#!/usr/bin/env python3
"""AH-2 acceptance: the page's cost claims must equal docs/strategies_hub.json.

The page used to say KYT-01..04 carried cost_bps_rt=0 so "the cost gate is a
no-op for them", and FU_MULTI_TREND carried null. This suite pins the corrected
claims to the hub so a re-typed number cannot come back, and pins the final
verification record to a green run.

    python tests/test_audit_hardening_ah2_claims.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PAGE = os.path.join(ROOT, "docs", "audit_hardening.html")
HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
VER = os.path.join(ROOT, "docs", "audit_hardening_verification.json")
KYT = ("KYT-01", "KYT-02", "KYT-03", "KYT-04")

results = []


def check(name, fn):
    try:
        fn()
    except AssertionError as exc:
        results.append((False, name, str(exc)))
    except Exception as exc:  # noqa: BLE001 - report, do not mask
        results.append((False, name, "%s: %s" % (type(exc).__name__, exc)))
    else:
        results.append((True, name, ""))


def page():
    with open(PAGE, encoding="utf-8") as fh:
        raw = fh.read()
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    import html as _html
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", body)))


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def hub_rows():
    hub = load(HUB)
    return {(r.get("id") or r.get("strategy_id")): r for r in hub["strategies"]}


def case_hub_kyt_costs_are_20():
    rows = hub_rows()
    for rid in KYT:
        assert rid in rows, "hub is missing %s" % rid
        assert rows[rid].get("cost_bps_rt") == 20, (
            "%s cost_bps_rt is %r, expected 20" % (rid, rows[rid].get("cost_bps_rt")))


def case_hub_fu_cost_is_explicit_int():
    val = hub_rows()["FU_MULTI_TREND"].get("cost_bps_rt")
    assert isinstance(val, int) and not isinstance(val, bool), (
        "FU_MULTI_TREND cost_bps_rt is %r; a null must never be read as zero" % (val,))


def case_page_states_kyt_20_and_fu_declared_cost():
    """The page must state the cost the hub declares, not a number somebody typed.

    FU_MULTI_TREND's figure moved from 8 to 10 when its cost basis was audited
    (the engine charges 5 bps per side and the ledger's prices confirm 10 bps
    round trip); reading it from the hub keeps this case from pinning a number
    that a later adjudication legitimately corrects.
    """
    txt = page()
    fu = hub_rows()["FU_MULTI_TREND"]["cost_bps_rt"]
    assert "KYT-01..04 each carry cost_bps_rt=20" in txt, "page does not state KYT cost=20"
    needle = "FU_MULTI_TREND now carries an explicit cost_bps_rt=%d" % fu
    assert needle in txt, "page does not state FU cost=%d (claims: %r)" % (
        fu, re.findall(r"FU_MULTI_TREND now carries[^<]{0,40}", txt))


def case_page_refutes_no_op_claim():
    txt = page()
    assert ("not a no-op" in txt) or ("cost gate is live for them" in txt), \
        "page no longer says the cost gate is live, not a no-op"
    assert "the cost gate is a no-op for them" not in txt.replace(
        'The "zero-cost survivors" claim is false', ""), \
        "the withdrawn no-op assertion survives unrefuted"


def case_page_does_not_claim_zero_cost():
    txt = page()
    for stale in ("cost_bps_rt=0 so", "have cost_bps_rt=0", "FU_MULTI_TREND carries cost_bps_rt = null"):
        assert stale not in txt, "stale AH-2 claim still present: %r" % stale


def case_final_record_is_green():
    ver = load(VER)
    assert ver.get("current_status") == "REMEDIATED_VERIFIED", \
        "record current_status is %r" % ver.get("current_status")
    run = (ver.get("verification_runs") or [])[-1]
    assert run.get("verdict") == "PASS", "final gate did not pass"
    failing = [c["id"] for c in run["checks"] if c["status"] != "PASS"]
    assert not failing, "final gate has failing checks: %r" % failing
    ids = {c["id"] for c in run["checks"]}
    for required in ("ah2_hub_kyt_costs", "ah2_hub_fu_cost_explicit", "ah2_gate_rejects_null"):
        assert required in ids, "record does not carry %s" % required


def case_record_values_match_hub():
    run = load(VER)["verification_runs"][-1]
    rows = hub_rows()
    by_id = {c["id"]: c for c in run["checks"]}
    for rid in KYT:
        actual = by_id["ah2_hub_kyt_costs"]["actual"][rid]
        assert actual == rows[rid]["cost_bps_rt"], \
            "%s: record %r != hub %r" % (rid, actual, rows[rid]["cost_bps_rt"])
    fu = by_id["ah2_hub_fu_cost_explicit"]["actual"]
    assert fu["cost_bps_rt"] == rows["FU_MULTI_TREND"]["cost_bps_rt"], \
        "FU: record %r != hub %r" % (fu["cost_bps_rt"], rows["FU_MULTI_TREND"]["cost_bps_rt"])


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("case_") and callable(fn):
            check(name[len("case_"):], fn)
    width = max(len(n) for _, n, _ in results)
    failed = 0
    for ok, name, msg in results:
        print("%-*s %s%s" % (width, name, "PASS" if ok else "FAIL",
                             "" if ok else "  <- " + msg))
        failed += 0 if ok else 1
    print("\n%d/%d cases passed" % (len(results) - failed, len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
