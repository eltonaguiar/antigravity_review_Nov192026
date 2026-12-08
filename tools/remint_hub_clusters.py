#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-mint and verify the entry-date cluster statistics on the published hub.

Why this exists
---------------
Upstream `clustered_stats()` bucketed trades on `entry_ts`/`signal_ts`/
`exit_ts`/`entry_utc`/`exit_utc`. A ledger whose trades carry `entry_date`
matched no key, so every trade collapsed into one empty-day bucket: 24 published
rows reported `n_clusters=1` while spanning up to 361 distinct dates, carried
`t=None` and could never rank, and `T-ETF-01` published `t_iid=-17.89` on n=2
(the two marks agree to four decimals, so the trade-level ratio is arithmetic,
not evidence).

Upstream fixed the key list, added a per-row cluster invariant and a 30-trade
floor on `t_iid` (PR #1572, commit c361a77f). This repo publishes its own hub of
record - a mirror of upstream's with review-side restatements (declared-cost
basis, price-identity quarantine, review PBO/DSR vintage) - and it is a MANUAL
mirror: the fix never reached `docs/strategies_hub.json`. This tool re-mints the
cluster/t fields from each row's OWN embedded ledger, using the vendored mint in
`tools/cluster_mint.py` (verbatim upstream code), so the review basis is
preserved while the numbers are recomputed.

What it writes (and what it refuses to touch)
---------------------------------------------
`evidence.t`, `t_iid`, `t_iid_suppressed`, `t_source`, `n_clusters`,
`distinct_entry_dates`, `design_effect` - and nothing else on a row. Status,
benchmarks, DSR, price coverage, the quarantine stamps and every review-only
block stay byte-identical; `--apply` re-reads the written hub and fails if any
t-family field still disagrees with the row's own ledger.

The page (`docs/strategies.html`) is upstream's render mirrored here, so the
t column, the `data-t` sort attribute and the five t keys inside each row's
`data-detail` payload are re-rendered from the hub with the builder's own
formatting rules. Every other byte of every row is asserted unchanged, and a
row whose current cell does not match those rules is refused rather than
rewritten. `tools/mirror_upstream_ledger.py --renders` calls this tool after it
copies upstream's render, so a future mirror cannot reintroduce the stale t.

A row whose page n disagrees with its own ledger is NOT skipped: `n=0` over a
ledger with trades publishes "no closed trades" beside them, and an n one trade
behind publishes a mean/PF/win-rate for a ledger that no longer exists. Both fail
(`--check`) and both refuse the rewrite instead of attaching a t to a count that
denies it. Whole rows are upstream's renderer, not this one: the four rows that
said `n=0` (BD-02/BD-04/BD-08/BD-10, `docs/review_2026-12-07/whole_row_rerender.json`)
and the two that lagged by one trade (ET-05/ET-12,
`docs/review_2026-12-07/review_row_rerender.json`) were re-rendered whole from the
hub by `tools/render_review_rows.py`.

The flat summary export (`docs/strategies.json`) carries the same `t` and
`t_source` per row; it is re-minted with the hub.

The fixed IS/OOS split is a THIRD surface on the same page: every row's
`data-detail` carries a `split` block minted by upstream's `row_split()` with no
floor, so `T-ETF-01` published `oos.t = -17.89` on n=2 - the same arithmetic it
withheld from `t_iid`. The split is re-minted from the row's own ledger with the
same 30-trade floor (`cluster_mint.split_block`), the `t_suppressed` reason
rides in the payload, and the visible IS/OOS cell is re-rendered. A split whose
date family missed `entry_date` is corrected at the same time: the block reads
the same entry-day key family the cluster count reads.

Usage
-----
    python tools/remint_hub_clusters.py --check     # gate: exit 1 on any drift
    python tools/remint_hub_clusters.py --apply     # hub + summary + page
    python tools/remint_hub_clusters.py --apply --no-page
    python tools/remint_hub_clusters.py --page-only # re-render the page t fields
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import cluster_mint as CM  # noqa: E402
# The review repo's own implementation of the gated chronological holdout. The
# holdout block is a sub-ledger minted by the SAME clustering code, so it carries
# the same defect: 18 rows publish `oos.cluster_t=None, clusters=1` over up to
# 145 dates. `tools/cost_basis_restatement.py --check` compares the summary's
# `holdout_cluster_t` against THIS function, so publishing its output is the only
# way the two agree without a second implementation.
import cost_basis_restatement as CBR  # noqa: E402
import hub_freshness as HF  # noqa: E402  (owns the hub's freshness stamp)

DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
SUMMARY = os.path.join(DOCS, "strategies.json")
PAGE = os.path.join(DOCS, "strategies.html")
ARTIFACT = os.path.join(DOCS, "review_2026-12-07", "cluster_remint.json")

#: Page fields that restate the minted block. The render carries these five
#: inside `data-detail` (it does not print `distinct_entry_dates`,
#: `t_iid_suppressed` or the overlap block), plus `data-t` and the t cell.
#: `falsifier_state_stale` rides along when the hub marks a row whose published
#: kill-switch text blamed the missing clustered t: the render has no visible
#: slot for it, so the page would otherwise publish "t clause NOT TESTABLE
#: (single entry-date cluster)" beside a real clustered t with no disclosure.
PAGE_KEYS = ("t", "t_iid", "t_source", "n_clusters", "design_effect",
             "falsifier_state_stale")

