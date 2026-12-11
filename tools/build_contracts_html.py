#!/usr/bin/env python3
"""Render the DSR/PBO contract, the forward claim rules and the trial-count sensitivity as one page."""
from __future__ import annotations
import html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(DOCS, "contracts.html")
sys.path.insert(0, HERE)
import dsr_disclosure as rule_dsr  # noqa: E402  (the disclosure rule of record)

def md_to_html(md):
    out, in_code, in_table = [], False, False
    for line in md.splitlines():
        if line.startswith("```"):
            in_code = not in_code
            out.append("<pre>" if in_code else "</pre>")
            continue
        if in_code:
            out.append(html.escape(line)); continue
        if re.match(r"^\|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            tag = "th" if not in_table else "td"
            if not in_table:
                out.append("<table>")
                in_table = True
            out.append("<tr>" + "".join("<%s>%s</%s>" % (tag, inline(c), tag) for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>"); in_table = False
        if line.startswith("#"):
            n = len(line) - len(line.lstrip("#"))
            out.append("<h%d>%s</h%d>" % (n, inline(line[n:].strip()), n))
        elif line.strip().startswith("- "):
            out.append("<li>%s</li>" % inline(line.strip()[2:]))
        elif line.strip():
            out.append("<p>%s</p>" % inline(line.strip()))
    if in_table: out.append("</table>")
    return "\n".join(out)

def inline(s):
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    s = re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)
    return s

def main():
    dsr = json.load(open(os.path.join(DOCS, "dsr_sensitivity.json"), encoding="utf-8"))
    surv = dsr.get("survivors", {})
    sr0 = dsr.get("sr0_at_each_N", {})
    ns = dsr.get("n_values", [])
    grid = "<table><tr><th>N</th>" + "".join("<th>%s</th>" % n for n in ns) + "</tr>"
    grid += "<tr><td>survivors (DSR&#8805;0.95)</td>" + "".join("<td>%s</td>" % surv.get(str(n), "-") for n in ns) + "</tr>"
    grid += "<tr><td>SR0 per trade</td>" + "".join("<td>%.3f</td>" % sr0.get(str(n), 0) for n in ns) + "</tr></table>"
    # The grid is a survivor count.  It is not rendered without the dispersion, trial count
    # and construction that produced it: a count without V is not comparable across seats.
    basis = dsr.get("survivor_count_basis")
    if not basis:
        sd = dsr.get("sd_cross_sectional")
        if sd is None:
            print("build_contracts_html: REFUSING to render a survivor count - "
                  "docs/dsr_sensitivity.json carries no sd_cross_sectional")
            return 2
        basis = {
            "v": sd ** 2,
            "sd": sd,
            "n": ns,
            "construction": "cross-sectional",
            "construction_text": "SR0(N) = SD_cs * [(1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))]; "
                                 "DSR = Phi((sr - SR0) * sqrt(n-1) / denom), "
                                 "denom = sqrt(1 - skew*sr + (kurt-1)/4 * sr^2)",
            "v_definition": ("cross-sectional sample variance (ddof=1) of per-trade Sharpe across %s "
                             "strategy rows with >= %s dated trades in docs/all_trades_canonical.json"
                             % (dsr.get("strategies_evaluated"),
                                (dsr.get("inputs") or {}).get("min_dated_trades"))),
        }
    rule_dsr.require_basis(basis, context="survivor count (contracts.html)")
    basis_html = rule_dsr.html_basis_note(
        basis,
        extra=("Measured independently by tools/measure_dsr_dispersion.py into "
               "docs/dsr_dispersion_measurement.json; a count that does not print these four "
               "fields is not comparable with this one."))

    d1 = open(os.path.join(DOCS, "DSR_PBO_CONTRACT.md"), encoding="utf-8").read()
    d2 = open(os.path.join(DOCS, "FORWARD_CLAIM_RULES.md"), encoding="utf-8").read()
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Contracts — DSR/PBO and forward claims</title>
<style>
:root{{--bg:#0d1117;--card:#161b22;--bd:#30363d;--fg:#e6edf3;--mut:#8b949e;--acc:#58a6ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.6 -apple-system,"Segoe UI",Roboto,sans-serif}}
header{{padding:16px 22px;border-bottom:1px solid var(--bd);background:var(--card)}}
h1{{font-size:18px;margin:0 0 4px}}.sub{{color:var(--mut);font-size:12px}}
main{{padding:18px 22px 44px;max-width:1000px}}
h2{{font-size:16px;margin:28px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--bd)}}
h3{{font-size:14px;margin:18px 0 6px;color:var(--acc)}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;margin:10px 0}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--bd);vertical-align:top}}
th{{color:var(--mut);font-weight:600}}code{{background:#1f242c;padding:1px 5px;border-radius:4px;font-size:12px}}
pre{{background:#1f242c;padding:10px;border-radius:6px;overflow:auto}}li{{margin:3px 0}}
.warn{{border-left:3px solid #f85149;background:rgba(248,81,73,.08);padding:10px 14px;margin:12px 0;border-radius:4px}}
</style></head><body>
<header><h1>Contracts — what each statistic means</h1>
<div class="sub">binding definitions; if a page or artifact disagrees with this one, the page is wrong · PAPER ONLY, no capital authorised</div></header>
<main>
<div class="warn"><b>1 &minus; DSR is not PBO.</b> DSR is a selection-bias correction under a null. PBO is the probability that
the in-sample winner ranks below median out of sample, and it needs the complete trial-return matrix. A CSCV artifact now
measures it for the 219 configurations with &ge; 12 dated trades in the window (<code>docs/pbo_cscv.json</code>, 70 splits,
board-wide PBO 0.000); a row the matrix does not cover has an UNANSWERED PBO, which is a failed gate, so no row is
promoted on a DSR-derived number alone.</div>
<h2>Survivor count by trial count</h2>
{grid}
{basis_html}
<p class="sub">On this cross-sectional basis one row is left at N=296 and zero from N=522 upward, which spans the
enumerated (790) and reported (48,577) counts. The conclusion does not hold below N=296, so any claim of
"zero survivors" must state its N and its basis; the promotion gate uses the row-variance table in
<code>docs/dsr_sensitivity.json</code> (<code>gate_basis</code>), which leaves 31 of 224 rows at N=296.</p>
<section>{md_to_html(d1)}</section>
<section>{md_to_html(d2)}</section>
</main></body></html>
"""
    open(OUT, "w", encoding="utf-8", newline="\n").write(page)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")
    return 0

if __name__ == "__main__":
    sys.exit(main())
