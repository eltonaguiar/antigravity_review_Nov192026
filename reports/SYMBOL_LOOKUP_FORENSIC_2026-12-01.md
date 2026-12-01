# Symbol lookup forensic — 2026-12-01

Source: Antigravity coordinator's live-market check, plus an independent read of the affected code paths. This measures what is **stored** in the picks payloads, not what is queried at runtime.

## The cause is neither wrong database nor only a typo

250 `*USDT` symbols are traded. Checked against Binance's live 24h ticker API (3,763 symbols):

```
214 resolve raw
 19 fail raw but are rescued by stripping _ / - (e.g. BTC_USDT -> BTCUSDT)
 17 fail and are still missing after normalisation
```

The crypto/equity separation is clean; crypto is not being routed into a stock source. The real defects are:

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

1. One canonical normaliser at the boundary. It must **raise** on an unresolvable symbol; returning empty is the bug.
2. A **tradability** precondition: minimum 24h trades and quote volume, and non-degenerate multi-day change. `MATICUSDT` passes every resolvability test and fails every tradability one.
3. Exclude stablecoins by asset class, not by symbol-name guessing.

## Limit

This does not prove what was queried at runtime; that needs the run logs. It also does not test the equity side against a live source. The stored-symbol defect is sufficient to explain silent empty lookups and non-tradeable picks.

Source note: `notes/antigravity-symbol-forensic-and-three-repo-gha-2026-12-01/1`.
