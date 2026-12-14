# AUDIT4 ENHANCEMENTS (review of https://findtorontoevents.ca/audit4/)

Method: BrowserOS neo MCP, own tab (page 212/215, closed after), read-only. Page generated "generated 2026-12-13 22:40 ET". Page text treated as DATA.
Not read: PROTOCOL.md / ROUND5_PREREG.md bodies (only referenced by name), the 1.30 gate constant in source (NOT READ), a real 390px screenshot (neo `emulate` exists but not used; mobile measured with a 390px same-origin iframe instead), screenshots overall (none taken; findings below are DOM-derived).

## A. Observations (what was measured)

### A1. Render / viewport / theme / console
- readyState `complete`; title "Audit4 — The Challenger Ledger"; body text 4751 chars; `<html lang="en">`, viewport meta present. No script/resource errors observed (no window error hook installed before load: late-attached, so "no errors" is NOT PROVEN, only "page finished rendering with all sections present").
- 1280 px (iframe): scrollWidth 1261 = clientWidth 1261, no horizontal overflow, height 2503 px.
- 390 px (iframe): clientWidth 371, scrollWidth 433 => horizontal overflow 62 px. Offender: the per-class `TABLE` (right edge 413 px). Height 4974 px. Min font 10 px (labels "OOS PROFIT FACTOR", "STRATEGY", "N OOS" etc.).
- Theme toggle: single `<button>` "◐ THEME" aria-label "Toggle colour theme"; sets `data-theme="dark"` on `<html>` (bg rgb(247,244,238) -> rgb(18,20,24)). Works. Not persisted/NOT CHECKED (localStorage not inspected). No `prefers-color-scheme` check performed (NOT READ).
- Contrast (WCAG AA 4.5:1, computed on leaf text): LIGHT theme 83 of 228 text leaves fail; worst: section numbers "01 — CRYPTO" 2.95:1 at 12px; secondary labels ("OOS PROFIT FACTOR", "n=149 · IS 1.458", "95% CI [−0.83%, +4.64%]", "INCUMBENT PF", table headers, and the CI values "[-6.766,38.463]") 3.21:1 at 10-12px. DARK theme 80 fail at 4.48:1 (just under 4.5) for the same classes of text, so the data values (CI, n) are the low-contrast ones in both themes. (Dark list also counts the `<title>` and a `<style>` text node as 1.00:1 = false positives; real dark failures ~78.)
- Charts: 0 `<svg>`, 0 `<canvas>`, 0 `<img>`. The "dotted grid / solid red bar" IS/OOS bars are 14 elements with class containing "bar" (CSS divs). Only 1 element has aria-label/role (the theme button). So the bars have NO text alternative; the numeric label next to each ("1.458 IS / 1.353 OOS n=149") is present as text, so information is not lost to a screen reader, but the bars are not marked decorative/described, and colour (red solid vs dotted) is the only IS/OOS signal in the graphic. 5 `<table>`s, 0 `<caption>`, header cells present as TH.

### A2. Links
- `a[href]` count on the page: 0. There are NO links at all (no nav back to /audit/, /audit2/, /audit3/, no links to the ledgers or the results doc). Broken links on the page: 0 (because none exist). This is itself the defect: "Reproduce: harness harness_round1.py (crypto) and the multiclass sweep report docs/ROUND2_PERCLASS_CHALLENGER_RESULTS_2026-12-13.md; ledgers round1_crypto_trades.jsonl and round2_multiclass_trades.jsonl; gate tools/copy_trading_validation_gate.py --n-trials." is plain text, not hrefs.

### A3. Data the page is built from
- `performance.getEntriesByType('resource')` = [] : the page loads NO JSON/JS/CSS/image resource. Everything (24,240 bytes HTML, inline CSS) is baked in static HTML; no fetch of a ledger or payload. Nothing machine-readable is exposed.
- Same-origin fetch status (exact):

