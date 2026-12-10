#!/usr/bin/env python3
"""Screen a selection of filed picks against a subset of the admissibility rules.

Source of the rules: 34_FINAL_PICKS_2026-11-23/README.md sections 5-6 (every number
carries n, measured-or-assumed cost, stated trial count, DSR >= 0.95, PBO <= 0.10).

Inputs (read only):
  34_FINAL_PICKS_2026-11-23/*/picks.json   structured filings
  34_FINAL_PICKS_2026-11-23/VETTING_LEDGER.md  the operator's per-pick verdicts
  docs/best_picks.json                    endorsed vehicles (frozen contest consensus)

Outputs:
  docs/data/valid_picks_2026-12-10.json    the rows below, with their reasons
  docs/data/valid_picks_2026-12-10.html    the rendered block
  docs/index.html                         with --apply, replaces the block between
                                          <!-- VALID_PICKS:START --> and :END -->

A pick is VALID in this screen only if it clears n>=30, DSR>=0.95 and PBO<=0.10
with a positive net edge; NEAR MISS if it has n>=30 and DSR>=0.5; otherwise
REJECTED with the number that killed it. Other admissibility gates are not checked.

Usage: python3 tools/build_valid_picks.py [--apply]
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICKS_DIR = ROOT / "34_FINAL_PICKS_2026-11-23"
OUT_JSON = ROOT / "docs" / "data" / "valid_picks_2026-12-10.json"
OUT_FRAG = ROOT / "docs" / "data" / "valid_picks_2026-12-10.html"
INDEX = ROOT / "docs" / "index.html"
START = "<!-- VALID_PICKS:START -->"
END = "<!-- VALID_PICKS:END -->"

MIN_N, MIN_DSR, MAX_PBO = 30, 0.95, 0.10
BP = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*bp")
AS_OF = "2026-12-10"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def first_bp(text):
    m = BP.search(str(text or ""))
    return float(m.group(1)) if m else None


def classify(n, dsr, pbo, net_bp):
    fails = []
    if n is None or n < MIN_N:
        fails.append("n %s < %d" % ("unstated" if n is None else n, MIN_N))
    if dsr is None or dsr < MIN_DSR:
        fails.append("DSR %s < %.2f" % ("unstated" if dsr is None else dsr, MIN_DSR))
    if pbo is None:
        fails.append("PBO unstated - cannot clear the gate")
    elif pbo > MAX_PBO:
        fails.append("PBO %s > %.2f" % (pbo, MAX_PBO))
    if net_bp is None:
        fails.append("net edge unstated - nothing to measure")
    elif net_bp <= 0:
        fails.append("net %+g bp <= 0" % net_bp)
    if not fails:
        return "VALID", ""
    if n is not None and n >= MIN_N and dsr is not None and dsr >= 0.5:
        return "NEAR MISS", "; ".join(fails)
    return "REJECTED", "; ".join(fails)


def ledger_rows():
    rows, path = [], PICKS_DIR / "VETTING_LEDGER.md"
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 7 or not cells[0].isdigit():
            continue
        pick = cells[1].strip("*").strip()
        c4 = cells[4].strip("*").strip()
        n = int(c4) if c4.isdigit() else None
        vetting = cells[6].strip("*")
        net = first_bp(cells[3])
        dsr_m = re.search(r"DSR\s*([\d.]+)", cells[5] + " " + cells[7])
        dsr = float(dsr_m.group(1)) if dsr_m else None
        verdict, fails = classify(n, dsr, None, net)
        rows.append(dict(kind="PICK", source="VETTING_LEDGER.md", agent="Kilo (vetted by operator)",
                         cls=cells[2], pick=pick, n=n, dsr=dsr, pbo=None, net_bp=net,
                         verdict=("REJECTED" if vetting.startswith("REJECT") and verdict != "VALID" else verdict),
                         reason=fails))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    rows = []
    seen = set()

    # 1. Vehicles the estate actually holds (frozen contest consensus).
    best = load(ROOT / "docs" / "best_picks.json")
    for r in best.get("rows", []):
        if str(r.get("endorsement", "")).startswith("ENDORSE"):
            rows.append(dict(kind="VEHICLE", source="docs/best_picks.json",
                             agent="%d agent entries" % r.get("agent_count", 0),
                             cls=r["class"], pick=r["consensus_pick"], n=None, dsr=None, pbo=None,
                             net_bp=None, verdict="HOLD AS VEHICLE", reason=r.get("why", "")))
            seen.add(str(r["consensus_pick"]).upper())

    # 2. Copilot's per-class rows: a filed pick, or an explicitly open question.
    vehicle_classes = {r["cls"] for r in rows if r["kind"] == "VEHICLE"}
    cop = load(PICKS_DIR / "GITHUB_COPILOT_DEEPSEEK" / "picks.json")
    for cls, r in (cop.get("per_class") or {}).items():
        pick = str(r.get("pick", ""))
        if pick.lower().startswith("none") and (cls in vehicle_classes or
                str(r.get("verdict", "")).upper() not in ("CANDIDATE", "ALIVE")):
            continue
        net = first_bp(r.get("edge"))
        verdict, fails = classify(r.get("n"), r.get("dsr"), r.get("pbo"), net)
        rows.append(dict(kind="PICK", source="GITHUB_COPILOT_DEEPSEEK/picks.json",
                         agent="GitHub Copilot", cls=cls, pick=pick, n=r.get("n"),
                         dsr=r.get("dsr"), pbo=r.get("pbo"), net_bp=net,
                         verdict=("OPEN QUESTION" if pick.lower().startswith("none") else verdict),
                         reason=(r.get("edge") if pick.lower().startswith("none") else fails)))

    # 3. Kilo's shortlist: the rows it itself ranked as closest to the DSR gate.
    kilo = load(PICKS_DIR / "KILOCODE_VSCODE" / "picks.json")
    for r in (kilo.get("g3_shortlist") or []):
        verdict, fails = classify(r.get("n"), r.get("dsr_now"), None, None)
        rows.append(dict(kind="PICK", source="KILOCODE_VSCODE/picks.json (g3_shortlist)",
                         agent="Kilo Code", cls=r.get("class"), pick=str(r.get("sym")) + " long",
                         n=r.get("n"), dsr=r.get("dsr_now"), pbo=None, net_bp=None,
                         verdict=verdict,
                         reason="; ".join(x for x in (fails, "needs n=%s" % r.get("needed_n")) if x)))

    # 4. The operator's per-pick verdicts from the vetting ledger.
    for r in ledger_rows():
        key = r["pick"].split()[0].upper()
        if key in seen:
            continue
        seen.add(key)
        rows.append(r)

    counts = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    valid = [r for r in rows if r["verdict"] == "VALID"]

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(dict(as_of=AS_OF, thresholds=dict(min_n=MIN_N, min_dsr=MIN_DSR,
                              max_pbo=MAX_PBO), counts=counts, valid_count=len(valid), rows=rows),
                              indent=1) + "\n", encoding="utf-8")

    e = html.escape
    order = {"VALID": 0, "HOLD AS VEHICLE": 1, "OPEN QUESTION": 2, "NEAR MISS": 3, "REJECTED": 4}
    body = []
    for r in sorted(rows, key=lambda x: (order.get(x["verdict"], 9), str(x["cls"]))):
        num = lambda v, f: f % v if v is not None else "&mdash;"
        body.append(
            "      <tr><td><b>%s</b></td><td>%s</td><td class=\"wrap-cell\">%s</td><td>%s</td>"
            "<td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td>"
            "<td class=\"wrap-cell\">%s</td></tr>"
            % (e(r["verdict"]), e(str(r["cls"])), e(r["pick"]), e(r["agent"]),
               num(r["n"], "%s"), num(r["dsr"], "%.4f"), num(r["pbo"], "%.3f"), num(r["net_bp"], "%+g bp"),
               e(r["reason"])))
    frag = """<div class="card" id="valid-picks-%s">
  <h3>Cross-agent re-vetting &middot; %s</h3>
  <p>A selection from structured filings, the vetting ledger and the vehicle consensus is screened for
  n &ge; 30, DSR &ge; 0.95, PBO &le; 0.10 and positive net edge. This is not a complete review of every
  filing or of all the admissibility rules in README &sect;5&ndash;6. Result:
  <b>%d screened picks pass these thresholds</b>, %d vehicle(s) hold, %d near miss(es),
  %d open question(s), %d rejected. Figures are taken from the cited sources, not independently recomputed.</p>
  <table>
    <thead><tr><th>verdict</th><th>class</th><th>pick</th><th>agent</th><th class="num">n</th><th class="num">DSR</th><th class="num">PBO</th><th class="num">net</th><th>why</th></tr></thead>
    <tbody>
