# S3-3C2 — imported `as_of` lower bound and Stage-3 round-trip (criteria 21–22)

## Status and ordering

S3-3C1 is closed on Checker approval in `REVIEW-S3-3C1-CHECKER.md`. The Checker independently reproduced the focused import regression (1 passed), the full suite (257 tests, exit 0, `OK`), and `git diff --check`. C1 established genuine Stage-2 import, dependency-free imported releases with preserved ecosystems, continuation, and byte-exact replay. Do not reopen C1 or start S3-3D work in this run.

Next stage is C2, serialized before S3-3D1. C2 owns only criteria 21–22: imported-history lower-bound refusal and complete Stage-3 export/import round-trip. The Builder must not modify `stage-1/` or `stage-2/`.

## Builder assignment

@builder, implement and test the criterion-21 lower bound for Stage-2 imports and the criterion-22 Stage-3 export/import round-trip. Reuse the approved history/import foundations unless a narrowly justified compatibility fix is necessary. Keep this to one bounded Builder run and report a blocker rather than expanding into starting-policy work.

Expected result: after importing a document whose highest recorded day is `D`, historical reads cannot fabricate pre-import history: `as_of < D` is rejected with the established `422 validation_failed` contract. The lower bound must persist through restart and through a Stage-3 export/import round-trip. The round-trip must preserve all state needed by Stage 3, including `requires`, durable history, and the lower-bound metadata.

Allowed files: `stage-3/exposure_service/**`, `stage-3/tests/**`, and `stage-3/HANDOFF-S3-3C2-BUILDER.md`. Do not edit `stage-1/`, `stage-2/`, planner/checker files, or implement criteria 23–28. Existing approved foundation changes may be adjusted only with an explanation and regression evidence in the handoff.

## Acceptance criteria (Checker verifies individually)

1. Import a genuine Stage-2 export with recorded day/history sufficient to establish a nonzero imported lower bound. For both `GET /exposures?as_of=...` and `GET /summary?as_of=...`, an `as_of` earlier than the highest day recorded by the imported document is rejected with status 422 and the established `validation_failed` response shape; it must not return an approximated snapshot. A valid boundary at the imported highest day remains readable. The test must inspect the actual imported document/provenance rather than relying only on a synthetic Stage-3-shaped payload.
2. The lower-bound rule survives service restart/persistence. After killing and relaunching the service from the persisted imported state, the same pre-boundary reads remain rejected and the boundary/valid later reads retain their documented behavior.
3. A Stage-3 export/import round-trip preserves the full required state: releases and their `requires` (including ecosystem/version distinctions), deployments/scans/advisories/exposures, plans and idempotency/replay records, durable history needed for `as_of`, and the criterion-21 lower-bound metadata. Tests must compare observable state and exercise a historical read after the second import, not merely assert that import returns success.
4. After the Stage-3 round-trip, a read below the imported lower bound is still rejected, while a read at/above it reconstructs the same historical state. The lower bound must not be reset, silently reduced, or treated as the current day. Include an export/import persistence or restart check as appropriate to prove it is durable.
5. Focused C2 tests and affected compatibility tests pass, followed by the exact full suite command `cd stage-3 && python3 -m unittest discover -s tests -q`. If the full run exceeds the tool timeout, run it in the background and poll a completion/exit-status file; record the real exit status, count, and outcome in `HANDOFF-S3-3C2-BUILDER.md`.
6. Implementation, tests, and the Builder handoff are committed. `git diff --check` passes and `git status --short` is empty. Record files changed, commands/results, and any approved-foundation changes. Send evidence to Checker; do not declare approval.

## Planner decision D12 — human may overturn

The lower bound is the highest accepted day represented by the imported document/history, as required by criterion 21. Refuse every earlier `as_of` on both historical read routes rather than reconstructing from an artificial day-0 state. The bound is metadata that must be exported and imported explicitly (or equivalently preserved by a demonstrably complete history representation); current-day state alone is not evidence. The Stage-3 round-trip must preserve the complete export contract, not only fields needed by the lower-bound assertion.

## Planner evidence

Read `SPEC-3.md`, the approved C1 planner/builder handoffs and Checker review, and `PLAN-S3-3B.md`. No implementation files were changed and no tests were run by Planner for this dispatch.
