"""Acceptance tests for the fill-containment basis harness and its panel resolver.

The harness used to assert an exact exclusion COUNT recomputed on whatever ledger it was handed.
The ledger and the local panel move daily, so that assertion FAILED on every run after the vintage
moved, and an empty panel produced the same FAIL as a real formula regression. These cases pin the
three outcomes apart: PASS, FAIL, UNMEASURABLE.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import verify_fill_containment_basis as V
import ledger_reconcile as L


def test_zero_stamped_is_unmeasurable_not_fail():
    status, basis = V.c_basis_check(0, 0)
    assert status == "UNMEASURABLE"
    assert "no fill" in basis


def test_same_vintage_requires_exact_count():
    status, _ = V.c_basis_check(78585, 42161)
    assert status == "PASS"


def test_same_vintage_off_by_one_fails():
    status, _ = V.c_basis_check(78585, 42160)
    assert status == "FAIL"


def test_moved_vintage_uses_ratio_form_and_passes():
    # the real 2026-12-08 measurement: 47,154 of 84,179 stamped fills (share 0.5602)
    status, basis = V.c_basis_check(84179, 47154)
    assert status == "PASS"
    assert "ratio form" in basis


def test_formula_regression_collapsing_the_share_fails():
    # a pre-fix ratio that stopped flagging fills (share -> 0) must not pass
    status, _ = V.c_basis_check(84179, 100)
    assert status == "FAIL"


def test_share_below_majority_fails_even_when_close_to_history():
    status, _ = V.c_basis_check(84179, 38000)  # 0.4514 < 0.50 floor
    assert status == "FAIL"


def test_recorded_basis_is_the_published_claim():
    # "42,161 of 78,585 fills" is quoted verbatim in docs/ledger_reconciliation.json
    # price_reconciliation.fill_containment.withdrawn_claims[1]
    assert V.OLD_BASIS == {"stamped_fills": 78585, "excluded": 42161}


def test_panel_dir_env_override_wins(tmp_path):
    d = tmp_path / "panel"
    d.mkdir()
    os.environ["LEDGER_PANEL_DIR"] = str(d)
    try:
        assert L._panel_dir("adj") == str(d)
    finally:
        del os.environ["LEDGER_PANEL_DIR"]


def test_panel_dir_falls_back_to_home_when_env_unset(tmp_path, monkeypatch):
    os.environ.pop("LEDGER_PANEL_DIR", None)
    home_cand = os.path.join(os.path.expanduser("~"), "diag", "edge", "data")
    got = L._panel_dir("adj")
    if os.path.isdir(home_cand):
        assert got in (home_cand, os.path.join(os.path.dirname(L.ROOT), "diag", "edge", "data"))
    else:
        assert got.endswith(os.path.join("diag", "edge", "data"))


def test_overflagging_formula_fails_the_band():
    # a "pre-fix" formula that flagged 95% of fills is a different defect, not the withdrawn one
    status, _ = V.c_basis_check(84179, 80000)
    assert status == "FAIL"


def test_band_is_symmetric_around_the_recorded_share():
    hist = V.OLD_BASIS["excluded"] / V.OLD_BASIS["stamped_fills"]
    # just inside the band on the high side passes, just outside fails
    hi_ok = int((hist + V.RATIO_BAND - 0.001) * 84179)
    hi_bad = int((hist + V.RATIO_BAND + 0.001) * 84179)
    assert V.c_basis_check(84179, hi_ok)[0] == "PASS"
    assert V.c_basis_check(84179, hi_bad)[0] == "FAIL"
