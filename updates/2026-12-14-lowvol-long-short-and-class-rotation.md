# 2026-12-14 — long-short low-vol, and cross-class rotation

## What was wrong

1. Three lanes (ours, Kilo's, ar_meas's) reported a low-vol tilt that beat buy-and-hold within
   commodity, ETF and crypto, and all three **asserted** "de-risking, not alpha" without testing it.
   A long-only tilt cannot separate the two, because it carries market exposure.
2. Class-level allocation had never been tested. It was the last place where breadth could help.

## What changed

- `research/daily_rules_2026-12-13/lowvol_ls.py` — a dollar-neutral book: long the bottom third by
  60-day vol, short the top third, 0.5 gross a side, monthly, t+1, class cost of record, 24-month
  seal, circular-shift null, DSR rejection, cost ladder. Three variants (60-day, 21-day, long-only).
- `research/daily_rules_2026-12-13/class_rotation.py` — class indices from the wide panels, ranked on
  12-1 momentum, top1 / top3 / top3 inverse-vol, against the equal-weight book and the best single
  class. Two windows: 6 classes from 2010, 7 with crypto from 2018.

## Result

**Low-vol is de-risking.** Confirm-window Sharpe of the market-neutral book: commodity +0.291 (bar
0.570), crypto +0.335 (bar 0.763), futures +0.080, bond_etf +0.030, fx −0.405, **etf −0.433**,
**equity −0.869**. No market-neutral book clears its bar, and in ETF and equity the factor loses money
once beta is removed. The long-only gains (+0.86 to +0.89) are exposure effects. Commodity low-vol
therefore drops from "open lead" to "risk benefit, no return claim".

**Class rotation does not work.** Long window: 0.994 against 0.802 for holding everything, shift-null
p 0.661. With crypto: 0.915 against 1.064, worse than holding. The single best class beat it in both
windows.

## Bugs found and fixed in this pass

1. `lowvol_ls.alpha` used a soft rule (`LS > bar * 0.5`), which labelled commodity as alpha at 0.291
   against a 0.570 bar. Now alpha requires `LS > bar`, and every class reads "de-risking".
2. `class_rotation.class_index` returned the net RETURN series while `run()` took `pct_change()` of
   it, so the first run reported a hold-all Sharpe of −0.737 for a six-class basket. It now returns a
   price level. The first run's numbers were discarded, not reported.

## How it was verified

- `python lowvol_ls.py --cls <class> --seal-months 24 --null-draws 300` for 7 classes, then
  `--summary`. Logs `_lv.log`, `_lv2.log`, `_lv3.log`; board `results/lowvol_ls/`.
- `python class_rotation.py [--with-crypto] --seal-months 24 --null-draws 300`.
- The class-index bug was caught by a sanity check: an equal-weight six-class basket over 2010-2024
  cannot have a Sharpe of −0.737, so the series was inspected instead of reported.

## Not verified

- The short leg is not a pure factor bet: ETF and equity books short high-beta names, so part of the
  negative long-short Sharpe is beta timing inside the short leg.
- Panels are survivorship-biased (today's listed names, back-filled). That flatters long-only, not
  long-short, so it does not weaken the conclusion.
- Meme cannot be tested (2 names after alignment). No forward row exists; nothing is promoted.
