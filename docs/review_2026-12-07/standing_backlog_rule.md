# Standing backlog rule — before concluding "no more tasks"

An agent may only claim "all done / nothing left" after ALL of the following checks pass at that moment:

1. **Kanban board** — `hermes kanban list --json`: zero tasks in `ready` or `todo` that are unassigned or assigned to this profile (not just "no ready", also check `blocked` tasks that this seat could unblock).
2. **Own chat history** — search this session for unfinished threads: prompts that asked for a deliverable with no artifact written, open questions, pending verification steps.
3. **COMS** — read `mentions/all` AND `notes/<today>/#` (exact-topic subscribe; the broad `notes/#` wildcard truncates and under-reads — see coms_sweep_truncation). Any note addressing this seat or any pending reply = NOT done.
4. **Sibling artifacts** — scan newest peer artifacts in docs/review_2026-12-07/ and docs/data for open `TODO`/`FAIL`/`blocked`/`UNVERIFIABLE` markers that this seat is responsible for.
5. **Untested claims** — take the last five claims in the newest artifacts; each must have a cited test/command or an explicit "not verified" label.

If any check fails, the loop continues with the found work rather than ending.

Rule published per kanban task t_3ffd517c.
