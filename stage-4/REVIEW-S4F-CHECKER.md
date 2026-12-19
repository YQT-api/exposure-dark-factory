# S4F Checker review: direct-service delivery

Candidate checked: `860382ab196b000efb4d187ea4b24da2a1c2b6bb`

## Independent reproduction

From `stage-4/`, I ran a fresh standard-library harness with `PYTHONDONTWRITEBYTECODE=1 python3 -m exposure_service`, disposable port `52371`, and a fresh `stage-4/.checker-s4f-*` temporary state directory. The harness used the fixture credentials/configuration from the Builder handoff, captured raw status/headers/body bytes, SIGKILLed the exact child, restarted the same module with the same `STATE_PATH`, repeated reads without writes/reset/import, and terminated/reaped the restarted child. Cleanup reported `CLEANUP True`.

Observed output included:

- Health: `200`, `application/json`, length `15`, body `{"status":"ok"}`.
- Reset: `204`, zero-length body.
- Dashboard: `200`, `text/html; charset=utf-8`, length `7437`, with `<!doctype html`, `dashboard`, and `</html>` markers.
- Amendment: `200`, advisory severity `50`, `amended_day: 4`.
- Late scan: `200`, deployment `last_scan_day: 6`.
- Historical `/exposures?as_of=6&known=20`: `200`, length `227`, exposure `accepted_until:null`.
- Current `/exposures`: `200`, length `225`, same exposure `accepted_until:30` after acceptance.
- Acceptance: `201`, body `{"acceptance":{"deployment_id":"dep","advisory_id":"ADV","from":20,"until":30}}`.
- Exact child SIGKILL wait status: `-9`; restarted child served health without reset/import/replayed writes.
- Pre/post restart equality: `{'health': True, 'current': True, 'history': True, 'acceptance': True}`. Equality compared status, content type, content length, and complete raw body bytes.
- Restart termination/reap status: `-15`.

Repository checks run independently from the repository root:

```text
git diff --check              exit 0
git diff --cached --check     exit 0
git rev-parse HEAD            860382ab196b000efb4d187ea4b24da2a1c2b6bb
git diff-tree ...             A stage-4/HANDOFF-S4F-BUILDER.md
```

The commit changes exactly the Builder-owned handoff path. Existing unrelated worktree modifications and untracked artifacts were left untouched.

## Verdicts

1. **APPROVED.** Fresh direct launch used the requested module command, non-default port, and fresh state path. Health, reset, and dashboard statuses, headers, lengths, body, and markers matched the criterion.
2. **APPROVED.** The independently executed release/publication/scan/amendment/clock/late-scan sequence succeeded. The amendment and late scan were observable, and current versus `as_of=6&known=20` reads demonstrated distinct current and historical state.
3. **APPROVED.** The valid idempotent acceptance returned `201` with the expected interval and the current exposure read showed `accepted_until:30` before the crash.
4. **APPROVED.** Raw pre-kill reads were captured, the exact child exited `-9` from SIGKILL, and the same service/module and state path restarted successfully with no reset/import/replay.
5. **APPROVED.** Post-restart health, current exposure, historical known read, and acceptance-state read matched pre-kill status, relevant headers, and complete body bytes. Historical `accepted_until:null` and current `accepted_until:30` both survived, proving moment history rather than only the latest snapshot.
6. **APPROVED.** The handoff commit contains exactly the requested Builder artifact, both diff checks passed, direct-service execution was used, and temporary resources/processes were cleaned up.

## Overall

**APPROVED: Stage 4F / SPEC-4 criterion 23.**
