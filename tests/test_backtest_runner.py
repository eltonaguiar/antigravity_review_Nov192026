#!/usr/bin/env python3
"""Tests for tools/backtest_runner.py.

Synthetic ledgers exercise the four things that can silently go wrong:
  * the IS/OOS split (cut fraction, cutoff date),
  * look-ahead (a trade opened before the cutoff but closed after it must not
    enter IS),
  * the statistics (PF and the one-sample t on hand-computed numbers),
  * validate drift detection (a wrong recorded stat is flagged, a matching one is not).
"""
from __future__ import annotations

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import backtest_runner as BR  # noqa: E402


def trade(entry, exit_, net, symbol="X"):
    return {"symbol": symbol, "entry_ts": entry, "exit_ts": exit_, "net_pct": net}


def ledger(n=50, start_year=2000):
    """50 trades, one every ~30 days, alternating +2 / -1."""
    out = []
    y, m, d = start_year, 1, 1
    for i in range(n):
        # simple monotonic dates: year advances every 12 trades
        year = start_year + i // 12
        month = (i % 12) + 1
        entry = "%04d-%02d-05" % (year, month)
        exit_ = "%04d-%02d-10" % (year, month)
        out.append(trade(entry, exit_, 2.0 if i % 2 == 0 else -1.0))
    return out


# ---------------------------------------------------------------------------
# split correctness
# ---------------------------------------------------------------------------
def test_split_is_chronological_60_40():
    trades = ledger(80)
    split = BR.gated_split(trades)
    assert split is not None
    assert split["cut_frac"] == 0.6
    # cut = int(80*0.6) = 48 -> OOS is the 32 newest trades
    assert len(split["oos_trades"]) == 32
    assert len(split["is_trades"]) == 48  # every IS trade exits before the cutoff
    cutoff = split["cutoff"]
    assert cutoff == trades[48]["entry_ts"][:10]
    assert all(t["entry_ts"] < cutoff for t in split["is_trades"])
    assert all(t["entry_ts"] >= cutoff for t in split["oos_trades"])


def test_split_falls_back_when_60_has_too_few_oos():
    # n=45 -> int(45*0.6)=27 OOS, still >=30 IS but OOS=18 <30 -> fall to 0.5 (OOS 23 <30)
    # ... keep trying: 0.55 -> cut 24 (OOS 21), 0.65 -> cut 29 (OOS 16) ...
    # only 0.5 gives OOS 23; all fail until none -> None for n=45
    assert BR.gated_split(ledger(45)) is None
    # n=60: 0.6 -> cut 36, OOS 24 <30; 0.5 -> cut 30, OOS 30 -> accepted
    split = BR.gated_split(ledger(60))
    assert split is not None and split["cut_frac"] == 0.5


def test_too_few_trades_is_no_split():
    assert BR.gated_split(ledger(39)) is None


# ---------------------------------------------------------------------------
# no look-ahead
# ---------------------------------------------------------------------------
def test_open_trade_never_enters_is():
    trades = ledger(80)
    # this trade opens before the cutoff but closes long after it
    trades[10] = trade("2000-10-20", "2099-01-01", 99.0)
    split = BR.gated_split(trades)
    assert split is not None
    entries = [t["entry_ts"] for t in split["is_trades"]]
    assert "2000-10-20" not in entries
    # it stays in the OOS tail only because it sorts by entry; either way it is
    # never counted as in-sample
    assert split["excluded_is"] == 1
    assert split["cutoff"] not in [t["entry_ts"] for t in split["is_trades"]]


def test_trade_exactly_at_cutoff_exit_is_excluded():
    # exit date == cutoff is NOT < cutoff, so it is dropped from IS
    trades = ledger(80)
    cutoff_entry = trades[48]["entry_ts"][:10]
    trades[5] = trade("2000-05-05", cutoff_entry, 5.0)
    split = BR.gated_split(trades)
    assert split["excluded_is"] == 1
    assert all(t["exit_ts"][:10] < split["cutoff"] for t in split["is_trades"])


# ---------------------------------------------------------------------------
# statistics on known numbers
# ---------------------------------------------------------------------------
def test_stats_pf_and_t_known_numbers():
    vals = [2.0, -1.0, 2.0, -1.0, 2.0]
    st = BR.stats(vals)
    assert st["n"] == 5
    assert st["mean"] == 0.8
    assert st["pf"] == 3.0  # wins 6 / losses 2
    assert st["win_rate"] == 60.0
    sd = math.sqrt(sum((v - 0.8) ** 2 for v in vals) / 4)
    t = 0.8 / (sd / math.sqrt(5))
    assert abs(st["t"] - t) < 1e-3


