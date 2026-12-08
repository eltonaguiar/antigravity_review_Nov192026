#!/usr/bin/env python3
"""The DSR reconciliation must not republish a cluster/t block its ledger refutes.

The defect being pinned (2026-12-08, main b5591ac): the DSR reconciliation merge
ran ``tools/reconcile_dsr_gate_status.py`` against a hub copied from upstream,
whose generator still lacked the cluster-key fix. The tool rewrites status and
status_source and dumps the WHOLE hub, so upstream's pre-fix block rode along:

  * 32 rows published ``n_clusters=1`` while their ledgers held up to 361 entry
    dates (``FX_CARRY_LONG_HIGH_YIELD``, n=414) and lost their clustered ``t``;
  * 0 rows carried ``distinct_entry_dates``;
  * 36 rows republished a ``t_iid`` below the 30-trade floor (``CR-02``, n=13,
    ``t_iid=0.75``).

t_277ff04e restored the numbers; this guard is what keeps the next DSR merge
from taking them away again. The tool mints every row's block from its own
``evidence.trades`` (tools/cluster_mint.py, the same mint the generator uses) and
refuses to write a hub where one disagrees.

Cases
  A detection  -- a hub row publishing n_clusters=1 over N dates is named, with
                  the field-level published -> minted delta
  B refusal    -- the reconcile tool exits 1 and leaves the hub bytes untouched
  C repair     -- --remint-clusters writes the ledger's own block instead of
                  refusing, and the written hub then has no drift
  D baseline   -- the shipped hub reproduces from its ledgers, so the guard is
                  not a blanket refusal
  E real hub   -- the measured b5591ac regression (one cluster over N real dates,
                  t_iid=0.75) is refused by row id, file untouched

Runs standalone (python tests/test_reconcile_cluster_guard.py) and under pytest.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cluster_mint as CM                      # noqa: E402
import reconcile_dsr_gate_status as R          # noqa: E402

DAYS = ("2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08")
NETS = (1.0, -0.5, 2.0, 0.25, -1.25)           # n=5: t_iid withheld, clustered t real


def _trades():
    return [{"entry_date": d, "exit_date": d, "net_pct": v}
            for d, v in zip(DAYS, NETS)]


def _stale_row(rid="CR-02"):
    """A row exactly as the DSR merge imported it: one cluster, no date field."""
    minted = CM.cluster_t_block(_trades(), row_id=rid)
    return {
        "id": rid,
        "status": "CANDIDATE",
        "status_before_gate": "CANDIDATE",
        "status_source": "computed from ledger dsr_0.9000 at N=110",
        "evidence": {
            "n": minted["n"],
            "mean_net_pct": minted["mean_net_pct"],
            "t": None,
            "t_iid": 0.75,                     # below the 30-trade floor
            "t_source": "undefined (single entry-date cluster)",
            "n_clusters": 1,                   # the shipped defect
            "design_effect": float(minted["n"]),
            "dsr": 0.9,
            "dsr_impl": "dsr-v1.0.0",
            "dsr_v": 1.0 / minted["n"],
            "dsr_n": minted["n"],
            "trades": _trades(),
        },
    }


def _hub(rows):
    return {"schema": "review-hub/test", "generated_at": "2026-12-08T00:00:00Z",
            "strategies": rows, "status_counts": {"CANDIDATE": len(rows)}}


def _write_hub(path, hub):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(hub, indent=2) + "\n")


def test_cluster_drift_names_one_cluster_over_n_dates():
    """A: detection, with the row id and the field-level delta."""
    rows = [_stale_row()]
    drift = R.cluster_drift(rows)
    assert len(drift) == 1, drift
    d = drift[0]
    assert d["id"] == "CR-02"
    assert d["delta"]["n_clusters"] == [1, len(DAYS)], d["delta"]
    assert d["delta"]["distinct_entry_dates"] == [None, len(DAYS)], d["delta"]
    assert d["delta"]["t_iid"] == [0.75, None], d["delta"]
    assert d["delta"]["t"] == [None, CM.cluster_t_block(_trades())["t"]], d["delta"]
    assert d["reason"] and "%d distinct entry dates" % len(DAYS) in d["reason"], d["reason"]


def test_reconcile_refuses_to_write_a_stale_cluster_block():
    """B: the tool exits 1 and the hub on disk is byte-identical."""
    with tempfile.TemporaryDirectory() as tmp:
        hub_path = os.path.join(tmp, "strategies_hub.json")
        _write_hub(hub_path, _hub([_stale_row()]))
        before = open(hub_path, "rb").read()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = R.main(["--hub", hub_path])
        text = out.getvalue()
        assert rc == 1, text
        assert "REFUSING TO WRITE" in text, text
        assert "n_clusters=1" in text and "%d distinct entry dates" % len(DAYS) in text, text
        assert "t_iid" in text, text
        assert open(hub_path, "rb").read() == before, "the refused hub was modified"


def test_reconcile_remints_the_block_with_the_flag():
    """C: --remint-clusters publishes the ledger's own block, then writes."""
    with tempfile.TemporaryDirectory() as tmp:
        hub_path = os.path.join(tmp, "strategies_hub.json")
        _write_hub(hub_path, _hub([_stale_row()]))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            R.main(["--hub", hub_path, "--remint-clusters"])
        text = out.getvalue()
        hub = json.load(open(hub_path, encoding="utf-8"))
        ev = hub["strategies"][0]["evidence"]
        assert ev["n_clusters"] == len(DAYS), (ev, text)
        assert ev["distinct_entry_dates"] == len(DAYS), ev
        assert ev.get("design_effect") == 1.0, ev
        assert ev.get("t_iid") is None, "a t_iid below the 30-trade floor was republished"
        assert "n=%d" % len(DAYS) in ev.get("t_iid_suppressed", ""), ev
        assert ev.get("t") is not None, "the clustered t was not restored"
        assert R.cluster_drift(hub["strategies"]) == [], R.cluster_drift(hub["strategies"])



