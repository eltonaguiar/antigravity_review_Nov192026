# Full GitHub Actions audit — 2026-12-01T12:30:48.243338+00:00

Repo: `eltonaguiar/findtorontoevents_antigravity.ca`; workflows: **410**; latest-completed non-success: **16**; in-flight: **19**; no runs: **3**; API errors: **0**

## Latest completed run is not success

| workflow | path | state | run | conclusion | created | branch | failed jobs / steps |
|---|---|---|---:|---|---|---|---|
| [torontoevent.net] Deploy Rise of the Claw | .github/workflows/torontoevent-deploy-riseoftheclaw.yml | active | 46646360962 | cancelled | 2026-12-01T12:27:45Z | main | deploy [cancelled] steps=Install Python dependencies |
| ALPHA ENGINE - ETF Emitter | .github/workflows/alpha-engine-etf.yml | active | 46593586481 | cancelled | 2026-12-01T06:50:34Z | main | emit-etf-picks [cancelled] steps=Commit ETF picks |
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | .github/workflows/alpha-engine-fast.yml | active | 46638908395 | failure | 2026-12-01T11:41:43Z | main | alpha-fast [failure] steps=Commit fast variant data |
| audit3 ledger | .github/workflows/audit3-ledger.yml | active | 46593573447 | cancelled | 2026-12-01T06:50:29Z | main | ledger [cancelled] steps=Commit ledger (data only, [skip ci]) |
| CI Tests | .github/workflows/ci-tests.yml | active | None | NO_COMPLETED_RUN | None | None | - |
| Clear Channel Command | .github/workflows/clear-channel-command.yml | active | 45875893722 | failure | 2026-11-26T18:26:08Z | main | clear-channel [failure] steps=Clear Channel |
| DB Freshness Guardian | .github/workflows/db-freshness-guardian.yml | active | 46643164510 | failure | 2026-12-01T12:08:17Z | main | DB Freshness Check [failure] steps=Freshness verdict (RED fails, absent DB secrets do not) |
| DB Secret Scan | .github/workflows/db-secret-scan.yml | disabled_manually | 27000447160 | failure | 2026-06-05T06:57:28Z | fix/md-action-items-2026-06-05 | Block hardcoded DB passwords [failure] steps=Scan for hardcoded stocks password |
| DB Sync: findtorontoevents.ca  torontoevent.net | .github/workflows/db-sync-to-mirror.yml | active | 46596667900 | failure | 2026-12-01T07:13:53Z | main | Sync databases to torontoevent.net [failure] steps=Import databases into torontoevent.net |
| Discord Bot  Persistent | .github/workflows/discord-bot.yml | active | 46591285976 | cancelled | 2026-12-01T06:32:47Z | main | - |
| Mermaid Test Deploy | .github/workflows/mermaid-test-deploy.yml | disabled_manually | 43626365232 | failure | 2026-11-14T18:23:49Z | wiring | deploy [failure] steps=Deploy to GH Pages |
| Ops - laptop SSH setup | .github/workflows/ops-laptop-ssh-setup.yml | active | 45780533385 | failure | 2026-11-26T08:07:33Z | ops/laptop-ssh | elevate-and-install [failure] steps=Attempt 1 - schtasks highest run level, no password |
| Ops - laptop sshd in WSL + reverse tunnel | .github/workflows/ops-laptop-ssh-tunnel.yml | active | 45781436167 | failure | 2026-11-26T08:14:06Z | ops/laptop-ssh | tunnel [failure] steps=Verify |
| Refresh Movies Databases (50webs + GoDaddy) | .github/workflows/fetch-movies-v3.yml | active | 46598167388 | failure | 2026-12-01T07:25:03Z | main | refresh [failure] steps=Refresh and verify both database hosts |
| Sign-Coherence Gate | .github/workflows/sign-coherence-gate.yml | active | 46578166289 | failure | 2026-12-01T04:46:36Z | main | scan [failure] steps=Gate decision |
| Won PNL Contradiction Backfill | .github/workflows/won-pnl-contradiction-backfill.yml | active | 45767067594 | failure | 2026-11-26T06:16:33Z | verify/self-hosted-routing | backfill [failure] steps=Run Won PNL Contradiction Backfill |

## In-flight / pending latest run

- 2hour-challenge (.github/workflows/2hour_challenge.yml): run 46646282232 in_progress  2026-12-01T12:27:16Z main
- [torontoevent.net] Deploy Rise of the Claw (.github/workflows/torontoevent-deploy-riseoftheclaw.yml): run 46646466278 in_progress  2026-12-01T12:28:24Z main
- ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds (.github/workflows/alpha-engine-fast.yml): run 46646235518 pending  2026-12-01T12:27:00Z main
- ALPHA ENGINE Gainer Capture (15min) (.github/workflows/alpha-gainer-capture.yml): run 46646731663 in_progress  2026-12-01T12:30:03Z main
- CI Tests (.github/workflows/ci-tests.yml): run 46646466425 pending  2026-12-01T12:28:24Z main
- Claude Gainer Short-Term Predictor (.github/workflows/claude-gainer-short-term.yml): run 46646763901 in_progress  2026-12-01T12:30:13Z main
- Continuous Improvement Monitor (.github/workflows/continuous-improvement-monitor.yml): run 46646719190 in_progress  2026-12-01T12:29:58Z main
- crypto intraday sim (.github/workflows/crypto-intraday-sim.yml): run 46646685465 in_progress  2026-12-01T12:29:46Z main
- Crypto Signal Engine (.github/workflows/signal-engine.yml): run 46646602031 in_progress  2026-12-01T12:29:15Z main
- Data Pipeline Reliability Test (.github/workflows/data-pipeline-test.yml): run 46646310588 in_progress  2026-12-01T12:27:26Z main
- DB Freshness Guardian (.github/workflows/db-freshness-guardian.yml): run 46646806153 in_progress  2026-12-01T12:30:27Z main
- Discord Bot  Persistent (.github/workflows/discord-bot.yml): run 46646266033 pending  2026-12-01T12:27:11Z main
- DNA Genome Daily Pipeline (.github/workflows/genome-daily-pipeline.yml): run 46646171466 in_progress  2026-12-01T12:26:36Z main
- Live Trading Bot - Canada Edition (.github/workflows/live_trading_canada.yml): run 46646818861 in_progress  2026-12-01T12:30:31Z main
- ML Feedback Retrain  Learn from Closed Trades (.github/workflows/ml-feedback-retrain.yml): run 46646823670 queued  2026-12-01T12:30:33Z main
- MOMENTUM CATCHER - Real-time Pump Detector (.github/workflows/momentum-catcher.yml): run 46646783330 in_progress  2026-12-01T12:30:19Z main
- Penny Stock Daily Picks (.github/workflows/penny-stock-picks.yml): run 46646649350 in_progress  2026-12-01T12:29:32Z main
- TV Paper TP/SL Watchdog (.github/workflows/tv-paper-tpsl-watchdog.yml): run 46646839918 in_progress  2026-12-01T12:30:38Z main
- Unified Audit Dashboard (.github/workflows/audit-dashboard.yml): run 46646757730 in_progress  2026-12-01T12:30:11Z main

## Workflows with no runs

- Dynamic Runner Template (.github/workflows/_dynamic-runner-template.yml) state=active
- GHA scan job (reusable) (.github/workflows/gha-scan-job.yml) state=active
- Resolver Step 7 — active_picks_sync APPLY (.github/workflows/resolver-step7-apply.yml) state=active
