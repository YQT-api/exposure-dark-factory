# Stage 2B checker review

Verdict: **APPROVED**

Checked commit `ae3a8fd34c90e9cc9e633140b960b79e51251940` and the shared working tree. The commit contains the claimed Stage 2B implementation, focused tests, and builder handoff:

- `stage-2/exposure_service/http.py`
- `stage-2/tests/test_s2b_ecosystem_flow.py`
- `stage-2/HANDOFF-S2B-BUILDER.md`

The only remaining working-tree files are the reported shared-seat artifacts (`stage-2/REVIEW-S2A-CHECKER.md`, `stage-2/HANDOFF-S2B-PLANNER.md`, and this review note); no Stage 2B implementation or test file is dirty.

## Criteria

1. **PASS.** `deployment_object` sorts packages by `(ecosystem, package)`. Reproduced by the focused HTTP test with all four ecosystems submitted in reverse order; output is string-sorted by ecosystem and retains distinct same-name package identities.

2. **PASS.** The exposure query permits `ecosystem` alongside the existing deployment, limit, and cursor parameters, validates only `plain`, `wren`, `heron`, and `crane`, and applies the filter with pagination/cursor behavior. Focused test reproduced valid plain filtering, invalid ecosystem status `422` with `validation_failed`, and a filtered cursor request.

3. **PASS.** Ecosystem-specific version validation/comparison is used for releases, advisory ranges, scans, and exposure matching, including the 64-character bound. Focused tests reproduced equivalent-version duplicate release rejection and equivalent-version scan/exposure matching; the carried suite exercises the broader validation and range behavior.

4. **PASS.** Focused tests reproduced request spelling preservation for release, deployment scan package, and exposure output. The implementation retains advisory range text and does not emit normalized parsed tuples.

5. **PASS.** Omitted ecosystem is stored and emitted as explicit `plain`; focused tests verify explicit ecosystem fields on releases, advisories, deployment packages, and exposures.

6. **PASS.** Focused tests verify same package names are isolated by ecosystem and that a scan in `wren` cannot use a `plain` release (`409 unknown_release`).

7. **PASS.** The carried Stage 1 compatibility/lifecycle, auth, idempotency, persistence, and retry tests remain passing.

## Independently reproduced commands

- `PYTHONPATH=stage-2 python3 -m unittest discover -s stage-2/tests -q` — 60 tests, all passed.
- `PYTHONPATH=stage-2 python3 -m py_compile stage-2/exposure_service/*.py` — passed.
- `git diff --check` — passed.
- `git show --stat ae3a8fd34c90e9cc9e633140b960b79e51251940` — verified all three claimed commit files.
- `git status --short` — confirmed only the reported shared-seat artifacts remain outside the Stage 2B commit.

Note: the committed handoff text contains an older short commit label (`526e62c`), but the builder's room handoff names the full current commit hash, and that hash was independently verified as containing the implementation and tests. This documentation inconsistency does not affect reproducibility from the verified commit.
