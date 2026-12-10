# The gate stamp is now commit-safe — one verdict, one commit

Task: the CLEAN/BLOCKED restamp race that failed `check_gate_phrases`. Written 2026-12-08.

## What was actually failing (not eleven broken pages)

`docs/gate_stamp.json` is committed, and `pages.yml` stamps the **served** verdict banner and every
`data-gate-verdict` / `data-gate-status` span from it. `gates.yml` then compares the pages against
that stamp (`tools/check_gate_phrases.py`). Nothing checked that the stamp describes the commit it
travels in.

So on 2026-12-08, when one commit moved `docs/action_status.json` and nine pages to `CLEAN` without
carrying the restamped `docs/gate_stamp.json` (run 47996664676, `a85f218`, 05:44Z), the phrase gate
failed on **eleven claims that were each individually correct**. The stamp was describing a different
commit. A restamp race reads as nine broken pages, and it cost a run to diagnose.

## The two-sided fix

**1. The gate: `tools/commit_gate_stamp.py --check`** (new step in `gates.yml`, placed *before* the
phrase gate). It renders the stamp **from this commit's own artifacts** and refuses a committed stamp
that is not that render. The render happens in a detached worktree of `HEAD` on purpose: `gates.yml`
runs `verify_action_plan.py` at step 1, which rewrites `docs/action_status.json` in the working copy,
so a render in place would judge CI's own regeneration instead of the artifacts being committed.

Only the decision fields are compared — `status`, `summary`, `blocking`, `conditions`, `reasons`,
`price_identity`, `policy`, the declared revisions and the head-derived status timestamp. The three
fields that make two identical verdicts compare unequal are excluded, each for a measured reason:

| field | why it cannot be compared |
|---|---|
| `thresholds_sha256` | raw-byte hash of a file a CRLF checkout rewrites (`gate_render` compares on the LF-normalised hash for the same reason) |
| `status_sha256` | hash of the working copy that `verify_action_plan.py` regenerates at step 1 |
| `generated_at` | build time, not a claim |

On failure it names the field that moved and prints the one command that fixes it. That is the point:
one actionable cause instead of eleven page claims.

**2. The fixer: `tools/commit_gate_stamp.py --write`** — the restamp can no longer land half-way.
It renders the stamp, rewrites the deploy-stamped spans (`tools/stamp_banner.py`), then runs
`tools/check_gate_phrases.py`. If any page still quotes a verdict the artifacts refute, **everything
is rolled back and nothing is staged** — a hand-typed claim is the author's to fix, not a number to
overwrite. On success the stamp and every page it changed are `git add`-ed together, so one commit
carries the verdict and the pages that quote it.

**3. The deploy cannot publish a stale verdict any more.** `pages.yml` now runs
`gate_render.py --stamp` on the tree being deployed, before the banner is stamped. Exit 1 (BLOCKED)
still publishes, because a blocked gate must be visible rather than silent; exit 2 (cannot evaluate)
stops the deploy. So even a commit that slipped past review cannot put a `CLEAN` banner on a page
whose artifact is blocked.

## Verification (this checkout, `9c490e6`)

```
python tools/commit_gate_stamp.py --check
  gate stamp: current - it is the render of this commit's artifacts (CLEAN, 14 pass / 1 fail, blocking none)
python tools/check_gate_phrases.py
  gate phrases: 9 claim(s) checked across 388 shipped files | gate_stamp CLEAN (14 pass / 1 fail, blocking none)
python tests/test_gate_phrases.py        7/7
python tests/test_commit_gate_stamp.py   6/6
```

`tests/test_commit_gate_stamp.py` builds a throwaway **git** repo (a plain directory fixture would not
exercise the worktree path) with the real tools and a minimal `docs/` set, and pins both directions:

| case | required |
|---|---|
| a commit with no stamp | exit 1, says the commit carries none, names `--write` |
| a restamp committed with its artifacts | exit 0, "current" |
| a P0 that flipped without a restamp (the real race) | exit 1, names `status`, `committed CLEAN \| renders BLOCKED`, quotes the reason |
| `--write` while a page still says `CLEAN` | exit 1, stamp **restored byte-for-byte**, nothing staged, no `gate_stamp.json` in the index |
| `--write` once the prose agrees | exit 0, stamp `BLOCKED`, stamp **and** page staged in the same index |
| `--check` on a clean tree | the stamp is not rewritten and `git status` stays empty |

## What this does not do

* It does not auto-commit a restamp. A bot that restamps on push would make the *next* run green
  while the failing commit still shipped a claim it could not support; the commit is where the
  property belongs, and `--write` makes holding it one command.
* It does not relax the phrase gate. `check_gate_phrases.py` is untouched: the same claims in the
  same files are still compared to the served stamp. The new step only makes the *cause* of a
  mismatch reachable in one line instead of eleven.