ROW_RE = re.compile(r"<tr class='row'[\s\S]*?</tr>")

#: A rendered row whose own count disagrees with its ledger is not a row this tool
#: may quietly enrich: the t column describes a ledger the row's `data-n` denies.
#: Two shapes, one rule:
#:   * `n=0` over a ledger with trades - the page says "no closed trades" beside
#:     trades it does not have. The four bond rows (BD-02/04/08/10) shipped this and
#:     were re-rendered whole (docs/review_2026-12-07/whole_row_rerender.json).
#:   * `n` one-or-more trades behind - ET-05 406->407, ET-12 1105->1106 shipped
#:     this and were re-rendered whole (docs/review_2026-12-07/review_row_rerender.json).
#: Both are hard failures here (`audit_page`) and a refusal to rewrite
#: (`rewrite_page`); the artifact reports the ids as `page_rows_predating_ledger` /
#: `page_n_drift`. There is deliberately no allowlist and no "stale count" carve-out:
#: a lagging n is the same defect as a zero n, one trade smaller, and excusing it is
#: how it survived a re-mint that had already restored 237 rows' cluster statistics.
#: Whole rows are re-rendered by `tools/render_review_rows.py`, not by this tool.


def _row_predates_ledger(detail, ev):
    """The rendered row still says n=0 while its ledger now has trades."""
    return (detail.get("n") or 0) == 0 and (ev.get("n") or 0) > 0


def _row_n_disagrees(detail, ev):
    """The rendered n is not the ledger's n (a zero, or a lagging count)."""
    return ((detail.get("n") or 0) != (ev.get("n") or 0)
            and not _row_predates_ledger(detail, ev))
DETAIL_RE = re.compile(r" data-detail='([\s\S]*?)' data-q='")
DATAT_RE = re.compile(r" data-t='([^']*)'")
NUMTD_RE = re.compile(r"<td class='num'>(.*?)</td>", re.S)
TAG_RE = re.compile(r"<tr class='row'[\s\S]*?>")

#: The stale-cause marker upstream stamps on a row whose published falsifier
#: text predates the re-minted t. This tool does not re-rank: it only marks the
#: row, so a reader is never told a kill switch is untestable when it is not.
STALE_NOTE = ("t re-minted from the ledger's own entry dates; the published "
              "falsifier_state predates it and is NOT re-evaluated in this "
              "commit (re-rank deferred for review - see "
              "docs/review_2026-12-07/cluster_remint.json)")


# ---------------------------------------------------------------------------
# file shape helpers - a rewrite must not turn every unrelated row into a diff
# ---------------------------------------------------------------------------
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _shape(path):
    """(indent, crlf, trailing_newline, ensure_ascii) that reproduce the file."""
    raw = open(path, "rb").read()
    head = raw[:8192]
    lines = head.decode("utf-8", "replace").split("\n")
    indent = (len(lines[1]) - len(lines[1].lstrip(" "))) if len(lines) > 1 else 1
    crlf = b"\r\n" in head
    trailing = raw.endswith(b"\n")
    payload = json.loads(raw.decode("utf-8"))
    for ascii_mode in (True, False):
        text = json.dumps(payload, ensure_ascii=ascii_mode, indent=indent or 1)
        if crlf:
            text = text.replace("\n", "\r\n")
        if trailing and not text.endswith(("\n", "\r\n")):
            text += "\r\n" if crlf else "\n"
        if text.encode("utf-8") == raw:
            return (indent or 1), crlf, trailing, ascii_mode
    raise SystemExit("%s: cannot reproduce this file's byte shape - refusing to "
                     "rewrite it" % path)


def _dump_like(obj, indent, crlf, trailing, ascii_mode):
    text = json.dumps(obj, ensure_ascii=ascii_mode, indent=indent)
    if crlf:
        text = text.replace("\n", "\r\n")
    if trailing and not text.endswith(("\n", "\r\n")):
        text += "\r\n" if crlf else "\n"
    return text


def _write_atomic(path, text, tries=6):
    tmp = os.path.join(os.path.dirname(path),
                       ".%s.tmp-%d" % (os.path.basename(path), os.getpid()))
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    last = None
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:            # indexer / scanner lock on Windows
            last = exc
            time.sleep(0.4 * (i + 1))
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise last


def write_shaped(path, payload):
    """Write `payload` in `path`'s existing byte shape. Returns the new sha."""
    indent, crlf, trailing, ascii_mode = _shape(path)
    _write_atomic(path, _dump_like(payload, indent, crlf, trailing, ascii_mode))
    return sha(path)


# ---------------------------------------------------------------------------
# the independent date witness
# ---------------------------------------------------------------------------
def distinct_entry_dates(trades):
    """Distinct dates over every family a ledger stamps, computed independently.

    Deliberately written out again instead of importing the mint's key list: the
    defect was a hand-written key list that fell behind the ledgers, and a
    witness derived from that same list could never have caught it.
    """
    seen, undated = set(), 0
    for t in trades or []:
        k = next((k for k in ("entry_ts", "signal_ts", "entry_utc", "entry_date",
                              "exit_ts", "exit_utc", "exit_date") if t.get(k)), None)
        if k:
            seen.add(str(t[k])[:10])
        else:
            undated += 1
    return len(seen), undated


