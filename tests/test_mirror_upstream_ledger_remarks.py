"""FU-01's re-mark: the mirror adopts a moved fill only when adjudicated.

The mirror's key is (strategy_id, entry date, exit date). A same-day TIME exit
whose exit price moved upstream keeps that key, so it is neither an added, an
advanced nor a dropped row. Before 2026-12-08 the tool refused with "differ
outside the delta"; a blind merge would have dropped the reviewed fill instead.

These tests pin the contract:
  * a re-mark is a refusal by default (the guard stays fail-closed);
  * with --adopt-remarks <id> the same trade is replaced once, not duplicated;
  * only exit_px/gross_pct/net_pct may move - a changed side, date or entry price
    is a different trade and still refuses;
  * the reviewed record's trade_id survives the replacement, so the trade log
    stays addressable.
"""
import copy
import importlib.util
import json
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "tools", "mirror_upstream_ledger.py")


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("mirror_upstream_ledger", TOOL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def trade(exit_px=81.589996, gross=-2.1351, net=-2.1951, side="LONG",
          entry="2026-12-07", exit_="2026-12-07", entry_px=83.370003,
          symbol="CL=F", trade_id=None):
    t = {"symbol": symbol, "side": side, "signal_ts": "2026-12-04",
         "entry_ts": entry, "entry_px": entry_px, "exit_ts": exit_,
         "exit_px": exit_px, "exit_reason": "TIME", "cost_bps_rt": 6,
         "gross_pct": gross, "net_pct": net, "tier": "BACKTEST"}
    if trade_id:
        t["trade_id"] = trade_id
    return t


STALE = trade(exit_px=84.129997, gross=0.9116, net=0.8516)   # reviewed vintage
FRESH = trade()                                              # upstream re-mark


def hub_with(trades, sid="FU-01", n=None):
    return {"closed_trade_count": n if n is not None else len(trades),
            "strategies": [{"id": sid, "status": "OBSERVE",
                            "evidence": {"n": n if n is not None else len(trades),
                                         "trades": trades}}]}


def test_remark_is_a_refusal_by_default(mod):
    with pytest.raises(SystemExit) as exc:
        mod.diff_payload(hub_with([FRESH]), hub_with([STALE]))
    msg = str(exc.value)
    assert "re-marked fill" in msg
    assert "--adopt-remarks FU-01" in msg


def test_adjudicated_remark_is_one_pair(mod):
    d = mod.diff_payload(hub_with([FRESH]), hub_with([STALE]), adopt_remarks={"FU-01"})
    assert list(d) == ["FU-01"]
    pairs = d["FU-01"]["remarks"]
    assert len(pairs) == 1
    rev_rec, up_rec = pairs[0]
    assert rev_rec["exit_px"] == 84.129997
    assert up_rec["exit_px"] == 81.589996


def test_merge_replaces_the_fill_once_and_never_duplicates(mod):
    pairs = mod.remark_pairs([FRESH], [STALE])
    merged, stats = mod.merge_trades([FRESH], [STALE], pairs)
    assert len(merged) == 1
    assert merged[0]["exit_px"] == 81.589996
    assert merged[0]["gross_pct"] == -2.1351
    assert stats["re_marked"] == 1
    assert stats["added"] == 0 and stats["dropped"] == 0


def test_new_trades_still_merge_alongside_an_adjudicated_remark(mod):
    new = trade(entry="2026-12-08", exit_="2026-12-08", exit_px=5.6205,
                gross=-0.5837, net=-0.6437, entry_px=5.6535, symbol="HG=F")
    pairs = mod.remark_pairs([FRESH, new], [STALE])
    merged, stats = mod.merge_trades([FRESH, new], [STALE], pairs)
    assert len(merged) == 2
    assert stats["re_marked"] == 1 and stats["added"] == 1


def test_changed_side_is_never_paired_as_a_remark(mod):
    """A side change is a different trade, so it is a delta - not a silent re-mark."""
    other = trade(exit_px=84.129997, gross=0.9116, net=0.8516, side="SHORT")
    assert mod.remark_pairs([FRESH], [other]) == []
    d = mod.diff_payload(hub_with([FRESH]), hub_with([other]))
    assert list(d) == ["FU-01"] and d["FU-01"]["remarks"] == []
    merged, stats = mod.merge_trades([FRESH], [other], [])
    # a dropped key plus an added key: upstream's record replaces the review one,
    # and the count is unchanged - the same rule the tool already applied to a
    # trade that genuinely left the ledger
    assert len(merged) == 1 and merged[0]["side"] == "LONG"
    assert stats["added"] == 1 and stats["dropped"] == 1


def test_changed_dates_are_not_a_remark(mod):
    moved = trade(exit_px=84.129997, gross=0.9116, net=0.8516, exit_="2026-12-08")
    assert mod.remark_pairs([FRESH], [moved]) == []


def test_moved_entry_price_is_a_remark(mod):
    # FU-05 on 2026-12-08: same trade_id, entry re-marked 5.6535 -> 5.486.
    stale = trade(exit_px=5.5945, gross=-1.0436, net=-1.1036, entry_px=5.6535)
    fresh = trade(exit_px=5.469, gross=-0.3099, net=-0.3699, entry_px=5.486)
    pairs = mod.remark_pairs([fresh], [stale])
    assert len(pairs) == 1 and pairs[0][1]["entry_px"] == 5.486


def test_lopsided_group_is_not_a_remark(mod):
    # two upstream records on one identity against one reviewed record is an
    # add, not a re-mark
    second = trade(exit_px=80.0, gross=-4.0, net=-4.06)
    assert mod.remark_pairs([FRESH, second], [STALE]) == []


def test_net_pct_rounding_is_not_a_moved_fill(mod):
    rounded = trade(exit_px=81.589996, gross=-2.1351, net=-2.195)
    assert mod.remark_pairs([FRESH], [rounded]) == []


def test_adjudication_does_not_admit_a_different_strategy(mod):
    with pytest.raises(SystemExit):
        mod.diff_payload(hub_with([FRESH]), hub_with([STALE]), adopt_remarks={"FX-02"})


def test_reviewed_trade_id_survives_the_replacement(mod):
    log_row = dict(STALE)
    log_row.update({"trade_id": "buffy:FU-01:13130", "row_id": "FU-01",
                    "entry_utc": "2026-12-07", "exit_utc": "2026-12-07"})
    up_row = dict(FRESH)
    up_row.update({"row_id": "FU-01", "entry_utc": "2026-12-07",
                   "exit_utc": "2026-12-07", "trade_id": "buffy:FU-01:13130"})
    out, n = mod.apply_remarks([log_row], [(log_row, up_row)])
    assert n == 1
    assert out[0]["trade_id"] == "buffy:FU-01:13130"
    assert out[0]["exit_px"] == 81.589996


def test_advanced_exits_do_not_swap_symbols(mod):
    """FX-09 on 2026-12-08: two same-day entries, both exits advance one day.

    The key used to carry no symbol, so the EURUSD advance could be paired with
    the GBPUSD record: the merged hub held EURUSD twice and no GBPUSD at all.
    """
    def t(sym, exit_, px):
        return trade(symbol=sym, entry="2026-12-07", exit_=exit_, exit_px=px,
                     gross=0.5, net=0.46, entry_px=1.0)
    up = [t("EURUSD=X", "2026-12-08", 1.01), t("GBPUSD=X", "2026-12-08", 1.02)]
    rev = [t("EURUSD=X", "2026-12-07", 1.005), t("GBPUSD=X", "2026-12-07", 1.015)]
    merged, stats = mod.merge_trades(up, rev, [])
    assert len(merged) == 2
    assert sorted(x["symbol"] for x in merged) == ["EURUSD=X", "GBPUSD=X"]
    assert {x["exit_ts"] for x in merged} == {"2026-12-08"}
    assert stats["advanced"] == 2 and stats["added"] == 0
    assert len(set(json.dumps(x, sort_keys=True) for x in merged)) == 2


def test_no_duplicate_records_after_a_mixed_merge(mod):
    """A re-mark plus an advance in one row leaves one record per trade."""
    def t(sym, entry, exit_, px, net):
        return trade(symbol=sym, entry=entry, exit_=exit_, exit_px=px,
                     gross=net + 0.06, net=net, entry_px=1.0)
    up = [t("EURUSD=X", "2026-12-07", "2026-12-08", 1.01, 0.46),
          t("GBPUSD=X", "2026-12-07", "2026-12-08", 1.02, 0.5)]
    rev = [t("EURUSD=X", "2026-12-07", "2026-12-07", 1.005, 0.4),
           t("GBPUSD=X", "2026-12-07", "2026-12-07", 1.015, 0.45)]
    pairs = mod.remark_pairs(up, rev)
    merged, stats = mod.merge_trades(up, rev, pairs)
    assert len(merged) == 2
    assert len({json.dumps(x, sort_keys=True) for x in merged}) == 2


def test_review_side_symbol_attribution_is_not_a_delta(mod):
    """Upstream names the fill ``proxy``; the review side resolved ``symbol``."""
    up = trade()
    up.pop("symbol")
    up["proxy"] = "CL=F"
    rev = dict(up)
    rev.update({"symbol": "CL=F", "symbol_role": "traded_proxy", "symbol_source": "proxy"})
    assert mod.trade_key(up) == mod.trade_key(rev)
    assert mod.diff_payload(hub_with([up]), hub_with([rev])) == {}
    merged, stats = mod.merge_trades([up], [rev], [])
    assert merged == [rev] and stats["added"] == 0 and stats["dropped"] == 0


def test_re_mark_is_found_across_proxy_and_symbol_keys(mod):
    up = trade(exit_px=81.589996, gross=-2.1351, net=-2.1951)
    up.pop("symbol"); up["proxy"] = "CL=F"
    rev = trade(exit_px=84.129997, gross=0.9116, net=0.8516)   # carries "symbol"
    pairs = mod.remark_pairs([up], [rev])
    assert len(pairs) == 1 and pairs[0][1]["exit_px"] == 81.589996


def test_unchanged_rows_are_left_byte_identical(mod):
    same = copy.deepcopy(FRESH)
    m = mod.merge_trades([same], [same], [])
    assert m[1] == {"added": 0, "advanced": 0, "dropped": 0, "re_marked": 0,
                    "attribution_carried": 0}
    assert m[0] == [same]