def _corrupt_cluster_block(hub, ids):
    """Republish the exact b5591ac values: one cluster, no date field, t_iid 0.75."""
    hit = []
    for r in hub["strategies"]:
        if r.get("id") not in ids:
            continue
        ev = r["evidence"]
        ev["n_clusters"] = 1
        ev["design_effect"] = float(ev.get("n") or 0)
        ev["t"] = None
        ev["t_source"] = "undefined (single entry-date cluster)"
        ev.pop("t_clustered_published", None)
        ev.pop("distinct_entry_dates", None)
        ev["t_iid"] = 0.75
        ev.pop("t_iid_suppressed", None)
        hit.append(r["id"])
    return hit


def test_the_shipped_b5591ac_regression_is_refused():
    """A/B: the measured regression, on real ledgers - refused by row id."""
    hub = json.load(open(R.HUB, encoding="utf-8"))
    rows = [r for r in hub["strategies"] if (r.get("evidence") or {}).get("trades")]
    ids = []
    for r in rows:
        block = CM.cluster_t_block(r["evidence"]["trades"], row_id=r["id"])
        if (block.get("distinct_entry_dates") or 0) > 1:
            ids.append(r["id"])
        if len(ids) == 3:
            break
    assert len(ids) == 3, "the shipped hub has no multi-date ledgers?"
    assert _corrupt_cluster_block(hub, ids) == ids
    with tempfile.TemporaryDirectory() as tmp:
        hub_path = os.path.join(tmp, "strategies_hub.json")
        _write_hub(hub_path, hub)
        before = open(hub_path, "rb").read()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = R.main(["--hub", hub_path])
        text = out.getvalue()
        assert rc == 1, text
        for rid in ids:
            assert rid in text, (rid, text)
        assert text.count("n_clusters=1 over") == 3, text
        assert open(hub_path, "rb").read() == before, "the refused hub was modified"

def test_shipped_hub_reproduces_from_its_ledgers():
    """D: the guard is not a blanket refusal - the real hub already agrees."""
    hub = json.load(open(R.HUB, encoding="utf-8"))
    drift = R.cluster_drift(hub["strategies"])
    assert drift == [], [d["id"] for d in drift[:10]]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = R.main(["--check"])
    assert rc == 0, out.getvalue()


if __name__ == "__main__":
    cases = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-56s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-56s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    sys.exit(1 if failed else 0)
