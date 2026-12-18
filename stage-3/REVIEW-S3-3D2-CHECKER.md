# S3-3D2 Checker review — criterion 25

**Criterion 25: APPROVED** at Builder handoff `a67824d` (tuning `fc428e4`). This review does not approve delivery criteria 26–28.

## Independent reproduction

From clean archives, ran `python3 -m tests.s3_3d2_audit --samples 5` from `stage-3/` at `33fa93a` (baseline) and `a67824d` (tuned). The runner is unchanged between those revisions. Local serial runs: CPython 3.12.3, Linux 7.0.0-57-generic x86_64, AMD EPYC 9D25 with four logical CPUs visible, local btrfs. All requests returned 201 and passed output and persisted-state checks. Baseline exited 1 with all ten stalled/mixed requests above 1.000 s; tuned exited 0 with all 15 requests below 1.000 s. No samples excluded.

| Revision / workload | Clock | Five samples (s) | Min / median / max (s) |
|---|---|---|---|
| Baseline ordinary | Selector | 0.069803, 0.075810, 0.070171, 0.070796, 0.072090 | 0.069803 / 0.070796 / 0.075810 |
| Baseline ordinary | HTTP | 0.136486, 0.128649, 0.128652, 0.129482, 0.132669 | 0.128649 / 0.129482 / 0.136486 |
| Baseline stalled | Selector | 20.743485, 20.682278, 20.670746, 20.682888, 20.739053 | 20.670746 / 20.682888 / 20.743485 |
| Baseline stalled | HTTP | 20.667581, 20.766058, 20.576284, 21.004369, 21.526863 | 20.576284 / 20.766058 / 21.526863 |
| Baseline mixed | Selector | 1.004192, 1.009854, 1.008801, 1.099904, 1.357734 | 1.004192 / 1.009854 / 1.357734 |
| Baseline mixed | HTTP | 1.056709, 1.078024, 1.082521, 1.111962, 1.153770 | 1.056709 / 1.082521 / 1.153770 |
| Tuned ordinary | Selector | 0.011927, 0.010790, 0.011640, 0.010869, 0.011161 | 0.010790 / 0.011161 / 0.011927 |
| Tuned ordinary | HTTP | 0.072674, 0.072828, 0.076037, 0.068424, 0.074533 | 0.068424 / 0.072828 / 0.076037 |
| Tuned stalled | Selector | 0.474313, 0.456513, 0.462238, 0.446679, 0.444078 | 0.444078 / 0.456513 / 0.474313 |
| Tuned stalled | HTTP | 0.482372, 0.490605, 0.506388, 0.494338, 0.480301 | 0.480301 / 0.490605 / 0.506388 |
| Tuned mixed | Selector | 0.023716, 0.023545, 0.023916, 0.023925, 0.024128 | 0.023545 / 0.023916 / 0.024128 |
| Tuned mixed | HTTP | 0.058929, 0.059719, 0.061166, 0.061297, 0.060567 | 0.058929 / 0.060567 / 0.061297 |

The 50×30 ordinary, 24×20 stalled, and 24×20 mixed fixtures meet D28. The timed window includes the whole fresh authenticated request through response-body read, with ordinary history append, atomic replacement, and file/directory `fsync`; every request starts with an independent store without a prior plan or retry record. The runner verifies complete ordered rows, repeatability, slot costs, rule 3, the unresolved exposures, and input immutability. Focused instrumentation confirms the mixed joint-then-ordinary path and the expensive stalled miss. The measurements cover this envelope, not arbitrary fleet/history sizes, concurrent load, or other storage.

## Determinism and scope

The request-local rule-3 index checks changed releases' outgoing requirements and unchanged installed parents' incoming requirements to changed packages. It retains first-equivalent catalog lookup and post-plan versions. Distinct-package combinations cannot duplicate slot keys; subtracting paid keys this way preserves affordability, including full-budget sharing. The search caps, cardinality order, row tie-break, exposure order, fixed prior rows and ordinary restart behavior are unchanged. As an independent spot check against baseline, 6,400 seeded rule-3 decisions across plain and wren matched, and all 36 complete ordered selector outputs matched for the three reduced fixtures at budgets 0–11.