%s
    </tbody>
  </table>
  <p class="mute">Screening reasons use each row's own numbers (n, DSR, PBO, net); the operator's
  per-pick reasoning for the Kilo rows is kept in <span class="mono">VETTING_LEDGER.md</span>. A claimed net below a
  measured cost band is not impossible by itself &mdash; it implies a larger gross edge that was never shown &mdash;
  so no row here is rejected on cost alone.</p>
  <p class="mute">Computed %s by <span class="mono">tools/build_valid_picks.py</span> from
  <span class="mono">34_FINAL_PICKS_2026-11-23/</span> and <span class="mono">docs/best_picks.json</span>;
  rows and reasons in <span class="mono">docs/data/valid_picks_%s.json</span>. Paper only. Not investment advice.</p>
</div>""" % (AS_OF, AS_OF, len(valid), counts.get("HOLD AS VEHICLE", 0), counts.get("NEAR MISS", 0),
           counts.get("OPEN QUESTION", 0), counts.get("REJECTED", 0), "\n".join(body), AS_OF, AS_OF)
    OUT_FRAG.write_text(frag + "\n", encoding="utf-8")

    if args.apply:
        page = INDEX.read_text(encoding="utf-8")
        if START not in page or END not in page:
            raise SystemExit("index.html has no VALID_PICKS markers; add them once, then re-run")
        pre, rest = page.split(START, 1)
        _, post = rest.split(END, 1)
        INDEX.write_text(pre + START + "\n" + frag + "\n" + END + post, encoding="utf-8")
        print("applied block to docs/index.html")

    print(json.dumps(counts, sort_keys=True), "valid=%d" % len(valid))


if __name__ == "__main__":
    main()
