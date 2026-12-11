# 2026-12-11 - H1 counted comments as secret references

## What was wrong

`tools/check_workflow_hygiene.py` scanned every line of every workflow for `secrets.NAME`, including lines that are
**comments**. Two of the entries on its own allowlist existed only because of that:

```
NEW {"workflow": "literal-secret-ratchet.yml", "secret": "py", ...}            <- fixed 2026-12-10 (lookbehind)
     # secrets.ALPHA_VANTAGE_KEY does not exist; the repo secret is ...        <- a comment explaining the fix
     # GITLEAKS_LICENSE: ${{ secrets.GITLEAKS_LICENSE }}  # uncomment for Pro  <- a commented-out line
     #     - GitHub Actions ${{ secrets.X }} template expressions              <- documentation of the pattern
```

The `ALPHA_VANTAGE_KEY` one is the clearest: the comment that documents the repaired lookup *is itself counted as the
defect*. That inflates the undefined-name census and keeps dead allowlist entries alive, which is how an allowlist rots.

## What changed

One guard before the scan: a line whose first non-space character is `#` is documentation, not a reference.

```python
if line.lstrip().startswith("#"):
    continue
```

## Measured effect

Run against `eltonaguiar/findtorontoevents_antigravity.ca`:

| | before | after |
|---|---|---|
| H1 findings | 134 | **117** |
| H1 allowlist entries | 84 | **77** |
| stale allowlist entries | 7 | **0** |
| `--strict-baseline` gate | `7 stale -> FAIL` | `0 new, 125 allowlisted, 0 stale -> PASS` |

The 7 entries that became stale are all explained: `ALPHA_VANTAGE_KEY`, `GITLEAKS_LICENSE` and `X` were comment-only, and
`ALPHAVANTAGE_API_KEY`, `CEREBRAS_API`, `DEEPSEEK_API`, `INCEPTION_AI_KEY` were repaired in the target repo (PRs #2115 /
#2119), so nothing references them any more. They are deleted here, because the baseline's contract is that it can only
shrink.

## An independent census, for the record

Counting only `secrets.NAME` inside `${{ }}` across the target repo's 423 workflow files, on 2026-12-11:

| class | sites | names |
|---|---|---|
| comment-only | 5 | 4 |
| live, but with a `\|\|` fallback | 71 | 12 |
| **live, no fallback** | **120** | **78** |

So the real backlog is 78 names at 120 sites, not the 84 that included comments. Most are optional vendor keys whose scripts
already treat an empty value as "feature disabled" - the issue for that is #2116, and the decision framework is the owner's,
not this tool's.

## Not done
Whether each of the 78 should become an alias, an environment secret, a `vars` entry, or be deleted from the workflow is a
per-name decision. This change only stops the tool from inventing rows.