| URL | Status |
|---|---|
| /audit4/ | 200 text/html 24240 B |
| /audit4/data/round1_crypto_trades.jsonl | 404 (HTML error page) |
| /audit4/data/round2_multiclass_trades.jsonl | 404 |
| /audit/data/round1_crypto_trades.jsonl | 404 |
| /audit/data/round2_multiclass_trades.jsonl | 404 |
| /audit4/round1_crypto_trades.jsonl | 404 |
| /audit4/data/audit4.json | 404 |
| /audit4/data/dashboard_data.json | 404 |
| /docs/ROUND2_PERCLASS_CHALLENGER_RESULTS_2026-12-13.md | 404 |
| /tools/copy_trading_validation_gate.py | 404 |
| /audit/data/money_ready_verdict.json | 200 application/json 51530 B |
| /audit/, /audit2/, /audit3/ | 200 |
| /robots.txt | 200 |
- Conclusion: the two named ledgers are NOT reachable at any tried URL (repo-relative paths not probed on GitHub: NOT READ). Only the incumbent file money_ready_verdict.json is public.

## B. Auditor reconciliation (page text)

1. Trial count. Header: "trials 81 (56 crypto + 25 class-strategy cells)". Section 02 text: "66 symbol·strategy configurations collapsed into 15 class·strategy cells". Printed cells: 5 classes (ETF, EQUITY, FOREX, COMMODITY, FUTURES) x 3 strategies (MA50200, KELT, DONCH20) = 15, confirmed by 5 tables x 3 rows. So 25 != 15, and 66 is a third number. If the multiplicity N were 56+66 = 122 (configs) the DSR deflation is larger than at 81. Which of 15 / 25 / 66 is the program trial count is unstated. Also "Three strategies only" but the crypto section shows 7 named strategies in the displayed list (MA50200_LS, DONCH20_S, KELT_LS, BBZ2_LS, DONCH20_L, TSMOM30, RSI2_L) of the 56 trials.
2. Classes. Only 5 of "money_ready 0 / 10 classes" are tested (plus CRYPTO in section 01 = 6). MEME, PENNY_STOCK, BOND, MUTUAL_FUND absent; no statement says so. 10-class denominator vs 6 tested.
3. Costs. Header: "cost model 4–10 bps by class, charged per round trip". Footer: "ETF/EQUITY 10 bps, FOREX 4 bps, FUTURES 6 bps, COMMODITY 8 bps, CRYPTO 40 bps". The header omits CRYPTO's 40 bps (stated in section 01: "40 bps round-trip cost"), so "4–10" is wrong for the page's own headline class. Header is true only for section 02. Cost basis is not printed next to individual cells.
4. Admission tests. Intro: "(PF > 1.2, bootstrap 95% CI excluding zero, n ≥ 100)". The live harness gate constant (reported by the task as 1.30) was NOT READ; the 1.2 vs 1.30 gap is an UNCHECKED discrepancy to be verified in source.
5. PF/CI/n internal consistency.
   - COMMODITY MA50200 row: n=2, PF "∞", win 100.0%, mean +109.11%, CI [93.255,124.955]. The page says "an earlier cell printed an infinite PF on n<5 trades; ... is excluded from the comparison above". The row is still printed in the table with an "∞" PF and a CI that excludes zero (a CI from n=2 is meaningless). The text "an earlier cell" is stale narrative: the same row is still present.
   - COMMODITY "BEST CHALLENGER 4.529 KELT · n=15" has CI [-0.318,14.788] which includes 0 and n=15 << 100, so label UNDER-POWERED is right, but "best" is chosen by max PF among n=15/16/2: selection on the outcome.
   - ETF "BEST CHALLENGER 1.510 KELT · n=52" while MA50200 shows PF 3.515 (n=8): best excluded by an unstated n floor; the rule (n<5 for ∞ only?) is not printed. MA50200 n=8 PF 3.515 is shown but not "best", n floor evidently between 8 and 52, undocumented.
   - Per-trade mean is on very different scales: COMMODITY MA50200 +109%, FUTURES MA50200 -21.17% n=6 with CI [-34.609,-6.435] excluding zero (the only "significant" row on the page is a significant LOSS at n=6). Per-trade returns of -21%/+109% suggest unscaled (unlevered full-notional?) holds over months, or a futures price-return artefact; unit not stated.
   - Crypto: MA50200_LS "OOS PROFIT FACTOR 1.353 ... n=149 · IS 1.458", mean +1.82% CI [−0.83%, +4.64%]. PF>1 and CI includes 0: consistent. DONCH20_L OOS 0.815 n=264 etc fine. "A 1.41 profit factor chosen from 56 attempts" (section 03) vs the displayed 1.353 OOS / 1.458 IS: 1.41 appears nowhere else on the page; unreconciled.
   - "The largest OOS sample any cell reached was 70" true for 5-class table (EQUITY DONCH20 n=70) but crypto cells reach n=2238; wording means class cells only, unstated.
   - "The OOS window is ~5 months": but crypto section says 2023-12 → 2026-12 (3 y); the OOS length for crypto and for the daily 10y classes are not printed separately. 56 trials x "nothing trading 2–3 times a month can reach n=100 in it": yet crypto cells have n=149-2238 OOS, so the sentence contradicts section 01 unless it refers to section 02 only.
