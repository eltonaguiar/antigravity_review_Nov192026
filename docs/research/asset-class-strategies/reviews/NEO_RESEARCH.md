# NEO_RESEARCH - data sources, evidence, untried ideas (accessed 2026-12-14)

Method: BrowserOS neo MCP, own tabs only (all closed), in-page fetch(). Page text treated as data. No logins, no CAPTCHAs, max 2 attempts per source. Quotes are copied from the fetched page text. Anything without a fetched source is labelled UNSOURCED.

## Q1. DATA

### Yahoo chart API returns full OHLCV (verified)
- Run from inside https://finance.yahoo.com/quote/SPY/ : `fetch('https://query1.finance.yahoo.com/v8/finance/chart/SPY?period1=1262304000&period2=1767225600&interval=1d')` returned HTTP 200.
- Fields in `indicators.quote[0]`: open, high, low, close, volume. `indicators.adjclose` is also present.
- 4,024 rows for 2010-01-01 to about 2026-12-31. First row: O 112.37, H 113.39, L 111.51, C 113.33, V 118,944,600. Last timestamp 1767191400.
- Same API verified in-page for EURUSD=X (open, high, low, close, volume; 21 rows for 1mo) and for CL=F (open, volume, low, high, close; 20 rows for 1mo).
- So the closes-only caches can be replaced by OHLCV. This unlocks overnight vs intraday splits (needs open), range-based volatility, and gap rules.
- Terms: Yahoo's data is unofficial and personal-use. UNSOURCED, I did not fetch the ToS.

### Source table

| Need | Source and URL | Terms | History depth | In-page fetch | Verdict |
|---|---|---|---|---|---|
| (a) ETF/stock OHLCV | Yahoo chart API `query1.finance.yahoo.com/v8/finance/chart/<SYM>` | unofficial, personal use (UNSOURCED) | SPY 2010-2026 tested; longer ranges not tested | works from a finance.yahoo.com page; plain HTTP gives 429 | USABLE (tested) |
| (a) | Stooq `stooq.com/q/d/l/?s=spy.us&i=d` | - | - | page returned "Access denied" | NOT (1 attempt) |
| (b) futures continuous | Yahoo `CL=F` | as above | front-month continuous only; OHLCV tested over 1mo | works | PARTLY USABLE: front-month series, no second contract, no term structure. Back-adjustment unverified |
| (b) second contract / curve | none free and key-less found | - | - | - | NOT. Roll-yield/term-structure carry cannot be built from Yahoo alone. A free curve source is UNSOURCED |
| (c) S&P 500 membership history | Wikipedia "List of S&P 500 companies" | CC BY-SA | the constituents table has 504 rows (current members plus date added). A second 12-row table was seen (id empty), probably the changes table, but I did not confirm its contents | page DOM readable | PARTLY USABLE: current membership plus add dates. Delisted names are not available, so survivorship remains. No free full point-in-time file verified. fja05680/sp500 on GitHub is UNSOURCED and untested |
| (d) CFTC managed-money COT | `https://publicreporting.cftc.gov/resource/72hh-3qpy.json` (Socrata) | US government public data | latest report date 2026-12-08, fields `m_money_positions_long_all` and `m_money_positions_short_all` returned | works from the publicreporting.cftc.gov origin | USABLE (tested). Verify that 72hh-3qpy is the disaggregated futures-only dataset before use |
| (e) FX OHLC | Yahoo `EURUSD=X` | as above | 1mo tested | works | USABLE (OHLC fields present; FX volume is typically empty) |
| (e) FX closes | FRED `fred.stlouisfed.org/graph/fredgraph.csv?id=DEXUSEU` | FRED terms (not read) | from 1999-01-04 | works (129,457 bytes) | USABLE for closes only (daily noon NY rate); not OHLC |
| (f) funding history | Bybit `api.bybit.com/v5/market/funding/history?category=linear&symbol=BTCUSDT` | public API | 8h records returned; depth not tested | works from bybit.com | USABLE (tested) |
| (f) | Deribit `get_funding_rate_history?instrument_name=BTC-PERPETUAL` | public API | hourly records for Nov 2023 returned | works from deribit.com | USABLE (tested) |
| (f) | OKX `/api/v5/public/funding-rate-history` | - | - | tab failed to open (page=null); not retried a third time | UNTESTED |
| (f) order book history | none free found | - | - | - | NOT. Historical order-book data is UNSOURCED |

