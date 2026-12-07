## Verified on v0.16.67: the key-wide bench is gone — numbers from the same box

Thanks for the fix and for naming #2334 / #2309; that made it easy to check rather than trust. We upgraded, cleared Router pressure once, and re-measured the same way the original report was measured. Posting the numbers so this can close on evidence.

**Build actually running:** desktop **0.16.67**, read from `app.asar` (sha256 `d44ceb99…`), not from the About box. This box had been on **0.16.55**, which is exactly why our earlier bursts were key-wide — your version guess was right.

**Before / after, same machine, same route set**

| measure | 0.16.55 | 0.16.67 |
|---|---|---|
| cooldown rows at rest | 1,820 total / 1,556 active | **0** after Clear all, 0 after the test |
| enabled models a key-wide bench could touch on `custom` | 4,467 | 4,467 |
| 10 calls, 5 s stagger (10 routes) | 300–400 rows per key | **17 new rows across 9 keys, max 2 per key**, 9/10 ok in 54 s |

The two-model keys are not fan-out: two different failing models landed on the same key in the same window, and each wrote one row. Before, one failure wrote a row per enabled model on the key. That is the defect gone, measured at 4,467 candidates versus 17 rows written.

**What changed in the code, for the changelog wording.** `benchKeyAcrossPlatform()` is still platform-wide in scope — it still selects every enabled model on the platform — but it is now only reached for account-level gates: account-suspended, the APINex daily check-in, and HuggingFace's shared credit. Ordinary per-model 402/403 reaches `setCooldown()` only. So your description is right at the behaviour level; the only thing I would add is that the function name and the log line still say "benched it on N model(s)", and N is the most useful single signal of blast radius a user can get. Exposing that N as a counter under Router pressure (or just in `/v1/providers`) would make the next report of this shape self-diagnosing.

**One thing that is not this bug: `fr-step` still fails, and it fails the same way.** `stepfun/step-3.7-flash` returns **502 "All 6 routed attempt(s) failed with upstream provider error"**. Not a cooldown, not a bench, not routing — the upstream attempts themselves are rejected, and it is the only one of our 13 routes that cannot be scored on 0.16.67. If that model is known to be out of credits / forbidden upstream, no action needed; if it should work, that is a separate provider-side issue and we can file it separately with the attempt detail.

**A correction I owe this thread.** The earlier note about the `/` in `fr-kimi` / `fr-step` was measured against the **stale 0.16.55 catalog**. After the upgrade's catalog sync both spellings resolve: `stepfun/step-3.7-flash` 6 rows, `step-3.7-flash` 1, `kimi-k2.6` 8, `moonshotai/kimi-k2.6` 8. So "the slashless id is disabled" no longer holds on this build, and I am withdrawing that line. We keep the slash form because it is the one with the bound keys, not because the other is missing.

**Two small suggestions before closing**

1. The UI tooltip for *Longest automatic cooldown* could say outright that the ceiling bounds **duration, not breadth**. That was the single most expensive misreading on our side: we assumed a 10-minute cap would also stop the row explosion, and it does not — only not over-subscribing a key does. Now that breadth is per-model the point is mostly historical, but it is cheap to state.
2. For "All N routed attempts failed", returning the per-attempt reasons (even truncated) in the 502 body would have saved us a round of DB archaeology. Today the caller sees one line and has to open `request_attempts` to learn that all six were provider-side.

On our side this is resolved: the 24-hour key-wide bench, the persistence across waves, and the resulting "whole fleet looks dead while the keys are fine" are all gone. Happy for you to close it.
