# 2026-12-10 - the H1 hygiene check read a filename as a secret reference

## What was broken

`tools/check_workflow_hygiene.py` H1 scanned every workflow line with

```python
re.finditer(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", line)
```

No leading boundary. The new `literal-secret-ratchet.yml` in the target repo runs `tools/check_literal_secrets.py`, and the
tail of that path is `_secrets.py` - which the pattern reads as a reference to a secret named **`py`**. Four fabricated
findings, all reported as NEW, which is what turned the gate red:

```
H1_undefined_secret        137 findings  <-- 4 NEW
    NEW {"workflow": "literal-secret-ratchet.yml", "secret": "py", "line": "- 'tools/check_literal_secrets.py'"}
    NEW {"workflow": "literal-secret-ratchet.yml", "secret": "py", "line": "run: python3 tools/check_literal_secrets.py --self-test"}
    NEW {"workflow": "literal-secret-ratchet.yml", "secret": "py", "line": "run: python3 tools/check_literal_secrets.py"}
gate: 6 new, 141 allowlisted, 7 stale -> FAIL
```

This is the same class of defect the file already documents at line 203, where an empty secret list once turned one unverified
class into "774 fabricated findings and 634 new ones". A gate that invents findings is worse than one that misses them,
because the allowlist gets poisoned.

## What changed

A negative lookbehind, so `secrets.` must not be glued to a preceding identifier character:

```python
re.finditer(r"(?<![A-Za-z0-9_])secrets\.([A-Za-z_][A-Za-z0-9_]*)", line)
```

## How it was verified

Pattern behaviour, before and after, on the four shapes that matter:

| line | old capture | new capture |
|---|---|---|
| `- 'tools/check_literal_secrets.py'` | `py` (fabricated) | none |
| `run: python3 tools/check_literal_secrets.py --self-test` | `py` (fabricated) | none |
| `key: ${{ secrets.SM_ADMIN_KEY }}` | `SM_ADMIN_KEY` | `SM_ADMIN_KEY` |
| `${{ secrets.MEME_SCAN_KEY \|\| secrets.LIVE_MONITOR_KEY }}` | both | both |

Live run against `eltonaguiar/findtorontoevents_antigravity.ca`:

| | before | after |
|---|---|---|
| H1 findings | 137 | 134 |
| H1 NEW | 4 | 1 |
| gate | 6 new -> FAIL | 1 new -> FAIL |

## Not done

The gate is still red, on one genuine finding it should be red for: `probe-live-monitor-key.yml` references `MEME_SCAN_KEY`,
which is not a repo secret (the repo is at the 100-secret cap). That workflow is a temporary diagnostic that was supposed to be
deleted in the same PR that added it and was not; it is being removed separately in the target repo rather than allowlisted
here.
