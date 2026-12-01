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

## Verification — failed, so the fix is incomplete

Run `46606799243` on merged `main` (`dac4d99`) failed at the **ingest** step, now visibly:

```
ERROR: ingestion unavailable
RuntimeError: forward read endpoint HTTP 412: denied by modsecurity
```

`pipefail` worked: the failure is no longer hidden behind the watchdog. But the 50-row request is still denied, so response size is not the only trigger. This PR fixed the masking, **not** the WAF rejection.

Next: inspect `scripts/db_read_runner.php` and `tools/db_http_reader.py`, determine whether the `cohort` operation is blocked by modsecurity regardless of limit, and add a supported paging/alternate read path. Do not claim the ingest fixed until a dispatched run completes with the ingest step green.