def test_stats_all_wins_has_no_pf():
    st = BR.stats([1.0, 2.0, 3.0])
    assert st["pf"] is None  # no losses -> undefined, not infinity
    assert st["win_rate"] == 100.0


def test_max_drawdown_known_curve():
    # cumulative: 1, 3, 0, 2, -1 -> peak 3, trough -1 -> dd 4
    assert BR.max_drawdown([1.0, 2.0, -3.0, 2.0, -3.0]) == 4.0
    assert BR.max_drawdown([1.0, 2.0, 3.0]) == 0.0


def test_median_and_per_year():
    trades = [trade("2020-01-01", "2020-01-02", 1.0),
              trade("2020-02-01", "2020-02-02", 3.0),
              trade("2021-01-01", "2021-01-02", -2.0)]
    st = BR.stats([t["net_pct"] for t in trades])
    assert st["median"] == 1.0
    py = BR.per_year(trades)
    assert list(py) == ["2020", "2021"]
    assert py["2020"]["n"] == 2 and py["2020"]["mean"] == 2.0
    assert py["2021"]["n"] == 1


# ---------------------------------------------------------------------------
# validate drift detection
# ---------------------------------------------------------------------------
def _strategy_with_recorded(summary):
    oos = summary["oos"]
    return {
        "id": "T-1",
        "evidence": {
            "n": summary["all"]["n"],
            "mean_net_pct": summary["all"]["mean"],
            "t": summary["all"]["t"],
            "pf": summary["all"]["pf"],
            "winrate_pct": summary["all"]["win_rate"],
        },
        "oos": {
            "cutoff": summary["split"]["cutoff"],
            "is_n": summary["is"]["n"],
            "is_mean": summary["is"]["mean"],
            "is_t": summary["is"]["t"],
            "n": oos["n"],
            "mean_net_pct": oos["mean"],
            "t": oos["t"],
            "pf": oos["pf"],
            "win_rate": oos["win_rate"],
        },
    }


def test_validate_matching_is_clean():
    strat = {"id": "T-1"}
    summary = BR.summarise(strat, {"T-1": ledger(80)})
    recorded = _strategy_with_recorded(summary)
    findings = BR.validate(recorded, summary)
    assert findings  # fields were actually compared
    assert not [f for f in findings if f["drift"]]


def test_validate_detects_drift():
    summary = BR.summarise({"id": "T-1"}, {"T-1": ledger(80)})
    recorded = _strategy_with_recorded(summary)
    recorded["oos"]["mean_net_pct"] += 0.5   # wrong published OOS mean
    recorded["oos"]["n"] += 3                # wrong published OOS count
    recorded["evidence"]["pf"] += 0.25       # wrong published PF
    findings = BR.validate(recorded, summary)
    drift = {(f["block"], f["field"]): f for f in findings if f["drift"]}
    assert ("OOS", "mean_net_pct") in drift
    assert ("OOS", "n") in drift
    assert ("ALL", "pf") in drift
    assert abs(drift[("OOS", "n")]["delta"]) == 3
    assert abs(drift[("OOS", "mean_net_pct")]["delta"] - (-0.5)) < 1e-9


def test_validate_flags_cutoff_mismatch():
    summary = BR.summarise({"id": "T-1"}, {"T-1": ledger(80)})
    recorded = _strategy_with_recorded(summary)
    recorded["oos"]["cutoff"] = "1999-01-01"
    findings = BR.validate(recorded, summary)
    assert any(f["block"] == "SPLIT" and f["field"] == "cutoff" and f["drift"]
               for f in findings)


# ---------------------------------------------------------------------------
# end to end on the CLI
# ---------------------------------------------------------------------------
def test_cli_json_and_validate(tmp_path, capsys):
    import json
    hub = {"strategies": []}
    rows = ledger(80)
    hub["strategies"].append({
        "id": "T-1", "name": "synthetic", "evidence": {"trades": rows},
        "oos": {"cutoff": BR.gated_split(rows)["cutoff"], "n": 20,
                "mean_net_pct": BR.gated_split(rows) and
                BR.stats([t["net_pct"] for t in BR.gated_split(rows)["oos_trades"]])["mean"]},
    })
    hub_path = tmp_path / "hub.json"
    trades_path = tmp_path / "trades.json"
    hub_path.write_text(json.dumps(hub))
    trades_path.write_text(json.dumps(rows))
    rc = BR.main(["T-1", "--hub", str(hub_path), "--trades", str(trades_path),
                  "--validate", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["strategies"][0]["strategy"] == "T-1"
    assert out["validation"]["T-1"]
