"""Regression tests for tools/check_anchor_gate_parity.py.

The defect these lock in (t_03784b0c): the anchor gate exists in two repositories and
nothing compared them, so the review copy could assert PC-09 = 11.9 LAGS while the FTE
authority had moved to 10.7 BEATS - the gate then failed the correct hub and passed a
regression. Each test below fails against a checker that reads only one side, or that
treats an unreadable authority as agreement.
"""
import os
import sys

import pytest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import check_anchor_gate_parity as parity  # noqa: E402

GATE_TMPL = (
    "CANONICAL = {\n"
    '    "HERMES-N07": {"bench": 8.6, "verdict": "LAGS_BENCHMARK"},\n'
    '    "PC-09": {"bench": %s, "verdict": "%s"},\n'
    "}\n"
)


def _write(tmp_path, name, bench, verdict="BEATS_BENCHMARK"):
    p = tmp_path / name
    p.write_text(GATE_TMPL % (bench, verdict), encoding="utf-8")
    return str(p)


def test_extracts_canonical_without_importing_the_gate():
    got = parity.extract_canonical(GATE_TMPL % (10.7, "BEATS_BENCHMARK"))
    assert got["PC-09"] == {"bench": 10.7, "verdict": "BEATS_BENCHMARK"}
    assert got["HERMES-N07"]["bench"] == 8.6


def test_missing_canonical_is_an_error_not_an_empty_pass():
    with pytest.raises(ValueError):
        parity.extract_canonical("x = 1\n")


def test_identical_copies_pass(tmp_path):
    local = _write(tmp_path, "local.py", 10.7)
    upstream = _write(tmp_path, "upstream.py", 10.7)
    assert parity.main(["--local", local, "--upstream-file", upstream]) == 0


def test_a_regressed_review_copy_fails_and_names_the_anchor(tmp_path, capsys):
    local = _write(tmp_path, "local.py", 11.9, "LAGS_BENCHMARK")
    upstream = _write(tmp_path, "upstream.py", 10.7)
    rc = parity.main(["--local", local, "--upstream-file", upstream])
    out = capsys.readouterr().out
    assert rc == 1
    assert "PC-09" in out
    assert "11.9" in out and "10.7" in out


def test_an_unreadable_authority_is_UNVERIFIABLE_and_never_a_pass(tmp_path):
    local = _write(tmp_path, "local.py", 10.7)
    rc = parity.main(["--local", local,
                      "--upstream-url", "https://raw.githubusercontent.com/nope/nope/main/x.py"])
    assert rc == 2
