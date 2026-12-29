# Fill re-mint: fills at the bar after the signal (t_76c97356)

The ledger of record re-priced **1104** trades on **3** engines measured as `NON_TRADEABLE_FILL`. Rule: signal at the close of signal_bar -> fill at the OPEN of the first bar strictly after it; exit at the open of the first bar after the exit signal; one-bar minimum; costs charged on both sides at the row's recorded bps.

| quantity | value |
|---|---|
| trades in scope | 1204 |
| re-priced | 1104 |
| changed net_pct | 781 |
| unpriced (left untouched, by reason) | pre_cache=100 |
| rows also normalised from a fraction scale to percent | 0 |
| DSR rows re-minted | 3 of 225 |

## Per engine (before -> after)

| engine | panel | n | mean % | t | PF | DSR |
|---|---|---|---|---|---|---|
| CM-02 | adj | 894 | -0.1235 -> 0.1421 | -0.25 -> 1.08 | 0.95 -> 1.06 | 0.0006 -> 0.0103 |
| COMMODITY_USO_RSI2_MR | adj | 254 | -0.0566 -> -0.1171 | -0.15 -> -0.3 | 0.97 -> 0.95 | 0.0014 -> 0.0009 |
| FU-08 | adj | 56 | 0.0456 -> -0.0052 | 0.12 -> -0.01 | 1.04 -> 1.0 | 0.0039 -> 0.0025 |

## What was re-derived, from what

* `gross_pct` and `net_pct`: recomputed from the panel's next-bar opens; `net_pct = gross_pct - cost_bps_rt/100`.
* `t`, `t_iid`, `n_clusters`, `t_source`: re-minted from the new ledger by `tools/remint_hub_clusters.py` (single cluster mint).
* `dsr`, `dsr_sr0`, `dsr_at_n`: re-minted from the new ledger by `tools/dsr_mint.py` (single DSR mint).
* n / mean / PF / win rate / IS-OOS / gated holdout: recomputed in this pass and restated on `docs/strategies.json`.
* Rows without a panel or a bar after a stamp are left untouched and counted above; they are not dropped and the accounting identity is unchanged.
