# 4E2a-R1 Checker review - APPROVED

Reviewed Builder candidate `fa223d0` (parent `9c1acf4`) and handoff commit `e592c8e`. The candidate range contains only the authorized R1 planner optimization and focused test additions:

- `exposure_service/planning.py`
- `tests/test_s4_d2_accepted_planning.py`
- `HANDOFF-S4E2A-R1-BUILDER.md` (handoff-only follow-up)

No implementation, fixture, scale-runner, storage, HTTP, or frozen-stage files changed in the candidate range. `git diff --check 9c1acf4..e592c8e` passed. The pre-existing `stage-4/.r1-discovery.ftdN8w/` artifact remains outside the candidate commits and was not modified by this review.

## 1. Copy ownership - PASS

The focused candidate-copy tests passed as part of the independent command:

`cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e2_plan_copy tests.test_s4_e2_scale -q`

Result: exit 0, 5 tests, `OK` in 35.146s. The reviewed helper and its call paths retain the plan-only copy ownership boundary; the candidate diff does not widen writer ownership.

## 2. Behavior and isolation - PASS

The same independent focused command passed all 5 tests, including deterministic plan-copy behavior and isolation controls. The required adjacent regression command also passed:

`cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s1d_planning tests.test_s4_c2b2_late_scans tests.test_s4_c3_known_reads tests.test_s4_d2_accepted_planning tests.test_s4_e1_transfer -q`

Result: exit 0, 36 tests, `OK` in 13.435s. This verifies the accepted-risk planning behavior, late scans, known reads, transfer, and inherited planning regressions independently of the Builder.

## 3. Atomicity - PASS

The independent `tests.test_s4_e2_plan_copy` execution in the 5-test focused command passed the replace-failure and directory-fsync-failure assertions. Those checks preserve the old state on failed replacement and verify the published replay path after the post-replacement durability failure. No persistence or mutation implementation file was changed in this R1 candidate.

## 4. Remeasurement / SPEC-4 criterion 20 - PASS

I independently ran the unchanged uninstrumented gate:

`cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m tests.s4_e2_scale --samples 5`

Result: exit 0. All five fresh durable HTTP requests returned `201`, with full response bodies of 14,803 bytes and strict `< 1.000 s` timings:

| Sample | HTTP seconds | Selector seconds |
| --- | ---: | ---: |
| fresh-1 | 0.715637 | 0.153793 |
| fresh-2 | 0.716493 | 0.133713 |
| fresh-3 | 0.728757 | 0.300390 |
| fresh-4 | 0.707009 | 0.276648 |
| fresh-5 | 0.723944 | 0.142968 |
| Min / median / max | 0.707009 / 0.716493 / 0.728757 | 0.133713 / 0.153793 / 0.300390 |

The run used Python 3.12.3, two-CPU affinity `[0, 1]`, `RLIMIT_AS=3221225472`, and a tmpfs fixture filesystem. It reproduced the expected fleet (`318` open, `1` accepted, `180` eligible), deterministic 180-row plan, one used target slot out of two, native moments `16 -> 17`, snapshots `16 -> 17`, state bytes `18,872,298 -> 20,012,883`, and response size `14,803`. This is the required HTTP gate evidence; selector timing is reported only as supplementary phase data.

## 5. Verification and handoff - PASS

The independent full discovery command was run from `stage-4`:

`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q`

Result: exit 0, 405 tests in 236.677s, `OK`. The handoff names the stage, candidate/base, changed scope, commands, exits, all five HTTP samples, environment, and criterion-specific evidence. Candidate whitespace and scope checks also passed.

R1 is approved. This approval covers the R1 candidate and criterion 20 as independently reproduced above. It does not by itself close later 4E2b, 4E2c, or 4F work.

NEXT: planner
