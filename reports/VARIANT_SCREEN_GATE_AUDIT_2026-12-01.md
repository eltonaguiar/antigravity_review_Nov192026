# Variant screen gate audit — PBO sign inversion

Date: 2026-12-01

## Finding

Copilot's COMS cross-check (`notes/crosscheck-h266-copilot-2026-12-01`, 10:15Z)
reported that the 20x8 screen's PBO gate was sign-inverted:

> `pbo_class()` returns mean(OOS percentile of IS winner) where higher=better,
> gated as `pbo < 0.05`, i.e. it required overfitting.

That is correct. The old function returned the OOS percentile of the
in-sample winner. A `< 0.05` gate therefore selected the most overfit result,
not the least.

## Correction

`tools/variant_screen_20x8.py` now returns:

```python
pbo = 1.0 - mean(oos_percentile_of_is_winner)
```

so `pbo < 0.05` means the IS winner usually lands in the bottom OOS half.

## Re-run

Command, on `gx10-c9b9.local`:

```bash
python3 tools/variant_screen_20x8.py
```

Result:

```
rows=152
Stocks       PASS 0 CAND 0 KILL 19 NOT_RUN 1
Crypto       PASS 0 CAND 0 KILL 19 NOT_RUN 1
FX           PASS 0 CAND 0 KILL 19 NOT_RUN 1
Bonds        PASS 0 CAND 0 KILL 19 NOT_RUN 1
ETFs         PASS 0 CAND 0 KILL 19 NOT_RUN 1
Futures      PASS 0 CAND 0 KILL 19 NOT_RUN 1
Commodities  PASS 0 CAND 0 KILL 19 NOT_RUN 1
Mutual Funds PASS 0 CAND 0 KILL 19 NOT_RUN 1
```

Corrected class PBO:

| Class | PBO |
|---|---:|
| Stocks | 0.1316 |
| ETFs | 0.1776 |
| Crypto | 0.3421 |
| FX / Bonds / Futures / Commodities / Mutual Funds | > 0.05 (no pass) |

The prior values (Stocks 0.8684, ETFs 0.8224, Crypto 0.6579) were the
percentile, not PBO. They were not evidence for or against a strategy.

## Verdict

The zero-survivor conclusion **stands**, but the previous PBO column was not
valid evidence. The best stock near-miss remains `STK-14` (MA 50/200):
OOS +5.33 bp, CI-LB +0.96, 2x cost +0.85, excess +1.15, DSR 0.910, corrected
PBO 0.132 — still KILL because DSR < 0.95 and PBO >= 0.05.

The screen's PBO gate was broken; the result was not rescued by the bug. That is
the distinction the changelog must preserve.
