# Checker review: Stage 1 checkpoint a0145e6

## Verdict: BLOCKED

I independently checked the builder's claimed checkpoint in the shared working tree. The handoff identified the checkpoint, changed scope, test command, and claimed evidence, but the claimed full-suite result was explicitly a failure. The repository is clean at the checkpoint, and `git diff --check` passes; no builder-owned files were changed by this review.

Commands run:

```text
git status --short && git log -1 --oneline && git diff --check
cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v
cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest tests.test_s1b_mutations.MutationTests.test_replay_bytes_refusals_reuse_and_immutable_responses tests.test_s1b_mutations.MutationKillTests.test_acknowledged_mutations_and_retries_survive_sigkill tests.test_s1c_exposures.ExposureTests.test_atomic_lifecycle_and_change_failure_and_replay 'tests.test_s1c_exposures.ExposureTests.test_changes_validation_precedence_and_preserved_scan_deadlines' tests.test_s1d_planning.PlanHTTPTests.test_validation_authorization_and_replay_precedence -v
```

The first command reported clean status, commit `a0145e6`, and no whitespace errors. Both test commands exited 1. The full discovery run reproduced **40 tests, 5 failures**.

## Criterion verdicts

1. **S1B durable refusal/idempotency behavior — BLOCKED.**
   `MutationTests.test_replay_bytes_refusals_reuse_and_immutable_responses` expected the persisted `unknown_release` refusal for the same caller/key/body after a release was later added, but received 200 and accepted the scan. `MutationKillTests.test_acknowledged_mutations_and_retries_survive_sigkill` expected three persisted idempotency records after restart but found two. Reproduce with the focused command above. The implementation does not currently provide the claimed durable refusal/replay behavior.

2. **S1C exposure lifecycle and refusal/replay behavior — BLOCKED.**
   `ExposureTests.test_atomic_lifecycle_and_change_failure_and_replay` expected the persisted unknown-release scan refusal to replay as 409 but received 200 after state changed. Reproduce with the focused command above. This leaves the lifecycle criterion's required refusal persistence and byte-stable replay unverified and failing.

3. **S1C deployment-change validation precedence — BLOCKED.**
   `ExposureTests.test_changes_validation_precedence_and_preserved_scan_deadlines` expected malformed `{"day": 3}` with the already-used key to return 422, but received 409 `idempotency_key_reuse`. Reproduce with the focused command above. The stated body-before-replay/validation precedence is not met by the checked implementation.

4. **S1D plan validation/replay precedence — BLOCKED.**
   `PlanHTTPTests.test_validation_authorization_and_replay_precedence` expected 422 for the malformed request in its precedence matrix, but received 201. Reproduce with the focused command above. The acceptance criterion covering exact validation and precedence therefore lacks passing evidence.

5. **S1B–S1D integrated regression criterion — BLOCKED.**
   The required discovery command fails, so the integrated stage cannot be approved. The five failures above are reproducible; the builder must correct the implementation/tests and rerun the full required suite with exit 0 before resubmission.

The prior `REVIEW-S1B.md`, `REVIEW-S1C.md`, and `REVIEW-S1D.md` notes claim approval from earlier runs, but they do not supersede this review of checkpoint `a0145e6`; the current shared tree and current test results are the evidence for this checkpoint.
