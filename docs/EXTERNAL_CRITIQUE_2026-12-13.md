# External critique of the research method, and what we changed

2026-12-13. Three outside reviewers read the same dossier: the per-class table, the five failed
searches, the SHIB rounding story, the intraday grid and the two forward tests. Two answered
(ChatGPT and Gemini through the browser); arena.ai opened in Agent Mode and had no chat composer,
so it produced no critique. Raw replies: `diag/critique_chatgpt.md`, `diag/critique_gemini.md`.

## The points that land

1. **The random-entry null does not isolate predictive skill.** It copies trade count, holding,
   window and cost, but not the market conditions. A rule that only trades after big declines is
   compared with random entries drawn from all days, so it can "beat" the null by being conditional
   on volatility and trend, not by predicting returns. Fix: stratify the placebo by volatility
   decile, trend and calendar period.
2. **Inverse-volatility rows are not alpha tests.** ETF 0.62 vs 0.62 and equity 0.71 vs 0.69 are
   allocation choices judged against an entry-null, which is the wrong null. For a weighting rule,
   randomise the weights under the same turnover, exposure and risk constraints.
3. **The luck bar is an approximation, not a test.** It assumes independent trials, normal returns
   and equal sample lengths. It also uses the whole history for `T` instead of the selection window.
   Fix: Deflated Sharpe Ratio with skew, kurtosis and the effective number of trials, plus PBO/CSCV
   as a separate diagnostic.
4. **No rule passed selection in the first place.** Every picked cell's select Sharpe was already
   below its own luck bar. So "passed selection, failed confirmation" is the wrong description; the
   correct one is "nothing passed selection".
5. **The last 40% is no longer an untouched holdout.** We have read it many times and changed the
   code after seeing it. Need development / validation / sealed holdout / forward as separate stages,
   with every hypothesis recorded, including the rejected ones.
6. **300 null books cannot give p = 0.000.** The smallest achievable value is about 0.003. Use
   p = (1 + #(null >= observed)) / (B + 1) and B >= 2,000 (10,000 for a final claim).
7. **The forward-test bootstrap is IID over trades**, and trades cluster in time. Use a
   calendar-time block bootstrap. FT-02's 65% drawdown rule should be a paired block-bootstrap
   difference, not a ratio of two noisy statistics.
8. **Mechanism beats pattern.** Stop testing price indicators. Better-founded hypotheses: futures
   carry and term structure, post-earnings drift, FX carry, crypto derivatives positioning
   (funding, open interest, crowding).

Gemini's independent summary reached the same conclusion in one line: the pipeline tests 1980s
technical rules on 2-11 symbols, then tries to rescue broken leads in paper trading, and should
require a named counterparty, feed hygiene and minimum breadth before a backtest runs.

## What changed in the code today

| change | file | effect |
|---|---|---|
| deflated Sharpe (Bailey & Lopez de Prado) with trial variance, skew and kurtosis | `research/daily_rules_2026-12-13/stats_gate.py` | a rule now has to clear DSR > 0.95, not just a Sharpe number |
| moving-block bootstrap CI | same | confidence intervals no longer assume independent observations |
| honest p-value p = (1 + #)/(B + 1) | same | no more p = 0.000 from a finite simulation |
| feed-hygiene check, reject above 2% identical closes | same | the SHIB file (68%) is rejected before any test runs; Binance SHIBUSDT (1.3%) passes |
| null draws raised to 2,000 | `funding_check.py` | resolution down to about 0.0005 |

## The first mechanism-based test: crypto funding and crowding

`funding_check.py` — Binance USD-M funding history plus unrounded daily closes, 10 symbols.

- **Time series:** 3-day funding sum, z-scored over 90 days. Long when z < −threshold, short when
  z > +threshold, hold 3 days, cost 40 bp.
  Select −0.01, confirm −0.03 Sharpe. DSR 0.0. Ten percent of null books beat it (it is *worse*
  than random entries).
- **Cross-section, weekly:** rank symbols by 7-day funding sum, long the bottom third and short the
  top third, market neutral.
  Confirm Sharpe 0.018, total +22.8% over 1,363 days, DSR 0.50, block CI −0.032..0.070, null median
  0.0196. So the result sits exactly at the null middle.

**Verdict: no edge found.** The mechanism is real — funding is a cash flow one side pays — but at
8-hour granularity, 40 bp cost and a 3-day to 1-week hold, the crowd-premium is not tradable in this
data. That is a useful negative: it removes the one hypothesis we expected to work.

## Third and fourth reviewers: the local free-model router

arena.ai had no composer, so the panel came from the local free LLM router (`:31415`) instead. Four
distinct backends answered the same four questions: `zai-org/glm-5.3-flash`, `gpt-oss-120b`,
`nvidia/nemotron-3-ultra-550b-a55b` and `Gemma 4 31B IT`. Two more calls (`auto`, `auto:fast`) were
both served by `qwen3-8-27b`, so they are one source with two samples, not two reviewers.
Raw text: `diag/critique_router_*.md`.

**New points these four added.**

1. **The buy-and-hold hurdle is apples-to-oranges for a timing overlay.** Turn-of-month is invested
   about 25% of days, so its Sharpe is not comparable with a fully invested index. CLAUDE-style
   fix: regress the rule on buy-and-hold and test the intercept, or compare per unit of invested
   capital. Today the rule is simply marked failed, which is too harsh on overlays.
2. **The 40% window is used for selection again after the first look.** Every re-run after reading
   it lowers its information value. This repeats ChatGPT point 5, from a different model, so it is
   corroborated: the last window must be sealed, not re-read.
3. **Two mechanism variants worth testing**, both from `gpt-oss-120b` and `gemma-4-31b-it` in
   different words: FX carry (rate differential vs 30-day realised vol) and commodity roll yield
   (second month minus front month). Both are testable on free daily data, and both name their kill
   rule (carry sign flip or a vol spike; roll-yield sign flip or a cost threshold).
4. **"Recent-only means data mining unless a regime is specified in advance"** — three of the four
   said this independently. A rule that works only in the last 40% may be kept only with a
   pre-declared regime switch and a test in a period containing that regime.

**One objection that is wrong, and why.** `nemotron` argued the multiple-testing protocol is
incoherent: it says the luck bar must be applied on the select window, and that applying
Benjamini-Hochberg across 24 cells on the confirm window double-penalises. The code does not do
that. `class_hunt.py` picks one cell per class on the select window only (line 11), judges that one
cell on confirm, and `aggregate_hunt.py` applies BH across the 8 class-level results — 8 tests, one
per class. The earlier table listed 24 cells, which is the search space, not the test count.
Where all cells are corrected (`crypto_search_clean.py`, the 1h grid), the correction is over every
tested cell, which is stricter than needed, never looser.

**Score the critics, not the fluency.** All four found the same structural defect (research-level
leakage from re-reading the confirm window), in different words. Only `glm` found the exposure
confound in the buy-and-hold hurdle, and only `nemotron` raised a protocol objection — which, on
inspection of the code, does not hold. Convergence on the defect is corroboration; each proposed
fix is still a single suggestion.

## Still open, and in order

1. Stratified null (volatility decile × trend × calendar period), then re-run the 8-class board with it.
2. Sealed holdout: stop scoring the last 40%; hold back the last 24 months for one final read.
3. Block bootstrap for FT-01 and FT-02, and a paired difference test for the QQQ book.
4. Minimum breadth rule: no class verdict from fewer than 5 symbols (futures had 2).
5. Replace price-indicator families with the four mechanism families the review named. Futures carry
   needs individual contracts and rolls; crypto funding was the cheapest to test and is now closed.