# ---------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------
def rows_with_ledger(hub):
    return [(r.get("id"), r, (r.get("evidence") or {})) for r in hub.get("strategies") or []
            if ((r.get("evidence") or {}).get("trades") or [])]


def audit(hub, only=None):
    """One record per row: published block, minted block, delta, violations."""
    out, violations = [], []
    for rid, row, ev in rows_with_ledger(hub):
        if only and rid not in only:
            continue
        trades = ev["trades"]
        minted = CM.cluster_t_block(trades, row_id=rid)
        dates, undated = distinct_entry_dates(trades)
        published = {k: ev.get(k) for k in CM.PUBLISHED_KEYS}
        n_clusters = minted.get("n_clusters")
        n = minted.get("n")
        try:
            CM.assert_cluster_invariant(rid, n_clusters, dates, n, undated)
        except CM.ClusterInvariantError as exc:
            violations.append(str(exc))
        if n_clusters is not None and dates and n_clusters != dates + (1 if undated else 0):
            violations.append("row %s: n_clusters=%s but %s distinct entry dates"
                              % (rid, n_clusters, dates))
        delta = {k: [published.get(k), minted.get(k)] for k in CM.PUBLISHED_KEYS
                 if published.get(k) != minted.get(k)}
        out.append({"id": rid, "n": n, "mean_net_pct": ev.get("mean_net_pct"),
                    "distinct_entry_dates": dates, "undated_trades": undated,
                    "minted": minted, "published": published, "delta": delta,
                    "status_published": row.get("status"),
                    "falsifier_state_published": row.get("falsifier_state"),
                    "holdout": audit_holdout(row, trades)})
    return out, violations


def audit_holdout(row, trades):
    """The gated holdout block's cluster numbers, re-minted from the same ledger.

    The block is a sub-ledger: `oos.cluster_t` is the entry-date clustered t of
    the chronological holdout, minted by the same `clustered_stats()`. It carries
    the same defect and must be re-minted with it, or the row publishes a holdout
    whose verdict says "cluster t None < 2" beside a real sub-ledger.

    The block's cut is fixed when the generator writes it, so this only adopts a
    recomputation that reproduces the published cut (cutoff and n). A recompute
    that would CHANGE the verdict is not applied: that is a re-rank, and this
    tool does not re-rank.
    """
    oos = row.get("oos") or {}
    if not oos:
        return None
    fresh = CBR.gated_holdout(trades)
    if fresh is None:
        return {"id": row.get("id"), "recomputable": False,
                "published": {"cluster_t": oos.get("cluster_t"),
                              "clusters": oos.get("clusters")}}
    same_cut = (str(oos.get("cutoff"))[:10] == str(fresh.get("cutoff"))[:10]
                and oos.get("n") == fresh.get("n"))
    published = {"cluster_t": oos.get("cluster_t"), "clusters": oos.get("clusters")}
    minted = {"cluster_t": fresh.get("cluster_t"), "clusters": fresh.get("clusters")}
    return {"id": row.get("id"), "recomputable": True, "same_cut": same_cut,
            "published": published, "minted": minted,
            "delta": {k: [published.get(k), minted.get(k)] for k in minted
                      if published.get(k) != minted.get(k)},
            "verdict_published": oos.get("verdict"),
            "verdict_minted": fresh.get("verdict"),
            "verdict_moves": oos.get("verdict") != fresh.get("verdict"),
            "fails_minted": fresh.get("fails")}


def holdout_drift(records):
    """Rows whose published holdout cluster numbers the mint would move.

    A recompute that would change the holdout VERDICT is excluded here and
    reported separately: adopting it would re-rank the row, which this tool does
    not do (the published verdict stays, flagged in the artifact).
    """
    out = []
    for r in records:
        ho = r.get("holdout") or {}
        if ho.get("delta") and ho.get("recomputable") and ho.get("same_cut") \
                and not ho.get("verdict_moves"):
            out.append(r)
    return out


def holdout_reranks(records):
    return [r["id"] for r in records
            if (r.get("holdout") or {}).get("verdict_moves")]


def summary_drift(summary, hub_by_id, only=None):
    drift = []
    for r in summary.get("rows") or []:
        rid = r.get("id")
        if only and rid not in only:
            continue
        ev = (hub_by_id.get(rid) or {}).get("evidence") or {}
        if not ev.get("trades"):
            continue
        for k in ("t", "t_source"):
            if r.get(k) != ev.get(k):
                drift.append({"id": rid, "field": k, "summary": r.get(k),
                              "hub": ev.get(k)})
        oos = (hub_by_id.get(rid) or {}).get("oos") or {}
        for sk, hk in (("holdout_cluster_t", "cluster_t"),
                       ("holdout_verdict", "verdict")):
            if hk in oos and r.get(sk) != oos.get(hk):
                drift.append({"id": rid, "field": sk, "summary": r.get(sk),
                              "hub": oos.get(hk)})
    return drift


# ---------------------------------------------------------------------------
# page render: the builder's own formatting, restated from the hub
# ---------------------------------------------------------------------------
def render_t_cell(n, t):
    """The t column, exactly as tools/strategy_hub.py renders it."""
    if (n or 0) < 30:
        return ("<span class='ext' title='n=%s, below the 30-trade floor for a t'>"
                "&ndash; (n&lt;30)</span>" % (n if n is not None else 0))
    if isinstance(t, (int, float)) and not isinstance(t, bool):
        return "%.2f" % t
    return "-"


