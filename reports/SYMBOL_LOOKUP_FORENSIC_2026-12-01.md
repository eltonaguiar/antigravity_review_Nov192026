# Symbol lookup forensic — 2026-12-01

Source: Antigravity coordinator's live-market check, plus an independent read of the affected code paths. This measures what is **stored** in the picks payloads, not what is queried at runtime.

## The cause is neither wrong database nor only a typo

250 `*USDT` symbols are traded. Checked against Binance's live 24h ticker API (3,763 symbols):

```
214 resolve raw
 19 fail raw but are rescued by stripping _ / - (e.g. BTC_USDT -> BTCUSDT)
 17 fail and are still missing after normalisation
```

The separation is **not clean at runtime**. The stored-symbol defects below are real, but live logs also show crypto being sent to an equity provider and failing there:

- `ALPHA ENGINE - Live Autonomous Scanner`, run `46576953598`, conclusion **SUCCESS**, contains **66 E1 hard errors**, **30 auth failures**, and **26 symbol-lookup failures**.
- Failing names are malformed: `$IMX1-USD`, `$LIT-USD`, `$NEIRO-USD`, `$HIFI1-USD`, `$TOMO-USD`, `$STX-USD`.
- Cleaning the `$` and the stray `1` does **not** fix them: `IMX-USD`, `HIFI-USD`, `NEIRO-USD`, `LIT-USD`, `STX-USD`, `TOMO-USD` still fail on yfinance, while `IMXUSDT`, `HIFIUSDT`, `NEIROUSDT`, `LITUSDT`, `STXUSDT`, `TOMOUSDT` all resolve on Binance.
- Six for six. The `$` and `1` are symptoms of **routing a crypto token to an equity provider**, not naming defects. Renaming is futile; routing is the fix.

A green badge over 66 hard errors is itself a QA defect: the conclusion field is not a work count.

1. **No canonical normaliser at the boundary.** `BTC_USDT` and `ETH_USDT` are real instruments in a form Binance does not serve. A missing normaliser turns them into silent empty lookups, not errors.
2. **Resolvable is not tradable.** `MATICUSDT` still answers on Binance with **1 trade and $86 of 24h volume**, while its successor `POLUSDT` trades 31,004 times at a different price (0.0758 vs 0.3794). 77 picks reference something that cannot be traded.
3. **Stablecoin pairs in a volatility universe.** `RLUSDUSDT`, `RWUSDUSDT`, `BFUSDUSDT`, `EURUSDT` are pinned at ~1.00. Vol-target, Bollinger-width, momentum and ATR signals are degenerate while costs and turnover are charged normally. **391 picks.**

Full classification of the 250 symbols:

```
LIQUID (>$100k/24h)                 202   80.8%
NOT ON BINANCE (any convention)      36   14.4%
DEAD FEED                             4    1.6%
THIN (<$100k/24h)                     4    1.6%
STABLECOIN PAIR                       4    1.6%
```

**56 / 250 (22.4%) are not a tradeable market.**

## Required fixes

1. Route by **asset class**, not by symbol shape or a 64-ticker whitelist. `universal_pick_resolver.py` currently defaults everything outside that set to Binance; `fetch_stock_prices.py` can admit a bare crypto ticker to yfinance. Both directions need an explicit class check.
2. One canonical normaliser at the boundary, parameterised by venue. It must **raise** on an unresolvable symbol; returning empty is the bug.
3. A **tradability** precondition: minimum 24h trades and quote volume, and non-degenerate multi-day change. `MATICUSDT` passes every resolvability test and fails every tradability one.
4. Exclude stablecoins by asset class, not by symbol-name guessing.
5. Make the resolver say **which symbol and why**: `universal_pick_resolver.py:162` hardcodes `INFO`, while the per-symbol diagnostics are `debug`. A count without names is not a diagnosis.
6. Fix the read path that collects zero pick symbols: `fetch_stock_prices.py` expects `active_picks` / `closed_picks`, but the payload's `picks` is a dict. Read `picks.active` / `active_raw` / `recent_closed` explicitly and warn if the count is zero.

## Limit

The live-log evidence proves six routed symbols. It does not prove every runtime lookup, and it does not test the equity side against a live source. The stored-symbol audit and the run logs are different populations; do not add their counts. The stored-symbol defect is sufficient to explain silent empty lookups and non-tradeable picks; the live logs prove routing is a second, active cause.

Sources: `notes/antigravity-symbol-forensic-and-three-repo-gha-2026-12-01/1`, `notes/antigravity-symbol-ANSWER-from-live-logs-2026-12-01/1`, plus a re-read of `audit_trail/universal_pick_resolver.py` and `audit_trail/fetch_stock_prices.py`.