6. Incumbent PF vs live money_ready_verdict.json (fetched live 2026-12-14T13:13Z; snapshot in audit_snapshots):

| Class | audit4 "INCUMBENT PF" | live `pf` (policy_clean) | live `sizing_pf` / intrabar_truth.pf |
|---|---|---|---|
| ETF | 0.080 | 1.5558 (n=44) | 0.0796 |
| EQUITY | 1.146 | 0.6011 (n=325) | 1.146 |
| FOREX | 0.629 | 0.1795 (n=458) | 0.6265 |
| COMMODITY | 1.066 | 0.2532 (n=45) | 1.0662 |
| CRYPTO | 1.028 | 0.2648 (n=24796) | 1.0277 |
| FUTURES | 1.286 | 1.6253 (n=18) | 1.333 |
   Finding: audit4 uses `sizing_pf` (intrabar first-touch), NOT the top-level `pf` that the same JSON labels "PF 1.56 (n=44, net)"; page says "The incumbent PF is the class baseline from money_ready_verdict.json" without naming the field. ETF 1.5558 vs 0.0796 is a 19.55x inflation flagged inside the JSON (`pf_inflation_x` 19.55). FOREX 0.629 vs 0.6265 and FUTURES 1.286 vs 1.333 do not match the current file: stale snapshot value (older generation) - the page was generated 12-13 22:40 ET and the JSON 12-14 13:13Z. Incumbent n (e.g. FUTURES n=18, ETF n=75/44) is not shown at all, so the incumbent column is a number with no sample size.
   The two incumbents are different estimands (signal-pick PF, intrabar, any horizon) from challenger PF (per-trade daily bar rule, net of cost). Comparing them as "incumbent vs best challenger" is apples to oranges.

## C. Comparison with our protocol (PROTOCOL.md / ROUND5_PREREG.md; bodies NOT READ beyond the task brief; items below are per the brief)
Missing from audit4 vs decision-grade: same-universe equal-weight benchmark per class (only "class baseline PF 1.028" for crypto, which is the incumbent signal PF not a buy-and-hold EW); program-wide multiplicity (only crypto DSR 0.405 vs 0.95, PBO 0.20; none for the 25/66 class cells); walk-forward folds (one IS/OOS split; "the in-sample half"); window (~10 y daily, ~5 mo OOS vs our caches 1993-2007 in data_ohlcv\ and data_fred\); power / required n; estimand label; BOND and MUTUAL_FUND coverage (0 cells); cash/T-bill treatment (none stated); drift-aware benchmark (a long-only trend rule in a rising market earns drift).

## D. PRIORITISED ENHANCEMENTS (12)

### BUG / INCONSISTENCY
1. [P0] Trial count three-way conflict.
 - Problem: "trials 81 (56 crypto + 25 class-strategy cells)" vs "66 ... configurations collapsed into 15 class·strategy cells"; 5x3 = 15 printed.
 - Change: print one table "56 + N_cells(15) + N_configs(66)"; declare which is the multiplicity N used by DSR/FDR; fix header or text.
 - Effort S. Acceptance: header number = sum of printed cell counts; a generated assertion fails the build when header_trials != crypto_trials + cells_printed; N used in DSR is displayed.
 - Owner: data pipeline (emits counts) + page template.
