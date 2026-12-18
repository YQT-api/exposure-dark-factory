# S1F-fix independent review — 8b2fe12

**APPROVED** for the S1B–S1D regression checkpoint. Supersedes the block at a0145e6 for these findings only, not final Stage 1 acceptance.

I read the commit diff, both submitted notes, HTTP and mutation handling, and regression assertions. `git status --short` was empty before and after testing. `git diff --check` and `git diff --check HEAD^ HEAD` passed. The single commit adds the handoff and preserves the prior Checker report; only http.py changed in implementation. No test changes.

Independent commands from stage-1:

```sh
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD"
python3 -m unittest tests.test_s1b_mutations.MutationTests.test_replay_bytes_refusals_reuse_and_immutable_responses tests.test_s1b_mutations.MutationKillTests.test_acknowledged_mutations_and_retries_survive_sigkill tests.test_s1c_exposures.ExposureTests.test_atomic_lifecycle_and_change_failure_and_replay tests.test_s1c_exposures.ExposureTests.test_changes_validation_precedence_and_preserved_scan_deadlines tests.test_s1d_planning.PlanHTTPTests.test_validation_authorization_and_replay_precedence -v
python3 -m unittest discover
```

Focused: 5 passed in 2.977s, exit 0. Verdicts against the previous findings:

1. **PASS — S1B:** unknown_release replays after release creation; SIGKILL/restart test confirms three persisted keys and retry behavior.
2. **PASS — S1C:** lifecycle test retains the 409 scan refusal after state changes rather than accepting the scan.
3. **PASS — S1C:** day-only change under a used key returns 422 before key conflict.
4. **PASS — S1D:** two Idempotency-Key headers return 422; authorization and replay ordering matrix passed.
5. **PASS — integration:** discovery passed 40 tests in 23.257s, exit 0.

Additional in-memory test harness run via `python3 -` using MutationTests with a temporary Store: accepted a 200-character key containing /+=, advanced day to 2, confirmed stale_time for missing team on day 1 and 404 not_found on day 2. After advancing to day 3, replay returned identical 404 bytes and changed body returned idempotency_key_reuse. Reopened Store contained four records. All assertions passed.