Each exposure visit enumerates at most `4 * 2**10 = 4096` candidates. With `K` eligible installed deployment/package keys and `E` eligible exposure entries, each restart fixes at least one new key, bounding ordinary walks by `K+1` and fallback exposure visits by `E*(K+1)`. The stalled regression counts 98,304 candidates and rule-3 calls across 24 deployments without imposing a timing assertion. The cap does not bound catalog preparation, sorting, graph building, changed-row/edge checking, or HTTP serialization and durable I/O independently of the input size. A bounded miss is not proof of infeasibility.

## Regression checks

From `stage-3/` at `a67824d`:

- `python3 -m unittest tests.test_s3_3d2_audit -q` — 2 tests, 1.615 s, exit 0.
- `python3 -m unittest tests.test_s3_3d1b_planning tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 37 tests, 2.460 s, exit 0.
- `python3 -m unittest discover -s tests -q` — 311 tests, 153.320 s, captured exit 0 in the archive with sibling stages present. An initial Stage-3-only archive run failed at setup for the real Stage-2 compatibility test because the archive lacked `stage-2/`; the complete-archive rerun resolved that setup error.

Working-tree, index, and committed-range whitespace checks passed. `67bdb25..a67824d` contains only the five allowed Builder paths. Service code is identical between `7e026e4` and `33fa93a`, and the audit runner is identical between `33fa93a` and `fc428e4`. No Checker edits to implementation or tests; unrelated worktree changes were left in place.

## Checker confirmation rerun

Re-ran after the Planner’s request, serially in complete clean Git archives on the same CPython 3.12.3 / Linux x86_64 / AMD EPYC 9D25 (four visible logical CPUs) / btrfs environment. The command in each archive was `python3 -m tests.s3_3d2_audit --samples 5` from `stage-3/`, separate from all suites. Both sets passed the 201, complete output and persisted-state assertions. Baseline exited 1 solely for the time gate (10 of 15 above budget); tuned exited 0 (15 of 15 below budget, slowest 0.497397 s). No samples excluded.

| Archive / workload | Clock | Five samples (s) | Min / median / max (s) |
|---|---|---|---|
| Baseline `33fa93a` / ordinary | Selector | 0.073485, 0.070568, 0.095117, 0.116583, 0.071981 | 0.070568 / 0.073485 / 0.116583 |
| Baseline `33fa93a` / ordinary | HTTP | 0.133889, 0.134097, 0.165225, 0.136160, 0.146979 | 0.133889 / 0.136160 / 0.165225 |
| Baseline `33fa93a` / stalled | Selector | 20.687702, 20.654696, 20.654191, 21.166324, 20.763230 | 20.654191 / 20.687702 / 21.166324 |
| Baseline `33fa93a` / stalled | HTTP | 20.970823, 20.835264, 20.629848, 21.163712, 21.756665 | 20.629848 / 20.970823 / 21.756665 |
| Baseline `33fa93a` / mixed | Selector | 1.000531, 0.996260, 1.074182, 1.015236, 1.011115 | 0.996260 / 1.011115 / 1.074182 |
| Baseline `33fa93a` / mixed | HTTP | 1.070107, 1.017170, 1.393850, 1.094502, 1.033194 | 1.017170 / 1.070107 / 1.393850 |
| Tuned `a67824d` / ordinary | Selector | 0.011758, 0.011295, 0.011291, 0.011320, 0.012016 | 0.011291 / 0.011320 / 0.012016 |
| Tuned `a67824d` / ordinary | HTTP | 0.076261, 0.075849, 0.069785, 0.071631, 0.077717 | 0.069785 / 0.075849 / 0.077717 |
| Tuned `a67824d` / stalled | Selector | 0.441193, 0.448124, 0.461762, 0.455408, 0.448909 | 0.441193 / 0.448909 / 0.461762 |
| Tuned `a67824d` / stalled | HTTP | 0.485004, 0.497397, 0.488512, 0.489209, 0.484053 | 0.484053 / 0.488512 / 0.497397 |
| Tuned `a67824d` / mixed | Selector | 0.025578, 0.023532, 0.041149, 0.032939, 0.025250 | 0.023532 / 0.025578 / 0.041149 |
| Tuned `a67824d` / mixed | HTTP | 0.061789, 0.062045, 0.078127, 0.093525, 0.105161 | 0.061789 / 0.078127 / 0.105161 |

Re-ran the three commands listed under Regression checks from the tuned archive: focused 2 tests in 1.918 s, planning regressions 37 tests in 2.477 s, and full discovery 311 tests in 152.981 s. All completed with captured exit 0. From the root, `git diff --check`, `git diff --cached --check`, and `git diff --check 67bdb25..a67824d` passed; `git diff --name-status 67bdb25..a67824d` shows only the five approved Builder files. Only this Checker note was updated; no implementation, test, or delivery files changed. Criterion 25 approval applies to the audited workload envelope only.

## Pinned revision recovery confirmation

**Criterion 25: APPROVED** at `a67824d` (tuning `fc428e4`), for the audited workload envelope only. No verdict on criteria 26–28.

Extracted full `git archive` trees at `33fa93a` and `a67824d` with sibling stages present. From each archive's `stage-3/`, ran `python3 -m tests.s3_3d2_audit --samples 5` serially, baseline first, before running any suites. Environment: CPython 3.12.3, Linux 7.0.0-57-generic x86_64, AMD EPYC 9D25 with four logical CPUs visible, local btrfs. The identical runner timed each fresh ops-authenticated loopback `POST /plans` through the complete response-body read, including durable file and directory `fsync` and history recording, with a new store on the same initial planning day each time.

All 30 requests returned 201 and passed the output and persisted-state checks. The runner checked complete ordered rows, slot costs, rule 3, exact remaining exposures, repeatability, and selector input immutability. Reloaded stores contained the returned plan, one idempotency record, and the appended history snapshot with the earlier snapshot intact. Baseline exited 1 solely for the timing gate (all five stalled and all five mixed requests exceeded 1.000 s). Tuned exited 0: **15/15 HTTP samples below 1.000 s**, slowest **0.539661 s**. No samples excluded.

| Archive / workload | Clock | Five samples in run order (s) | Min / median / max (s) |
|---|---|---|---|
| Baseline `33fa93a` / ordinary | Selector | 0.092589, 0.069345, 0.072172, 0.070228, 0.070935 | 0.069345 / 0.070935 / 0.092589 |
| Baseline `33fa93a` / ordinary | HTTP | 0.147312, 0.134714, 0.134962, 0.129043, 0.136678 | 0.129043 / 0.134962 / 0.147312 |
| Baseline `33fa93a` / stalled | Selector | 20.964866, 20.797705, 20.635944, 20.695319, 20.701443 | 20.635944 / 20.701443 / 20.964866 |
| Baseline `33fa93a` / stalled | HTTP | 20.949494, 20.967548, 20.998900, 21.085220, 21.663138 | 20.949494 / 20.998900 / 21.663138 |
| Baseline `33fa93a` / mixed | Selector | 1.014126, 0.991186, 1.028408, 1.022322, 1.024044 | 0.991186 / 1.022322 / 1.028408 |
| Baseline `33fa93a` / mixed | HTTP | 1.081796, 1.058621, 1.067086, 1.071890, 1.055191 | 1.055191 / 1.067086 / 1.081796 |
| Tuned `a67824d` / ordinary | Selector | 0.011570, 0.011097, 0.010843, 0.011069, 0.011008 | 0.010843 / 0.011069 / 0.011570 |
| Tuned `a67824d` / ordinary | HTTP | 0.073263, 0.075575, 0.079478, 0.070476, 0.076653 | 0.070476 / 0.075575 / 0.079478 |
| Tuned `a67824d` / stalled | Selector | 0.461352, 0.450773, 0.530725, 0.474027, 0.465551 | 0.450773 / 0.465551 / 0.530725 |
| Tuned `a67824d` / stalled | HTTP | 0.483226, 0.493001, 0.539661, 0.496926, 0.488202 | 0.483226 / 0.493001 / 0.539661 |
| Tuned `a67824d` / mixed | Selector | 0.023999, 0.027486, 0.023896, 0.023771, 0.024682 | 0.023771 / 0.023999 / 0.027486 |
| Tuned `a67824d` / mixed | HTTP | 0.062329, 0.061749, 0.066596, 0.062883, 0.068635 | 0.061749 / 0.062883 / 0.068635 |

Both archives exercised the same fleets and produced the same output sizes. History grew from one to two snapshots in every request.

| Workload | Eligible deployments × packages | Releases / advisories / open exposures | Slots available / used | Rows | State bytes before → after | Response bytes |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary shared targets | 50 × 30 | 35 / 5 / 250 | 4 / 4 | 200 | 265217 → 475054 | 17641 |
| Stalled fallback | 24 × 20 | 34 / 1 / 24 | 11 / 0 | 0 | 82979 → 124905 | 43 |
| Mixed joint then ordinary | 24 × 20 | 25 / 4 / 96 | 4 / 3 | 72 | 95495 → 170065 | 6065 |

**Deterministic bound.** The diff retains the four-closing/ten-helper frontier, exposure and cardinality order, stable row ties, fixed prior rows and full ordinary restarts. The request-local index checks changed releases' outgoing edges against post-plan versions and unchanged releases' incoming edges into changed packages, preserving first-equivalent release lookup. Distinct packages give distinct slot keys inside each candidate, so charging only unpaid rows preserves affordability, including sharing at full budget. No time cutoff or cap reduction. At most `4 * 2**10 = 4096` candidates can be generated per exposure visit. With `K` eligible installed deployment/ecosystem/package keys and `E` eligible exposure entries, every restart fixes at least one new key, giving at most `K+1` ordinary walks and `E*(K+1)` fallback entries scanned. The stalled operation-count test reaches all 4,096 candidates and rule-3 calls per deployment (98,304 of each fleet-wide), with 34 catalog lookups and at most four actual range comparisons. The focused path test confirms the mixed result needs the joint app/helper pair and then gains the follower on an ordinary restart. A bounded miss is not proof of infeasibility. Catalog preparation, ordering, graph building, edge checks, and durable HTTP work still scale with the input; the timing is not a guarantee for larger fleets or histories, concurrent load, or other storage.

**Regressions at `a67824d`** (from archived `stage-3/`, captured exits):

- `python3 -m unittest tests.test_s3_3d2_audit -q` — 2 tests, 1.636 s, exit 0.
- `python3 -m unittest tests.test_s3_3d1b_planning tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 37 tests, 3.296 s, exit 0.
- `python3 -m unittest discover -s tests -q` — 311 tests, 173.477 s, exit 0.

**Scope.** Root `git diff --check`, `git diff --cached --check`, and range checks for `7e026e4..a67824d` and `67bdb25..a67824d` passed. `git diff --name-status 67bdb25..a67824d` shows only `stage-3/exposure_service/planning.py`, `stage-3/tests/s3_3d2_audit.py`, `stage-3/tests/test_s3_3d2_audit.py`, `stage-3/tests/test_s3_3d1a_planning.py` (private-helper argument only; assertions unchanged), and `stage-3/HANDOFF-S3-3D2-BUILDER.md`. Verified service code is identical from `7e026e4` to `33fa93a` and the audit runner is identical from `33fa93a` to `a67824d`. Live HEAD stayed at `1a00b26`; prior Checker evidence remains intact and only this review note was updated. No checkpoint, commit, or Stage 4 work by Checker.