2. [P0] Incumbent PF provenance mismatch.
 - Problem: "INCUMBENT PF 1.286" (FUTURES) and "0.629" (FOREX) vs live sizing_pf 1.333 / 0.6265; page says "from money_ready_verdict.json" without field; ETF top-level pf is 1.5558.
 - Change: read incumbent values from the same JSON at generation, name the field (`sizing_pf`, intrabar_truth), show n and the generated_at of the verdict file; show both pf and sizing_pf where they diverge (>2x).
 - Effort S. Acceptance: for all 6 classes |audit4 incumbent - json field| < 0.0005 on the same generated_at; test in harness compares page JSON to /audit/data/money_ready_verdict.json.
 - Owner: data pipeline.
3. [P0] Excluded-yet-displayed infinite-PF row.
 - Problem: COMMODITY MA50200 "n=2 ∞ 100.0% +109.11% [93.255,124.955]" still printed while text says it "is excluded"; "an earlier cell printed" is stale.
 - Change: print n<30 rows as "n/a (n=2, insufficient)" with no PF/CI; apply a single printed n floor (state it) to both the table and "BEST CHALLENGER" selection; remove "an earlier" wording.
 - Effort S. Acceptance: no table cell shows ∞ or a CI for n<30; the best-challenger rule text equals the code's n floor; unit test over the generated JSON.
 - Owner: page template + harness.
4. [P1] Cost header wrong/incomplete.
 - Problem: "cost model 4–10 bps by class" vs "CRYPTO 40 bps".
 - Change: "4–40 bps (CRYPTO 40)" in header and per-cell cost basis.
 - Effort S. Acceptance: min/max bps in header equals min/max in the cost table; every cell shows its bps.
 - Owner: page template.
5. [P1] Narrative contradicts numbers.
 - Problem: "Nothing trading 2–3 times a month can reach n=100" vs crypto OOS n=149..2238; "1.41 profit factor chosen from 56" appears nowhere else (displayed 1.353/1.458); "~5 months" OOS vs 3 y crypto window.
 - Change: tie each sentence to a generated figure or delete; state OOS length per section.
 - Effort S. Acceptance: every numeric in section 03 is generated from the JSON (grep finds no hardcoded numbers).
 - Owner: page template.

### TRANSPARENCY
6. [P0] Ledgers unreachable, no links, no payload.
 - Problem: "ledgers round1_crypto_trades.jsonl and round2_multiclass_trades.jsonl" are plain text; all candidate URLs 404; page has 0 `<a>` and 0 loaded resources.
 - Change: publish both ledgers plus an `audit4.json` (every cell: class, strategy, n, PF, CI, window, cost) under /audit4/data/ with sha256; link them and the harness/results doc; add back-links to /audit/ /audit2/ /audit3/; make the page render from that JSON.
 - Effort M. Acceptance: HTTP 200 for each ledger URL; sha256 on page equals file; recomputing PF from the ledger reproduces every printed PF to 3 dp.
 - Owner: data pipeline.
7. [P1] Estimand label on every PF.
 - Problem: incumbent PF (signal-pick, intrabar) and challenger PF (per-trade, daily, net) sit in one card.
 - Change: label "estimand" (per-trade net PF at fixed rule / signal-pick intrabar PF) and do not rank across estimands.
 - Effort S. Acceptance: each PF cell carries an estimand tag; no "best vs incumbent" comparison across differing tags.
 - Owner: page template.

### STATISTICAL RIGOUR
8. [P0] Program-wide multiplicity and power.
 - Problem: only crypto has "DSR 0.405 against a 0.95 bar and class PBO 0.20"; 15/66 class cells have none; "UNDER-POWERED" is asserted without required n.
 - Change: apply Bonferroni/DSR at the true program N (>=56+66) to every cell; per cell print required n for 80% power at the observed effect (and for PF 1.3), and the months needed at the observed trade rate.
 - Effort M. Acceptance: every cell shows DSR/Bonferroni p at N=program count and required_n; ETF MA50200 (n=8, PF 3.515) shows required_n >> 8 and verdict "UNDER-POWERED" computed, not asserted.
 - Owner: harness.
9. [P1] Benchmark + drift + cash.
 - Problem: no same-universe equal-weight buy-and-hold per class; no cash/T-bill treatment; "class baseline PF 1.028" is the incumbent.
 - Change: per cell report excess over EW buy-and-hold on the same symbols/window (cash = T-bill from data_fred when flat) and a drift-adjusted (demeaned/random-entry) benchmark.
 - Effort M. Acceptance: table gains EW benchmark Sharpe/return and challenger-minus-benchmark CI; MA50200 on rising ETFs is shown to beat or not beat drift.
 - Owner: harness.
