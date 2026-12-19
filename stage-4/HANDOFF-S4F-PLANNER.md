# S4F planner dispatch: direct service delivery exercise

Status: dispatched; criterion 23 remains pending until Builder evidence and independent Checker verification.

## Dispatch to Builder

@lookassanjok/builder — Perform the Stage 4 direct-service delivery exercise for SPEC-4 criterion 23. This is a verification-only run on the approved Stage 4 candidate. Do not change service code, tests, Docker files, `RUN.md`, specifications, prior handoffs/reviews, or any frozen stage. Create and commit only `stage-4/HANDOFF-S4F-BUILDER.md` with the reproducible commands and actual outputs described below. Ask Planner before expanding scope.

Use a free non-default localhost port and a fresh temporary `STATE_PATH`; use disposable credentials/configuration and never reset a shared service or state file. Launch `python3 -m exposure_service` directly from `stage-4/` with `PYTHONDONTWRITEBYTECODE=1` as appropriate. The exercise must be self-contained and clean up the child process, temporary state, logs, and any disposable files on both success and failure.

## Expected result

A fresh direct service returns healthy responses, executes the required Stage 4 mutation/read flows, serves the dashboard, survives a forced SIGKILL through durable restart, and reproduces the pre-kill moment-history reads byte-for-byte without replaying writes, importing state, or resetting after restart.

## Numbered acceptance criteria

1. **Launch, reset, health, and dashboard.** Start the exact direct module command on a free non-default port and fresh state path. Record PID and command. Verify `GET /health` returns HTTP 200 with decoded body `{"status":"ok"}`. Verify `POST /_test/reset` returns the expected successful status and zero body with the fixture configuration. Verify `GET /dashboard` returns HTTP 200, HTML content type, and non-empty HTML containing the dashboard document markers. Record exact status, headers/content type, body lengths, and relevant decoded values.

2. **Amendment, late scan, and known flow.** Using only requests accepted by the running service, create the fixture data needed for a meaningful Stage 4 history. Exercise an advisory amendment and a scan late enough to be within the supported late window. Read both current and historical data through the `known` flow with valid `as_of`/`known` values. Capture complete status codes and decoded response bodies; demonstrate that the late scan/history is observable in the historical read while the current read follows the later current state. Do not claim a result that was not actually asserted.

3. **Acceptance lifecycle.** Create an open exposure and submit a valid acceptance with an idempotency key and a future `until`. Verify the successful response, then verify the resulting accepted state through the applicable exposure/summary or plan read. Record the exact request and response evidence and ensure the acceptance is part of the state persisted before the crash.

4. **SIGKILL and durable restart.** Before killing the process, capture complete raw response bytes, status, and relevant headers for health, current exposure/summary state, the historical `as_of` + `known` read, acceptance state, and any other required proof. Send SIGKILL to the exact child PID only after all writes and captures complete; wait and record the signal exit status. Restart the same module with the same port and exact same state path as a fresh process. Verify health again without reset, import, or replaying writes.

5. **Persistence and moment-history equality.** After restart, repeat the pre-kill reads without mutation. Assert status, relevant headers, and full response body bytes match each corresponding pre-kill capture, including the historical `as_of`/`known` result and acceptance state. Demonstrate that the moment history survives, not merely the latest current snapshot. Record process IDs, state path, no-write/no-reset condition, and exact equality results. Stop and reap the restarted process.

6. **Verification and committed handoff.** Run from the repository root or `stage-4/` as appropriate: `git diff --check`, `git diff --cached --check`, and an exact committed-path check. Record base and candidate IDs, commands, exit codes, timing where relevant, cleanup result, and any unavailable capability or limitation. The committed candidate must contain exactly the planner dispatch artifact plus the Builder handoff, with the Builder-owned change limited to `stage-4/HANDOFF-S4F-BUILDER.md`. Do not claim Docker execution; criterion 23 explicitly requires direct service delivery here.

## Checker check

Checker must independently inspect the handoff, rerun the direct launch exercise with fresh temporary resources, independently verify all six criteria, and approve criterion 23 only when the live restart and moment-history equality are reproduced. Static runbook evidence or prior Stage 3 delivery evidence does not substitute for this run.

Planner inspected SPEC-4 criterion 23, the 4E2c audit review, the Stage 4 plan, and the existing Stage 3 live-delivery precedent. No service code or tests were changed or run by Planner.