def render_data_t(t):
    return "" if t is None else str(t)


#: Titles the builder stamps on the visible IS/OOS span. Reproduced verbatim so
#: a row that does not need to move stays byte-identical.
SPLIT_TITLE_IS = ("IS &lt;= %s, OOS &gt;= %s"
                  % (CM.SPLIT_IS_END, CM.SPLIT_OOS_START))
SPLIT_TITLE_NO_IS = ("no trade entered on or before %s, so there is no earlier "
                     "history to compare against" % CM.SPLIT_IS_END)


def render_split_cell(split):
    """The visible IS/OOS cell, exactly as the builder renders it.

    "withheld" is not cosmetic: a half below the 30-trade floor publishes no t,
    and the cell says so instead of printing a ratio of two marks.
    """
    if not split:
        return ""
    h_is, h_oos = split.get("is") or {}, split.get("oos") or {}
    ni, no = h_is.get("n") or 0, h_oos.get("n") or 0
    if ni < 2 and no < 2:
        return ""
    if ni == 0:
        return ("no earlier history &middot; all %d trades entered after %s"
                % (no, CM.SPLIT_OOS_START))

    def f(h):
        n, m, t = h.get("n") or 0, h.get("mean"), h.get("t")
        if m is None:
            return "n=%d" % n
        if t is not None:
            return "%+.2f (t%.2f, n%d)" % (m, t, n)
        if n < CM.T_IID_MIN_N:
            return "%+.2f (t withheld: n%d&lt;%d)" % (m, n, CM.T_IID_MIN_N)
        return "%+.2f (t-, n%d)" % (m, n)

    return "IS %s &middot; OOS %s" % (f(h_is), f(h_oos))


def render_split_span(split):
    """The whole `<span class='rule'>` that carries the IS/OOS cell."""
    cell = render_split_cell(split)
    if not cell:
        return ""
    title = SPLIT_TITLE_NO_IS if (split.get("is") or {}).get("n") == 0 else SPLIT_TITLE_IS
    if any((split.get(s) or {}).get("t_suppressed") for s in ("is", "oos")):
        title += ("; a trade-level t is withheld on a half below %d trades"
                  % CM.T_IID_MIN_N)
    return "<span class='rule' title='%s'>%s</span>" % (title, cell)


def _escape_detail(detail, ascii_mode):
    return html.escape(json.dumps(detail, ensure_ascii=ascii_mode), quote=True)


def _detect_ascii_mode(raw, detail):
    for mode in (True, False):
        if _escape_detail(detail, mode) == raw:
            return mode
    return None


def _page_rows(text):
    """(start, end, chunk) for every library row, in document order."""
    return [(m.start(), m.end(), m.group(0)) for m in ROW_RE.finditer(text)]


def _rows_by_id(text):
    """id -> row chunk, for the byte-confinement proof."""
    out = {}
    for _s, _e, chunk in _page_rows(text):
        m = DETAIL_RE.search(chunk)
        if not m:
            continue
        try:
            rid = json.loads(html.unescape(m.group(1))).get("id")
        except ValueError:
            continue
        if rid is not None:
            out[rid] = chunk
    return out


def audit_page(text, hub_by_id):
    """Every rendered row must be the builder's output of the hub numbers.

    Includes the fixed IS/OOS `split` block: its halves are recomputed from the
    row's own ledger with the same 30-trade floor, so a page that still prints a
    trade-level t on n=2 (T-ETF-01 published -17.89) fails here.
    """
    problems, rows = [], 0
    for _s, _e, chunk in _page_rows(text):
        m = DETAIL_RE.search(chunk)
        if not m:
            problems.append("page row without a data-detail payload")
            continue
        detail = json.loads(html.unescape(m.group(1)))
        rid = detail.get("id")
        ev = (hub_by_id.get(rid) or {}).get("evidence") or {}
        if not ev.get("trades"):
            continue
        if _row_predates_ledger(detail, ev):
            # Not skippable: the row states "no closed trades" over a ledger that
            # has them, so every significance field below is uncheckable until the
            # whole row is re-rendered from the hub. Fail closed instead.
            problems.append("page %s: rendered n=0 (%r) but its own ledger carries "
                            "%d trades - the page row predates its ledger and must be "
                            "re-rendered whole from the hub"
                            % (rid, detail.get("n"), ev.get("n") or 0))
            continue
        if _row_n_disagrees(detail, ev):
            # Same defect as n=0, one trade smaller: the row describes another
            # ledger, so every significance field below it is uncheckable.
            problems.append("page %s: rendered n=%r but its own ledger carries %d "
                            "trades - the page row lags its ledger and must be "
                            "re-rendered whole from the hub (%s)"
                            % (rid, detail.get("n"), ev.get("n") or 0,
                               "tools/render_review_rows.py"))
            continue
        rows += 1
        for k in PAGE_KEYS:
            if detail.get(k) != ev.get(k):
                problems.append("page %s: %s=%r but the hub says %r"
                                % (rid, k, detail.get(k), ev.get(k)))
        tag = TAG_RE.match(chunk).group(0)
        dt = DATAT_RE.search(tag)
        if not dt or dt.group(1) != render_data_t(ev.get("t")):
            problems.append("page %s: data-t=%r but the hub says %r"
                            % (rid, dt.group(1) if dt else None, render_data_t(ev.get("t"))))
        body = chunk[len(tag):]
        cells = NUMTD_RE.findall(body)
        if len(cells) < 4:
            problems.append("page %s: expected >=4 numeric cells, found %d" % (rid, len(cells)))
            continue
        want_cell = render_t_cell(detail.get("n"), detail.get("t"))
        if cells[3] != want_cell:
            problems.append("page %s: t cell %r is not the builder's own output %r"
                            % (rid, cells[3], want_cell))
        if "split" in detail:
            minted_split = CM.split_block(ev.get("trades") or [], row_id=rid)
            if detail.get("split") != minted_split:
                problems.append("page %s: split=%r but its own ledger mints %r"
                                % (rid, detail.get("split"), minted_split))
            span = render_split_span(detail.get("split"))
            want_span = render_split_span(minted_split)
            if span != want_span:
                problems.append("page %s: IS/OOS cell %r is not the builder's "
                                "output %r" % (rid, span, want_span))
            elif span and span not in chunk:
                problems.append("page %s: IS/OOS span is in the payload but not "
                                "in the row" % rid)
    return problems, rows