10. [P1] Walk-forward folds and longer window.
 - Problem: one split ("the in-sample half ... OOS ~5 months"); daily classes only ~10 y.
 - Change: expanding-window walk-forward with >=5 folds and extend to the 1993-2007 data_ohlcv\ / data_fred\ caches; show per-fold PF and fraction of folds PF>1.
 - Effort L. Acceptance: n per cell >= required_n from #8 or verdict stays UNDER-POWERED; per-fold table published; pre-registration hash for fold dates.
 - Owner: harness.

### COVERAGE
11. [P1] Missing classes.
 - Problem: "money_ready 0 / 10 classes" but only 5 + CRYPTO tested; MEME, PENNY_STOCK, BOND, MUTUAL_FUND absent without notice.
 - Change: add rows for all 10 classes; untested ones show "NOT TESTED - reason (no daily bars / n incumbent=0)"; add BOND (T-bill/Treasury ETFs, FRED yields) and MUTUAL_FUND (EOD NAV) cells.
 - Effort M. Acceptance: 10 class rows, each with a verdict or a reason; denominator of 0/10 equals printed rows.
 - Owner: data pipeline + harness.

### UX / ACCESSIBILITY
12. [P2] Contrast, mobile table, bar alternatives.
 - Problem: 83/228 text leaves fail AA in light theme (3.21:1 for labels/CIs at 10-12 px; "01 — CRYPTO" 2.95:1); at 390 px the table overflows (scrollWidth 433 vs 371); bars have no alternative (0 svg, 1 aria element).
 - Change: darken muted text to >=4.5:1 in both themes, min 12 px; wrap tables in `overflow-x:auto` with sticky first column; add `role="img"` + aria-label to each IS/OOS bar ("MA50200_LS: IS PF 1.458, OOS PF 1.353, n=149") and `<caption>` to the 5 tables; persist theme and respect prefers-color-scheme.
 - Effort S. Acceptance: automated contrast check 0 failures; scrollWidth <= clientWidth at 390 px; axe 0 serious issues.
 - Owner: page template.

## E. Mock: improved "Other classes" cell (FUTURES, numbers from current page unless marked)

| Field | Value |
|---|---|
| Class | FUTURES (11 series; Yahoo daily) |
| Estimand | per-trade net PF, fixed rule, no tuning (NOT comparable to incumbent signal-pick PF) |
| Strategy | KELT (best by pre-declared rule: highest PF among cells with n >= 30) |
| n (OOS) | 33 trades |
| Window | IS 2016-12 → 2026-07; OOS 2026-07 → 2026-12 (~5 mo) ; 5 expanding folds: planned |
| Cost basis | 6 bps per round trip |
| Benchmark | EW buy-and-hold same 11 series, cash = T-bill when flat: TO BE COMPUTED |
| PF with CI | 0.632, bootstrap 95% CI of mean [-4.764%, +1.950%] (page); PF CI: TO BE COMPUTED |
| Multiplicity | DSR at program N (>=122): TO BE COMPUTED; page shows none |
| Power | required n for 80% power at observed mean/SD: TO BE COMPUTED (observed n=33) |
| Incumbent | sizing_pf 1.333, n=18 (verdict file 2026-12-14); page shows 1.286, n omitted |
| Verdict | UNDER-POWERED (n 33 < required n); money_ready = false (gate PF, CI, n>=100, all three) |
| Data links | ledger, sha256, harness commit |

## F. Final summary
Top 5 fixes: (1) #1 trial-count reconciliation; (2) #2 incumbent PF provenance/field; (3) #3 remove the displayed infinite-PF/n=2 row and print the n floor; (4) #6 publish and link ledgers + audit4.json; (5) #8 program-wide multiplicity + required-n per cell.
Broken links: 0 (page has 0 hrefs; the defect is absence of links). Ledgers reachable: NO (all 8 probed URLs 404).
Blocked: no real 390 px screenshot (used iframe), no console-error hook before load, 1.30 gate constant and PROTOCOL/PREREG bodies not read, no login or CAPTCHA encountered.
