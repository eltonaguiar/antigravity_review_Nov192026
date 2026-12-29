#!/usr/bin/env python3
"""Acceptance: a snapshot banner may only quote the PUBLISHED HUB's count.

Measured 2026-12-07: docs/all_trades.csv (a mirror of the upstream repository)
carried 106,781 rows while docs/strategies_hub.json, docs/trade_log.csv and
docs/all_trades.json carried 106,779. The banner read its "current published
hub" number from the CSV, so eight pages told the reader the hub had 106,781
closed trades and that any other count was stale. The banner now reads
closed_trade_count from the hub (cross-checked against the sum of embedded
evidence.n), counts live/paper rows from the hub's own trades, and names the
export's separate vintage instead of quoting it as the hub's.

Cases pin both directions:
  * the hub wins over the export, with the export's row count named separately;
  * a banner quoting the export count is a CHECK failure;
  * a hub whose closed_trade_count disagrees with its own ledgers says so;
  * a builder page with no banner is not a failure (state/readiness carry none).

    python tests/test_snapshot_banner.py   # PASS/FAIL per case, exit 1 on any fail
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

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


def tool():
    path = os.path.join(ROOT, "tools", "snapshot_banner.py")
    spec = importlib.util.spec_from_file_location("snapshot_banner_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fixture(tmp, trades=3, sum_n=None, csv_rows=4, live=1):
    """Write a hub (and optionally an export) into tmp; point the tool at them."""
    strat = [{"id": "S1", "status": "OBSERVE",
              "evidence": {"n": trades if sum_n is None else sum_n,
                           "trades": [{"symbol": "SPY", "tier": "LIVE_PAPER" if i < live else "BACKTEST"}
                                      for i in range(trades)]}}]
    hub = {"generated_at": "2026-12-07T12:03:56Z", "closed_trade_count": trades,
           "strategies": strat}
    hub_path = os.path.join(tmp, "strategies_hub.json")
    json.dump(hub, open(hub_path, "w", encoding="utf-8"))
    ledger_path = os.path.join(tmp, "all_trades.csv")
    with open(ledger_path, "w", encoding="utf-8", newline="") as fh:
        fh.write("strategy_id,symbol,tier\n")
        for i in range(csv_rows):
            fh.write("S1,SPY,%s\n" % ("LIVE_PAPER" if i < live else "BACKTEST"))
    return hub_path, ledger_path


def with_tool(fn):
    def run():
        tmp = tempfile.mkdtemp(prefix="sb-test-")
        try:
            old = None
            mod = tool()
            hub, ledger = fixture(tmp)
            mod.HUB, mod.LEDGER, mod.DOCS = hub, ledger, tmp
            fn(mod, tmp, hub, ledger)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    run.__name__ = fn.__name__
    return run


@with_tool
def hub_count_wins_over_export(mod, tmp, hub, ledger):
    fig = mod.live_figures()
    assert fig["trades"] == 3, "expected the hub's 3, got %r" % (fig["trades"],)
    assert fig["csv_rows"] == 4, "export census should still be reported"
    text = mod.banner_text(fig)
    assert "3 closed trades" in text, text
    assert "4 rows" in text and "different vintage" in text, text
    assert "1 of the 3 ledger rows are live/paper" in text, text


@with_tool
def stale_export_count_is_a_check_failure(mod, tmp, hub, ledger):
    # A page claiming the export's 4 rows as the published hub count must fail.
    page = os.path.join(tmp, "p.html")
    open(page, "w", encoding="utf-8").write(
        '<html><body><div id="snapshot-banner">Current published hub: '
        '<b>1 rows, 4 closed trades</b>; status OBSERVE 1. Only 1 of the 4 ledger '
        'rows are live/paper. Do not quote an older trade count as current.</div></body></html>')
    problems, seen, fig = mod.check(pages=["p.html"])
    assert problems, "a banner quoting the export count must fail"
    assert any("stale trade count" in m for _, m in problems), problems
    # The current banner passes.
    open(page, "w", encoding="utf-8").write(
        '<html><body><div id="snapshot-banner">%s</div></body></html>' % mod.banner_text(fig))
    problems, seen, fig = mod.check(pages=["p.html"])
    assert not problems and seen == ["p.html"], (problems, seen)


@with_tool
def hub_internal_disagreement_is_said_out_loud(mod, tmp, hub, ledger):
    # closed_trade_count 3 but the embedded ledgers sum to 2: the banner must say so.
    mod.HUB, mod.LEDGER = fixture(tmp, trades=3, sum_n=2, csv_rows=3, live=1)
    fig = mod.live_figures()
    assert fig["count_conflict"] == {"closed_trade_count": 3, "sum_evidence_n": 2}, fig["count_conflict"]
    text = mod.banner_text(fig)
    assert "disagrees with the sum of embedded ledgers" in text, text


@with_tool
def builder_page_without_banner_is_not_a_problem(mod, tmp, hub, ledger):
    open(os.path.join(tmp, "state.html"), "w", encoding="utf-8").write("<html><body>no banner</body></html>")
    old = list(mod.EMITTED_BY_BUILDER)
    mod.EMITTED_BY_BUILDER[:] = ["state.html"]
    try:
        problems, seen, fig = mod.check(pages=["state.html"])
    finally:
        mod.EMITTED_BY_BUILDER[:] = old
    assert not problems, problems


@with_tool
def placeholder_is_a_failure(mod, tmp, hub, ledger):
    # overview.html shipped the literal {CANON} because the builder never filled it.
    fig = mod.live_figures()
    open(os.path.join(tmp, "overview.html"), "w", encoding="utf-8").write(
        '<html><body><div id="snapshot-banner">Canonical ledger: <b>3 closed trades</b>, '
        '<b>2 valid</b>. {CANON}</div></body></html>')
    old = list(mod.EMITTED_BY_BUILDER)
    mod.EMITTED_BY_BUILDER[:] = ["overview.html"]
    try:
        problems, seen, fig = mod.check(pages=["overview.html"])
    finally:
        mod.EMITTED_BY_BUILDER[:] = old
    assert any("placeholder" in m for _, m in problems), problems


def main():
    for fn in (hub_count_wins_over_export, stale_export_count_is_a_check_failure,
               hub_internal_disagreement_is_said_out_loud, builder_page_without_banner_is_not_a_problem,
               placeholder_is_a_failure):
        check(fn.__name__, fn)

    fails = [r for r in results if not r[0]]
    for ok, name, msg in results:
        print("%-4s %s%s" % ("PASS" if ok else "FAIL", name, (" - " + msg) if msg else ""))
    print("%d/%d passed" % (len(results) - len(fails), len(results)))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
