#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cluster statistics for a hub row's own embedded ledger - one mint, two repos.

Why this file exists
--------------------
``clustered_stats()`` in the upstream generator
(``eltonaguiar/findontorontoevents_antigravity.ca``, ``tools/strategy_hub.py``)
bucketed trades on ``entry_ts``/``signal_ts``/``exit_ts``/``entry_utc``/
``exit_utc``. A ledger whose trades carry ``entry_date`` matched no key, so every
trade fell into one empty-day bucket: 24 published rows reported
``n_clusters=1`` while their ledgers spanned up to 361 distinct dates, carried
``t=None`` and could never rank; ``T-ETF-01`` published ``t_iid=-17.89`` on n=2.

Upstream fixed the key list (``_HUB_DAY_KEYS`` now reads ``entry_date`` first
family), added the per-row invariant and the ``n < 30`` trade-level-t floor.
This repo publishes its own hub (``docs/strategies_hub.json``) as a mirror with
review-side restatements, and must mint the same numbers from the same ledgers
without depending on a second checkout at run time. So the minting path below is
**vendored verbatim** from upstream ``tools/strategy_hub.py`` at commit
``c361a77f94042481ff64525fd8e6dd5f1308c772`` (upstream PR #1572):

    * ``_HUB_ENTRY_DAY_KEYS`` / ``_HUB_EXIT_DAY_KEYS`` / ``_HUB_DAY_KEYS``
    * ``_LEDGER_DATE_WITNESS`` (independent date witness)
    * ``T_IID_MIN_N``
    * ``ClusterInvariantError`` / ``ClusterKeyMismatch`` /
      ``assert_cluster_invariant``
    * ``cluster_t_block`` / ``clustered_stats`` / ``overlap_stats`` / ``_dts``
    * ``split_block`` / ``_split_half`` / ``_split_entry_day`` (the fixed
      IS/OOS split and its trade-level-t floor; vendored from upstream PR #1578,
      commit ``54657eba969``, which applies the same floor inside ``row_split``)

Do not "improve" a function here in isolation: ``tests/test_cluster_remint.py``
pins the behaviour upstream's ``tests/test_cluster_count_invariant.py`` pins
(three points on three dates are three clusters), and
``tools/remint_hub_clusters.py`` is the only writer allowed to publish its
output. A key list that falls behind the ledgers is the exact defect this file
exists to prevent - the witness in ``clustered_stats`` fails the build naming the
row and the field instead of shipping a deflated cluster count.
"""
from __future__ import annotations

import datetime as _dt

#: Vendored from: upstream ``tools/strategy_hub.py`` @ c361a77f.
MINTED_FROM_COMMIT = "c361a77f94042481ff64525fd8e6dd5f1308c772"

#: The only evidence keys ``tools/remint_hub_clusters.py`` may write from this
#: module's output. Anything else moving is a tool regression, not data.
PUBLISHED_KEYS = ("t", "t_iid", "t_iid_suppressed", "t_source", "n_clusters",
                  "distinct_entry_dates", "design_effect")

#: Keys a stale overlap block leaves behind when a ledger stops having that
#: shape; the writer must be able to delete them.
OVERLAP_KEYS = ("t_overlap", "n_overlap", "mean_overlap", "overlap_factor",
                "hold_days", "t_clustered_published")


# ---------------------------------------------------------------------------
# Date families (upstream lines 500-520)
# ---------------------------------------------------------------------------
# Every date-stamp family a hub ledger uses, declared ONCE so the cluster
# counter, the invariant below and the OOS split cannot disagree about which key
# carries the date. entry_date was absent from clustered_stats for weeks: every
# date-stamped ledger fell through to one empty-day bucket, so 24 published rows
# reported n_clusters=1 while their trades spanned up to 361 distinct dates,
# lost their clustered t, and sat capped at OBSERVE.
_HUB_ENTRY_DAY_KEYS = ("entry_ts", "signal_ts", "entry_utc", "entry_date")
_HUB_EXIT_DAY_KEYS = ("exit_ts", "exit_utc", "exit_date")
_HUB_DAY_KEYS = _HUB_ENTRY_DAY_KEYS + _HUB_EXIT_DAY_KEYS

# An INDEPENDENT witness of every date field a hub trade can carry. Deliberately
# written out again instead of derived from _HUB_DAY_KEYS: the defect was a
# hand-written key list that had fallen behind the ledgers, and a witness derived
# from that same list could never have caught it. Every witness day must equal the
# day the clustering used, or the build names the row and the field it missed.
_LEDGER_DATE_WITNESS = ("entry_ts", "signal_ts", "entry_utc", "entry_date",
                        "exit_ts", "exit_utc", "exit_date")

# Below this many closed trades a trade-level t is arithmetic, not a
# measurement. T-ETF-01 published t_iid = -17.89 on n = 2.
T_IID_MIN_N = 30

#: Fixed calendar cut the page's IS/OOS cell has always used (upstream
#: ``row_split()``): IS is entry day <= 2018-12-31, OOS is entry day >=
#: 2019-01-01. Declared here so the render, the gate and upstream's generator
#: cannot drift apart on the boundary.
SPLIT_IS_END = "2018-12-31"
SPLIT_OOS_START = "2019-01-01"


# ---------------------------------------------------------------------------
# Invariant (upstream lines 523-574)
# ---------------------------------------------------------------------------
class ClusterInvariantError(Exception):
    """A row reports fewer entry-date clusters than its ledger has dates."""

    def __init__(self, row_id, n_clusters, distinct_entry_dates, n=0):
        self.row_id = row_id
        self.n_clusters = n_clusters
        self.distinct_entry_dates = distinct_entry_dates
        self.n = n
        super().__init__(
            "row %s: n_clusters=%s but the ledger holds %s distinct entry "
            "dates (n=%s trades) - the cluster key missed the date stamp"
            % (row_id, n_clusters, distinct_entry_dates, n))


class ClusterKeyMismatch(ClusterInvariantError):
    """A trade's date sits in a field the clustering key list does not read."""

    def __init__(self, row_id, idx, witness_key, cluster_key, witness_day,
                 cluster_day):
        self.row_id = row_id
        self.idx = idx
        self.witness_key = witness_key
        self.cluster_key = cluster_key
        self.n_clusters = None
        self.distinct_entry_dates = None
        self.n = 0
        Exception.__init__(
            self,
            "row %s: trade %d is dated %r by %s but the cluster key %s produced "
            "%r - the cluster key list has fallen behind the ledger's date stamps"
            % (row_id, idx, witness_day, witness_key, cluster_key, cluster_day))


def assert_cluster_invariant(row_id, n_clusters, distinct_entry_dates, n=0,
                            undated=0):
    """n_clusters <= distinct_entry_dates, enforced per row.

    Two failure modes, both named after the row so the build says WHICH row is
    wrong instead of shipping a silently deflated cluster count:

    * more clusters than dates - impossible unless the day key is fabricated;
    * one cluster over several dates - the defect that shipped (a date family
      absent from the key list collapsed 24 rows / 3,145 trades into one bucket).
    """
    if n_clusters is None:
        return
    _dates = int(distinct_entry_dates or 0)
    _bucket_allowance = 1 if undated else 0
    if n_clusters > _dates + _bucket_allowance:
        raise ClusterInvariantError(row_id, n_clusters, _dates, n)
    if n_clusters <= 1 and _dates > 1:
        raise ClusterInvariantError(row_id, n_clusters, _dates, n)


# ---------------------------------------------------------------------------
# The mint (upstream lines 577-702, 705-771)
# ---------------------------------------------------------------------------
def cluster_t_block(trades, row_id=None, use_overlap=True):
    """Every published significance statistic for one ledger, minted once.

    reclassify_from_trades() (the generator) and tools/remint_hub_clusters.py
    (the repair applied to already-published rows) both call THIS, so the t
    convention cannot be fixed in one place and left broken in the other.
    """
    nets = [float(t["net_pct"]) for t in trades
            if isinstance(t.get("net_pct"), (int, float))]
    if not nets:
        return {}
    n = len(nets)
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t_iid = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    _cs = clustered_stats(trades, row_id=row_id)
    _ov = overlap_stats(trades) if use_overlap else None
    out = {"n": n, "mean_net_pct": round(mean, 4),
           "n_clusters": _cs.get("n_clusters"),
           "design_effect": _cs.get("design_effect"),
           "distinct_entry_dates": _cs.get("distinct_entry_dates"),
           "t_clustered": _cs.get("t_clustered"),
           "day_source": _cs.get("day_source")}
    if _ov and _ov.get("t") is not None:
        t = _ov["t"]
        t_source = ("overlap-adjusted (n_eff=%d of %d, hold %dd vs %dd entry "
                    "gap)" % (_ov["n"], n, _ov["hold_days"],
                              _ov["entry_gap_days"]))
        out.update({
            "t_overlap": round(_ov["t"], 2), "n_overlap": _ov["n"],
            "mean_overlap": round(_ov["mean"], 4),
            "overlap_factor": _ov["factor"], "hold_days": _ov["hold_days"],
            "t_clustered_published": (
                round(_cs["t_clustered"], 2)
                if _cs.get("t_clustered") is not None else None),
        })
    elif _cs.get("t_clustered") is not None:
        t = _cs["t_clustered"]
        t_source = (("entry-date clustered (%s)" % _cs["day_source"])
                    if _cs.get("day_source") else "entry-date clustered")
    else:
        # No clustered t. Say WHY, and never claim "single cluster" when the
        # ledger visibly holds several dates.
        t = None
        if (_cs.get("distinct_entry_dates") or 0) == 0:
            t_source = "trade-level (no trade carries a date)"
        elif _cs.get("n_clusters") == 1:
            t_source = "undefined (single entry-date cluster)"
        else:
            t_source = ("undefined (no variance across %s entry-date clusters)"
                        % _cs.get("distinct_entry_dates"))
    out["t"] = round(t, 2) if t is not None else None
    out["t_exact"] = t
    out["t_source"] = t_source
    if n >= T_IID_MIN_N:
        out["t_iid"] = round(t_iid, 2) if t_iid is not None else None
    else:
        out["t_iid"] = None
        out["t_iid_suppressed"] = (
            "n=%d < %d: a trade-level t is not published on a sample this small"
            % (n, T_IID_MIN_N))
    return out


# ---------------------------------------------------------------------------
# The page's fixed IS/OOS split (upstream ``row_split()`` / ``_half()``)
# ---------------------------------------------------------------------------
def _split_entry_day(t):
    """The entry day a fixed-calendar split reads, over every date family.

    Upstream's original split read ``entry_ts`` only, so a ledger stamped
    ``entry_date`` fell entirely into one half (HERMES-CRYPTO-ALT-CROSS-MOM
    published IS n=0 / OOS n=361 while every trade in its ledger predates
    2019). Read the same entry-day family the cluster count reads.
    """
    for k in _HUB_ENTRY_DAY_KEYS:
        v = t.get(k)
        if v:
            return str(v)[:10]
    return None


def _split_half(xs):
    """(n, mean_net_pct, t) for one half of a book - upstream ``_half()``."""
    v = [x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool)]
    if len(v) < 2:
        return (len(v), None, None)
    m = sum(v) / len(v)
    var = sum((x - m) ** 2 for x in v) / (len(v) - 1)
    return (len(v), round(m, 3),
            round(m / ((var / len(v)) ** 0.5), 2) if var > 0 else None)


