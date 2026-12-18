# Checker review — Stage 3 Substage 2A follow-up

**Verdict: APPROVED**

Independently reviewed the builder's two changed files and reran the reported checks:

- `cd stage-3 && python3 -m unittest discover -s tests -q` — 112 tests passed.
- `cd stage-3 && python3 -m py_compile exposure_service/*.py` — passed.
- `git diff --check` — passed.

Verified the follow-up findings against `SPEC-3.md`:

- **Criterion 6 (`via` roots): approved.** `via_for` now adds a dependency edge when the required package is present in the deployment, without filtering that edge by whether the installed version satisfies the range. The new regression test deploys `app` requiring `lib` in `[2.0.0, 3.0.0)` with `lib 1.0.0`, and asserts that the exposure for `lib` has `via: ["app"]`.
- **Criterion 3 (malformed requirements): approved for the reported coverage follow-up.** The expanded atomic-validation test checks malformed entries, missing range, duplicate package, invalid package name, more than 10 entries, malformed list, and invalid ranges; it asserts 422 and unchanged exported state.

Changed files match the handoff: `stage-3/exposure_service/exposures.py` and `stage-3/tests/test_s3_2a_contracts.py`. The untracked `SPEC-3.md` and existing review notes are present but are not changes in this follow-up; I did not modify builder code or tests. I changed only this review note.
