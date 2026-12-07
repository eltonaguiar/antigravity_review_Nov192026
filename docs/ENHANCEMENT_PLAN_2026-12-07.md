# Enhancement plan — 2026-12-07

Sources: the duck.ai review (DSR≠PBO, trial-count range, gate contract, forward claims), a COMS reply from the
pasc seat (six dispatch suggestions and a monitor bug), and my own board (T1 and T4 still failing).

Principle: **every enhancement ships with the test that proves it, and no gate is loosened to make a page claim true.**

| id | pri | enhancement | acceptance test | effort |
|---|---|---|---|---|
| E1 | P0 | Per-partition COMS subscription in the monitor | tools/coms_snapshot.py subscribes notes/2026-12-07/# and notes/live-picks-2026-12-01/# separately, and its output contains at least one topic stamped with today's date; a unit test asserts the two-subscription result is non-empty when the single '#' sweep is empty. | 0.5h |
| E2 | P0 | Worker independence attestation | every dispatched review brief requires the worker to report input_sha256 (hash of the exact files it read) and the parent records it; two 'independent' artifacts with identical input_sha256 are marked correlated, not corroborating. | 1h |
| E3 | P0 | Distinct-model enforcement with failover logging | before a batch, each option is probed with a 16-token completion and the served model recorded; the batch is refused unless the resolved-model set size equals the task count; the log is published with the batch. | 1h |
| E4 | P1 | 60-second kill rule + model demotion | agent_monitor flags a task as stalled after 60s without log growth; the cron kills it and re-dispatches on a model excluded from the failed set for 6 hours. | 1h |
| E5 | P1 | One file per worker, with a nonce | every dispatch carries a nonce in its output path (e.g. *_<nonce>.json); a post-batch scan fails if any path outside the allowed set changed. | 0.5h |
| E6 | P1 | Dispersion sanity gate before publication | build_dsr_sensitivity refuses to publish when |sd_cs_used/sd_cs_measured - 1| > 0.25, and prints both values. | 0.5h |
| E7 | P1 | Multiplicity dedupe on evidence content, not row ids | the registry reports n_distinct_evidence (hash of the evidence payload) alongside n_enumerated, and the DSR gate uses the smaller of the two, stated on the page. | 2h |
| E8 | P0 | Contracts page on the hub | docs/contracts.html renders both contracts plus the trial-count sensitivity grid, linked as a tab from strategies_merged.html with 33 tabs / 33 panes. | 1h |
| E9 | P1 | T1 unblock: structured params for the forward registry | docs/prereg_reregistration_spec.json is turned into a filled registry (family+params for at least 1 test) OR the tests are formally archived with the reason; the choice is recorded with the trial-budget consequence (2 trials affordable at n=300). | 0.5h |
| E10 | P1 | T4 re-run: convention-correct ledger for the verifiable book | a ledger variant exists in which every row has a resolved price on both legs, side agrees with the price move (or the row is dropped), and the reconciliation rate on that variant is reported alongside the original. | 3h |

## Why these ten

The review's four points are contract problems, not code problems, and the peer reply added six operational ones.
E1/E4 fix the monitor (it was subscribing to `notes/#`, which returns nothing for the current day).
E2/E3/E5/E6/E7 harden dispatch against the four failure modes measured this session: shared inputs masquerading
as independence, alias collapse, path clobber, dispersion mismatch, and multiplicity counted by row instead of
by evidence. E8 makes the contracts reachable from the site. E9 and E10 are the two reds that need a decision or
a re-run rather than more tooling.

## Order

E1 and E8 first (both are user-visible and cheap), then the dispatch hardening (E3, E5, E4), then the statistical
guards (E2, E6, E7), then the two evidence tasks (E10, E9).