def page_rows_predating_ledger(text, hub_by_id):
    """Rendered rows the t remint must not touch because the whole row is stale."""
    out = []
    for _s, _e, chunk in _page_rows(text):
        m = DETAIL_RE.search(chunk)
        if not m:
            continue
        detail = json.loads(html.unescape(m.group(1)))
        ev = (hub_by_id.get(detail.get("id")) or {}).get("evidence") or {}
        if ev.get("trades") and _row_predates_ledger(detail, ev):
            out.append(detail.get("id"))
    return sorted(out)


def page_n_drift(text, hub_by_id):
    """Rendered rows whose n is stale (not zero) against their own ledger.

    A page row can lag its ledger by a trade: the copy carries the previous render
    while the hub advanced. That is the SAME defect as n=0 over a ledger, one
    trade smaller - the row's significance block describes a ledger its own count
    denies - so `audit_page` fails it and `rewrite_page` refuses it. This function
    exists to report the ids in the artifact (`page_n_drift`); a clean page has
    none, and `--check` says so by printing nothing here.
    """
    out = []
    for _s, _e, chunk in _page_rows(text):
        m = DETAIL_RE.search(chunk)
        if not m:
            continue
        detail = json.loads(html.unescape(m.group(1)))
        rid = detail.get("id")
        ev = (hub_by_id.get(rid) or {}).get("evidence") or {}
        if not ev.get("trades"):
            continue
        if (detail.get("n") or 0) != (ev.get("n") or 0) and not _row_predates_ledger(detail, ev):
            out.append({"id": rid, "page_n": detail.get("n"), "hub_n": ev.get("n")})
    return sorted(out, key=lambda r: str(r["id"]))


