# 2026-12-14 — wide-universe rerun, promotion meaning, roll-yield proxy, neo client

## What was wrong

1. **The 8-class board passed three classes on 10-11 names each.** A cross-section over that few names
   is close to a coin flip, and the equity basket was chosen in-sample from the same 10 mega-caps. A
   "candidate" on a narrow universe may be an artifact of the names, not the rule.
2. **The word "promoted" is used for four different state changes** across the hub, `/audit3`,
   `/audit` and `/audit2`, so two true statements about the same strategy look contradictory.
3. **Roll yield was blocked**, and the blockers had never been checked in a real browser: only with curl.
4. There was no working BrowserOS neo client in this repo (the old `mcp9002.py` path does not exist).

## What changed

- `research/daily_rules_2026-12-13/portfolio_wide.py` — the same protocol on 24-30 names per class,
  with the universes declared in the file before the run and a cache in `results/cache_wide/`.
  `portfolio_hunt.run()` now accepts an external panel, an output directory and a filename tag, so
  there is one implementation of the protocol, not two.
- Alignment rule: a name is dropped when keeping it would cut the common window below 85 % of the
  longest history. Without it, ABBV (spun off 2013) cut the equity panel from 2008 to 2013 and lost
  the GFC; with it, 30 symbols become 28 and the panel starts in 2010.
- `research/daily_rules_2026-12-13/roll_carry_proxy.py` — roll yield via `log(USL) - log(USO)`
  (12-month strip minus front month), with a fixed-weight control so a de-risking effect cannot be
  read as alpha.
- `diag/neo_research.py` + `diag/sink.py` + `diag/neo_probe.py` — stdlib BrowserOS neo client
  (MCP on 127.0.0.1:9010) and a localhost sink, so the browser can hand over a page body.
- `docs/WIDE_UNIVERSE_TEST_2026-12-14.md`, `docs/WHAT_PROMOTED_MEANS_2026-12-14.md`,
  `docs/AUDIT4_ENHANCEMENTS_2026-12-14.md`.

## Result

| class | narrow | wide | verdict now |
|---|---|---|---|
| equity | +0.222 over basket | **+0.002**, p 0.279 | WEAK — edge was name selection |
| etf | +0.110 | **+0.143**, p 0.086, DSR 0.933 | WEAK — holds, below both gates |
| futures | +0.059 on 2 contracts | +0.056, p 0.655 | NOISE — edge was the universe |
| commodity | NOISE | **+0.604**, p 0.0033, DSR 0.877 | WEAK — new, fails DSR only |
| crypto / bond_etf / fx / meme | NOISE | NOISE | unchanged |

Zero CANDIDATE after widening. Commodity low-vol is now the only lead seen by three independent
lanes (ours, Kilo's round 4, the ar_meas lane) and cleared by none of their bars.

Roll-yield proxy: NOISE. Rule 0.053 vs hold 0.100 on the confirm window, shift p 0.392, DSR 0.528,
cost ladder 0.053 / −0.005 / −0.119 at 1×/2×/4×.

## How it was verified

- `python portfolio_wide.py --cls <class> --seal-months 24 --null-draws 300` for 8 classes, then
  `--summary`. Logs `_wide.log`, `_wide2.log`, `_wide3.log`; board `results/portfolio_wide/`.
- `python roll_carry_proxy.py --seal-months 24 --null-draws 300` → `results/roll_carry_proxy.json`.
- Neo checks, live in a real browser: Yahoo `CL2=F` → 404, `CLZ25.NYM` → 404, Stooq `cl2.f` →
  "Symbol CL2.F nie istnieje w bazie", Barchart `CL*/futures-prices` → 200 with today's curve only.
  So the contract-spread test remains blocked and the proxy is the honest substitute.
- The neo client handshake was found by probe: protocol `2026-07-28` is required; an earlier
  `2025-06-18` attempt returns HTTP 422, and omitting the JSON-RPC `id` also fails.

## Not verified

- **No forward row exists.** Nothing here is a live pick, and every gate still says `insufficient`.
- The commodity low-vol effect is a de-risking effect. It has not been shown to generate return.
- The roll proxy is not the roll: USL vs USO is a strip-versus-front return difference, not a
  contract spread, and the spread is not observable in it.
- The wide crypto panel is 9 pairs, not 24: 15 pairs were dropped by the alignment rule.
- Meme is 2 pairs. It is unmeasured, not rejected.
