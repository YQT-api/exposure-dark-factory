# Stage 2B builder handoff

## Commit

`526e62c` — `test: assert ecosystem deployment sort order`

The commit contains the Stage 2B implementation and focused tests together:

- `stage-2/exposure_service/http.py`
- `stage-2/tests/test_s2b_ecosystem_flow.py`
- `stage-2/HANDOFF-S2B-BUILDER.md`

The essential implementation change rejects equivalent-version duplicate releases within the same ecosystem while preserving the first request's version spelling.

## Required checks

- `PYTHONPATH=stage-2 python3 -m unittest discover -s stage-2/tests -q`
  — `Ran 60 tests in 23.745s`, `OK`
- `PYTHONPATH=stage-2 python3 -m py_compile stage-2/exposure_service/*.py`
  — exit 0
- `git diff --check`
  — exit 0

## Acceptance evidence

The focused HTTP tests cover all four ecosystems and omitted `plain`, explicit ecosystem records, same-name isolation, equivalent-version release and scan matching, request spelling preservation, deployment ordering, and filtered exposure pagination. The carried suite covers the remaining Stage 1 compatibility and lifecycle behavior.

The working tree also contains unrelated shared-seat files outside this stage commit: modified `stage-2/REVIEW-S2A-CHECKER.md`, and untracked `stage-2/HANDOFF-S2B-PLANNER.md` and `stage-2/REVIEW-S2B-CHECKER.md`. They are not Stage 2B builder changes.