def split_block(trades, row_id=None):
    """The page's fixed IS/OOS split, minted from the row's own ledger.

    This is the block behind the ``split`` key in each rendered row's
    ``data-detail`` payload. It used to publish a trade-level t with no floor:
    T-ETF-01 carried ``oos.t = -17.89`` on n=2, where the two marks agree to four
    decimals - the same "arithmetic, not evidence" case the ``t_iid`` floor
    exists to stop, in a different block. A half below ``T_IID_MIN_N`` now
    carries no t and says why in ``t_suppressed``.

    ``row_id`` is accepted for parity with ``cluster_t_block``; this block has no
    cross-row witness because it splits the same ledger the caller already holds.
    """
    is_, oos = [], []
    for t in trades or []:
        if not isinstance(t, dict) or not isinstance(t.get("net_pct"), (int, float)):
            continue
        day = _split_entry_day(t)
        if day is None:
            continue                      # undated: neither half can claim it
        if day <= SPLIT_IS_END:
            is_.append(float(t["net_pct"]))
        elif day >= SPLIT_OOS_START:
            oos.append(float(t["net_pct"]))
    ni, mi, ti = _split_half(is_)
    no, mo, to = _split_half(oos)
    if ni < 2 and no < 2:
        return None
    out = {"is": {"n": ni, "mean": mi, "t": ti},
           "oos": {"n": no, "mean": mo, "t": to}}
    for side, n, t in (("is", ni, ti), ("oos", no, to)):
        if t is not None and n < T_IID_MIN_N:
            out[side]["t"] = None
            out[side]["t_suppressed"] = (
                "n=%d < %d: a trade-level t is not published on a sample this small"
                % (n, T_IID_MIN_N))
    return out


