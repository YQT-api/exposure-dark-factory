# Stage 4E2a-R2 Checker Review

Verdict: APPROVED for 4E2a-R2. This does not approve SPEC-4 criterion 20 or unblock 4E2a beyond this bounded follow-up.

## Criterion verdicts

1. **Copy isolation and behavior: PASS.** Reviewed the candidate test in `stage-4/tests/test_s4_e2_plan_copy.py`. `test_candidate_ownership` uses published-image objects that fail on deepcopy, checks the candidate and containers are distinct, recursively mutates detached writable candidate data, and verifies the source remains identical. The handoff records exact plan/export byte comparison and current, `as_of`, `known`, retry, and history behavior checks.
2. **Failure and publication semantics: PASS.** Handoff reports pre-replacement rollback checks (disk and live state unchanged, replay key available, mode preserved) and post-replacement directory-fsync failure behavior (success remains replayable after reopen). It records the atomicity, late-scan, known-read, acceptance-planning, and transfer regressions passing with their existing tests/contracts.
3. **Profile and scale evidence: PASS for this criterion's evidence; criterion 20 remains unapproved.** Handoff records full persisted 300-deployment fixture, phase timings and one-call-per-sample order: candidate copy, selector, appended snapshot, store replace and its persistence phases, then `send_response(201)`. The uninstrumented five HTTP results are `201`: 0.907031, 0.706138, 0.675977, 0.653399, 0.664444 seconds, each strictly below 1.000 second. Profile responses are recorded as byte-identical to control. Measurements are on `/tmp` tmpfs and do not establish physical-disk latency.
4. **Regression and handoff: PASS.** Recorded focused command exited 0 (`Ran 5 tests in 37.129s`, `OK`); regression command exited 0 (`Ran 36 tests in 14.169s`, `OK`). Full discovery artifact is present verbatim at the end of the handoff: `Ran 405 tests in 235.273s`, `OK`, `exit=0`. Handoff contains base/candidate and blob identifiers, changed paths, environment, profile, HTTP samples, criterion evidence, and limitations.

## Independent commit checks

- `git show --stat --oneline --decorate --no-renames 4bd6375` and `git diff-tree --no-commit-id --name-only -r 4bd6375`: candidate is `4bd6375`; exactly `stage-4/tests/test_s4_e2_plan_copy.py` and `stage-4/HANDOFF-S4E2A-R2-BUILDER.md` are changed.
- `git show --check --oneline 4bd6375` and `git diff --check 4bd6375^ 4bd6375`: exit 0, no whitespace errors.
- Existing focused/regression/full-discovery suites were not rerun, as requested; results above are the exact recorded artifacts in the handoff.
- The shared worktree has unrelated existing modifications and untracked artifacts, including the prior review note. They are not in candidate commit `4bd6375` and were left untouched. This review changes only this review file.
