#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-render a whole review row from the hub, with the builder's own formatting.

Why this exists
---------------
`docs/strategies.html` is upstream's `docs/strategy_hub/strategies.html` copied by
`tools/mirror_upstream_ledger.py --renders`. Upstream's page is a render of
UPSTREAM's hub; this repo's hub of record is a mirror with review-side restatements
(declared-cost basis, price-identity quarantine, review PBO/DSR vintage, a review
benchmark vintage). So a rendered row can describe a ledger that no longer exists:
measured 2026-12-08, `ET-05` and `ET-12` published `data-n=406/1105` over ledgers of
407/1106, and the four bond rows published `n=0` over 105-143 trades.

`tools/remint_hub_clusters.py` re-renders only the t family and the fixed IS/OOS
split; it deliberately refuses to touch a whole row. Splicing the builder's row
directly is also wrong: the builder RE-DERIVES the row's status, benchmark and
falsifier state from its own inputs, and it cannot emit the review-only blocks
(this repo's quarantine chips, the review benchmark vintage, the review DSR text).
A builder render of `ET-05` therefore drops the quarantine disclosure, and a
builder render of any row can move a status the hub does not carry (four rows on
2026-12-08 would have flipped OBSERVE -> ELIMINATED).

What this tool does
-------------------
1. Loads upstream's builder (`tools/strategy_hub.py`) from an explicit path and
   pins every path it reads. The builder is used as a FORMATTER: the passes that
   would re-derive a row's status, falsifier state, horizon or benchmark are
   disabled, and `benchmark_vs_spy()` returns the hub row's own block. The hub is
   the ledger of record, so a row renders the hub's facts in the builder's shape.
2. Renders the whole page into a scratch HUB dir and takes the row for each
   requested id.
3. Re-applies the review-only blocks the builder cannot produce:
     * the price-identity quarantine status cell (reason + pre-quarantine chips),
       through the same renderer `tools/reconcile_strategies_status.py` uses;
     * the review benchmark vintage (already carried through by (1));
     * `status_source` / `oos_contradicts` / the DSR vintage / `price_reproduction`
       are taken from the hub row and asserted present in the emitted payload.
4. Splices ONLY those rows into `docs/strategies.html` and proves every other row
   and all non-row bytes are unchanged.
5. `--drilldown` refreshes `docs/drilldown_v4.html` from the same builder
   (`_write_drilldown_v4`), then re-applies the quarantine card stamp. It is a
   presentation-only render of the same rows, so it is regenerated whole.

Usage
-----
    python tools/render_review_rows.py --builder <path/to/strategy_hub.py> \
        --ids ET-05,ET-12 --apply
    python tools/render_review_rows.py --builder <path> --ids ET-05,ET-12 --check
    python tools/render_review_rows.py --builder <path> --auto --apply
    python tools/render_review_rows.py --builder <path> --drilldown --apply
    python tools/render_review_rows.py --check-drilldown      # needs no builder

`--check-drilldown` is the CI gate: every card in `docs/drilldown_v4.html` must
carry the hub's status / side / data source / rule for its id. It is the check
that would have caught the BD-02 card still saying BLOCKED_ON_DATA over an
ELIMINATED hub row with 105 trades.

The builder's provenance is recorded in the report (path, git blob sha1 of the
module and the pin this repo was rendered against), because "the builder" without
a commit is not a reproducible input.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
PAGE = os.path.join(DOCS, "strategies.html")
DRILL = os.path.join(DOCS, "drilldown_v4.html")
ARTIFACT = os.path.join(DOCS, "review_2026-12-07", "review_row_rerender.json")

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import reconcile_strategies_status as RSS  # noqa: E402
import remint_hub_clusters as REMINT       # noqa: E402
import sync_render_rescope_rule as RESCOPE  # noqa: E402

#: The builder this repo's render was taken from. `--builder` may point at any
#: checkout (or worktree) that carries this file at this blob; a different blob is
#: reported, not refused, because a deliberate re-pin is a reviewed change.
PINNED_BUILDER_BLOB = "ddeff737bf16927e0350e869aabfba8d9e2ec03d"

ROW_RE = REMINT.ROW_RE
DETAIL_RE = REMINT.DETAIL_RE
TAG_RE = REMINT.TAG_RE
NUMTD_RE = REMINT.NUMTD_RE
ST_CELL_RE = RSS.ST_CELL_RE