def clustered_stats(trades, row_id=None):
    """Trade-level t, entry-date clustered t, and the cluster count.

    Six FX pairs opened on the same day are one dollar bet, not six observations.
    The trade-level t assumes independence and inflates by roughly sqrt(pairs per
    date); clustering on the entry date takes each date's mean return and runs the
    t across dates, which is the number the ladder has to read. Design effect
    (n / clusters) says how many trades one real episode was worth.
    """
    pairs = []
    day_keys = []
    days = []
    witness_days = []
    for _i, t in enumerate(trades):
        if not isinstance(t.get("net_pct"), (int, float)):
            continue
        # ENTRY families first, EXIT families only when the ledger carries no
        # entry date at all. The previous order read exit_ts before entry_utc and
        # read no date key that it did not list: a ledger stamped entry_date
        # collapsed into one "" cluster even though every trade had a date. A
        # trade with no date in ANY family gets its own undated bucket rather
        # than being silently folded in with the dated ones.
        _k = next((k for k in _HUB_DAY_KEYS if t.get(k)), None)
        _w = next((k for k in _LEDGER_DATE_WITNESS if t.get(k)), None)
        day_keys.append(_k)
        day = str(t.get(_k))[:10] if _k else ""
        wday = str(t.get(_w))[:10] if _w else ""
        if day != wday:
            raise ClusterKeyMismatch(row_id, _i, _w, _k, wday, day)
        days.append(day)
        witness_days.append(wday)
        pairs.append((day, float(t["net_pct"])))
    if not pairs:
        return {}

    def _t(xs):
        if len(xs) < 2:
            return None
        mu = sum(xs) / len(xs)
        var = sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)
        return mu / ((var / len(xs)) ** 0.5) if var > 0 else None

    by_day = {}
    for day, v in pairs:
        by_day.setdefault(day, []).append(v)
    day_means = [sum(v) / len(v) for v in by_day.values()]
    n, k = len(pairs), len(day_means)
    # The dominant stamp kind is what the label reports: a ledger stamped in
    # UTC is still entry-date clustered, but the reader deserves to know which
    # key produced the dates.
    _known = [x for x in day_keys if x]
    day_source = max(set(_known), key=_known.count) if _known else None
    distinct_entry_dates = len({d for d in witness_days if d})
    undated = sum(1 for d in witness_days if not d)
    # n_clusters <= distinct_entry_dates, per row, with the row id in the error.
    assert_cluster_invariant(row_id, k, distinct_entry_dates, n, undated)
    return {"n": n, "n_clusters": k,
            "t_iid": _t([v for _, v in pairs]), "t_clustered": _t(day_means),
            "day_source": day_source,
            "distinct_entry_dates": distinct_entry_dates,
            "undated_trades": undated,
            "design_effect": round(n / k, 2) if k else None}


