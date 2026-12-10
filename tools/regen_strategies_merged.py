#!/usr/bin/env python3
"""Regenerate the data-derived figures on docs/strategies_merged.html from source.

The merged page had several vintages of the same number: asset-class badges that
disagreed with the hub rows and the trade ledger, a section-8 census left over
from an older snapshot, four different "closed trades" totals, and a handful of
row stats copied from IID t-stats / missing fields instead of the hub's declared
values. Every figure this tool rewrites is a projection of one of two artifacts:

  docs/strategies_hub.json   - strategy rows (asset_class, status, evidence.*)
  docs/all_trades.csv        - the flat per-trade ledger

What is regenerated
-------------------
* class badges: strategy count from strategies[], "with closed trades" and the
  trade total from the CSV joined on strategy_id. Mean net / pooled t / PF stay
  the hub's class_performance values (the only published pooled estimate) and
  are labelled as such in the badge title.
* section 8: BLOCKED_ON_DATA / OBSERVE / GATE / ELIMINATED counts and the
  per-class blocked breakdown, all from strategies[].status.
* trade totals: every "106,781", "99,461" and "79,440" figure becomes the CSV
  row count; the tier-split sentence is rewritten from the hub evidence tiers;
  the section-2 mean/trade and win rate are recomputed from the CSV.
* five rows whose stats did not match the hub's declared evidence fields:
  n <- evidence.n, t <- evidence.t (entry-date clustered), PF <- evidence.PF or
  evidence.pf. The falsifier table headers name the field each column reads.
* the section-2 ledger table gains a Status column from strategies[].status
  (with the hub's artifact note for engine-absent rows and a title when the
  row's status conflicts with class_baseline_leaderboard).
* CH-B1's prose now states the hub status (OBSERVE) instead of guessing.

    python tools/regen_strategies_merged.py            # apply
    python tools/regen_strategies_merged.py --check    # exit 1 on drift, write nothing
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
HUB = os.path.join(DOCS, "strategies_hub.json")
LEDGER = os.path.join(DOCS, "all_trades.csv")
PAGE = os.path.join(DOCS, "strategies_merged.html")

# The five rows that disagreed with strategies[].evidence, keyed by the label
# printed in the page. Values are read from the hub; nothing is hard-coded here.
ROW_FIXES = {
    "PC-02": ("small", "PC-02"),
    "EQ-06 (breadth thrust)": ("falsifier", "EQ-06"),
    "BOND_CREDIT_MOMENTUM": ("falsifier", "BOND_CREDIT_MOMENTUM"),
    "R2_best_six_months": ("falsifier", "R2_best_six_months"),
    "R18_crypto_monthly_rp_mom": ("falsifier", "R18_crypto_monthly_rp_mom"),
}

STATUS_TITLES = {
    "OBSERVE": "Watched only. Kept because the claim is interesting, but no promotable evidence exists.",
    "ELIMINATED": "Tested and failed, usually because the edge vanished out of sample or did not beat buy-and-hold.",
    "QUARANTINED": "Quarantined: excluded from tradeable results until its evidence is reconciled.",
    "GATE": "Gate/control row rather than a tradeable signal.",
    "BLOCKED_ON_DATA": "Cannot be evaluated yet: a required data series is missing.",
    "CANDIDATE": "Has positive backtest signal but is not yet forward-validated.",
    "ACCUMULATING": "Collecting evidence; not enough closed trades for a verdict.",
    "RETIRED": "Retired from the board.",
}
STATUS_COLORS = {
    "ELIMINATED": "#f85149", "QUARANTINED": "#db6d28", "OBSERVE": "#8b949e",
    "BLOCKED_ON_DATA": "#db6d28", "GATE": "#a371f7", "CANDIDATE": "#3fb950",
    "ACCUMULATING": "#58a6ff", "RETIRED": "#8b949e",
}


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def fmt_n(n):
    return f"{n:,}" if n < 1000 else f"{n / 1000:.1f}k"


def fmt_stat(v):
    """Keep the declared value, but pad 1-2 decimal values to two places."""
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v:.2f}" if round(v, 2) == v else str(v)
    return str(v)


def sub_once(pattern, repl, text, name, already=None, flags=0):
    """Apply one regex substitution, refusing to guess when the anchor moved."""
    new, n = re.subn(pattern, repl, text, flags=flags)
    if n == 1:
        return new
    if n == 0 and already is not None and already in text:
        return text
    raise SystemExit("FAIL: %s matched %d times (expected 1)" % (name, n))


def derive(hub_path=HUB, ledger_path=LEDGER):
    hub = load_json(hub_path)
    strategies = hub.get("strategies") or hub.get("rows") or []
    by_id = {s.get("id"): s for s in strategies if s.get("id")}
    with open(ledger_path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    trades_by_id = collections.Counter(r["strategy_id"] for r in rows)
    members = collections.defaultdict(int)
    with_trades = collections.defaultdict(int)
    class_trades = collections.Counter()
    for s in strategies:
        cls = s.get("asset_class") or "UNKNOWN"
        members[cls] += 1
        n = trades_by_id.get(s.get("id"), 0)
        class_trades[cls] += n
        if n:
            with_trades[cls] += 1
    unmapped = sorted(set(trades_by_id) - set(by_id))
    if unmapped:
        raise SystemExit("FAIL: ledger strategy_ids not in the hub: %s" % unmapped[:10])
    if sum(class_trades.values()) != len(rows):
        raise SystemExit("FAIL: per-class trades sum to %d, ledger has %d"
                         % (sum(class_trades.values()), len(rows)))

    counts = collections.Counter(str(s.get("status") or "UNKNOWN").upper() for s in strategies)
    declared = {str(k).upper(): int(v) for k, v in (hub.get("status_counts") or {}).items()}
    drift = sorted(k for k in set(declared) | set(counts) if declared.get(k, 0) != counts.get(k, 0))
    if drift:
        raise SystemExit("FAIL: hub status_counts disagree with its rows for %s" % ", ".join(drift))

    blocked_by_class = collections.Counter(
        (s.get("asset_class") or "?").lower() for s in strategies
        if str(s.get("status")).upper() == "BLOCKED_ON_DATA")

    net = []
    cost = []
    for r in rows:
        try:
            net.append(float(r["net_pct"]))
        except (TypeError, ValueError):
            pass
        if (r.get("cost_bps_rt") or "").strip():
            try:
                cost.append(float(r["cost_bps_rt"]))
            except ValueError:
                pass

    tier = collections.Counter()
    for s in strategies:
        for t in ((s.get("evidence") or {}).get("trades") or []):
            tier[str((t or {}).get("tier") or "").upper()] += 1
    live = tier["LIVE_PAPER"]
    forward = tier["PAPER_FORWARD"]

    baseline_status = {r.get("id"): r.get("status") for r in hub.get("class_baseline_leaderboard") or []}

    return {
        "hub": hub,
        "strategies": strategies,
        "by_id": by_id,
        "class_perf": hub.get("class_performance") or {},
        "members": members,
        "with_trades": with_trades,
        "class_trades": class_trades,
        "counts": counts,
        "blocked_by_class": blocked_by_class,
        "total": len(rows),
        "mean": statistics.mean(net),
        "win": sum(1 for v in net if v > 0) / len(net),
        "cost_rows": len(cost),
        "cost_median": statistics.median(cost) if cost else None,
        "live": live,
        "forward": forward,
        "tier_total": sum(tier.values()),
        "baseline_status": baseline_status,
    }


def badge_repl(d, cls):
    perf = d["class_perf"].get(cls) or {}
    n = d["class_trades"].get(cls, 0)
    count = d["members"].get(cls, 0)
    ev = d["with_trades"].get(cls, 0)
    mean = perf.get("mean_net_pct")
    t = perf.get("pooled_t")
    pf = perf.get("pooled_pf")

    def num(v, spec):
        return format(v, spec) if isinstance(v, (int, float)) else "n/a"

    title = ("%s: %d strategies, %d with closed trades, %s trades. "
             "Mean net %s pp/trade, pooled t %s, PF %s (mean/t/PF from class_performance). "
             "Backtest evidence only \u2014 not forward-validated and not a capital signal."
             % (cls, count, ev, format(n, ","), num(mean, "+.2f"), num(t, ".2f"), num(pf, ".2f")))
    cv = "%spp \u00b7 t %s \u00b7 n %s" % (num(mean, "+.2f"), num(t, ".2f"), fmt_n(n))
    return title, cv


def regen(text, d):
    counts = d["counts"]
    blocked = counts.get("BLOCKED_ON_DATA", 0)
    observe = counts.get("OBSERVE", 0)
    gate = counts.get("GATE", 0)
    eliminated = counts.get("ELIMINATED", 0)
    structural = observe + gate + eliminated
    tracked = blocked + structural
    total = d["total"]

    # ---- class badges ------------------------------------------------
    badge_re = re.compile(
        r'(<span class="cbadge [^"]+" data-class="([A-Z]+)" title=")([^"]*)(">'
        r'<i class="dot"></i><b>[A-Z]+</b><span class="cv">)([^<]*)(</span></span>)')

    def badge(m):
        title, cv = badge_repl(d, m.group(2))
        return m.group(1) + title + m.group(4) + cv + m.group(6)

    text, n = badge_re.subn(badge, text)
    if n != len(d["members"]):
        raise SystemExit("FAIL: rewrote %d of %d class badges" % (n, len(d["members"])))

    # ---- section 8 ---------------------------------------------------
    text = sub_once(r'8\. Blocked / NO_DATA &mdash; \d+ strategies tracked',
                    '8. Blocked / NO_DATA &mdash; %d strategies tracked' % tracked, text,
                    "section-8 heading")
    text = sub_once(r'(<div style="color:#3fb950;font-size:1\.4em;font-weight:700;">)\d+(</div>)',
                    lambda m: m.group(1) + str(blocked) + m.group(2), text, "section-8 blocked count")
    breakdown = " &middot; ".join(
        "%s %d" % (cls, n) for cls, n in
        sorted(d["blocked_by_class"].items(), key=lambda kv: (-kv[1], kv[0])))
    text = sub_once(
        r'(<div style="color:#8b949e;font-size:11\.5px;">)(?:[a-z]+ \d+(?: &middot; )?)+(</div>)',
        lambda m: m.group(1) + breakdown + m.group(2), text, "section-8 blocked breakdown")
    text = sub_once(r'(<div style="color:#d29922;font-size:1\.4em;font-weight:700;">)\d+(</div>)',
                    lambda m: m.group(1) + str(structural) + m.group(2), text,
                    "section-8 structural count")
    text = sub_once(
        r'(<span title="Watch only; insufficient trades\.">OBSERVE</span> )\d+'
        r'( &middot; <span title="Currently inside an active gate review\.">GATE</span> )\d+'
        r'( &middot; <span title="Failed a gate or evidence negative\.">ELIMINATED</span> )\d+',
        lambda m: m.group(1) + str(observe) + m.group(2) + str(gate) + m.group(3) + str(eliminated),
        text, "section-8 structural detail")
    text = sub_once(r'Every one of the \d+ repairable blocks',
                    'Every one of the %d repairable blocks' % blocked, text,
                    "section-8 repairable prose")

    # ---- trade totals ------------------------------------------------
    # Sentence that pairs the total with a tier split.
    tier_sentence = ('%s of its %s trades are BACKTEST (or untagged) and %d are forward/paper'
                     % (format(total - d["live"] - d["forward"], ","), format(total, ","),
                        d["live"] + d["forward"]))
    text = sub_once(
        r'106,769 of its 106,781 trades are BACKTEST and 12 are forward/paper',
        lambda m, s=tier_sentence: s,
        text, "section-2 tier sentence", already=tier_sentence)
    # Footer provenance: the old tier split no longer describes the artifacts.
    footer = ('Ledger (<code>docs/all_trades.csv</code>): <b>%s closed trades</b>; '
              '%d are forward/paper (%d PAPER_FORWARD, %d LIVE_PAPER) per the hub evidence ledger.'
              % (format(total, ","), d["live"] + d["forward"], d["forward"], d["live"]))
    text = sub_once(
        r'Ledger tier split \(<code>docs/all_trades\.csv</code>, <code>tier</code> on 100% of '
        r'106,781 rows\): <b>106,769 BACKTEST / 2 PAPER_FORWARD / 10 LIVE_PAPER</b> &middot; '
        r'split recounted from the CSV against the 106,781 trades embedded in '
        r'findtorontoevents_antigravity\.ca <code>docs/strategy_hub/strategies_hub\.json</code> '
        r'&mdash; 0\.000%pt disagreement per bucket, checked by '
        r'<code>tools/verify_all_trades_tier\.py</code> in that repo\.',
        lambda m, s=footer: s, text, "footer tier split", already=footer)
    # Every remaining occurrence of an older total.
    for old in ("106,781", "99,461", "79,440"):
        text = text.replace(old, format(total, ","))

    # Section-2 summary cards.
    text = sub_once(
        r'(<div style="color:#8b949e;font-size:11px;text-transform:uppercase;letter-spacing:\.5px;">Mean / trade</div>\s*'
        r'<div style="color:#3fb950;font-size:20px;font-weight:600;">)[^<]*(</div>)',
        lambda m: m.group(1) + "%+.2f%%" % d["mean"] + m.group(2), text, "mean/trade")
    text = sub_once(
        r'(<div style="color:#8b949e;font-size:11px;text-transform:uppercase;letter-spacing:\.5px;">Win rate</div>\s*'
        r'<div style="color:#c9d1d9;font-size:20px;font-weight:600;">)[^<]*(</div>)',
        lambda m: m.group(1) + "%.0f%%" % (100 * d["win"]) + m.group(2), text, "win rate")
    text, _ = re.subn(r'\(\d[\d,]* rows carry cost\)',
                     "(%s rows carry cost)" % format(d["cost_rows"], ","), text)

    # ---- five row stats ---------------------------------------------
    for label, (kind, sid) in ROW_FIXES.items():
        s = d["by_id"][sid]
        ev = s.get("evidence") or {}
        n = ev.get("n")
        t = ev.get("t")
        pf = ev.get("PF") if ev.get("PF") is not None else ev.get("pf")
        vals = []
        if n is not None:
            vals.append('<td style="padding:6px;text-align:right;">%s</td>' % fmt_stat(n))
        if t is not None:
            vals.append('<td style="padding:6px;text-align:right;">%s</td>' % fmt_stat(t))
        if pf is not None:
            vals.append('<td style="padding:6px;text-align:right;">%s</td>' % fmt_stat(pf))
        if kind == "small":  # the top-return table: name, return, n
            text = sub_once(
                r'(<td style="padding:7px 6px;">%s</td>(?:<td[^>]*>[^<]*</td>){1})<td[^>]*>[^<]*(</td>)' % re.escape(label),
                lambda m: m.group(1)
                + '<td style="padding:7px 6px;text-align:right;color:#8b949e;">%s' % fmt_stat(n)
                + m.group(2), text, "row %s" % label)
        else:
            text = sub_once(
                r'(<td style="padding:6px;">%s</td>)(?:<td style="padding:6px;text-align:right;[^"]*">[^<]*</td>){%d}'
                % (re.escape(label), len(vals)),
                lambda m, v="".join(vals): m.group(1) + v, text, "row %s" % label)

    bond_ev = (d["by_id"].get("BOND_CREDIT_MOMENTUM") or {}).get("evidence") or {}
    if bond_ev.get("PF") is not None or bond_ev.get("pf") is not None:
        text = text.replace("Missing PF + timestamps", "Timestamps missing")

    # Column headers: say which hub field each column reads.
    t_head = ('<th style="padding:7px 6px;text-align:right;" title="docs/strategies_hub.json '
              'strategies[].evidence.t (entry-date clustered, not t_iid)">t (clustered)</th>')
    text = sub_once(r'<th style="padding:7px 6px;text-align:right;">t \(IID\)</th>',
                    lambda m, s=t_head: s, text, "t column header", already=t_head)
    pf_head = ('<th style="padding:7px 6px;text-align:right;" title="docs/strategies_hub.json '
               'strategies[].evidence.PF, else evidence.pf">PF</th>')
    text = sub_once(r'<th style="padding:7px 6px;text-align:right;">PF</th>',
                    lambda m, s=pf_head: s, text, "PF column header", already=pf_head)

    # ---- ledger table Status column ---------------------------------
    start = text.find("2. Large-Ledger Cross-Check")
    end = text.find("3. Top-10 Outlier Audit")
    if start < 0 or end < start:
        raise SystemExit("FAIL: cannot locate section 2 in the page")
    block = text[start:end]
    artifacts = set(re.findall(
        r'<td style="padding:6px;">([^<]+)</td>[^<]*<td[^<]*</td>[^<]*<td[^<]*</td>'
        r'<td style="padding:6px;color:#f85149;font-weight:600;">Artifact ', block))
    added_header = False
    if 'Status</th>' not in block:
        block = sub_once(
            r'(<th style="padding:8px 6px;font-weight:500;text-align:right;">n</th>)',
            r'\1\n          <th style="padding:8px 6px;font-weight:500;">Status</th>',
            block, "ledger status header")
        added_header = True

    def add_status(m):
        name = m.group(1)
        s = d["by_id"].get(name)
        status = str(s.get("status")).upper() if s else "UNKNOWN"
        color = STATUS_COLORS.get(status, "#8b949e")
        note = ""
        title = STATUS_TITLES.get(status, status)
        if name in artifacts:
            note = ' &middot; artifact (engine absent)'
        base = d["baseline_status"].get(name)
        if base and base.upper() != status:
            title += " Hub conflict: class_baseline_leaderboard says %s." % base.upper()
        return (m.group(0)[:-len("</tr>")]
                + '<td style="padding:7px 6px;color:%s;" title="%s">%s%s</td>'
                % (color, title, status, note) + "</tr>")

    block, nrows = re.subn(
        r'<tr[^>]*><td style="padding:7px 6px;">([^<]+)</td>(?:<td[^>]*>[^<]*</td>){2}</tr>',
        add_status, block)
    if added_header and nrows == 0:
        raise SystemExit("FAIL: no ledger rows found in section 2")
    if added_header and nrows != 7:
        raise SystemExit("FAIL: annotated %d ledger rows, expected 7" % nrows)
    anchor = ("Rows ordered by return. Small-n strategies (e.g. FU_MULTI_TREND, n=40) "
              "should be read with caution.")
    note = (" Status is the hub's <code>strategies[]</code> status: QUARANTINED, ELIMINATED "
            "and OBSERVE rows are not tradeable signals.")
    if note not in block:
        block = block.replace(anchor, anchor + note, 1)
    text = text[:start] + block + text[end:]

    # ---- CH-B1 prose ------------------------------------------------
    chb1 = d["by_id"].get("CH-B1")
    if chb1:
        status = str(chb1.get("status")).upper()
        title = STATUS_TITLES.get(status, status)
        text = sub_once(
            r'likely <span title="Failed a gate or evidence negative\.">ELIMINATED</span>',
            'hub status <span title="%s">%s</span>' % (title, status),
            text, "CH-B1 status",

            already='hub status <span title="%s">%s</span>' % (title, status))
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 on drift, write nothing")
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--ledger", default=LEDGER)
    a = ap.parse_args(argv)

    d = derive(a.hub, a.ledger)
    old = read(a.page)
    new = regen(old, d)
    if a.check:
        if new != old:
            print("DRIFT: %s does not project %s + %s"
                  % (os.path.basename(a.page), os.path.basename(a.hub), os.path.basename(a.ledger)))
            return 1
        print("OK: %s projects %s + %s (%d trades, %d strategies)"
              % (os.path.basename(a.page), os.path.basename(a.hub), os.path.basename(a.ledger),
                 d["total"], len(d["strategies"])))
        return 0
    if new != old:
        write(a.page, new)
        print("regenerated %s from %s + %s: %d strategies, %d trades"
              % (os.path.basename(a.page), os.path.basename(a.hub), os.path.basename(a.ledger),
                 len(d["strategies"]), d["total"]))
    else:
        print("no drift: %s already projects %s + %s"
              % (os.path.basename(a.page), os.path.basename(a.hub), os.path.basename(a.ledger)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
