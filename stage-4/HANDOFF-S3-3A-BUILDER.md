# Builder handoff — Stage S3-3A

Stage S3-3A implements plan requirements criteria 9–12.

## Changed files

- `stage-3/exposure_service/planning.py`: validates combined post-upgrade
  requirement state; searches bounded, smallest rule-3-allowed upgrade sets so
  prerequisite upgrades are selected together, including the worked-example
  client and `libz` upgrades.
- `stage-3/tests/test_s3_3a_planning.py`: existing focused planning tests
  retained and used.
- `stage-3/REVIEW-S3-2B-CHECKER.md`: checker review supplied by the prior
  stage and included as requested for this stage commit.
- `stage-3/HANDOFF-S3-3A-BUILDER.md`: this handoff.

## Checks and results

- `cd stage-3 && python3 -m unittest tests.test_s3_3a_planning tests.test_s2c_slot_plans -q`
  — **5 tests passed** (`OK`).
- `cd stage-3 && python3 -m unittest discover -s tests -q`
  — **115 tests passed** (`OK`).

Criteria 9–11 are covered by `combined_requirements_hold` and the grouped
same-day selection: requirements are checked against the merged post-state,
including incoming requirements on upgraded packages, and candidate sets are
validated together rather than sequentially. Criterion 12 is covered by the
rule-3-allowed set search: a 3-slot plan can select both clients and `libz`
when compatible, while a 2-slot budget cannot select that three-upgrade set.

The builder did not modify Stage 1 or Stage 2.
