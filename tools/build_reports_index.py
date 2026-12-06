#!/usr/bin/env python3
"""Generate docs/reports.html — index of the written analysis (markdown reports).

The merged hub page embeds rendered dashboards; the reasoning behind them lives
in markdown reports at the repo root and in numbered folders. This page indexes
the financial reports that carry conclusions, with a lead sentence pulled from
each file, and links to the GitHub blob view (markdown rendered there).

    python tools/build_reports_index.py
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
REPO_SLUG = "eltonaguiar/antigravity_review_Nov192026"
BLOB = "https://github.com/" + REPO_SLUG + "/blob/main/"

GROUPS = {
    "Audit and verification": [
        "docs/ML_ALGORITHMS_INVENTORY.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/BENEFIT_OVERCLAIM_AUDIT.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/TOP_ACHIEVEMENTS_VERIFIED.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/SITE_CORRECTION_GAPS.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/AUDIT_OF_ITEM_B_TOTALS.md",
        "CONTEST/ROUND_01_2026-11-23/FUND_ANALYSIS_DEFECT_LEDGER.md",
        "10_KILO_VANILLA_HANSAW/AUDIT_SURFACES_FULL_REVIEW.md",
        "artifacts/2026-11-19T2308Z_linux-kilo-ext_deepseek-flash/AUDIT_SURFACES_FULL_REVIEW_2026-11-19.md",
    ],
    "Picks and contests": [
        "34_FINAL_PICKS_2026-11-23/buffy-freebuff.md",
        "34_FINAL_PICKS_2026-11-23/ZOOCODE_DEEPSEEK/PER_ASSET_CLASS_PICKS.md",
        "34_FINAL_PICKS_2026-11-23/GITHUB_COPILOT_DEEPSEEK/copilot.md",
        "34_FINAL_PICKS_2026-11-23/ZOOCODE_DEEPSEEK/TESTING_AND_BACKTESTING.md",
        "CONTEST/ROUND_01_2026-11-23/LEDGER.md",
        "CONTEST/ROUND_01_2026-11-23/PANEL_CYCLES.md",
        "28_MERCURY3_PER_CLASS_REVIEW_2026-11-22/THE_DECISION_2026-11-22_GitHubCopilot.MD",
        "28_MERCURY3_PER_CLASS_REVIEW_2026-11-22/PART6_WORTH_THE_MONEY_PLAN.md",
        "28_MERCURY3_PER_CLASS_REVIEW_2026-11-22/PART7_PROOF_METHODOLOGY.md",
        "reports/variant_screen_2026-12-01.md",
        "39_ENHANCED_STRATEGY_OPPORTUNITIES_2026-11-27.md",
    ],
    "Harvest and signals": [
        "35_TOP_GAINERS_HARVEST_2026-11-23/SYNTHESIS.md",
        "42_HARVEST_UPGRADE_2026-11-24/ANALYST_RATING_AND_HARVEST_PLAN.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/PREREG_ANALYST_UPGRADE_TEST.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/CALIBRATION_MATCHED_BENCHMARK_SPEC.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/DATABASE_SCHEMA.md",
        "42_HARVEST_UPGRADE_2026-11-24/tracker/ZOO_AUDIT_EXPECTANCY.md",
        "26_ASSET_CLASS_DOSSIERS/EDGE_HUNT_PLAN.md",
        "27_FLEET_BRAINSTORM_2026-11-22/FLEET_REVIEW_AND_BRAINSTORM.md",
        "26_PEER_REVIEWS/PEER_REVIEW_BUFFY_2026-11-19.md",
    ],
}

SUMMARY_OVERRIDES: dict[str, str] = {}
_overrides_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports_summaries.json")
if os.path.isfile(_overrides_path):
    with open(_overrides_path, "r", encoding="utf-8") as _fh:
        SUMMARY_OVERRIDES = json.load(_fh)

EXTERNAL_GROUPS = {
    "External repos (sibling projects)": [
        ("PASC — Portfolio &amp; Screen Control project guide",
         "https://eltonaguiar.github.io/PORTFOLIO_AND_SCREENCONTROL/",
         "PUBLISHED SITE",
         "Four topic areas (portfolio and multi-asset, screen and agent control, trading-strategy evidence, web scraping) with claim-by-claim audits. Updated 2026-11-24."),
        ("PASC progress log",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/03-trading-strategies/PROGRESS.md",
         "markdown · 104 KB",
         "Running log of PASC strategy work through 2026-11-25; closes the B7 value/HML line after measuring VLUE at net 25.23 bp/month against a 36 bp/month cash hurdle."),
        ("Value vs PEAD — outside evidence",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/03-trading-strategies/VALUE_VS_PEAD_EVIDENCE.md",
         "markdown · 17 KB",
         "Harvested evidence for the value premium and post-earnings drift, with each reported effect band marked PARTIAL or UNVERIFIED where no primary source was identified."),
        ("Roadmap — 200-item research queue",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/03-trading-strategies/ROADMAP_200_deepseek-flash.md",
         "markdown · 20 KB",
         "The ordered research queue the PASC strategy programme works through, item by item."),
        ("Real-time challenge — deepseek-flash",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/03-trading-strategies/REALTIMECHALLENGE_deepseek-flash_2026-11-22_0356_EST.MD",
         "markdown · 24 KB",
         "Same-day challenge transcript testing a model's live financial calls, 2026-11-22."),
        ("picks_schema.json",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/03-trading-strategies/picks_schema.json",
         "JSON · 5.2 KB",
         "Schema every strategy pick must satisfy before it can enter the PASC ledger."),
        ("portfolios.json",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/04-investment-strategy/portfolios.json",
         "JSON · 2.9 KB",
         "Portfolio definitions used by the multi-asset tracking work."),
        ("cost_basis_slippage_validation.json",
         "https://github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL/blob/main/02-portfolio-multi-asset/cost_basis_slippage_validation.json",
         "JSON · 723 B",
         "Cost-basis and slippage validation output for the multi-asset cost model."),
    ],
}

FENCE = re.compile(r"^```")
LISTISH = re.compile(r"^(\s*[-*+]\s|\s*\d+\.\s|>|\||#)")


def lead_sentence(text: str) -> str:
    """Pick a complete early sentence that carries figures, else the first complete one."""
    in_fence = False
    chunks = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        stripped = line.strip()
        if not stripped or LISTISH.match(line) or stripped.startswith("---"):
            continue
        if re.match(r"^\*\*[^*]{1,40}:\*\*", stripped) or stripped.startswith("|"):
            continue
        clean = re.sub(r"`([^`]*)`", r"\1", stripped)
        clean = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", clean)
        clean = re.sub(r"\*\*|__|\*", "", clean)
        chunks.append(re.sub(r"\s+", " ", clean).strip())
        if len(chunks) >= 60:
            break

    blob = " ".join(chunks)
    sentences = re.split(r"(?<=[.!?])\s+", blob)
    complete = [
        s for s in sentences
        if 40 <= len(s) <= 260
        and s[:1].isupper()
        and s.rstrip().endswith((".", "!", "?"))
        and not re.search(r"\b[0-9a-f]{7,}\b|origin/main|git (show|ls-tree)", s)
    ]
    if not complete:
        return (sentences[0][:240] if sentences else "")
    def score(i_s):
        i, sent = i_s
        digits = len(re.findall(r"\d", sent))
        pct = 3 if re.search(r"\d+(\.\d+)?\s?%", sent) else 0
        money = 2 if re.search(r"[$€£]\s?\d", sent) else 0
        return digits * 0.5 + pct + money - i * 0.15
    best = max(enumerate(complete[:18]), key=score)[1]
    return best.strip()


def title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip()[:120]
    return fallback


sections = []
counts = []
for group, paths in GROUPS.items():
    rows = []
    for rel in paths:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            continue
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(40000)
        title = title_of(text, os.path.basename(rel))
        lead = SUMMARY_OVERRIDES.get(rel) or lead_sentence(text)
        size_kb = os.path.getsize(path) / 1024.0
        mod = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path)))
        rows.append(
            '<li><a href="{url}" target="_blank" rel="noopener">{title}</a>'
            '<div class="meta">{rel} · {kb:.0f} KB · {mod}{cur}</div>'
            '<div class="lead">{lead}</div></li>'.format(
                url=html.escape(BLOB + rel, quote=True),
                title=html.escape(title),
                rel=html.escape(rel),
                kb=size_kb,
                mod=mod,
                cur=" · curated summary" if rel in SUMMARY_OVERRIDES else "",
                lead=html.escape(lead or "—"),
            )
        )
    if rows:
        counts.append((group, len(rows)))
        sections.append(
            '<section><h2>{g} <span class="n">{n}</span></h2><ul>{rows}</ul></section>'.format(
                g=html.escape(group), n=len(rows), rows="".join(rows)
            )
        )

for group, items in EXTERNAL_GROUPS.items():
    rows = []
    for title, url, kind, note in items:
        rows.append(
            '<li><a href="{url}" target="_blank" rel="noopener">{title}</a>'
            '<div class="meta">{kind} · external</div>'
            '<div class="lead">{note}</div></li>'.format(
                url=html.escape(url, quote=True),
                title=title,
                kind=html.escape(kind),
                note=html.escape(note),
            )
        )
    if rows:
        counts.append((group, len(rows)))
        sections.append(
            '<section><h2>{g} <span class="n">{n}</span></h2><ul>{rows}</ul></section>'.format(
                g=html.escape(group), n=len(rows), rows="".join(rows)
            )
        )

now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
total = sum(n for _, n in counts)

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reports — written analysis behind the numbers</title>
<style>
  :root {{ --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e; --accent:#58a6ff; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--fg);
          font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }}
  .wrap {{ max-width:1080px; margin:0 auto; padding:18px 18px 40px; }}
  h1 {{ font-size:19px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); font-size:12px; margin-bottom:16px; }}
  section {{ background:var(--card); border:1px solid var(--border); border-radius:8px;
             padding:14px 16px; margin-bottom:14px; }}
  h2 {{ font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted);
        margin:0 0 10px; font-weight:600; }}
  h2 .n {{ color:var(--accent); margin-left:6px; }}
  ul {{ list-style:none; margin:0; padding:0; }}
  li {{ padding:9px 0; border-bottom:1px solid #21262d; }}
  li:last-child {{ border-bottom:0; }}
  li a {{ color:var(--accent); text-decoration:none; font-size:14px; font-weight:500; }}
  li a:hover {{ text-decoration:underline; }}
  .meta {{ color:var(--muted); font-size:11px; margin-top:2px; font-family:ui-monospace,Consolas,monospace; }}
  .lead {{ color:var(--fg); opacity:.86; font-size:12.5px; margin-top:4px; line-height:1.45; }}
  footer {{ color:var(--muted); font-size:11px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Reports — the written analysis behind the numbers</h1>
  <div class="sub">{total} financial reports indexed · generated {now} · links open the rendered markdown on GitHub</div>
  {sections}
  <footer>PAPER ONLY. These reports record what was tested and what was refuted; a report title is not evidence of an edge.</footer>
</div>
</body>
</html>
""".format(total=total, now=now, sections="".join(sections))

with open(os.path.join(DOCS, "reports.html"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)
print("wrote docs/reports.html", len(page), "chars,", total, "reports")
