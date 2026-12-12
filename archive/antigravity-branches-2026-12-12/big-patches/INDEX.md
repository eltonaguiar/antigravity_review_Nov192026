# Large branch patches — 2026-12-12

Second archive pass for branches whose whole patch was over 1.5 MB.
Files ending `.patch.gz` are gzipped. Restore either kind:

```
git am <file>.patch
gunzip -c <file>.patch.gz | git am
```

## Exported (60)

| branch | source SHA | age (days) | files | size | first commit subject |
|---|---|---|---|---|---|
| `audit-copy-trader-stale-check` | `10dcbf693e5f` | 53 | 633 | 10538 KB | fix(ci): reconcile gate drift — conftest + position caps + quarantine |
| `audit-dig-deeper-2026-06-12` | `2f0b3d3423c1` | 181 | 27 | 3465 KB | docs: drop ACTION_PLAN_AUDIT_EDGE_2026-06-12.md with suggested fixes f |
| `audit/hilarious-seer-plan-2026-11-15` | `73616766dbc3` | 27 | 22 | 1670 KB | docs(plan): hilarious-seer comprehensive profitability recovery plan 2 |
| `audit/live-audit-2026-11-14` | `94f6c2b6bbc3` | 28 | 123 | 361 KB | audit: live /audit prediction-system audit 2026-11-14 (peer-review arc |
| `audit/variant-screen-pbo-inversion` | `990900b78349` | 11 | 2233 | 28877 KB | fix(provenance): guard sys.path.insert so repeated scans don't accumul |
| `block-d-session-record-2026-11-22` | `6e160cf72125` | 20 | 879 | 13129 KB | final notes for independent review |
| `buffy/hub-grounding-review-20261206` | `89c5bf1b8115` | 6 | 26 | 6339 KB | coms: record the headline-pick review broadcast and its methodology tr |
| `ci-verify2` | `c9e007132a53` | 7 | 7 | 2798 KB | Add credential scanner + hook; document second leak sweep |
| `closing-edge-programme-2026-11-22` | `8229bb6d015f` | 20 | 870 | 13093 KB | final notes for independent review |
| `coverage-and-verdict-tooling-2026-11-24` | `12b0e523a0cb` | 17 | 1846 | 27663 KB | final notes for independent review |
| `dedup-approach-upload` | `b44b6f15d2b1` | 3 | 129 | 1476 KB | docs(hub): strategies vs enhanced cross-reference report + scrub Infin |
| `docs/zoo-audit-consolidation-log` | `359e3a8b3124` | 18 | 37 | 1773 KB | final notes for independent review |
| `edge-program-2026-11-27` | `db7fbb900003` | 15 | 1909 | 27822 KB | final notes for independent review |
| `fc-opportunity-frequency-2026-11-22` | `d6627aef1835` | 20 | 877 | 13124 KB | final notes for independent review |
| `feat/coms-final-notes-2026-11-20` | `39e7337b42d9` | 18 | 171 | 914 KB | final notes for independent review |
| `feat/fund-deep-dive-fixes-2026-11-23` | `96d817b74c36` | 18 | 173 | 1052 KB | final notes for independent review |
| `feat/ghcopilot-grok-scorecard` | `e0fdb455c6e9` | 51 | 20 | 4194 KB | fix(audit): verify card evidence and explain strategy readiness |
| `feature/strategy-hub-on-main` | `c3e2f76bcb53` | 8 | 50 | 1722 KB | Strategy hub: replay the registry onto origin/main so it is mergeable |
| `fix-cluster-count-t_dd6473f4` | `2c0badd822da` | None | 22 | 7791 KB | Merge branch 'main' into fix-cluster-count-t_dd6473f4 |
| `fix/consult-multi-key-repair` | `3af2b3032c5d` | 4 | 108 | 1409 KB | docs(hub): strategies vs enhanced cross-reference report + scrub Infin |
| `fix/discord-strip-batch1-20261210` | `d2af0a7e8e45` | 2 | 5 | 51 KB | alpha-engine-live: comment out Discord alert steps (owner policy: aler |
| `fix/dsr-baselines-h146-key-scrub-2026-11-21` | `f84fe03638f3` | 18 | 109 | 2268 KB | fix(dsr): deflate CRYPTO/FOREX/COMMODITY by their measured cell count |
| `fix/duplicate-cron-fire-20261209` | `b1af80923dd1` | 3 | 59 | 2304 KB | fix(gha): stop two crons double-firing and widen audit-dashboard to a  |
| `fix/forward-trackers-20261209` | `73ce5df93dc4` | 3 | 1982 | 8104 KB | fix(hub): cluster on entry_date - 24 rows lost their t to a one-cluste |
| `fix/gha-tier3-20261209` | `5d3fc3e633b3` | 3 | 25 | 1698 KB | fix(gha): tier-3 claude-gainer bootstrap/persistence, futures sweep gu |
| `fix/gha-workflow-audit` | `c1f44d660121` | 10 | 51 | 2776 KB | feat(ci): registry-first Actions audit; fix safe_push dropping a rebas |
| `fix/ghcopilot-btc-mtm-guard` | `88c79b772bb1` | 51 | 24 | 383 KB | feat: certify high_trust_momentum (CRYPTO) as winning candidate |
| `fix/js-reference-accuracy-audit` | `ff3f3a0e4163` | 54 | 600 | 10488 KB | fix(ci): reconcile gate drift — conftest + position caps + quarantine |
| `fix/litellm-free-first-20261127` | `2aedfb32dcac` | 15 | 1889 | 27800 KB | final notes for independent review |
| `fix/oct10-thumbnail-crop-age-gate` | `597bcb9c49bc` | 61 | 110 | 8838 KB | fix(ci): reconcile gate drift — conftest + position caps + quarantine |
| `fix/sleeve-implausible-pf-2026-11-19` | `d9d5829c25cf` | 23 | 64 | 1237 KB | feat(audit3): P0/P1 correctness — G8 alpha gate, global-n DSR, G9 stre |
| `hermes-strategy-search-2026-12-05` | `b2512332b4ad` | 6 | 55 | 14961 KB | strategy-search artifacts 2026-12-05: prereg + nextgen-vs-champions co |
| `hilarious-seer-to-main` | `cc48f21ee3c6` | 27 | 43 | 1790 KB | feat(pilot): deploy BTC SMA200 + RSI2 paper pilot + peer convergence a |
| `huggle-agent-2026-10-30` | `8742ac4d8761` | 43 | 2825 | 2123 KB | feat: add MEASUREMENT_HYGIENE_V1 rollout flag (default OFF) |
| `investigate-litellm-port-conflict` | `86e5df20390a` | 9 | 1898 | 27815 KB | final notes for independent review |
| `job-search-2026-11-03` | `7ed21345a971` | 39 | 2835 | 2166 KB | feat: add MEASUREMENT_HYGIENE_V1 rollout flag (default OFF) |
| `job-search-2026-11-03-fresh-48h` | `43e66e2f6787` | 39 | 2839 | 2604 KB | feat: add MEASUREMENT_HYGIENE_V1 rollout flag (default OFF) |
| `job-search-2026-11-03-jd-scoring` | `0f937d5c4e6d` | 39 | 2839 | 2319 KB | feat: add MEASUREMENT_HYGIENE_V1 rollout flag (default OFF) |
| `job-search-2026-11-03-ledger` | `7a5f48ff785e` | 39 | 2844 | 2759 KB | feat: add MEASUREMENT_HYGIENE_V1 rollout flag (default OFF) |
| `job-search-2026-11-03-rounds21-27` | `32d3a9723d98` | 39 | 2843 | 2254 KB | feat: add MEASUREMENT_HYGIENE_V1 rollout flag (default OFF) |
| `m1-equity-cost-measurement` | `3f76b1040666` | 20 | 865 | 13055 KB | final notes for independent review |
| `m2-residual/fx-cost-overlap-scheduler` | `692d30d7e620` | 20 | 862 | 13034 KB | final notes for independent review |
| `m3-cost-triage-2026-11-22` | `87a2e0cbe2fa` | 20 | 867 | 13073 KB | final notes for independent review |
| `oc-winning-candidate` | `2e6a3805fc87` | 50 | 28 | 410 KB | feat: certify high_trust_momentum (CRYPTO) as winning candidate |
| `opencode/audit-empty-state` | `ecfb22bd162b` | 53 | 635 | 10542 KB | fix(ci): reconcile gate drift — conftest + position caps + quarantine |
| `pr/1582` | `248618518624` | 4 | 20 | 7895 KB | fix(hub): cluster on entry_date - 24 rows lost their t to a one-cluste |
| `push-readiness/handoff-2026-11-22` | `679a5f741a0c` | 20 | 872 | 13105 KB | final notes for independent review |
| `push/m2-forex-cost-2026-11-22` | `24db34304c91` | 20 | 860 | 13015 KB | final notes for independent review |
| `push/phase2-round-2026-11-22` | `1c15c5d7d079` | 20 | 852 | 12991 KB | final notes for independent review |
| `push/push-record-2026-11-22` | `8f4ca428385a` | 20 | 879 | 13132 KB | final notes for independent review |
| `reconcile/tally-enumeration` | `59f536ce2a5b` | 20 | 871 | 13101 KB | final notes for independent review |
| `research/cell-BTCUSDT-trend_pullback-1h` | `54887ed78ee1` | 18 | 173 | 839 KB | cell BTCUSDT/trend_pullback/1h: KILLED (n=15<30, net +16.1bp, CI[-108, |
| `research/cells-copilot-2026-11-24` | `98f3b9436f31` | 18 | 161 | 331 KB | research(cells): measure 2 cells - BTCUSDT trend_pullback 1d KILL, 1w  |
| `research/edge-candidates-2026-11-22` | `559e7795320e` | 20 | 870 | 13090 KB | final notes for independent review |
| `research/m1-provenance-repair` | `649aa763afdc` | 20 | 869 | 13088 KB | final notes for independent review |
| `research/sweep-genfix` | `8f4adba23597` | 18 | 960 | 1284 KB | sweep (round-robin claim): claim+measure next cells; blocked where no  |
| `subq/ml-scan-2026-12-03` | `1ae5149a65dd` | 8 | 73 | 1564 KB | ml scan 2026-12-03: asset-class reports, squads, pods A/B, 10-DB read- |
| `tally-drift-fix-2026-11-22` | `ba70af2cfad3` | 20 | 874 | 13110 KB | final notes for independent review |
| `techfinds-page-oct12` | `e2261a7dc7a6` | 61 | 30 | 5655 KB | feat(techfinds): add source-verified Tech Finds page to findtorontoeve |
| `wired-in/buffy-2026-11-15` | `8ad536c4d520` | 27 | 60 | 1274 KB | feat(wired-in): measure live-pick excess returns; binary PREDICTION se |

## Not exported (2)

Export failed or timed out. Source SHA is the only handle left.

| branch | source SHA | age (days) | files | error |
|---|---|---|---|---|
| `pr/1580` | `0c05f45d86c6` | 4 | 7 | empty or rc=0 |
| `pr/1634` | `10b0276a6b84` | 4 | 7 | empty or rc=0 |