def rewrite_page(text, hub_by_id):
    """Re-render the t family and the fixed IS/OOS split from the hub.

    Refuses to move any other byte: every row not scheduled to change must be
    identical after the write, keyed by row id because offsets shift as soon as
    one payload resizes.
    """
    edits, changes, problems = [], [], []
    for start, end, chunk in _page_rows(text):
        m = DETAIL_RE.search(chunk)
        if not m:
            problems.append("page row without a data-detail payload")
            continue
        raw = m.group(1)
        detail = json.loads(html.unescape(raw))
        rid = detail.get("id")
        ev = (hub_by_id.get(rid) or {}).get("evidence") or {}
        if not ev.get("trades"):
            continue                    # no ledger: not this tool's row
        if _row_predates_ledger(detail, ev):
            problems.append("page %s: rendered n=0 but its own ledger carries %d "
                            "trades - refusing to attach a t to a row whose own "
                            "count says there are none" % (rid, ev.get("n") or 0))
            continue
        if _row_n_disagrees(detail, ev):
            problems.append("page %s: rendered n=%r but its own ledger carries %d "
                            "trades - refusing to re-mint a t on a row that "
                            "describes another ledger (re-render it whole with "
                            "tools/render_review_rows.py)"
                            % (rid, detail.get("n"), ev.get("n") or 0))
            continue
        tag = TAG_RE.match(chunk).group(0)
        body = chunk[len(tag):]
        cells = list(NUMTD_RE.finditer(body))
        if len(cells) < 4:
            problems.append("page %s: expected >=4 numeric cells, found %d"
                            % (rid, len(cells)))
            continue
        old_cell = cells[3].group(1)
        builder_cell = render_t_cell(detail.get("n"), detail.get("t"))
        if old_cell != builder_cell:
            problems.append("page %s: t cell %r is not the builder's own output %r - "
                            "refusing to rewrite a page this tool cannot reproduce"
                            % (rid, old_cell, builder_cell))
            continue
        want = {k: ev.get(k) for k in PAGE_KEYS}
        delta = {k: [detail.get(k), want[k]] for k in PAGE_KEYS
                 if detail.get(k) != want[k]}
        dt = render_data_t(ev.get("t"))
        new_cell = render_t_cell(detail.get("n"), ev.get("t"))
        old_dt = DATAT_RE.search(tag).group(1)

        # The fixed split lives in the same row. Recompute it from the ledger so
        # the block, its cell and its withhold reason all move together.
        has_split = "split" in detail
        old_split = detail.get("split") if has_split else None
        minted_split = CM.split_block(ev.get("trades") or [], row_id=rid) \
            if has_split else None
        split_delta = has_split and old_split != minted_split
        old_span = render_split_span(old_split) if has_split else ""
        new_span = render_split_span(minted_split) if has_split else ""
        if old_span != new_span:
            if not old_span:
                problems.append("page %s: the ledger now mints an IS/OOS split but "
                                "the row renders none - refusing to insert into a "
                                "cell this tool cannot reproduce" % rid)
                continue
            if old_span not in chunk:
                problems.append("page %s: the rendered IS/OOS cell is not the "
                                "builder's output of its own payload" % rid)
                continue

        if not delta and dt == old_dt and new_cell == old_cell and not split_delta:
            continue                    # already the builder's output of this hub
        # Only a row that must move needs a re-serialisable payload. A row the
        # mirror's own text patch left with an unescaped quote cannot be
        # round-tripped; refuse rather than silently re-escape the whole row.
        mode = _detect_ascii_mode(raw, detail)
        if mode is None:
            problems.append("page %s: data-detail is not reproducible from its own "
                            "JSON and this row needs a t re-render - refusing to "
                            "rewrite it" % rid)
            continue
        new_detail = dict(detail)
        new_detail.update(want)
        if has_split:
            new_detail["split"] = minted_split
        new_raw = _escape_detail(new_detail, mode)
        new_tag = DATAT_RE.sub(lambda mm: " data-t='%s'" % dt, tag, count=1)
        new_tag = DETAIL_RE.sub(lambda mm: " data-detail='%s' data-q='" % new_raw,
                                new_tag, count=1)
        new_body = (body[:cells[3].start(1)] + new_cell + body[cells[3].end(1):])
        new_chunk = new_tag + new_body
        if old_span != new_span:
            if new_span:
                new_chunk = new_chunk.replace(old_span, new_span, 1)
            else:
                # Upstream renders no span when both halves hold <2 marks; drop
                # the span and the <br> that introduced it.
                new_chunk = new_chunk.replace("<br>" + old_span, "", 1)
        if new_chunk == chunk:
            continue
        edits.append((start, end, new_chunk))
        change = {"id": rid, "n": detail.get("n"),
                  "values": delta,
                  "t_cell": [old_cell, new_cell],
                  "data_t": [old_dt, dt]}
        if split_delta:
            change["split"] = {"old": old_split, "new": minted_split}
        changes.append(change)
    out = text
    for start, end, new_chunk in reversed(edits):
        out = out[:start] + new_chunk + out[end:]
    # every row that was not scheduled to change must be byte-identical (keyed
    # by row id: offsets shift as soon as one row's payload resizes)
    if not problems:
        before_rows = _rows_by_id(text)
        after_rows = _rows_by_id(out)
        changed_ids = {c["id"] for c in changes}
        if set(before_rows) != set(after_rows):
            problems.append("page: the set of rendered row ids changed")
        for rid, chunk in before_rows.items():
            if rid in changed_ids:
                continue
            if after_rows.get(rid) != chunk:
                problems.append("page: row %s changed but was not scheduled to change"
                                % rid)
    return out, changes, problems


# ---------------------------------------------------------------------------
# writers
# ---------------------------------------------------------------------------
def apply_hub(hub, records):
    """Set the minted cluster/t fields on every audited row. Returns changed ids."""
    changed = []
    by_id = {r["id"]: r for r in records}
    for rid, row, ev in rows_with_ledger(hub):
        rec = by_id.get(rid)
        if not rec:
            continue
        minted = rec["minted"]
        touched = False
        for k in CM.PUBLISHED_KEYS:
            if k in minted:
                if ev.get(k) != minted[k]:
                    ev[k] = minted[k]
                    touched = True
            elif k in ev:
                # t_iid_suppressed is absent on a row that may publish t_iid
                ev.pop(k, None)
                touched = True
        for k in CM.OVERLAP_KEYS:
            if k not in minted and k in ev:
                ev.pop(k, None)
                touched = True
        ho = rec.get("holdout") or {}
        if (ho.get("recomputable") and ho.get("same_cut") and not ho.get("verdict_moves")
                and ho.get("delta")):
            block = row.get("oos") or {}
            block["cluster_t"] = ho["minted"]["cluster_t"]
            block["clusters"] = ho["minted"]["clusters"]
            if ho.get("fails_minted") is not None:
                block["fails"] = ho["fails_minted"]
            row["oos"] = block
            touched = True
        if touched:
            if _falsifier_text_went_stale(rec):
                ev["falsifier_state_stale"] = STALE_NOTE
            changed.append(rid)
    return changed


def _falsifier_text_went_stale(rec):
    """The row's published kill-switch text blamed the missing clustered t."""
    if rec["published"].get("t") is not None or rec["minted"].get("t") is None:
        return False
    text = str(rec.get("falsifier_state_published") or "")
    return ("NOT TESTABLE" in text.upper() and "cluster" in text.lower())