def overlap_stats(trades):
    """Non-overlapping effective sample for ledgers that re-enter daily.

    The same-day cluster guard in clustered_stats treats trades entering on one
    date as one bet. It cannot see the other way a ledger inflates n: a rule that
    holds 21 trading days and re-enters EVERY day gets 1,859 trades on 1,859
    distinct entry dates, so every date is its own cluster and design_effect
    reads 1.0 - while consecutive trades share 20 of their 21 holding days. The
    t across them (HERMES-CRYPTO-MTF20-50 published 14.49) is arithmetic over
    ~21 copies of the same bet.

    Returns None unless the ledger really is that shape: dated trades, every
    entry date distinct, and median hold > 2x the median entry gap. Otherwise
    the existing entry-date clustering already covers it.
    """
    rows = []
    for t in trades or []:
        if not isinstance(t.get("net_pct"), (int, float)):
            continue
        e = _dts(t.get("entry_ts") or t.get("signal_ts") or t.get("entry_utc"))
        x = _dts(t.get("exit_ts") or t.get("exit_utc"))
        if e is None or x is None:
            continue
        rows.append((e, x, float(t["net_pct"])))
    if len(rows) < 20:
        return None
    rows.sort(key=lambda r: (r[0], r[1]))
    # Collapse to one observation per ENTRY DATE first: six pairs opened on one
    # date are one bet, and a ledger with a few same-day batches is still
    # daily-re-entering (HEN-TAC-EQ-MOM12: 1,126 dates for 1,191 trades, 28d hold
    # vs 11d gap). Requiring every date to be unique let those rows through.
    by_day = {}
    for e, x, p in rows:
        by_day.setdefault(e.date(), []).append((x, p))
    if len(by_day) < 20:
        return None
    series = []                          # (entry date, median hold, day mean)
    holds_all = []
    for d in sorted(by_day):
        legs = by_day[d]
        holds_all.extend((x.date() - d).days for x, _p in legs if (x.date() - d).days > 0)
        hs = sorted((x.date() - d).days for x, _p in legs if (x.date() - d).days > 0)
        series.append((d, hs[len(hs) // 2] if hs else 0,
                       sum(p for _x, p in legs) / len(legs)))
    if not holds_all:
        return None
    holds_all.sort()
    hold = holds_all[len(holds_all) // 2]
    gaps = sorted((series[i][0] - series[i - 1][0]).days for i in range(1, len(series)))
    gaps = [g for g in gaps if g > 0]
    if not gaps or hold < 3:
        return None
    gap = gaps[len(gaps) // 2]
    if hold <= 2 * gap:
        return None                      # legs do not meaningfully overlap
    keep, last = [], None
    for d, _h, p in series:
        if last is None or (d - last).days >= hold:
            keep.append(p)
            last = d
    if len(keep) < 10:
        return None
    mu = sum(keep) / len(keep)
    var = sum((v - mu) ** 2 for v in keep) / (len(keep) - 1)
    return {"n": len(keep), "mean": mu, "t": mu / ((var / len(keep)) ** 0.5) if var > 0 else None,
            "hold_days": hold, "entry_gap_days": gap,
            "factor": round(hold / gap, 1), "legs": keep}


# ---------------------------------------------------------------------------
# Timestamp parser the overlap guard uses (upstream lines 3257-3265)
# ---------------------------------------------------------------------------
def _dts(x):
    s = str(x or "").replace("Z", "+00:00")
    try:
        return _dt.datetime.fromisoformat(s)
    except ValueError:
        try:
            return _dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
