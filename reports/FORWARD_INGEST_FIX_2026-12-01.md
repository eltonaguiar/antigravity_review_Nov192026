# Forward observations ingest failure — root cause and fix

Run `46600082983` was reported as a watchdog failure. The watchdog was the visible red step, not the cause.

## Actual chain

```
ingest step:
  python3 -m alpha_engine.forward_observations_ingest ... | tee /tmp/forward_ingest.json

  ERROR: ingestion unavailable (RuntimeError: forward read endpoint HTTP 412: denied by modsecurity)
  exit code was masked by tee (no pipefail)

watchdog:
  json.loads(open('/tmp/forward_ingest.json'))   # empty file
  JSONDecodeError: Expecting value: line 1 column 1
  exit 1
```

The 50webs modsecurity WAF returns HTTP 412 when the cohort response is too large. The endpoint has no server-side paging, and the workflow was requesting too many rows.

## Fix

PR #1252 (`fix/forward-ingest-waf-pipefail`):

- `set -euo pipefail` in the ingest step, so the Python failure fails the ingest step.
- `id: ingest`, and watchdog/summary/commit now require `steps.ingest.outcome == 'success'`.
- cohort read lowered from 200 to 50 rows to stay under the WAF response-size threshold.
- no routing, strategy, or verdict change.

## Verification required

1. CI checks on PR #1252.
2. Merge.
3. Dispatch `forward-observations-ingest` on `main`.
4. Confirm the **ingest** step is green and `/tmp/forward_ingest.json` is valid JSON.
5. Confirm the watchdog runs only after success and the ledger commit occurs.

Do not call this fixed on the watchdogs' red badge alone; the point is to make the hidden failure visible and to keep the request under the WAF limit.
