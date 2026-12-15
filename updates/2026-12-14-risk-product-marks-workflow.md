# Weekly marks workflow for the ETF forward slot (risk-product-marks)

**2026-12-14** · branch `feat/risk-product-marks-workflow`.

## What was broken

The risk-product forward slots accumulate marks only when someone runs
`python tools/risk_product_ledger.py --slot <slot> --append`. No workflow or schedule did that,
so the registered slots (futures, commodity, commodity_trail20, etf_xsmom) sat at 1 mark each and
the ">= 60 weekly marks" promotion/kill rules could never be reached.

## What changed

- New `.github/workflows/risk-product-marks.yml`: weekly Monday 04:37 UTC + workflow_dispatch.
  Checks out main, installs pandas+numpy, runs
  `python tools/risk_product_ledger.py --slot etf_xsmom --append` and `--report`, then commits
  `docs/risk_product_forward_etf_xsmom.jsonl` (+ spec) only if it changed, with `[skip ci]`
  (data-only commit). Concurrency group `risk-product-marks`, cancel-in-progress false.
- Only `etf_xsmom` is run: its inputs are in the repo (`data/etf_daily/`,
  `docs/etf_forward_universe.json`). Slots 1-3 read the local `EDGE_DATA` panels
  (`tools/class_vol_prediction.py` default `C:/Users/zerou/diag/edge/data`), which do not exist
  on a GitHub runner, so appending them in CI would just fail the job.

## Verification

- Local run of the same command was already proven by the slot PR (7/7 ledger tests, idempotent
  append, asof 2026-12-14).
- Workflow file follows the shape of `.github/workflows/refresh-sources.yml` (checkout@v4,
  setup-python@v5, git identity, commit-if-changed push origin main) and avoids the :17 / :41 / :53
  scheduled-writer minutes.
- YAML was not parsed locally (no PyYAML in the local interpreter); GitHub validates on push and
  the hardening gates run on this PR.

## Next

Once merged, the first scheduled run should add the next Monday mark; the ledger then grows
weekly with no manual step. Slots 1-3 still need a runner that has the EDGE_DATA panels (open
question: commit a small panel snapshot or leave them manual).
