# Stage 2C follow-up — explicit plain ecosystem output

## Scope and ownership reconciliation

This follow-up resolves the four legacy expected-output failures caused by the
Stage 2C implementation's explicit ecosystem contract. The complete builder
change set relevant to Stage 2C is:

- `stage-2/exposure_service/planning.py` — Stage 2C implementation; every
  selected upgrade now contains `ecosystem`, including `"plain"`.
- `stage-2/tests/test_s2c_slot_plans.py` — Stage 2C acceptance/regression tests;
  verifies shared-ecosystem selection, distinct plain deployment slots, and
  the shared target preference scenario.
- `stage-2/tests/test_s1d_planning.py` — this follow-up only; four legacy
  expected output dictionaries now include `"ecosystem": "plain"`. No test
  logic or implementation behavior was weakened.
- `stage-2/HANDOFF-S2C-BUILDER.md` — prior S2C builder handoff, updated to
  record the compatibility follow-up.
- `stage-2/HANDOFF-S2C-PLAIN-ECOSYSTEM-FIX.md` — this complete follow-up
  handoff.

`stage-2/REVIEW-S2C-CHECKER.md` is a checker review artifact and is not a
builder change; it is listed here to make the shared-tree scope explicit.

## Acceptance evidence

- Criterion 17: `tests.test_s2c_slot_plans` passes. It verifies that shared
  ecosystems consume one slot for a common target, while plain packages use
  individual deployment slots; all returned plans, including plain plans,
  carry the expected ecosystem field.
- Criterion 18: `tests.test_s2c_slot_plans` passes. The differing-fix fixture
  verifies that the common `3.0` target across deployments beats separate
  per-deployment fixes under one slot.
- Legacy compatibility: the full test suite passes after the four expected
  plain outputs were updated to match the explicit output contract.

## Checks run

- `cd stage-2 && python3 -m unittest tests.test_s2c_slot_plans` — exit 0;
  2 tests, OK.
- `cd stage-2 && python3 -m unittest discover -s tests` — exit 0;
  62 tests, OK.
- `git diff --check` — exit 0; no whitespace errors.
