"""Pins for the hub freshness field and the identity gate.

The defect: commit a84cb76 rewrote every ``benchmark`` block, added
``class_benchmarks`` and recomputed every verdict at 06:53:11Z while the only
top-level stamp, ``generated_at``, stayed at 00:26:58Z. The file's content was
newer than the date it advertised; the compensating stamp lived inside
``benchmark_provenance`` where no consumer reads it.

These tests pin every layer of the fix:

* the published hub carries a freshness field that is >= its content change and
  >= ``generated_at``;
* ``advance()`` is monotonic - a rewrite whose clock is behind an existing stamp
  never publishes a regression;
* a rewrite that changes content but preserves the old stamp FAILS, which is the
  a84cb76 shape;
* each content writer (class-benchmark regen, upstream mirror, gate repair)
  advances the field;
* the identity (generator commit/blob/map/panels) matches the pins and
  re-derives from the committed bytes, LF-normalised so Windows and Linux agree.
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "PLAN", "tools"))

import hub_freshness as HF            # noqa: E402
import regen_class_benchmarks as REGEN  # noqa: E402
import mirror_upstream_ledger as MIRROR  # noqa: E402
import gate_pbo_dsr as GATE             # noqa: E402
import check_hub_freshness as CHECK     # noqa: E402

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
PINS = os.path.join(ROOT, "tools", "hub_identity_pins.json")

_CACHE = {}


def load_hub():
    """Load the 40 MB hub once per process (several tests read it)."""
    if "hub" not in _CACHE:
        with open(HUB, encoding="utf-8") as fh:
            _CACHE["hub"] = json.load(fh)
    return _CACHE["hub"]


def load_pins():
    with open(PINS, encoding="utf-8") as fh:
        return json.load(fh)


def mini_hub(generated="2026-12-08T00:26:58+00:00", regenerated=None):
    doc = {
        "protocol": "strategy-record/v1",
        "generated_at": generated,
        "strategies": [{"id": "X", "status": "CANDIDATE", "evidence": {"n": 3}}],
        "class_benchmarks": {"EQUITY": {"series": "SPY"}},
        "benchmark_provenance": {
            "generator_commit": "327c7dac6a3ae3709b1fc3629e054da585d20e06",
            "generator_blob_sha1": "ecbde15944dd959b32f37d8c486b921fbf92918f",
            "map_sha256": "d41c1eae900140f976b64477c925a79b832464e1275f9f5c4e3a7233b19579d7",
            "panels": {"SPY_1d.csv": "0d2552d6081349995f257b79e0b9f04d918f72265766c2630fe88eb52264cbf8"},
            "regenerated_at": "2026-12-08T06:53:11+00:00",
        },
        "mirror": {"mirrored_at": "2026-12-08T00:26:58+00:00"},
    }
    if regenerated is not None:
        doc["regenerated_at"] = regenerated
    return doc


# --------------------------------------------------------------------------
# the published artifact
# --------------------------------------------------------------------------
def test_published_hub_has_a_coherent_freshness_field():
    hub = load_hub()
    assert HF.freshness_errors(hub) == [], HF.freshness_errors(hub)
    assert HF.parse_ts(hub["regenerated_at"]) >= HF.parse_ts(hub["generated_at"])


def test_published_hub_freshness_is_at_least_the_benchmark_rewrite():
    hub = load_hub()
    rewritten = HF.parse_ts(hub["benchmark_provenance"]["regenerated_at"])
    # the class-benchmark rewrite that a84cb76 landed
    assert rewritten == HF.parse_ts("2026-12-08T06:53:11+00:00")
    assert HF.parse_ts(hub["regenerated_at"]) >= rewritten
    # What a rewrite must advance is the freshness field. `generated_at` is the
    # ledger-generation clock: a later hub generation legitimately moves it past
    # this rewrite, so "generated_at is older than the benchmark stamp" was a
    # snapshot of the a84cb76 repair, not an invariant (it failed the first time
    # the hub was regenerated afterwards - the 106,785 mirror run).
    assert HF.parse_ts(hub["generated_at"]) <= HF.parse_ts(hub["regenerated_at"])


def test_published_hub_identity_matches_the_pins():
    assert os.path.exists(PINS), "tools/hub_identity_pins.json is the expected identity"
    assert HF.identity_errors(load_hub(), load_pins()) == []


def test_published_hub_identity_reproduces_from_committed_bytes():
    errors = HF.input_sha_errors(load_hub(), ROOT)
    assert errors == [], errors


def test_identity_key_is_a_hash_not_a_clock():
    hub = load_hub()
    before = HF.identity_key(hub)
    restamped = dict(hub, generated_at="2020-01-01T00:00:00+00:00",
                     regenerated_at="2030-01-01T00:00:00+00:00")
    assert HF.identity_key(restamped) == before


def test_gate_passes_on_the_published_hub():
    args = argparse.Namespace(hub=HUB, pins=PINS, base=None, check_inputs=True,
                              expect_generator_commit=None,
                              expect_generator_blob_sha1=None)
    errors, summary = CHECK.check(load_hub(), args)
    assert errors == [], errors
    assert summary["identity_key"] == HF.identity_key(load_hub())


HUB_WRITERS = (
    "tools/mirror_upstream_ledger.py",        # generated_at + regenerated_at
    "tools/regen_class_benchmarks.py",        # benchmark half
    "tools/gate_pbo_dsr.py",                  # row status demotions
    "tools/remint_hub_dsr.py",                # evidence.dsr
    "tools/reconcile_dsr_gate_status.py",     # restored/demoted statuses
    "tools/remint_hub_clusters.py",           # t family
    "tools/cost_basis_restatement.py",        # declared-cost repricing
)


def test_every_hub_writer_advances_the_freshness_field():
    """Every tool that rewrites docs/strategies_hub.json must advance the stamp.

    A writer that changes the artifact and leaves the old date behind is the
    a84cb76 defect; the CI gate would fail the next run of that tool, so the
    ownership table has to stay true. If you add a writer, add it here.
    """
    for rel in HUB_WRITERS:
        src = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert "hub_freshness" in src, "%s does not import hub_freshness" % rel
        assert "HF.advance(" in src, "%s never calls HF.advance()" % rel


# --------------------------------------------------------------------------
# monotonic advance
# --------------------------------------------------------------------------
def test_advance_moves_forward():
    doc = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
    assert HF.advance(doc, "2026-12-08T07:10:00+00:00") == "2026-12-08T07:10:00+00:00"


def test_advance_never_regresses_when_the_clock_is_behind():
    doc = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
    assert HF.advance(doc, "2026-12-08T06:00:00+00:00") == "2026-12-08T06:53:11+00:00"
    assert HF.advance(doc, "2026-12-07T23:00:00+00:00") == "2026-12-08T06:53:11+00:00"


def test_stamp_block_sits_at_the_head_of_the_document():
    """A freshness field the served copy cannot reach is not a freshness field.

    The state page probes the served hub with ``Range: bytes=0-262143`` and a
    human reads the first screen, so a stamp appended after 40 MB of rows is
    invisible to both. ``advance()`` must place it beside ``generated_at``.
    """
    doc = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
    doc["gate_applied_at"] = "2026-12-08T09:00:00+00:00"
    # the shape json.dumps produces when a writer assigns new keys after load
    for key in ("regenerated_at", "gate_applied_at"):
        doc[key] = doc.pop(key)
    assert list(doc)[-1] == "gate_applied_at"
    HF.advance(doc, "2026-12-08T12:00:00+00:00")
    keys = list(doc)
    after = keys.index("generated_at") + 1
    assert keys[after] == "regenerated_at", keys
    assert keys[after + 1] == "gate_applied_at", keys
    assert '"regenerated_at"' in json.dumps(doc, indent=1)[:4096]
    assert HF.freshness(doc) == doc["regenerated_at"]


def test_published_hub_freshness_is_inside_the_served_head_window():
    with open(HUB, encoding="utf-8") as fh:
        head = fh.read(262144)
    assert '"generated_at"' in head
    match = re.search(r'"regenerated_at"\s*:\s*"([^"]+)"', head)
    assert match, "regenerated_at is not in the first 262144 bytes the state page reads"
    hub = load_hub()
    assert match.group(1) == hub["regenerated_at"]
    assert HF.freshness(hub) == hub["regenerated_at"]


def test_head_window_gate_bites_when_the_stamp_is_out_of_range():
    tmp = tempfile.mkdtemp(prefix="hubfresh-head-")
    try:
        path = os.path.join(tmp, "hub.json")
        doc = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
        doc["regenerated_at"] = doc.pop("regenerated_at")  # the tail-append shape
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(doc, indent=1) + "\n")
        assert CHECK.head_window_errors(path) == []
        cut = open(path, encoding="utf-8").read().index('"regenerated_at"')
        errs = CHECK.head_window_errors(path, window=cut)
        assert errs and "range request" in errs[0], errs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_advance_is_never_older_than_generated_at():
    doc = mini_hub(generated="2026-12-08T09:00:00+00:00", regenerated=None)
    assert HF.advance(doc, "2026-12-08T08:00:00+00:00") == "2026-12-08T09:00:00+00:00"


def test_freshness_errors_name_a_missing_field():
    doc = mini_hub()
    doc.pop("regenerated_at", None)
    errors = HF.freshness_errors(doc)
    assert any("regenerated_at is missing" in e for e in errors)


def test_freshness_errors_name_a_regression():
    doc = mini_hub(regenerated="2026-12-08T00:00:00+00:00")
    errors = HF.freshness_errors(doc)
    assert any("older than generated_at" in e for e in errors)


def test_freshness_errors_name_a_benchmark_rewrite_that_did_not_advance():
    doc = mini_hub(regenerated="2026-12-08T06:00:00+00:00")  # before the 06:53 rewrite
    errors = HF.freshness_errors(doc)
    assert any("did not advance the hub" in e for e in errors)


# --------------------------------------------------------------------------
# content changed vs stamp advanced
# --------------------------------------------------------------------------
def test_content_changed_with_a_preserved_stamp_fails():
    before = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
    after = json.loads(json.dumps(before))
    after["strategies"][0]["status"] = "ELIMINATED"      # the a84cb76 shape
    after["class_benchmarks"]["BOND"] = {"series": "TLT"}
    errors = HF.advance_errors(before, after)
    assert errors and "did not advance" in errors[0]


def test_content_changed_with_an_advanced_stamp_passes():
    before = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
    after = json.loads(json.dumps(before))
    after["strategies"][0]["status"] = "ELIMINATED"
    HF.advance(after, "2026-12-08T07:30:00+00:00")
    assert HF.advance_errors(before, after) == []


def test_a_restamp_is_not_a_content_change():
    before = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
    after = json.loads(json.dumps(before))
    after["generated_at"] = "2026-12-08T08:00:00+00:00"
    after["regenerated_at"] = "2026-12-08T08:00:00+00:00"
    after["mirror"]["mirrored_at"] = "2026-12-08T08:00:00+00:00"
    after["benchmark_provenance"]["regenerated_at"] = "2026-12-08T08:00:00+00:00"
    assert HF.content_digest(before) == HF.content_digest(after)
    assert HF.advance_errors(before, after) == []


# --------------------------------------------------------------------------
# the writers
# --------------------------------------------------------------------------
def test_class_benchmark_regen_advances_the_freshness_field():
    tmp = tempfile.mkdtemp(prefix="hubfresh-regen-")
    try:
        path = os.path.join(tmp, "hub.json")
        doc = mini_hub(regenerated="2026-12-08T06:53:11+00:00")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
        value = REGEN.write_hub(path, doc, now="2026-12-08T09:15:00+00:00")
        assert value == "2026-12-08T09:15:00+00:00"
        with open(path, encoding="utf-8") as fh:
            written = json.load(fh)
        assert written["regenerated_at"] == "2026-12-08T09:15:00+00:00"
        assert HF.freshness_errors(written) == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_mirror_writer_sets_both_stamps_and_keeps_a_newer_freshness_value():
    doc = mini_hub(regenerated="2026-12-09T00:00:00+00:00")  # a later benchmark rewrite
    summary = {}
    value = MIRROR.finalise_stamps(doc, summary, now="2026-12-08T10:00:00+00:00")
    assert doc["generated_at"] == "2026-12-08T10:00:00+00:00"
    assert value == "2026-12-09T00:00:00+00:00"          # monotonic, not regressed
    assert summary["regenerated_at"] == value
    assert summary["generated_at"] == doc["generated_at"]


def test_gate_repair_advances_freshness_and_keeps_the_gate_stamp():
    tmp = tempfile.mkdtemp(prefix="hubfresh-gate-")
    try:
        path = os.path.join(tmp, "hub.json")
        doc = mini_hub(generated="2026-12-08T00:26:58+00:00",
                       regenerated="2026-12-08T06:53:11+00:00")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1)
        stamp = "2026-12-08T11:00:00+00:00"
        sources = [{"path": path, "path_name": "hub.json", "key": "strategies",
                    "doc": doc, "rows": doc["strategies"]}]
        verdicts = [{"id": "X", "gated": True, "pass": False, "reasons": ["dsr below 0.95"]}]
        GATE.repair(sources, verdicts, stamp)
        with open(path, encoding="utf-8") as fh:
            written = json.load(fh)
        assert written["gate_applied_at"] == stamp
        assert written["regenerated_at"] == stamp
        assert HF.freshness_errors(written) == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------------
# identity is checkout-independent
# --------------------------------------------------------------------------
def test_lf_normalised_identity_hashes_agree_across_line_endings():
    tmp = tempfile.mkdtemp(prefix="hubfresh-sha-")
    try:
        lf = os.path.join(tmp, "lf.csv")
        crlf = os.path.join(tmp, "crlf.csv")
        text = "Date,Close\n2026-01-02,100.0\n2026-01-03,101.0\n"
        for path, newline in ((lf, "\n"), (crlf, "\r\n")):
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(text.replace("\n", newline))
        assert HF.sha256_file_lf(lf) == HF.sha256_file_lf(crlf)
        assert HF.sha256_bytes(open(lf, "rb").read()) != HF.sha256_bytes(open(crlf, "rb").read())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_regen_input_hashes_are_lf_normalised():
    tmp = tempfile.mkdtemp(prefix="hubfresh-rehash-")
    try:
        panels = os.path.join(tmp, "panels")
        os.makedirs(panels)
        with open(os.path.join(panels, "SPY_1d.csv"), "w", encoding="utf-8", newline="") as fh:
            fh.write("Date,Close\r\n2026-01-02,100.0\r\n")
        mapping = os.path.join(tmp, "map.json")
        with open(mapping, "w", encoding="utf-8", newline="") as fh:
            fh.write('{"classes": {}}\r\n')
        old = (REGEN.PANEL_DIR, REGEN.CLASS_MAP)
        REGEN.PANEL_DIR, REGEN.CLASS_MAP = panels, mapping
        try:
            prov = REGEN.rehash_provenance(mini_hub())
        finally:
            REGEN.PANEL_DIR, REGEN.CLASS_MAP = old
        lf = os.path.join(tmp, "SPY_1d.lf.csv")
        with open(lf, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("Date,Close\n2026-01-02,100.0\n")
        assert prov["panels"]["SPY_1d.csv"] == HF.sha256_file_lf(lf)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    failed = 0
    for name in sorted(n for n in globals() if n.startswith("test_")):
        fn = globals()[name]
        try:
            fn()
            print("ok  ", name)
        except Exception as exc:  # noqa: BLE001 - a test runner prints and counts
            failed += 1
            print("FAIL", name, type(exc).__name__, exc)
    sys.exit(1 if failed else 0)
