# S3-3A complete handoff evidence — criteria 9–12

## Verified checkpoint

Implementation and regression tests verified at commit `325e2f9` (`S3-3A recovery checkpoint`). The checkpoint contains the S3-3A planning changes, tests, and recovery handoff/review. This handoff adds evidence only; it does not re-implement criteria 9–12.

The existing independent checker approval is `stage-3/REVIEW-S3-3A-FIX-CHECKER.md` (APPROVED). Its recorded checks include the focused and full suites and independent reproduction of the worked-example probe.

## Focused regression suite

Command (from repository root):

```sh
cd stage-3 && python3 -m unittest tests.test_s3_3a_planning tests.test_s2c_slot_plans -q
```

Complete output:

```text
----------------------------------------------------------------------
Ran 7 tests in 0.007s

OK
```

Exit status: 0.

## Full suite

Command (from repository root):

```sh
cd stage-3 && python3 -m unittest discover -s tests -q
```

Complete output:

```text
----------------------------------------------------------------------
Ran 117 tests in 51.265s

OK
```

Exit status: 0.

## Worked-example result

As independently reproduced in `REVIEW-S3-3A-FIX-CHECKER.md`, for the specified deployment and releases:

- With 3 slots, the selection includes `api 2.0.0`, `libz 1.1.0`, and `worker 2.0.0` together.
- With 2 slots, the selection is empty.
- The combined requirements check accepts the three-upgrade result.

## Criteria evidence (9–12)

The following evidence is tied to the independent approval in `stage-3/REVIEW-S3-3A-FIX-CHECKER.md`; the checker records approval and details of the probes, rather than this builder claiming independent approval:

9. **Approved (fix scope):** `combined_requirements_hold` checks requirements of upgraded packages and incoming requirements on upgraded packages from unchanged packages. The checker records the regression suite passing.
10. **Approved (fix scope):** Non-exposure dependency upgrades may participate as prerequisites, while zero-benefit groups are excluded from independent ranking. The checker independently reproduced the required 3-slot worked-example plan.
11. **Approved (fix scope):** Accumulated combined upgrade unions are validated before commitment. The checker independently ran an invalid-union probe and records that only the valid app result was returned and accepted.
12. **Approved:** The checker independently reproduced the required three-upgrade result at 3 slots and no plan at 2 slots; regression coverage includes both.

Files changed for this handoff: `stage-3/HANDOFF-S3-3A-COMPLETE.md` only.

NEXT: checker
