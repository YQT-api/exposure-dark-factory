# S3-3A blocker-fix checker review

**APPROVED** — the previously reported planner blockers are fixed and regression-covered.

## Independent checks

- `git status --short`: only `stage-3/exposure_service/planning.py`, `stage-3/tests/test_s3_3a_planning.py` and the builder handoff are changed/untracked; no files outside Stage 3 changed.
- `cd stage-3 && python3 -m unittest tests.test_s3_3a_planning tests.test_s2c_slot_plans -q` — 7 tests passed.
- `cd stage-3 && python3 -m unittest discover -s tests -q` — 117 tests passed.
- Reproduced worked-example probe: selector returns api 2.0.0, libz 1.1.0 and worker 2.0.0 with 3 slots; returns `[]` with 2 slots; combined requirement check accepts the triple.
- Reproduced invalid-union probe: selector returns app only, and combined requirement check accepts its result (does not return the invalid app+lib union).

## Criteria

9. **APPROVED (fix scope).** `combined_requirements_hold` checks upgraded packages' requirements and only incoming edges to changed packages for unchanged packages. The regression suite passes.
10. **APPROVED (fix scope).** Non-exposure dependency upgrades may participate in prerequisites; zero-benefit groups are excluded from independent ranking. Worked-example selector reproduces required plan at 3 slots.
11. **APPROVED (fix scope).** Accumulated combined upgrade unions are validated before commitment. Invalid-union probe returns only a valid result.
12. **APPROVED.** Worked example returns the required triple at 3 slots and no plan at 2 slots, independently reproduced; regression covers both.

Files changed by checker: `stage-3/REVIEW-S3-3A-FIX-CHECKER.md` only.