Blockers: Stooq denied. OKX tab did not open. The Wikipedia changes table was not parsed. Semantic Scholar from its own origin gave a fetch error (CORS), so OpenAlex and Crossref were used for literature lookups.

## Q2. EVIDENCE (paper titles verified via Crossref and OpenAlex, abstracts read via neo)

1. **DeMiguel, Garlappi, Uppal, "Optimal Versus Naive Diversification: How Inefficient Is the 1/N Portfolio Strategy?"** RFS 22(5) 2009 (doi 10.1093/rfs/hhm075). Source: https://academic.oup.com/rfs/article/22/5/1915/1592901
   - Quote: "Of the 14 models we evaluate across seven empirical datasets, none is consistently better than the 1/N rule in terms of Sharpe ratio, certainty-equivalent return, or turnover".
   - Quote: "the estimation window needed ... is around 3000 months for a portfolio with 25 assets and about 6000 months for a portfolio with 50 assets".
   - Verdict: MATCHES our NO-IMPROVEMENT result. It covers optimizers, not timing rules.
2. **Moskowitz, Ooi, Pedersen, "Time Series Momentum"** (JFE 2012, doi 10.1016/j.jfineco.2011.11.003). Source: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2089463
   - Quote: "significant 'time series momentum' in equity index, currency, commodity, and bond futures for each of the 58 liquid instruments we consider" and "A diversified portfolio of time series momentum strategies across all asset classes delivers substantial abnormal returns".
   - Universe is futures, 1985 onward. The abstract does not mention costs.
   - Verdict: CONTRADICTS us on futures. It is not tested against 1/N. Our universes were ETFs and spot, so it is not a like-for-like contradiction. It is an untested gap in our program.
