# S1F-fix builder handoff

Status: submitted for independent Checker verification; Stage 1 remains blocked pending approval.

Read the existing Checker review and all of SPEC.md before editing. The Checker review is included unchanged in this commit, preserving its blocked findings.

## Changes

Only service file changed: `stage-1/exposure_service/http.py`.

- Move scan release-existence checks into the durable mutation action, after complete body validation, replay, and stale-time checks. Unknown-release refusals now use the existing atomic persistence/byte-response mechanism rather than escaping it.
- Require criticality or windows in a deployment change before replay lookup (SPEC 21 and 11).
- Reject multiple Idempotency-Key headers instead of silently accepting the first. Validate the specified 1–200 character length without the former undocumented restricted alphabet (SPEC 28).
- Move token-selector team existence checking into the mutation action: this is required state, not a path id or body shape check, and must follow replay/stale-time; its refusal now also uses durable persistence.

No tests changed or weakened. No test-change justification needed. No root app/ or tests/ files changed.

## Commands and actual results

Focused command, run before and after the edit:

```sh
cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD python3 -m unittest tests.test_s1b_mutations.MutationTests.test_replay_bytes_refusals_reuse_and_immutable_responses tests.test_s1b_mutations.MutationKillTests.test_acknowledged_mutations_and_retries_survive_sigkill tests.test_s1c_exposures.ExposureTests.test_atomic_lifecycle_and_change_failure_and_replay tests.test_s1c_exposures.ExposureTests.test_changes_validation_precedence_and_preserved_scan_deadlines tests.test_s1d_planning.PlanHTTPTests.test_validation_authorization_and_replay_precedence -v
```

Before: exit 1, `Ran 5 tests in 2.897s`, `FAILED (failures=5)`. Reproduced unknown-release replay returning 200 instead of 409 (two tests), two persisted keys instead of three after SIGKILL, malformed change returning 409 instead of 422, and duplicate key headers returning 201 instead of 422.

After: exit 0, all five named tests printed `ok`; `Ran 5 tests in 3.194s`, `OK`.

Required integrated command:

```sh
cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD python3 -m unittest discover
```

Actual output (exit 0):

```text
........................................
----------------------------------------------------------------------
Ran 40 tests in 22.007s

OK
```

`git diff --check` exited 0 with no output after the service changes. Diff inspection showed only the service changes above; initial status showed the existing Checker review untracked. Review and this handoff are included along with the fix in one substage commit. The commit id is reported in the room handoff.

## Acceptance evidence

1. All five named regression tests: focused result above, including the hard-kill refusal/retry persistence test.
2. Full discovery: 40 tests, exit 0, above.
3. Whitespace check: no errors; single substage commit includes the service fix and both reviews.
4. Independent verification requested from Checker; these command results are builder evidence, not an approval verdict.
