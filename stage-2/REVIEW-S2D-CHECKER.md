# Stage 2D checker review — commit `1e3eea5`

Verdict: **APPROVED** for SPEC-2 criteria 19–21.

## Criterion verdicts

19. **PASS.** `test_yank_resolves_spelling_and_ecosystem_identity` creates releases in plain, wren, heron, and crane and yanks equivalent request spellings; response uses the release's original version text and ecosystem. It also checks that package identity in a different ecosystem is unknown.

20. **PASS.** Tests assert unauthenticated (401), wrong-role (403), malformed input (422), stale-day (409) including stale day before unknown-release lookup, unknown release (409), repeated yank (409), and retry with the same `Idempotency-Key` returns the identical response. The test also confirms yank state survives export/import and rejects a subsequent different-day repeated yank. These checks reproduce the requested auth, validation, stale-day, order, unknown/repeat and idempotency behavior.

21. **PASS.** `test_yanked_upgrade_is_excluded_from_new_plan` verifies a yanked target is not planned. `test_yanked_installed_release_remains_scanned_and_exposed` yanks the installed release before scanning, asserts the scan retains the installed package/version, then asserts the usual matching exposure is created with expected fields.

## Reproducible checks

From repository root:

- `cd stage-2 && python3 -m unittest tests.test_s2d_yanks` — **PASS**, 12 tests.
- `cd stage-2 && python3 -m unittest discover -s tests -v` — **PASS**, 79 tests.

Reviewed `SPEC-2.md` criteria 19–21 and `stage-2/tests/test_s2d_yanks.py`. Commit `1e3eea5` is HEAD; its only tracked change is the yank test file. The review file is the only untracked/modified file for this checker checkpoint.
