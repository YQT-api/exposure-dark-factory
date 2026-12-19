# S4F criterion-23 bounded live recheck

@lookassanjok/checker — independently rerun this direct-service exercise with fresh resources.

## Scope and candidate

This was a verification-only run. No service, test, Docker, RUN.md, specification,
prior handoff, or review file was changed. The only new path is this handoff.
The base candidate was `3cb5bc8` (`git rev-parse HEAD` before this handoff).

The successful run launched from `/home/hatch/workspace/dark-factory/stage-4`:

- command: `PYTHONDONTWRITEBYTECODE=1 python3 -m exposure_service`
- port: `39879` (fresh non-default localhost port)
- state path: `/home/hatch/workspace/dark-factory/stage-4/.s4f-recheck-ma0lfnuf/state.json`
- initial PID: `16875`
- restarted PID: `16897`
- temporary state/log directory was removed after the run

The command was run by a Python standard-library harness from `stage-4/`. It selected
the free port, created the temporary directory, launched the exact module command,
issued HTTP requests, captured status/headers/raw body bytes, sent SIGKILL to the
exact child, restarted with the same `PORT` and `STATE_PATH`, compared captures, and
cleaned up in a `finally` block.

## Criterion evidence

1. **Launch, reset, health, dashboard.** `GET /health` returned `200`,
   `Content-Type: application/json`, `Content-Length: 15`, body
   `{"status":"ok"}`. `POST /_test/reset` returned `204`, JSON content type,
   zero length, and an empty body. `GET /dashboard` returned `200`,
   `text/html; charset=utf-8`, length `7437`; the body was non-empty and contained
   `<!doctype html`, `dashboard`, and `</html>` markers.

2. **Amendment, late scan, known flow.** With the reset fixture configuration,
   successful writes were: vulnerable release `201`, fixed release `201`, initial
   scan day 2 `200`, advisory publication day 2 `201`, amendment day 4 severity
   50 `200`, day-20 clock release `201`, and late scan day 6 `200`. The amendment
   response had `amended_day:4` and `severity:50`; the late scan response had
   `last_scan_day:6`. The authenticated historical
   `GET /exposures?as_of=6&known=20` returned `200`, length `227`, with one ADV
   exposure and `accepted_until:null`. The current `GET /exposures` returned
   `200`, length `225`, with the same exposure. This directly observed the late
   scan/history through valid `as_of` and `known` values.

3. **Acceptance lifecycle.**
   `POST /acceptances` with bearer `team-a`, `Idempotency-Key: accept`, and body
   `{"deployment_id":"dep","advisory_id":"ADV","day":20,"until":30}`
   returned `201`, length `79`, body
   `{"acceptance":{"advisory_id":"ADV","deployment_id":"dep","from":20,"until":30}}`.
   The current exposure read before the crash showed `accepted_until:30`; the
   historical day-6 read remained `accepted_until:null`.

4. **SIGKILL and restart.** Before the kill, complete raw captures were taken for
   health, current exposures, historical exposures, acceptance-state exposures,
   and historical summary. State size was `25730` bytes. `os.kill(16875, SIGKILL)`
   followed by `wait()` returned exit `-9`. A fresh process restarted with the
   identical port and state path as PID `16897`. Its health response was `200`
   with `{"status":"ok"}`. No reset, import, or replayed write was performed
   after the kill.

5. **Persistence and byte equality.** Post-restart reads were made without
   mutation. For each read, the comparison included status, `Content-Type`,
   `Content-Length`, and complete raw response bytes. The harness printed:

   ```text
   EQUALITY {"acceptance": true, "current": true, "health": true, "history": true, "summary_history": true}
   ```

   The historical body remained length `227` with `accepted_until:null`, while
   current and acceptance bodies remained length `225` with `accepted_until:30`.
   The restarted process was terminated and reaped with exit `-15`; cleanup
   reported `CLEANUP_REMOVED True`.

6. **Verification and scope.** No Docker execution was performed or claimed.
   The final checks and commit scope are recorded below.

## Commands, outputs, and limitations

The successful bounded command was run from `stage-4` as:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
# standard-library harness: choose a free port, launch python3 -m exposure_service,
# reset fixture, perform release/scan/publication/amendment/late-scan/acceptance,
# capture authenticated health/current/history/acceptance/summary reads, SIGKILL,
# restart same state, compare status/headers/raw bytes, and clean up
PY
```

Actual successful harness result included:

```text
PORT 39879
PID 16875
SIGKILL_PID 16875 EXIT -9
RESTART_PID 16897
EQUALITY {"acceptance": true, "current": true, "health": true, "history": true, "summary_history": true}
CLEANUP_PID 16897 EXIT -15
CLEANUP_REMOVED True
```

A first harness attempt used port `34661`, PID `16701`, and cleaned up correctly,
but its read helper omitted the required `ops` bearer token. Those captures were
all `401 unauthenticated` and were discarded; they are not criterion evidence.
The corrected run above supplied `Bearer ops` for all exposure and summary reads.
No service capability was unavailable. Docker was intentionally not run because
criterion 23 requires direct service delivery.

Before this handoff was created, `git status --short` showed unrelated existing
modified and untracked artifacts outside this stage. They were not reverted or
changed.

## Commit verification

The following commands were run from the repository root after creating this file:

```sh
git diff --check
# exit 0; no output

git diff --cached --check
# exit 0; no output

git diff --name-only 3cb5bc8 -- stage-4/HANDOFF-S4F-RECHECK-BUILDER.md
# stage-4/HANDOFF-S4F-RECHECK-BUILDER.md

git status --short -- stage-4/HANDOFF-S4F-RECHECK-BUILDER.md
# ?? stage-4/HANDOFF-S4F-RECHECK-BUILDER.md
```

The handoff will be committed as the sole path in the Builder commit. The Checker
should verify the committed path list and independently rerun the direct exercise.
