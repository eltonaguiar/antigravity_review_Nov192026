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


# PLAN/tools/ci_anchor_gate.py is a shim that re-exports the authority with
# `CANONICAL = _gate.CANONICAL` after loading tools/ci_anchor_gate.py via
# spec_from_file_location. ast.literal_eval cannot parse that Attribute, so the
# checker must statically resolve the referenced module and read its literal.
SHIM_TMPL = (
    "import importlib.util\n"
    "import os\n"
    "ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n"
    'AUTHORITY = os.path.join(ROOT, "tools", "ci_anchor_gate.py")\n'
    '_spec = importlib.util.spec_from_file_location("_ci_anchor_gate_authority", AUTHORITY)\n'
    "_gate = importlib.util.module_from_spec(_spec)\n"
    "_spec.loader.exec_module(_gate)\n"
    "CANONICAL = _gate.CANONICAL\n"
)


def _write_shim_layout(tmp_path, bench=9.4, verdict="BEATS_BENCHMARK"):
    """Build the PLAN/tools shim + tools/ authority layout the checker resolves."""
    (tmp_path / "tools").mkdir()
    (tmp_path / "PLAN" / "tools").mkdir(parents=True)
    authority = tmp_path / "tools" / "ci_anchor_gate.py"
    authority.write_text(GATE_TMPL % (bench, verdict), encoding="utf-8")
    shim = tmp_path / "PLAN" / "tools" / "ci_anchor_gate.py"
    shim.write_text(SHIM_TMPL, encoding="utf-8")
    return str(shim), str(authority)


def test_resolves_indirect_canonical_shim(tmp_path):
    shim, _ = _write_shim_layout(tmp_path)
    got = parity.extract_canonical((tmp_path / "PLAN" / "tools" / "ci_anchor_gate.py")
                                   .read_text(encoding="utf-8"), shim)
    assert got["PC-09"] == {"bench": 9.4, "verdict": "BEATS_BENCHMARK"}
    assert got["HERMES-N07"]["bench"] == 8.6


def test_shim_local_resolves_and_passes_against_authority(tmp_path):
    shim, authority = _write_shim_layout(tmp_path)
    assert parity.main(["--local", shim, "--upstream-file", authority]) == 0


def test_unresolvable_indirection_is_not_a_pass(tmp_path):
    shim = tmp_path / "shim.py"
    shim.write_text("import os\nCANONICAL = _gate.CANONICAL\n", encoding="utf-8")
    with pytest.raises(ValueError):
        parity.extract_canonical(shim.read_text(encoding="utf-8"), str(shim))