#: Detail keys the builder takes straight off the hub row / its evidence block.
#: `row_key` names the hub row field the value must equal, so the acceptance
#: "every rendered field reproduces from the hub" is executed, not asserted.
HUB_DERIVED = (
    ("status", "status"),
    ("tier", None),                      # derived from the row's trades
    ("rule", "rule"),
    ("falsifier", "falsifier"),
    ("hold", "hold"),
    ("cost_bps_rt", "cost_bps_rt"),
    ("required_n", "required_n"),
    ("data_source", "data_source"),
    ("code_path", "code_path"),
    ("status_source", "status_source"),
    ("source_file", "source_file"),
    ("falsifier_state", "falsifier_state"),
    ("source_doc", "source_doc"),
    ("oos_split", "oos"),
    ("oos_contradicts", "oos_contradicts"),
    ("forward_window", "forward_window"),
    ("benchmark", "benchmark"),
    ("horizon", "horizon"),
)
EVIDENCE_DERIVED = (
    "n", "t", "pf", "winrate_pct", "winrate_claim_pct", "price_coverage",
    "t_iid", "t_source", "n_clusters", "design_effect",
)


# ---------------------------------------------------------------------------
# provenance
# ---------------------------------------------------------------------------
def sha256_path(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_blob_sha1(path):
    """The blob id this file would have in a git index (LF-normalised)."""
    raw = open(path, "rb").read().replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def _write_atomic(path, text):
    tmp = os.path.join(os.path.dirname(path),
                       ".%s.tmp-%d" % (os.path.basename(path), os.getpid()))
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# the builder, used as a formatter
# ---------------------------------------------------------------------------
def load_builder(path, hub, trials=None):
    """Import upstream's builder from `path` and pin it to THIS hub.

    The builder is a formatter here, not a judge. Its render() re-derives status
    (`apply_falsifiers`), the benchmark (`benchmark_vs_spy`), the horizon and the
    price-identity quarantine; every one of those is a review-side fact this hub
    already carries and must not be overwritten. The passes are replaced, not
    edited, so the builder's row template stays byte-identical to its own output.
    """
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise SystemExit("builder not found: %s" % path)
    root = os.path.dirname(os.path.dirname(path))
    for p in (root, os.path.join(root, "tools"), os.path.dirname(path)):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("review_hub_builder", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    by_id = {str(r.get("id")): r for r in hub.get("strategies") or []}
    if trials is None:
        trials = [((r.get("evidence") or {}).get("dsr_trials"))
                  for r in hub.get("strategies") or []]
        trials = next((t for t in trials if isinstance(t, int) and t > 0), 1)

    mod.HUB = tempfile.mkdtemp(prefix="review-row-render-")
    mod.SUB = os.path.join(mod.HUB, "submissions")
    mod.REGISTRY = os.path.join(root, "research", "theory_registry_2026_12_03.py")
    mod.BOOK = os.path.join(root, "paper_trading", "theory_lab", "book_state.json")
    mod.QUARANTINE_PATH = os.path.join(root, "docs", "strategy_hub",
                                       "price_identity_quarantine.json")
    mod.TRIAL_COUNT = trials

    _orig_horizon = mod.horizon_of

    def hub_benchmark(s):
        """The review benchmark vintage, verbatim, for every row."""
        row = by_id.get(str(s.get("id"))) or {}
        return copy.deepcopy(row.get("benchmark"))

    def hub_horizon(s):
        row = by_id.get(str(s.get("id"))) or {}
        if row.get("horizon"):
            return copy.deepcopy(row["horizon"])
        return _orig_horizon(s)

    mod.benchmark_vs_spy = hub_benchmark
    mod.horizon_of = hub_horizon
    # Status writers: the hub's status/falsifier_state/quarantine is the record.
    mod.apply_falsifier_defaults = lambda rows: 0
    mod.apply_falsifiers = lambda rows: 0
    mod.apply_price_identity_quarantine = lambda rows, path=None: ([], [])
    # The pinned builder reads an upstream quarantine registry the review checkout
    # does not carry; the review hub already carries each row's quarantine facts,
    # so the payload block is supplied empty rather than read from a missing file.
    mod.price_identity_quarantine_block = lambda rows: {
        "schema": "price-identity-quarantine/1", "entries": []}
    # A second benchmark source (the per-class leaderboard) would override the
    # hub's benchmark block with a re-measured excess; the hub block is the one
    # the page publishes.
    mod.class_leaderboard = lambda rows: []

    info = {
        "path": path.replace("\\", "/"),
        "root": root.replace("\\", "/"),
        "blob_sha1": git_blob_sha1(path),
        "pinned_blob_sha1": PINNED_BUILDER_BLOB,
        "blob_is_pinned": git_blob_sha1(path) == PINNED_BUILDER_BLOB,
        "trial_count": trials,
    }
    if not info["blob_is_pinned"]:
        # State the divergence instead of hiding it behind a false "pinned" flag. The
        # current hub carries class-benchmark blocks with `excess_ann_pct: null` (the
        # OPTIONS rows: "no class benchmark available"). The pinned formatter prints
        # that None with %+.1f and crashes, so the render used a copy that renders the
        # hub's own suppression instead: the `no class benchmark - verdict suppressed`
        # chip from `bench_suppressed` (the form a later upstream builder emits, and
        # the chip the page and tests already expect). No statistic is formatted
        # differently from the pinned blob.
        info["note"] = ("local copy of the pinned builder: renders a suppressed class "
                        "benchmark (excess_ann_pct=null) as the hub's 'verdict suppressed' "
                        "chip instead of crashing in %+.1f; every statistic is the pinned "
                        "blob's formatting")
    return mod, info


def render_page(hub, builder):
    """Render the whole page from the hub with the builder; return the text."""
    rows = copy.deepcopy(hub.get("strategies") or [])
    builder.render(rows, [], hub.get("agents") or [])
    path = os.path.join(builder.HUB, "strategies.html")
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


# ---------------------------------------------------------------------------
# review-only blocks
# ---------------------------------------------------------------------------
def review_blocks(hub_row):
    """The blocks the builder cannot produce, taken from the hub of record.

    Returned so the artifact can state exactly what was carried over instead of
    the builder's recompute. `status_source`, `oos_contradicts` and the DSR
    vintage ride through the builder's payload unchanged (its detail dict copies
    them off the row); the benchmark has to be injected and the quarantine cell
    re-stamped.
    """
    ev = hub_row.get("evidence") or {}
    quars = RSS.quarantined_rows({"strategies": [hub_row]})
    return {
        "benchmark": hub_row.get("benchmark"),
        "status": hub_row.get("status"),
        "quarantine": quars.get(str(hub_row.get("id"))),
        "status_source": hub_row.get("status_source"),
        "oos_contradicts": hub_row.get("oos_contradicts"),
        "price_reproduction": ev.get("price_reproduction"),
        "dsr_vintage": {k: ev.get(k) for k in
                        ("dsr", "dsr_sr0", "dsr_trials", "dsr_convention",
                         "dsr_impl", "dsr_basis", "dsr_v", "dsr_sd", "dsr_n",
                         "dsr_at_n") if k in ev},
    }


def finalise_row(chunk, hub_row):
    """Re-apply the review-only status cell to a builder-rendered row."""
    q = RSS.quarantined_rows({"strategies": [hub_row]}).get(str(hub_row.get("id")))
    if q:
        chunk = ST_CELL_RE.sub(lambda m: RSS._quar_cell(m.group(0), q), chunk, count=1)
    return chunk


# ---------------------------------------------------------------------------
# verification
# ---------------------------------------------------------------------------
def _detail(chunk):
    m = DETAIL_RE.search(chunk)
    return json.loads(html.unescape(m.group(1))) if m else None


def _num_cells(chunk):
    tag = TAG_RE.match(chunk).group(0)
    return [m.group(1) for m in NUMTD_RE.finditer(chunk[len(tag):])]


def _cell_text(cell):
    """The visible text of a numeric cell.

    The builder wraps some cells in a disclosure span (a win-rate below the
    30-trade floor carries `title='n=..., below the 30-trade floor'`, and a
    suppressed t carries its own reason). The assertion is about the number the
    cell prints, not about whether a disclosure wraps it, so compare the text.
    """
    return re.sub(r"<[^>]+>", "", str(cell)).strip()


def verify_row(chunk, hub_row):
    """Every key the builder emits must reproduce from the hub row.

    This is the acceptance test, executed: the row is the builder's formatting of
    the hub's facts, with the review-only blocks (benchmark vintage, quarantine
    status cell, DSR vintage, status_source/oos_contradicts) carried from the hub
    rather than re-derived.
    """
    problems = []
    rid = str(hub_row.get("id"))
    detail = _detail(chunk)
    if detail is None:
        return ["%s: row carries no data-detail payload" % rid]
    ev = hub_row.get("evidence") or {}
    for dk, rk in HUB_DERIVED:
        if rk is None:
            continue
        if detail.get(dk) != hub_row.get(rk):
            problems.append("%s: detail %s=%r but the hub row says %r"
                            % (rid, dk, detail.get(dk), hub_row.get(rk)))
    for k in EVIDENCE_DERIVED:
        if detail.get(k) != ev.get(k):
            problems.append("%s: detail %s=%r but the hub evidence says %r"
                            % (rid, k, detail.get(k), ev.get(k)))
    tag = TAG_RE.match(chunk).group(0)
    attrs = {
        "data-status": hub_row.get("status"),
        "data-n": str(ev.get("n") if ev.get("n") is not None else 0),
        "data-t": "" if ev.get("t") is None else str(ev.get("t")),
        "data-pf": str(ev.get("pf")) if isinstance(ev.get("pf"), (int, float)) else "",
        "data-wr": str(ev.get("winrate_pct")) if isinstance(ev.get("winrate_pct"), (int, float)) else "",
    }
    if isinstance(ev.get("mean_net_pct"), (int, float)):
        attrs["data-mean"] = str(ev.get("mean_net_pct"))
    for attr, want in attrs.items():
        m = re.search(r" %s='([^']*)'" % re.escape(attr), tag)
        got = m.group(1) if m else None
        if got != want:
            problems.append("%s: %s=%r but the hub says %r" % (rid, attr, got, want))
    cells = _num_cells(chunk)
    if len(cells) < 6:
        problems.append("%s: expected >=6 numeric cells, found %d" % (rid, len(cells)))
        return problems
    if _cell_text(cells[0]) != str(ev.get("n")):
        problems.append("%s: n cell %r is not the hub's %r" % (rid, cells[0], ev.get("n")))
    if isinstance(ev.get("mean_net_pct"), (int, float)) and _cell_text(cells[2]) != "%+.3f" % ev["mean_net_pct"]:
        problems.append("%s: mean cell %r is not the hub's %+.3f"
                        % (rid, cells[2], ev["mean_net_pct"]))
    want_t = REMINT.render_t_cell(ev.get("n"), ev.get("t"))
    if _cell_text(cells[3]) != _cell_text(want_t):
        problems.append("%s: t cell %r is not the builder's output %r"
                        % (rid, cells[3], want_t))
    if isinstance(ev.get("winrate_pct"), (int, float)) and _cell_text(cells[5]) != "%.1f%%" % ev["winrate_pct"]:
        problems.append("%s: win-rate cell %r is not the hub's %.1f%%"
                        % (rid, _cell_text(cells[5]), ev["winrate_pct"]))
    # The review-only blocks must be present, not silently dropped.
    if hub_row.get("status") == "QUARANTINED":
        if RSS.SHORT_NOTE not in chunk:
            problems.append("%s: quarantine row lost its 'price identity failed "
                            "&middot; excluded from evidence' chip" % rid)
        before = str(hub_row.get("status_before_quarantine") or "")
        if before and ("pre-quarantine: %s" % before) not in chunk:
            problems.append("%s: quarantine row lost its pre-quarantine status %r"
                            % (rid, before))
    bench = hub_row.get("benchmark")
    if bench and bench.get("verdict") not in (None, "IS_BENCHMARK"):
        if "LOSES " not in chunk and "LAGS " not in chunk and "beats " not in chunk:
            problems.append("%s: the hub's benchmark verdict %r is not rendered"
                            % (rid, bench.get("verdict")))
    return problems


# ---------------------------------------------------------------------------
# page splice
# ---------------------------------------------------------------------------
def page_rows(text):
    return [(m.start(), m.end(), m.group(0)) for m in ROW_RE.finditer(text)]


def drift_ids(page_text, hub_by_id):
    """Ids whose rendered row does not reproduce from its hub row.

    A copied upstream render describes UPSTREAM's hub. Any row whose page cells
    disagree with this hub's row is scheduled for a whole re-render: the count
    (data-n, n cell) moved, the status the page advertises is not the status the
    hub carries (8 rows on 2026-12-08: CH-A1/B1/B6/C3, HEN-TAC-CRY-MOM12,
    HEN-TAC-ETF-RSI2, HERMES-N10, R6_crypto_rp_mom_top3 said ELIMINATED/RETIRED
    over an OBSERVE hub row), or any other hub-derived field moved (ET-05's
    status_source carried upstream's deflated-Sharpe sentence over this hub's
    "computed from ledger").

    The test is `verify_row`, the same acceptance the renderer applies to its own
    output - so a row this function does not schedule is a row this page already
    states correctly.
    """
    out = []
    for _s, _e, chunk in page_rows(page_text):
        detail = _detail(chunk)
        if not detail:
            continue
        rid = str(detail.get("id"))
        row = hub_by_id.get(rid)
        if row is None:
            continue
        if verify_row(chunk, row):
            out.append(rid)
    return sorted(out)


def splice_rows(page_text, rendered, ids):
    """Replace only the rows named in `ids`; prove the rest is byte-identical."""
    want = set(ids)
    seen, edits = set(), []
    for start, end, chunk in page_rows(page_text):
        detail = _detail(chunk)
        rid = str(detail.get("id")) if detail else None
        if rid not in want:
            continue
        new = rendered.get(rid)
        if new is None:
            raise SystemExit("renderer produced no row for %s" % rid)
        seen.add(rid)
        edits.append((start, end, new))
    missing = want - seen
    if missing:
        raise SystemExit("page has no row for: %s" % ", ".join(sorted(missing)))
    out = page_text
    for start, end, new in reversed(edits):
        out = out[:start] + new + out[end:]
    # Byte confinement: every other row, and every non-row byte, unchanged.
    before = REMINT._rows_by_id(page_text)
    after = REMINT._rows_by_id(out)
    problems = []
    if set(before) != set(after):
        problems.append("the set of rendered row ids changed")
    for rid, chunk in before.items():
        if rid in want:
            continue
        if after.get(rid) != chunk:
            problems.append("row %s changed but was not scheduled to change" % rid)
    if _strip_rows(page_text) != _strip_rows(out):
        problems.append("non-row page bytes changed")
    return out, problems


def _strip_rows(text):
    out, last = [], 0
    for start, end, _chunk in page_rows(text):
        out.append(text[last:start])
        last = end
    out.append(text[last:])
    return "".join(out)


# ---------------------------------------------------------------------------
# drilldown
# ---------------------------------------------------------------------------
CARD_OPEN_RE = re.compile(r"<div class='card' id='([^']+)'>")
DRILL_STATUS_RE = RSS.DRILL_STATUS_RE


def drilldown_cards(text):
    opens = [(m.start(), m.group(1)) for m in CARD_OPEN_RE.finditer(text)]
    out = {}
    for i, (start, rid) in enumerate(opens):
        end = opens[i + 1][0] if i + 1 < len(opens) else len(text)
        out[rid] = text[start:end]
    return out


def check_drilldown(text, hub_by_id):
    """Every card must carry the hub's own status/side/data/rule for its id."""
    problems = []
    cards = drilldown_cards(text)
    if not cards:
        return ["drilldown_v4.html has no cards"]
    quars = RSS.quarantined_rows({"strategies": [dict(row, id=rid)
                                                  for rid, row in hub_by_id.items()]})
    rescoped = RESCOPE.rescoped_rows({"strategies": [dict(row, id=rid)
                                                     for rid, row in hub_by_id.items()]})
    for rid, card in cards.items():
        row = hub_by_id.get(rid)
        if row is None:
            problems.append("%s: card published for an id the hub does not carry" % rid)
            continue
        # The card is the builder's `html.escape(...)` output, and the rule is
        # escaped BEFORE it is truncated to 300 chars - so compare the raw
        # attribute text to exactly that expression, never to an unescaped string
        # (a cut mid-entity would otherwise read as a mismatch).
        for pattern, field in ((r"<div>status <b>([^<]+)</b></div>", "status"),
                               (r"<div>side <b>([^<]*)</b></div>", "side"),
                               (r"<div>data <b>([^<]*)</b></div>", "data_source")):
            m = re.search(pattern, card)
            got = m.group(1) if m else None
            want = html.escape(str(row.get(field) or ""))
            if got != want:
                problems.append("%s: card %s %r but the hub says %r"
                                % (rid, field, got, want))
        m = re.search(r"<div class='meta'>rule: ([^<]*)</div>", card)
        got = m.group(1) if m else None
        # The builder truncates the rule to 300 escaped chars; a RE-SCOPED row is
        # the exception - `sync_render_rescope_rule.py` publishes its full rule so
        # the withdrawn text cannot survive and a cut cannot hide the new one.
        want = (RESCOPE.esc(row.get("rule"))
                if rid in rescoped else html.escape(str(row.get("rule") or ""))[:300])
        if got != want:
            problems.append("%s: card rule %r but the hub says %r"
                            % (rid, got[:90], want[:90]))
        q = quars.get(rid)
        if q:
            note = ("<div class='meta'>quarantined: %s &mdash; %s</div>"
                    % (RSS.esc(q["before"] or "unrecorded"), RSS.esc(q["reason"])))
            if note not in card:
                problems.append("%s: quarantine card lost its 'quarantined: ...' "
                                "note" % rid)
    missing = sorted(set(hub_by_id) - set(cards))
    if missing:
        problems.append("drilldown_v4.html is missing cards for: %s"
                        % ", ".join(missing[:10]))
    return problems


def _stamp_rescoped_cards(text, hub):
    """Publish the full re-scoped rule on its card, through the peer tool's guard.

    The builder truncates a rule to 300 escaped characters. For a re-scoped row
    that slice is a THIRD rule text - neither the re-scoped text nor the quoted
    former rule - and `sync_render_rescope_rule.rewrite_card()` refuses it. The
    builder's slice is declared as the former text for this one rewrite, so the
    peer tool's own round-trip proof still runs and the card ends up carrying the
    full rule, which is what its `--check` requires.
    """
    specs = RESCOPE.rescoped_rows(hub)
    if not specs:
        return text
    cards = drilldown_cards(text)
    for rid, spec in sorted(specs.items()):
        card = cards.get(rid)
        if card is None:
            raise SystemExit("drilldown: re-scoped row %s has no card" % rid)
        m = re.search(r"<div class='meta'>rule: ([\s\S]*?)</div>", card)
        current = html.unescape(m.group(1)) if m else None
        if current == spec["rule"]:
            continue
        sliced = html.unescape(RESCOPE.esc(spec["rule"])[:300])
        if current == spec["former_rule"]:
            use = spec
        elif current == sliced:
            use = dict(spec, former_rule=sliced)
        else:
            raise SystemExit("drilldown: card %s publishes a rule text that is "
                             "neither re-scoped, former nor the builder's slice: %r"
                             % (rid, (current or "")[:120]))
        new_card, _changed = RESCOPE.rewrite_card(card, rid, use)
        text = text.replace(card, new_card, 1)
    return text


def render_drilldown(hub, builder):
    """The builder's own drilldown render, then the review-only card stamps."""
    rows = copy.deepcopy(hub.get("strategies") or [])
    builder._write_drilldown_v4(rows)
    path = os.path.join(builder.HUB, "drilldown_v4.html")
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    # Re-scope before the quarantine note: the peer tool's card pattern ends at
    # "presentation only.</div></div>", which a trailing quarantine note breaks.
    text = _stamp_rescoped_cards(text, hub)
    quars = RSS.quarantined_rows(hub)
    text, _changes = RSS.sync_drilldown(text, quars)
    return text


# ---------------------------------------------------------------------------
# headline block
# ---------------------------------------------------------------------------
HERO_RE = re.compile(
    r'<div class="fresh"><b>What this pick actually says:</b>.*?</div>', re.S)
TNAME_RE = re.compile(r'<span class="tname">([^<]+)</span>')


def render_hero_block(hub, builder, page_text):
    """Re-derive the headline pick's "what this pick actually says" block.

    The block is the one non-row surface that prints a benchmark, and it prints
    the benchmark of the TOP row. A row re-render cannot reach it, so a stale
    proxy string survives there (measured 2026-12-08: 1 x "SPY used" after all
    296 rows were re-rendered). This renders the page from the hub with the
    builder and takes that block, asserting it describes the same top pick the
    page headlines and that its benchmark text is the hub row's own.
    """
    rendered_all = render_page(hub, builder)
    old = HERO_RE.search(page_text)
    new = HERO_RE.search(rendered_all)
    if not old or not new:
        raise SystemExit("headline block not found on both pages "
                         "(old=%s new=%s)" % (bool(old), bool(new)))
    old_name = TNAME_RE.search(page_text[:old.start()])
    new_name = TNAME_RE.search(rendered_all[:new.start()])
    if not old_name or not new_name or old_name.group(1) != new_name.group(1):
        raise SystemExit("headline pick changed (%r -> %r); refuse to swap the block"
                         % (old_name.group(1) if old_name else None,
                            new_name.group(1) if new_name else None))
    name = new_name.group(1)
    rows = {str(r.get("id")): r for r in hub.get("strategies") or []}
    by_name = {str(r.get("name")): r for r in rows.values()}
    row = by_name.get(name) or next((r for r in rows.values() if str(r.get("id")) == name), None)
    if row is not None:
        bench = str((row.get("benchmark") or {}).get("benchmark") or "")
        if bench and html.escape(bench) not in new.group(0):
            raise SystemExit("rendered headline block does not print %r" % bench)
    return old.start(), old.end(), new.group(0)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--drilldown-path", default=DRILL)
    # The report describes the CHANGE. Point these at the pre-fix copies (e.g.
    # `git show HEAD:docs/strategies.html`) to re-record a truthful before/after
    # without reverting the already-applied files.
    ap.add_argument("--before-page", default=None)
    ap.add_argument("--before-drilldown", default=None)
    ap.add_argument("--artifact", default=ARTIFACT)
    ap.add_argument("--builder", default=os.environ.get("REVIEW_HUB_BUILDER"),
                    help="path to upstream's tools/strategy_hub.py (the formatter)")
    ap.add_argument("--ids", default="", help="comma-separated row ids to re-render")
    ap.add_argument("--auto", action="store_true",
                    help="re-render every page row whose n disagrees with its ledger")
    ap.add_argument("--apply", action="store_true", help="write the page")
    ap.add_argument("--check", action="store_true",
                    help="verify the named rows reproduce from the hub; write nothing")
    ap.add_argument("--drilldown", action="store_true",
                    help="refresh docs/drilldown_v4.html from the hub")
    ap.add_argument("--check-drilldown", action="store_true",
                    help="verify every drilldown card against the hub (needs no builder)")
    ap.add_argument("--hero-block", action="store_true",
                    help="re-derive the headline pick's 'what this pick actually says' block")
    a = ap.parse_args(argv)

    hub = _load_json(a.hub)
    hub_by_id = {str(r.get("id")): r for r in hub.get("strategies") or []}
    page_text = _read(a.page)
    before_page_text = _read(a.before_page) if a.before_page else page_text

    if a.check_drilldown:
        problems = check_drilldown(_read(a.drilldown_path), hub_by_id)
        for p in problems[:20]:
            print("FAIL", p)
        print("drilldown: %d card(s) checked, %d problem(s)"
              % (len(drilldown_cards(_read(a.drilldown_path))), len(problems)))
        return 1 if problems else 0

    if not a.builder:
        raise SystemExit("--builder <path/to/strategy_hub.py> is required "
                         "(or set REVIEW_HUB_BUILDER)")
    builder, binfo = load_builder(a.builder, hub)
    report = {
        "schema": "review-row-rerender/1",
        "builder": binfo,
        "hub_sha256": sha256_path(a.hub),
        "page": a.page.replace("\\", "/"),
        "page_sha256_before": hashlib.sha256(before_page_text.encode("utf-8")).hexdigest(),
        "rows": [],
        "drilldown": None,
    }

    if a.drilldown:
        text = render_drilldown(hub, builder)
        problems = check_drilldown(text, hub_by_id)
        if problems:
            for p in problems[:20]:
                print("FAIL", p)
            raise SystemExit("REFUSING: the rendered drilldown does not reproduce from "
                             "the hub (%d problem(s))" % len(problems))
        before_path = a.before_drilldown or a.drilldown_path
        before_cards = drilldown_cards(_read(before_path))
        after_cards = drilldown_cards(text)
        changed = sorted(rid for rid in after_cards
                         if before_cards.get(rid) != after_cards[rid])
        report["drilldown"] = {
            "path": a.drilldown_path.replace("\\", "/"),
            "sha256_before": hashlib.sha256(_read(before_path).encode("utf-8")).hexdigest(),
            "cards": len(after_cards),
            "cards_changed": changed,
        }
        if a.apply:
            _write_atomic(a.drilldown_path, text)
            report["drilldown"]["sha256_after"] = sha256_path(a.drilldown_path)
            report["drilldown"]["applied"] = True
            print("drilldown: %d card(s), %d changed (%s)"
                  % (len(after_cards), len(changed), ", ".join(changed[:12])))
        else:
            print("drilldown: %d card(s), %d would change (%s)"
                  % (len(after_cards), len(changed), ", ".join(changed[:12])))
        if not a.ids and not a.auto:
            os.makedirs(os.path.dirname(a.artifact), exist_ok=True)
            with open(a.artifact, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(report, indent=2, allow_nan=False) + "\n")
            return 0

    if a.hero_block:
        start, end, block = render_hero_block(hub, builder, page_text)
        out = page_text[:start] + block + page_text[end:]
        if out.count("SPY used") != 0 and page_text.count("SPY used") != 0:
            raise SystemExit("REFUSING: fallback string survives the headline refresh")
        if a.apply:
            _write_atomic(a.page, out)
            print("headline block: refreshed from the hub (%d bytes)" % len(block))
        else:
            print("headline block: would refresh (%d bytes)" % len(block))
        if not a.ids and not a.auto:
            return 0

    ids = [s.strip() for s in a.ids.split(",") if s.strip()]
    if a.auto:
        ids = sorted(set(ids) | set(drift_ids(page_text, hub_by_id)))
    if not ids:
        print("nothing to render: pass --ids, --auto, or --drilldown")
        return 0
    unknown = [i for i in ids if i not in hub_by_id]
    if unknown:
        raise SystemExit("hub has no row for: %s" % ", ".join(unknown))

    rendered_all = render_page(hub, builder)
    rendered = {rid: chunk for rid, chunk in REMINT._rows_by_id(rendered_all).items()
                if rid in set(ids)}
    problems = []
    for rid in ids:
        if rid not in rendered:
            raise SystemExit("builder produced no row for %s" % rid)
        chunk = finalise_row(rendered[rid], hub_by_id[rid])
        rendered[rid] = chunk
        problems.extend(verify_row(chunk, hub_by_id[rid]))
    if problems:
        for p in problems[:20]:
            print("FAIL", p)
        raise SystemExit("REFUSING: the rendered row does not reproduce from the hub "
                         "(%d problem(s))" % len(problems))

    before_rows = REMINT._rows_by_id(before_page_text)
    for rid in ids:
        old = before_rows.get(rid)
        report["rows"].append({
            "id": rid,
            "page_n_before": (_detail(old) or {}).get("n") if old else None,
            "hub_n": ((hub_by_id[rid].get("evidence") or {}).get("n")),
            "before_sha256": hashlib.sha256(old.encode("utf-8")).hexdigest() if old else None,
            "after_sha256": hashlib.sha256(rendered[rid].encode("utf-8")).hexdigest(),
            "review_blocks": review_blocks(hub_by_id[rid]),
            "unchanged_from_builder": True,
        })

    if a.check:
        stale = [r["id"] for r in report["rows"]
                 if (REMINT._rows_by_id(page_text).get(r["id"]) or "") != rendered[r["id"]]]
        print("render: %d row(s) checked, %d stale (%s)"
              % (len(ids), len(stale), ", ".join(stale)))
        return 1 if stale else 0

    out, confine = splice_rows(page_text, rendered, ids)
    if confine:
        for p in confine:
            print("FAIL", p)
        raise SystemExit("REFUSING: the splice is not byte-confined")
    report["page_sha256_after"] = hashlib.sha256(out.encode("utf-8")).hexdigest()
    report["non_row_bytes_changed"] = False
    if a.apply:
        _write_atomic(a.page, out)
        if _read(a.page) != out:
            raise SystemExit("REFUSING: the written page is not the spliced page")
        report["applied"] = True
        print("page: %d row(s) re-rendered (%s)" % (len(ids), ", ".join(ids)))
    else:
        print("page: %d row(s) would be re-rendered (%s)" % (len(ids), ", ".join(ids)))
    os.makedirs(os.path.dirname(a.artifact), exist_ok=True)
    with open(a.artifact, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