3. **Hurst, Ooi, Pedersen, title as published: "A Century of Evidence on Trend-Following Investing"** (the user's title "A Century of Trend-Following" is a near match; the paper exists, JPM 2017, doi 10.3905/jpm.2017.44.1.015). Source: https://www.aqr.com/Insights/Research/Journal-Article/A-Century-of-Evidence-on-Trend-Following-Investing
   - Quote: "we construct a time series momentum strategy back to 1880 and find that the strategy was consistently profitable over the next 110 years."
   - Verdict: CONTRADICTS us on a multi-asset futures basket. It is an absolute-return claim, not vs 1/N. It is an AQR (practitioner) paper. Its costs treatment is UNSOURCED, because I read only the abstract.
4. **Liu and Tsyvinski, "Risks and Returns of Cryptocurrency"** (NBER w24877, Aug 2018). Source: https://www.nber.org/papers/w24877
   - Quote: "we determine that there is a strong time-series momentum effect and that proxies for investor attention strongly forecast cryptocurrency returns."
   - The sample covers BTC, XRP and ETH, early period. No cost analysis in the abstract.
   - Verdict: CONTRADICTS our crypto trend/momentum result in principle. It is a short, early sample, so likely not robust out of sample. This is a hypothesis, not tested.
5. **Harvey and Liu, "Backtesting"** (JPM 2015, doi 10.3905/jpm.2015.42.1.013). Source: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2345489
   - Quote: "When evaluating a trading strategy, it is routine to discount the Sharpe ratio from a historical backtest. ... We propose a method to determine the appropriate haircut for any given reported Sharpe ratio."
   - Verdict: SUPPORTS our approach (pre-registration plus haircut). No edge claim.
6. **Bailey and Lopez de Prado, "The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting, and Non-Normality"** (JPM 2014, doi 10.3905/jpm.2014.40.5.094). Source: OpenAlex abstract.
   - Quote: "Not controlling for the number of trials involved in a particular discovery leads to overly optimistic performance expectations."
   - Verdict: SUPPORTS. With 23 studies, the trial count must be deflated; a single "win" would have needed a DSR check.
7. **Harvey, Liu, Zhu, ". . . and the Cross-Section of Expected Returns"** (NBER w20592, 2014). Source: https://www.nber.org/papers/w20592
   - Quote: "a newly discovered factor needs to clear a much higher hurdle, with a t-ratio greater than 3.0. ... most claimed research findings in financial economics are likely false."
   - Verdict: SUPPORTS our null results. Use t>3 as the bar.
8. **Asness, Frazzini, Pedersen, "Quality Minus Junk"** (Rev. Accounting Studies 2018, doi 10.1007/s11142-018-9470-2). Source: OpenAlex abstract.
   - Quote: "a quality-minus-junk (QMJ) factor that goes long high-quality stocks and shorts low-quality stocks earns significant risk-adjusted returns in the United States and across 24 countries."
   - Verdict: CONTRADICTS in principle, but it needs fundamentals data and long/short implementation. It is not testable on daily bars. It is a factor, not a comparison with 1/N after costs.
9. **Frazzini and Pedersen, "Betting Against Beta"** (NBER w16601, JFE 2014). Title verified only; abstract not read, so any low-vol edge claim is UNSOURCED. The title "The Volatility Effect: Lower Risk Without Lower Return" was NOT FOUND in Crossref or OpenAlex, so mark it unverified and possibly FABRICATED if it was cited from memory.
10. Extra, **Bajgrowicz and Scaillet, "Technical trading revisited: False discoveries, persistence tests, and transaction costs"** (JFE 2012). Source: OpenAlex/CFA Digest summary.
    - Quote: "Using statistical measures to adjust for data snooping and transaction costs, the authors examine the performance of technical trading rules applied to the DJIA from 1897 to 2011. They conclude that technical trading rules have low predictive value."
    - Verdict: MATCHES our null result directly (daily-bar technical rules, costs, DJIA).
11. Extra, **Faber-related critique** (doi 10.1504/ijcee.2013.056268, "A quantitative approach to Faber's tactical asset allocation"). Quote: "We reject this conclusion, showing that a lot of caution should be used in this field". Verdict: MATCHES on SMA timing.

### Three strongest findings
1. FOR our conclusion: DeMiguel et al. found that none of 14 models beats 1/N consistently across 7 datasets, plus Bajgrowicz-Scaillet's low predictive value for daily technical rules once costs and snooping are adjusted for, and HLZ's t>3 bar.
2. AGAINST: time-series momentum and trend-following (MOP, HOP) claim profits in futures across 58 instruments, back to 1880. Our program used ETFs, spot and closes-only data, with no futures. Their claim is not "beats 1/N after costs", so the contradiction is unresolved, not refuted.
3. AGAINST/GAP: crypto time-series momentum (Liu-Tsyvinski) was found on 2011-2018-era data. We should state which sample window our crypto null covers. The paper's own sample is short, so it supports caution rather than rejecting our null.

## Q3. SIX UNTRIED IDEAS (not trend/SMA, momentum, reversal, carry, funding carry, COT-legacy, low-vol, vol-targeting, TIPS/IEF, skewness)
Kill rules are written with direction: the rule is killed when its metric is WORSE than the stated threshold. All are measured net of a stated cost (e.g. 5 bp one-way) against same-universe 1/N buy-and-hold.

1. **Overnight vs intraday split** (needs Yahoo OHLC, now verified).
   - Rule: hold each ETF close-to-open only, versus open-to-close only, equal-weighted.
   - Source: Lou, Polk, Skouras, "A tug of war: Overnight versus intraday expected returns", JFE 2019 (title verified, doi 10.1016/j.jfineco.2019.03.011). Abstract not fetched: quote UNSOURCED.
   - Kill rule: fires if net Sharpe of the overnight leg minus the 1/N net Sharpe is < +0.10, OR if the net CAGR of the overnight leg is < 1/N net CAGR. This is the first test that is mostly cost-bound, since it trades every day.
2. **Turn-of-the-month.** Rule: hold the equity ETF from the last trading day to the 3rd trading day of the month, else cash (or T-bills).
   - Source quote: "investors received no reward for bearing market risk except at turns of the month." (Equity Returns at the Turn of the Month, FAJ 2008, doi 10.2469/faj.v64.n2.11, via OpenAlex.)
   - Data: close-only is enough.
   - Kill rule: fires if the net Sharpe of the in-window strategy is < 1/N net Sharpe, OR if the bootstrap p-value of mean-return difference is > 0.01, using the t>3 hurdle (HLZ).
3. **Pre-FOMC drift.** Rule: hold SPY from the close before to the close of an FOMC announcement day (scheduled meetings only), else cash.
   - Source quote: "We document large average excess returns on U.S. equities in anticipation of monetary policy decisions made at scheduled meetings of the Federal Open Market Committee" (Lucca and Moench, JF 2015, doi 10.1111/jofi.12196, via OpenAlex). A 2020 paper titled "The disappearing pre-FOMC announcement drift" (doi 10.1016/j.frl.2020.101781) exists, so expect decay.
   - Data: Fed meeting calendar (federalreserve.gov, free) plus daily closes.
   - Kill rule: fires if the mean excess return per event over 2015-2026 is < 10 bp net, OR if the t-stat is < 3.
4. **Halloween (sell in May).** Rule: hold the equity ETF Nov-Apr, hold bonds or cash May-Oct.
   - Source: Bouman and Jacobsen's original paper was NOT FOUND by title search. Secondary quote (doi 10.12775/dem.2017.001): "'Halloween effect' is significant on 19 amongst 73 markets, but also in 11 amongst 23 with long time series data." Verdict: weak evidence by the secondary paper's own count.
   - Kill rule: fires if net Sharpe vs the 1/N buy-and-hold is lower (worse) by any margin over 2010-2026, OR if fewer than 60% of the years have a positive winter-minus-summer spread.
5. **MAX lottery effect (cross-section of ETFs/stocks).** Rule: each month, rank the universe by maximum daily return over the past month, hold the lowest-MAX tercile equal-weighted.
   - Source quote: "Average raw and risk-adjusted return differences between stocks in the lowest and highest MAX deciles exceed 1% per month." (Bali, Cakici, Whitelaw, "Maxing out", JFE 2010, NBER w14804.)
   - Data: daily closes only. It needs a stock universe; it may not transfer to 38 ETFs.
   - Kill rule: fires if the net Sharpe of low-MAX minus 1/N is < +0.10, OR if monthly turnover costs reduce the gross spread by > 50%.
6. **Rebalancing (diversification) premium.** Rule: compare 1/N rebalanced monthly or quarterly or on a 5-point drift band against 1/N buy-and-hold, with no new signal.
   - Source: UNSOURCED, because I did not fetch a rebalancing paper. DeMiguel et al. use 1/N rebalanced as the benchmark, which suggests our buy-and-hold benchmark differs from theirs, and this should be tested explicitly.
   - Kill rule: fires if the net CAGR of rebalanced 1/N is lower than that of buy-and-hold 1/N (any shortfall), OR if net Sharpe improves by less than 0.03.

Not usable: George and Hwang's 52-week-high paper was not found by title (OpenAlex returned only international follow-ups). I did not include it. Pre-registered MOP/HOP style futures trend needs futures data that is not available free (see Q1(b)).

## Q4. COMPARABLE PUBLISHED SERIES (Ken French data library, accessed 2026-12-14)
- Source: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html. Files `ftp/F-F_Momentum_Factor_daily_CSV.zip` (85,436 bytes) and `ftp/F-F_Research_Data_Factors_daily_CSV.zip` (178,487 bytes) were fetched in-page and unzipped locally. Header line: "This file was created by using the 202610 CRSP database."
- Window: 2010-01-04 to 2026-10-30, 4,233 daily observations. Annualized by sqrt(252). Returns are in percent; Sharpe is the mean divided by the standard deviation.

| Series | Sharpe, 2010-2026 | Annualized mean |
|---|---|---|
| Mkt-RF, excess market, value-weight US | 0.753 | 13.28% |
| Mkt-RF plus RF (total market return) | 0.837 | 14.76% |
| Mom (12-1 long/short factor, gross of costs) | 0.248 | 3.91% |

- Sanity check vs our numbers: our EW-38 net Sharpe of about 0.99-1.04 is above the cap-weighted US market (0.84 total return). EW-38 is a multi-asset basket (includes bonds, commodities, crypto), so the higher Sharpe is plausible but is not apples to apples. Compare like for like by computing the Sharpe of SPY on the same dates with the same code.
- The long/short Mom factor earned a Sharpe of only 0.25 over 2010-2026 before costs. This agrees with our null on momentum, but it is a long/short stock factor, not our rule. It is the French Mom factor, not a 12-1 long-only rule.
- Not done: open-source backtest repos were not fetched, so no public equal-weight vs 12-1 comparison. Any named repo is UNSOURCED.

## Blockers and caveats
- Terms of use for Yahoo and FRED were not read.
- The Lou-Polk-Skouras and Lucca-Moench abstracts for idea 1 and the 2020 pre-FOMC decay paper were taken from title and OpenAlex only. Idea 6 has no fetched source.
- OKX endpoint and a Wikipedia changes table were not tested. Stooq is denied.
- The "A Century of Trend-Following" title was matched to the actual title "A Century of Evidence on Trend-Following Investing". "The Volatility Effect: Lower Risk Without Lower Return" was not found in Crossref or OpenAlex (unverified, not confirmed as fabricated).
