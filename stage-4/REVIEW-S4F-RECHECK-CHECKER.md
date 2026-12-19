# S4F criterion-23 recheck: Checker review

Candidate checked: `4a4e19a4899fbcff1cb536164f164e4544500282`

## Independent reproduction

From `stage-4/`, I ran a fresh standard-library harness with
`PYTHONDONTWRITEBYTECODE=1 python3 -m exposure_service`, a fresh free localhost
port (`46887`), and a disposable state directory. The harness used the documented
fixture, authenticated all exposure and summary reads with `Bearer ops`, captured
status, headers, and complete raw bodies, SIGKILLed the exact child, restarted
with the same `PORT` and `STATE_PATH`, repeated reads without mutation, and
cleaned up the process and directory.

Observed output:

```text
PORT 46887 SIGKILL_EXIT -9 RESTART_PID 17765 EQUALITY {"acceptance": true, "current": true, "health": true, "history": true, "summary_history": true}
CLEANUP_EXIT -15
CLEANUP_REMOVED True
```

The reproduced flow returned health `200` with `application/json`, length `15`,
and body `{"status":"ok"}`; reset `204` with an empty body; and dashboard `200`
with HTML containing `<!doctype html`, `dashboard`, and `</html>`. Release,
publication, day-2 scan, day-4 severity amendment, day-20 clock release, and
day-6 late scan all succeeded. The amendment contained severity `50` and
`amended_day:4`; the late scan returned `last_scan_day:6`.

`GET /exposures?as_of=6&known=20` returned the historical exposure with
`accepted_until:null` and 227 raw bytes. After the valid team acceptance
(`day:20`, `until:30`), the current exposure returned `accepted_until:30` and
225 raw bytes. Pre-kill captures covered health, current exposure, historical
exposure, acceptance-state exposure, and historical summary. Every post-restart
capture matched its pre-kill status, relevant headers, and complete body bytes.

Repository checks run after the harness were successful:

```text
git diff --check                 exit 0
git diff --cached --check        exit 0
commit path check                passed: only stage-4/HANDOFF-S4F-RECHECK-BUILDER.md
```

The worktree still contains unrelated pre-existing modifications and artifacts
outside this checker note and the Builder handoff; none were changed.

## Verdicts

1. **APPROVED.** Direct launch on a fresh non-default port and state path succeeded. Health, reset, and dashboard matched the required status, headers/body, and HTML markers.
2. **APPROVED.** The release/publication/scan/amendment/clock/late-scan sequence succeeded. Authenticated `as_of`/`known` and current reads observed the late scan and distinct historical/current acceptance state.
3. **APPROVED.** The acceptance returned `201` with the expected interval, and current exposure state showed `accepted_until:30` before the crash.
4. **APPROVED.** Complete raw reads were captured before SIGKILL; the exact child exited `-9`; the same module restarted with the same state path and served health without reset, import, or replayed writes.
5. **APPROVED.** Five post-restart reads were byte-for-byte equal to their pre-kill captures, including headers and status. Historical `accepted_until:null` and current `accepted_until:30` both persisted.
6. **APPROVED.** Direct-service execution, whitespace checks, exact committed handoff scope, and process/resource cleanup were independently verified. No Docker capability was claimed or required for this bounded direct-service criterion.

## Overall

**APPROVED: Stage 4F / SPEC-4 criterion 23.**
