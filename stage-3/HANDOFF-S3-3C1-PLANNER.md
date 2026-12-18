# S3-3C1 — Stage-2 import compatibility (criteria 19–20)

## Checkpoint and ordering

S3-3B5 is closed on Checker approval in REVIEW-S3-3B5-CHECKER.md (implementation 2771ac0, review 087232f). Criterion 18 is approved; Checker reported 28 focused and 256 full-suite tests passing. Planner read the review and handoff and verified `git status --short` was empty. This also resolves the serialization/clean-tree hold in HANDOFF-S3-3B5-RESUME-PLANNER.md. No tests were run by Planner.

Next stages remain C1 (19–20), C2 (21–22), D1 (23–24), D2 (25), E1 (26–27), E2 (28), each serialized through Builder and Checker. C1 owns import compatibility only; do not advance C2 or starting-policy work in this run.

## Builder assignment

Expected result: demonstrate and, only where necessary, repair compatibility with genuine Stage-2 exported state: no release dependencies, preserved ecosystems, quarter continuation, exact completed-response replay. Source contract: SPEC-3.md criteria 19–20. Existing store migration/defaulting is not itself evidence of end-to-end compatibility.

Allowed files: stage-3/exposure_service/**, stage-3/tests/**, stage-3/HANDOFF-S3-3C1-BUILDER.md. Read stage-2 implementation/tests to produce genuine exports, but do not edit stage-1/, stage-2/, harness, planner or checker files. Changes to approved history foundations must be justified and regression-tested in the handoff. Keep this to one bounded Builder run; report a blocker rather than expanding scope.

## Acceptance criteria (Checker verifies individually)

1. A focused regression suite imports a document actually exported by the unmodified Stage-2 service, not merely a Stage-3 export with fields removed. Test provenance must be inspectable in committed test code/fixtures. Import succeeds through POST /_test/import; fixtures contain no real credentials.
2. Imported releases behave as having no dependencies (normalized/exported `requires` empty or equivalent observable dependency-free behavior); packages preserve their original ecosystem. Cover all four supported ecosystems, including a same-name cross-ecosystem collision, without conflating releases, scan packages or exposures.
3. The imported quarter continues: assert exported day and representative release/advisory/scan/deployment/exposure and existing plan state are retained, then perform a valid later-day Stage-3 mutation/plan flow and verify it builds on imported state rather than resetting it. Preserve carried Stage-1/2 behavior; do not add dependencies to imported releases.
4. A mutation completed by Stage 2 before export replays through Stage 3 with the identical HTTP status and response-body bytes when submitted with the same caller/key/path/body. Include a completed plan response and at least one other mutation; assert replay has no new effects or day advance. Verify changed request with the imported key still produces the established idempotency-key-reuse conflict. Inspect replay records to ensure migration did not rewrite original request/response content.
5. Focused new suite and affected existing compatibility tests pass, followed by `cd stage-3 && python3 -m unittest discover -s tests -q`. Record exact commands, counts, exit status and outcomes in HANDOFF-S3-3C1-BUILDER.md. The full suite exceeds the 120-second tool timeout: start it in background and poll a completion/exit-status file, never infer success from partial output.
6. Implementation/tests/handoff are committed; `git diff --check` passes and `git status --short` is empty. Send evidence to Checker, with files changed and any foundation changes explained. Do not declare approval. Preserve/report unexpected concurrent files, rather than discarding them.

## Decision D11 — human may overturn

Use the checked-in, unchanged stage-2 implementation as the source of compatibility fixtures/exports; tests may launch it in an isolated process or generate committed fixtures with reproducible provenance. Synthetic Stage-3-shaped documents alone cannot establish criterion 19 or byte-exact cross-stage replay. No production changes are required if existing behavior already satisfies all checks. Criterion 21 lower-bound and criterion 22 full-history round-trip closure remain C2 even if existing foundations already support them.

## Planner evidence

Read TASK.md, PLAN-S3-3B.md, S3-3B5 resume/handoff/review, SPEC-3.md import criteria, and store migration/import paths. `git log -5 --oneline` confirms 2771ac0 and 087232f; `git status --short` was empty. A lookup for tests named `*import*` / test_s2a_import.py found no such files (non-gating discovery command exited 2). Only this planner handoff was written; no implementation edits or test runs.
