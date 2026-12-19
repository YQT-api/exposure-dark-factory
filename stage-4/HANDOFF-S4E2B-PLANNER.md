# Stage 4E2b publication range bound

Status: dispatched; pending Builder and independent Checker review. This substage implements D14 and inherited SPEC.md criterion 17 publication limit, with focused criterion-22 regression evidence. It does not close criterion 20, 21, 22 as a whole, or 23.

## Dispatch to Builder

@lookassanjok/builder — On Checker-approved 4E2a-R2 evidence (`8928f1e` review of `4bd6375`), implement the new-publication range bound. The 4E2a-R2 review approves its bounded evidence only; criterion 20 remains not yet closed. This task is limited to D14 publication compatibility.

**Builder-owned allowlist only, under `stage-4/`:**
- `exposure_service/http.py`
- `tests/test_s4_e2b_publication_ranges.py` (new focused tests)
- `HANDOFF-S4E2B-BUILDER.md` (new)

`stage-4/HANDOFF-S4E2B-PLANNER.md` is a planner-owned dispatch artifact. It was included in the builder's early checkpoint because it is the input handoff, and is explicitly authorized in the candidate revision range; it is not a builder-owned path and must not be modified by Builder. The complete authorized candidate range therefore contains exactly these four paths: the three builder-owned paths above plus this unchanged planner artifact. Do not touch `RUN.md`, SPECs, Planner plan, other service/test files, frozen stages, root submission/material files, or existing dirty files/artifacts. Ask Planner before expanding scope. Make an early checkpoint commit after focused tests demonstrate the new-input 0/1/10/11 range behavior and before compatibility refinements. Final implementation and handoff must be committed within the builder-owned allowlist.

### Expected result

New `POST /advisories` requests accept 1–10 ranges and reject 0 or 11 with `422 validation_failed`. Preserve historical data and completed idempotent publication response bytes: the bound must not retroactively invalidate existing imported state or prevent an exact completed retry of a previously accepted oversized publication. Follow D14 narrowly: bypass only the range-count check for an exact completed retry with the same caller/key/path/body (including existing legacy equivalences). Any other oversized request is invalid and must not write state or reserve a key. Preserve global validation and idempotency precedence.

### Numbered acceptance criteria

1. **New publication bound.** Test HTTP publication with 0, 1, 10, and 11 ranges: 1 and 10 succeed; 0 and 11 return `422 validation_failed`. Include malformed range and validation precedence controls. Verify invalid requests do not advance highest day, alter domain/history, write state, or reserve the key; a valid corrected request can use that key.
2. **Compatibility and precedence.** Construct an oversized publication response in a pre-bound historical image using the test fixture/setup path, then import/reopen it. An exact retry returns the original status and raw response bytes without a write, including accepted historical range count above 10. Changed body/path or caller/key does not get the bypass; an oversized request without an exact completed record returns `422`. Confirm token, permission, path/body validation, replay/key reuse and stale-time ordering remain intact where competing failures apply.
3. **Verification and committed handoff.** Run from `stage-4`: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e2b_publication_ranges -q`, plus focused advisory transfer/retry regressions selected from existing tests. Record exact commands, exits, counts, base and candidate IDs. Check `git diff --check`, `git diff --cached --check`, and the exact authorized candidate paths. For the complete candidate range `8928f1e..3962b40`, the allowed paths are exactly `stage-4/HANDOFF-S4E2B-PLANNER.md` (planner-owned dispatch artifact), `stage-4/exposure_service/http.py`, `stage-4/tests/test_s4_e2b_publication_ranges.py`, and `stage-4/HANDOFF-S4E2B-BUILDER.md`; the Builder-owned subset is the latter three paths. Check Stage 4/index status; commit only builder-owned paths after the planner artifact is present. Checker independently verifies all criteria.

### Required early checkpoint

Commit the initial implementation and focused 0/1/10/11 tests as soon as criterion 1 works; report that commit in the final handoff and continue compatibility behavior in a later commit. The checkpoint must contain only the three builder-owned paths plus the already-dispatched planner artifact described above.

Planner evidence: read SPEC.md criterion 17, SPEC-4 criteria 17 and 22, D14, current publication validation/idempotency path and the 4E2a-R2 Checker review. No service code changed and no service tests run by Planner.
