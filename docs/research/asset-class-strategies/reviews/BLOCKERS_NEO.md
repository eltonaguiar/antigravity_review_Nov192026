# BLOCKERS_NEO - free no-login unblock probes (2026-12-14, BrowserOS neo, in-page fetch)

All fetches ran inside my own tab on the target's origin; tabs closed after. No login, no CAPTCHA. Prices quoted are page data, not instructions.

| # | Blocker | Verdict |
|---|---------|---------|
| B1 | Futures term structure / roll yield | PARTIAL (VIX: USABLE, 2013+; commodities: live contracts only) |
| B2 | Point-in-time S&P 500 constituents | USABLE (fja05680 CSV, 1996-01-02 .. 2026-08-18) |
| B3 | Survivorship-free mutual funds | NOT |
| B4 | CFTC disaggregated managed money | USABLE (72hh-3qpy, 2006-06-13+) |
| B5 | Crypto intraday / funding / L2 beyond Binance | PARTIAL (klines+funding USABLE; historical L2 NOT) |
| B6 | FRED via neo in-page | USABLE |

## B1 Futures second month / term structure

USABLE for VIX futures (>=2 maturities, >=5y):
- URL pattern (fetch from origin https://www.cboe.com/, cross-origin to cdn works there):
  `https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_<EXPIRY-DATE>.csv`
  One file per VX expiry (Wednesday settlement date). Each file = full life of that contract, daily.
- Proof: `VX_2019-01-16.csv` -> 200, header `Trade Date,Futures,Open,High,Low,Close,Settle,Change,Total Volume,EFP,Open Interest`, first row `2018-04-23,F (Jan 2019),...`.
- Rows (daily, excl header): VX_2013-03-20 = 54 (trades from 2013-01-02); VX_2014-01-22 = 191 (from 2013-04-22); VX_2015-01-21 = 191; VX_2016-01-20 = 191; VX_2026-12-16 = 184 (from 2026-03-23, still live).
- History depth: 2013-01-02 -> now (~14 years). Build the curve by stacking all expiry files and ranking by expiry per trade date (M1..M8, ~9 live maturities) -> roll yield / contango.
- Gotchas: non-expiry dates give 403 AccessDenied (e.g. VX_2015-01-14.csv); directory listing 403; expiry calendar must be computed (Wed 30 days before the 3rd Friday of the following month; holiday shifts, so try +-1 day). Fetch fails if the tab origin is the CSV URL itself; use www.cboe.com.
- Terms: Cboe public market-statistics page; no licence text read. Treat as personal research use; do not redistribute raw files.
- Not tested: Cboe weekly/VXM mini files (same path style likely).

Commodities (CL, GC, NG): PARTIAL, live contracts only.
- Yahoo chart, in-page from https://finance.yahoo.com/quote/CL=F/ (the 429 problem does not occur from inside Yahoo's own origin):
  - `https://query1.finance.yahoo.com/v8/finance/chart/CLF27.NYM?range=5y&interval=1d` -> 200, 128,448 chars, firstTradeDate 1516597200 (2018-01-22), isCMEFuture true.
  - `.../GCG27.CMX?range=1y&interval=1d` -> 200, 23,239 chars, firstTradeDate 1740632400 (2025-02-27).
  - `.../CL=F?range=max&interval=1mo` -> 200, firstTradeDate 967003200 (2000-08-23) (continuous front only).
- Expired contracts: CLF22.NYM, CLG22.NYM, CLZ19.NYM, CLG20.NYM, GCG22.CMX, GCJ22.CMX, NGF22.NYM all -> "No data found, symbol may be delisted". So Yahoo gives a 2-maturity spread only over the lifetime of currently listed far contracts (CLF27 since 2018 is the longest seen; CLG27 likewise), not a historical rolling M1/M2 series. Usable for a short-window or forward-recorded carry test; not for a 5y roll-yield backtest.
- Not attempted (page-scrape, max-2-attempt budget unspent but low value): Barchart, Investing.com (JS/ToS walls). FRED has no futures-curve series (DCOILWTICO spot only, 10,679 rows from 1986-01-02, proof fetched). Verdict on "ANY free source with >=2 maturities and >=5y": YES for VIX (Cboe); NO for energy/metals/ags found.
- Best commodity workaround: start a daily forward recorder of Yahoo CLx/GCx/NGx contract tickers now (needs ~1y to accrue), or use Cboe VX for carry tests.

## B2 Point-in-time S&P 500 membership

Wikipedia: the current page https://en.wikipedia.org/wiki/List_of_S%26P_500_companies (API parse, sections: "S&P 500 component stocks | See also | References | External links") now has 504 constituent rows and NO "Selected changes" table (tables: `constituents` 504 rows + a navbox). `Selected_changes_to_the_list_of_S&P_500_components` page does not exist (API error "The page you specified doesn't exist."). So the Wikipedia route is dead; do not rely on it. (2 attempts used.)

GitHub raw, reachable in-page from https://github.com/fja05680/sp500 (MIT licence, Copyright 2019-2020 Farrell J. Aultman, LICENSE fetched):
- `https://raw.githubusercontent.com/fja05680/sp500/master/S%26P%20500%20Historical%20Components%20%26%20Changes.csv` -> 200, 7,791,584 chars, 2,595 data rows, first 1996-01-02 (499 tickers), last 2019-01-11 (504). Tickers carry date suffixes for delisted names (e.g. `AAL-199702`, `AAMRQ-201312`) -> unambiguous identities.
- `.../S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv` -> 200, 2,720 data rows (2,721 lines incl header), header `date,tickers`, first 1996-01-02, last 2026-08-18. Suffixes removed in this variant ("AAL,AAMRQ,AAPL..."), so ticker reuse is possible; prefer the suffixed file for <=2019 and the Updated file for 2019+.
- `.../sp500_changes_since_2019.csv` -> 126 lines (125 change rows), header `date,add,remove`, 2019-01-18 .. 2026-08-18, e.g. `2019-01-18,"TFX","PCG"`, last `2026-08-18,"RDDT,VMRK","AVB,EQR"`.
- Also in repo: `sp500_ticker_start_end.csv` (28,058 B), `sp500.csv` (53,646 B).
- Rebuild feasibility: no rebuild needed, the CSVs are already snapshots per change date (members_at(d) = last row with date <= d). Latest snapshot ends 2026-08-18 (~4 months stale vs 2026-12-14): 4 months of additions/removals missing; patch from current constituents (504 Wikipedia rows) if needed.
- Estimated accuracy: not independently audited here. Repo is a hobbyist reconstruction from Wikipedia changes; expect a few mislabelled tickers/dates (ticker changes, mergers) - treat as ~95-99% membership accuracy; spot-check 5 dates against a second source before trusting. Price data for delisted tickers is a separate problem (Yahoo often lacks them, see B3).

## B3 Survivorship-free mutual funds

NOT usable. What was tried:
- Yahoo chart in-page (https://finance.yahoo.com/quote/VFINX/): alive funds fine (VFINX 168 monthly bars 1985-01..2026-10, AGTHX 168, VASVX 370 from 1996-03). Known-liquidated fund: Reserve Primary Fund `RRPXX` (broke the buck Sep 2008, liquidated; public source: Wikipedia "Reserve Primary Fund") -> "No data found, symbol may be delisted". So Yahoo purges dead funds. (BEARX, RPFRX, BUFSX, FAMVX still return data = alive/merged-successor, not graveyard evidence.)
- SEC EDGAR full-text search API `https://efts.sec.gov/LatestSearch/rest/search-index?...forms=497` from https://www.sec.gov/edgar/search/ -> 403 Forbidden (needs UA/rate rules; one retry not attempted - 2 attempts used incl. first tab error).
- `https://www.sec.gov/files/company_tickers_mf.json` : tab open failed; not read (current series only anyway).
- Wayback availability API (archive.org): tab open failed twice; not read.
- Morningstar graveyard, FINRA Fund Analyzer, Fidelity/Vanguard closure lists: not attempted (login/JS walls, paywall); no evidence any gives NAV history.
- Conclusion: no free source with dead-fund NAV history found. Best partial: SEC N-CEN/497 liquidation filings give names/dates only (no NAV); NAV would need CRSP-type paid data.

## B4 CFTC managed money (disaggregated)

Socrata metadata fetched in-page from https://publicreporting.cftc.gov/ (`/api/views/<id>.json`, all 200):
- `72hh-3qpy` = "Disaggregated - Futures Only" (category Commitments of Traders; tags cot, disaggregated, futures). 194 columns incl. `m_money_positions_long_all`, `m_money_positions_short_all`, `m_money_positions_spread`, `*_old`, ... -> THE dataset.
- `kh3c-gbw2` = "Disaggregated - Combined" (futures+options).
- `jun7-fc8e` = "Legacy - Combined" (not disaggregated; no managed-money).
- Query: `/resource/72hh-3qpy.json?$limit=5&$order=report_date_as_yyyy_mm_dd DESC&$where=market_and_exchange_names like 'GOLD - COMMODITY EXCHANGE INC.%25'`. 5 GOLD rows (report date, MM long, MM short, OI):
  - 2026-12-08: 124,338 / 25,487 / 352,525
  - 2026-12-01: 120,824 / 28,530 / 349,733
  - 2026-11-24: 122,882 / 21,471 / 373,563
  - 2026-11-17: 121,994 / 19,052 / 407,834
  - 2026-11-10: 127,406 / 15,065 / 404,725
- History start: 2006-06-13 (earliest report_date). Total rows in dataset: 188,437 (all markets). Weekly (Tuesday data, Friday release).
- Terms: US government open data (public domain).

## B5 Crypto/FX intraday beyond Binance

One fetch each (in-page from the host's own origin; Bybit/Deribit/Coinbase needed the API URL itself as the tab origin):
- Bybit `https://api.bybit.com/v5/market/funding/history?category=linear&symbol=BTCUSDT&limit=3` -> 200 OK, 8h funding (ts 1797235200000 rate 0.00003378). Kline `.../v5/market/kline?...interval=60&start=1577836800000&end=1580000000000` -> 200 but empty list (Jan 2020 pre-dates BTCUSDT linear); depth not pinned. Orderbook `.../orderbook?category=linear&symbol=BTCUSDT&limit=1` -> live top of book only.
- OKX `https://www.okx.com/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=3` -> 200, 8h funding. `.../market/history-candles?instId=BTC-USDT&bar=1H&limit=2&after=1500000000000` -> 200, empty (after mid-2017 predates listing). Funding history depth on OKX is typically ~3 months (not verified here).
- Deribit `https://www.deribit.com/api/v2/public/get_funding_rate_history?instrument_name=BTC-PERPETUAL&start_timestamp=1700000000000&end_timestamp=1700100000000` -> 200, hourly `interest_1h/8h` rows (index_price 35622.03 at 1700002800000). `get_tradingview_chart_data?...BTC-PERPETUAL&start=1500000000000&end=1700000000000&resolution=60` -> 200, 345,820 chars (1h OHLCV arrays; ~5,000-bar cap per call, page by window). Best free funding+kline source.
- Kraken spot `https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=60` -> 200, 59,889 chars = 720 latest bars max (hard cap, 30 days at 1h). `.../Trades?pair=XBTUSD&since=1500000000000000000&count=2` -> 200, tick trades from 2017-07-14 (id 2283221): full trade history paged by `since`, so OHLC can be rebuilt from 2013+. Kraken futures `https://futures.kraken.com/derivatives/api/v3/historical-funding-rates?symbol=PF_XBTUSD` -> 200, 1,020,767 chars, hourly 2025-12-10 -> 2026-12-14 (about 1 year only).
- Coinbase Exchange `https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start=2016-01-01T00:00:00Z&end=2016-01-02T00:00:00Z` -> 200, 24 hourly bars from 2016 (max 300 bars/call; deep history by paging). `.../book?level=2` -> 200, 1,016,452 chars, full live book only.
- Historical L2 order-book snapshots: none found free (all live-only). Record forward yourself (Bybit/Coinbase level-2 every N s) or use paid Tardis/Kaiko.
- Terms: public market-data endpoints, rate-limited; no redistribution rights read.

## B6 FRED via neo in-page route

USABLE. In-page from https://fred.stlouisfed.org/series/DFF: `fetch('/graph/fredgraph.csv?id=<ID>')` -> 200. Large bodies are truncated by the tool (~150 kB), so I stored the text in `window.__t` and read in 30 kB slices.

Six series fetched (rows excl header, first obs, last obs):
| id | rows | first | last |
|----|------|-------|------|
| BAA10Y (Baa corp - 10y spread) | 10,681 | 1986-01-02 | 2026-12-10 |
| VIXCLS | 9,639 | 1990-01-02 | 2026-12-11 |
| DFF (fed funds effective) | 26,461 | 1954-07-01 | 2026-12-10 |
| SOFR | 2,269 | 2018-04-03 | 2026-12-11 |
| T10Y3M | 11,725 | 1982-01-04 | 2026-12-11 |
| DCOILWTICO | 10,679 | 1986-01-02 | 2026-12-08 |
(TEDRATE not fetched; discontinued by FRED in 2022, use SOFR or DFF minus DTB3 instead.)

Cached (new files, nothing overwritten) under `C:\Users\zerou\ar_meas_wt_20261213\docs\research\asset-class-strategies\data_fred\`:
- `BAA10Y.csv` 169,136 bytes sha256 `9ff36103b28d30ba5f2e185f953723b5ff609952ee2d2903747da831e5f77b87`
- `VIXCLS.csv` 162,309 bytes sha256 `418583b253651cd27a613035785d5c4ccf62dcb2d5c5a5330446508b66a6e4d5`
MANIFEST.json was not updated (outside scope); add these two entries.

Next-useful series (ids): BAA10Y (done), VIXCLS (done), DFF, SOFR, T10Y3M, DCOILWTICO (all fetchable; cache on demand). FRED terms: fine for research use; some series carry third-party copyright (check each series' notes).

## Could not read / skipped
- Wikipedia S&P "Selected changes" table: page no longer carries it (see B2).
- archive.org Wayback and sec.gov company_tickers_mf.json: tab open failed; efts.sec.gov full-text 403.
- Barchart / Investing / Morningstar / FINRA: not attempted.
- Bybit kline depth, OKX funding depth: not pinned.

## Single best next fetch
Download all Cboe VX expiry CSVs 2013-2026 (about 170 files via `https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_<expiry>.csv` from a www.cboe.com tab) and build an M1..M8 curve, giving a pre-registered carry/roll-yield test on a futures term structure with 13 years of history. Second: pull `fja05680 ... (Updated).csv` for survivorship-aware equity universes.