def apply_summary(summary, hub_by_id):
    """Restate the summary export from the hub it was exported from."""
    changed = []
    for r in summary.get("rows") or []:
        row = hub_by_id.get(r.get("id")) or {}
        ev = row.get("evidence") or {}
        if not ev.get("trades"):
            continue
        for k in ("t", "t_source"):
            if r.get(k) != ev.get(k):
                r[k] = ev.get(k)
                changed.append("%s:%s" % (r.get("id"), k))
        oos = row.get("oos") or {}
        for sk, hk in (("holdout_cluster_t", "cluster_t"),
                       ("holdout_verdict", "verdict")):
            if hk in oos and r.get(sk) != oos.get(hk):
                r[sk] = oos.get(hk)
                changed.append("%s:%s" % (r.get("id"), sk))
    return changed


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------
def md_table(records):
    """The published numbers that move, split by what a reader would notice."""
    def f(v):
        if v is None:
            return "-"
        if isinstance(v, bool):
            return str(v)
        return ("%.2f" % v) if isinstance(v, float) else str(v)

    def moved(r, key):
        return r["published"].get(key) != r["minted"].get(key)

    cluster = [r for r in records
               if any(moved(r, k) for k in ("n_clusters", "t", "t_source"))]
    withheld = [r for r in records if moved(r, "t_iid") and r not in cluster]
    backfilled = sum(1 for r in records if moved(r, "distinct_entry_dates"))
    out = ["### Cluster repair (n_clusters and t move)", "",
           "| id | n | distinct entry dates | n_clusters | t | t_source | status (unchanged) |",
           "|---|---|---|---|---|---|---|"]
    for r in sorted(cluster, key=lambda x: -(x["n"] or 0)):
        p, m = r["published"], r["minted"]
        out.append("| `%s` | %s | %s | %s -> %s | %s -> %s | %s | %s |"
                   % (r["id"], r["n"], r["distinct_entry_dates"],
                      f(p.get("n_clusters")), f(m.get("n_clusters")),
                      f(p.get("t")), f(m.get("t")),
                      m.get("t_source"), r["status_published"]))
    out += ["", "### Trade-level t withheld (n < 30; t and status unchanged)", "",
            "| id | n | t | t_iid | status (unchanged) |", "|---|---|---|---|---|"]
    for r in sorted(withheld, key=lambda x: -(x["n"] or 0)):
        p, m = r["published"], r["minted"]
        out.append("| `%s` | %s | %s | %s -> %s (withheld) | %s |"
                   % (r["id"], r["n"], f(m.get("t")), f(p.get("t_iid")),
                      f(m.get("t_iid")), r["status_published"]))
    out += ["", "%d row(s) also publish `distinct_entry_dates` for the first time "
            "(the field the review hub never carried)." % backfilled, ""]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--summary", default=SUMMARY)
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--check", action="store_true",
                    help="verify only; exit 1 on any cluster/t drift in hub, summary or page")
    ap.add_argument("--apply", action="store_true", help="re-mint hub + summary (+ page)")
    ap.add_argument("--page-only", action="store_true",
                    help="re-render only the page's t fields from the hub")
    ap.add_argument("--no-page", action="store_true",
                    help="skip the render (hub + summary only)")
    ap.add_argument("--only", nargs="*", default=None, help="restrict to these row ids")
    ap.add_argument("--report", default=ARTIFACT)
    ap.add_argument("--table", default=None, help="also write the markdown table here")
    a = ap.parse_args(argv)

    only = set(a.only) if a.only else None
    hub = json.load(open(a.hub, encoding="utf-8"))
    hub_by_id = {r.get("id"): r for r in hub.get("strategies") or []}
    summary = json.load(open(a.summary, encoding="utf-8"))
    page_text = open(a.page, encoding="utf-8", errors="replace").read()

    records, violations = audit(hub, only=only)
    s_drift = summary_drift(summary, hub_by_id, only=only)
    p_problems, p_rows = audit_page(page_text, hub_by_id)
    stale = [r["id"] for r in records if _falsifier_text_went_stale(r)]
    stale_page_rows = page_rows_predating_ledger(page_text, hub_by_id)
    n_drift = page_n_drift(page_text, hub_by_id)
    split_withheld = []
    for rid, row, ev in rows_with_ledger(hub):
        if only and rid not in only:
            continue
        sp = CM.split_block(ev.get("trades") or [], row_id=rid)
        if sp and any((sp.get(s) or {}).get("t_suppressed") for s in ("is", "oos")):
            split_withheld.append(rid)

    print("hub: %d row(s) with a ledger; %d whose cluster/t block disagrees "
          "with their own ledger" % (len(records),
                                     sum(1 for r in records if r["delta"])))
    print("summary: %d t/t_source/holdout disagreement(s)" % len(s_drift))
    print("holdout block: %d row(s) publish a cluster count the ledger contradicts"
          % len(holdout_drift(records)))
    print("page: %d rendered row(s) with a ledger; %d t-family problem(s)"
          % (p_rows, len(p_problems)))
    print("page split: %d row(s) publish an IS/OOS half below the %d-trade floor "
          "with its t withheld" % (len(split_withheld), CM.T_IID_MIN_N))
    if stale_page_rows:
        print("page rows that say n=0 over a ledger with trades (whole row must be "
              "re-rendered): %s" % ", ".join(stale_page_rows))
    if n_drift:
        print("page n drift (whole row must be re-rendered): %s"
              % ", ".join("%s %s->%s" % (d["id"], d["page_n"], d["hub_n"])
                          for d in n_drift))
    print("invariant: %d violation(s)" % len(violations))
    for v in violations:
        print("  FAIL", v)
    for d in s_drift[:10]:
        print("  summary %s: %s=%r but the hub says %r"
              % (d["id"], d["field"], d["summary"], d["hub"]))
    for p in p_problems[:10]:
        print("  ", p)

    if a.check:
        bad = bool(violations or s_drift or p_problems or n_drift
                   or any(r["delta"] for r in records)
                   or holdout_drift(records))
        if bad:
            print("BLOCKED: the hub, its summary export and/or the published page "
                  "do not carry the ledger's own cluster statistics")
            return 1
        print("OK: every published cluster/t field reproduces from the row's own "
              "ledger, and the summary and page restate the hub")
        return 0

    if not (a.apply or a.page_only):
        return 1 if (violations or any(r["delta"] for r in records)) else 0

    before = {"hub_sha256": sha(a.hub), "summary_sha256": sha(a.summary),
              "page_sha256": sha(a.page)}
    changed_rows, changed_summary, page_changes, page_problems = [], [], [], []

    # Everything is computed in memory from the values this run is about to
    # publish, and written only once every stage has passed: a page this tool
    # cannot reproduce must abort the whole change, never leave a re-minted hub
    # beside a stale page. `apply_hub` mutates each row's evidence in place, so
    # `hub_by_id` already carries the post-apply state for the render.
    if a.apply:
        changed_rows = apply_hub(hub, records)
        changed_summary = apply_summary(summary, hub_by_id)
    if not a.no_page:
        page_text, page_changes, page_problems = rewrite_page(page_text, hub_by_id)
        if page_problems:
            print("REFUSING TO WRITE: %d page row(s) could not be reproduced from "
                  "the hub" % len(page_problems))
            for p in page_problems[:10]:
                print("  ", p)
            return 1

    if a.apply:
        if changed_rows:
            HF.advance(hub)  # t-family fields moved, so the freshness stamp must move too
            write_shaped(a.hub, hub)
        if changed_summary:
            write_shaped(a.summary, summary)
    if page_changes and not a.no_page:
        _write_atomic(a.page, page_text)

    after = {"hub_sha256": sha(a.hub), "summary_sha256": sha(a.summary),
             "page_sha256": sha(a.page)}

    # post-write verification, from disk
    hub2 = json.load(open(a.hub, encoding="utf-8"))
    summary2 = json.load(open(a.summary, encoding="utf-8"))
    page2 = open(a.page, encoding="utf-8", errors="replace").read()
    hub2_by_id = {r.get("id"): r for r in hub2["strategies"]}
    records2, violations2 = audit(hub2, only=only)
    s_drift2 = summary_drift(summary2, hub2_by_id, only=only)
    p_problems2, _ = audit_page(page2, hub2_by_id)
    residual = [r["id"] for r in records2 if r["delta"]]
    residual_holdout = [r["id"] for r in holdout_drift(records2)]
    if violations2 or s_drift2 or p_problems2 or residual or residual_holdout:
        print("REFUSING: post-write audit still has %d invariant violation(s), "
              "%d residual row(s), %d holdout row(s), %d summary drift, "
              "%d page problem(s)"
              % (len(violations2), len(residual), len(residual_holdout),
                 len(s_drift2), len(p_problems2)))
        for p in p_problems2[:10]:
            print("  ", p)
        return 1

    # The report describes the CHANGE, so it carries the pre-write audit (where
    # `published` is the number that shipped and `minted` the one that replaced
    # it), and a separate post-write verification block read from disk.
    payload = {
        "schema": "review-cluster-remint/2",
        "minted_from_commit": CM.MINTED_FROM_COMMIT,
        "hub_generated_at": hub2.get("generated_at"),
        "rows_with_ledger": len(records),
        "rows_reminted": len(changed_rows),
        "rows_n_clusters_changed": sum(
            1 for r in records if r["id"] in changed_rows
            and r["published"].get("n_clusters") != r["minted"].get("n_clusters")),
        "rows_t_gained": sum(1 for r in records if r["id"] in changed_rows
                             and r["minted"].get("t") is not None
                             and r["published"].get("t") is None),
        "rows_t_iid_withheld": sum(1 for r in records if r["id"] in changed_rows
                                   and r["minted"].get("t_iid") is None
                                   and r["published"].get("t_iid") is not None),
        "rows_falsifier_text_marked_stale": [i for i in stale if i in changed_rows],
        "holdout_rows_reminted": [r["id"] for r in holdout_drift(records)],
        "holdout_verdict_would_move": holdout_reranks(records),
        "summary_fields_reminted": changed_summary,
        "page_rows_re_rendered": len(page_changes),
        "page_row_ids": [c["id"] for c in page_changes],
        "page_changes": page_changes,
        "page_split_rows_re_rendered": sum(1 for c in page_changes if "split" in c),
        "split_rows_t_withheld": split_withheld,
        "split_t_floor_n": CM.T_IID_MIN_N,
        "page_rows_predating_ledger": stale_page_rows,
        "page_n_drift": n_drift,
        "before": before, "after": after,
        "applied": True,
        "post_write": {"rows_with_ledger": len(records2),
                       "residual_rows": len(residual),
                       "invariant_violations": violations2,
                       "summary_drift": s_drift2,
                       "page_problems": p_problems2},
        "rows": records,
    }
    os.makedirs(os.path.dirname(a.report), exist_ok=True)
    with open(a.report, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, indent=2, allow_nan=False) + "\n")

    table = md_table(records)
    if a.table:
        with open(a.table, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(table)
    print("re-minted %d hub row(s), %d summary field(s), %d page row(s)"
          % (len(changed_rows), len(changed_summary), len(page_changes)))
    print("wrote report %s" % a.report)
    print(table[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
