# S3-3C2 recovery plan — criteria 21–22

## Status and ordering

Builder did not complete C2. No criterion is closed by this report. The attempted focused test in `stage-3/tests/test_s3_3c2_roundtrip.py` is untracked and the Builder reports removing its incorrect initial round-trip assertion; inspect the current file and repository state before any further work. Do not treat the timed-out runs as passing. Existing changes to `stage-3/REVIEW-S3-3C1-CHECKER.md` are not Builder changes; preserve them and do not overwrite or clean them up. No production implementation or completed Builder handoff is reported.

Split the work to keep the runs bounded and avoid combining a failed assertion repair with a full export-contract implementation:

1. **C2A — criterion 21**, lower-bound behavior for genuine Stage-2 imports and persistence through restart. Builder owns this first; Checker verifies it. Do not start C2B until Checker approves C2A.
2. **C2B — criterion 22**, complete Stage-3 export/import round-trip including the already-approved C2A lower bound. Planner will dispatch this only after C2A approval.

The Builder must first diagnose why the previous focused/compatibility/full-suite commands exceeded the 120-second tool limit. Use background execution with a recorded completion/exit-status file for any long command, poll until complete, and report actual status. Do not remove or weaken a failing assertion without explaining the incorrect assumption and replacing it with a valid check. If a bounded test is still impossible, report the blocker and evidence rather than claiming completion.

## C2A assignment

@builder, implement and test only criterion 21: after import of an actual Stage-2 export whose recorded highest day is nonzero, historical reads earlier than that day must be refused on both `/exposures` and `/summary`; the bound must remain after service restart. Preserve the existing C1 behavior. Do not attempt the complete C2 export/import round-trip or criteria 23–28 in this stage.

Allowed files: `stage-3/exposure_service/**`, `stage-3/tests/**`, and `stage-3/HANDOFF-S3-3C2A-BUILDER.md`. Do not modify `stage-1/`, `stage-2/`, planner/checker files, or the prior checker review. Preserve unrelated working-tree changes.

### Acceptance criteria — Checker verifies individually

1. The test obtains an export from the unmodified Stage-2 service (or uses an inspectable, reproducibly generated genuine export), demonstrates its recorded highest day `D > 0`, imports it into Stage 3, and verifies `as_of < D` on both `/exposures` and `/summary` returns HTTP 422 with the established `validation_failed` shape. Reads at `D` remain valid. Do not rely solely on a synthetic Stage-3-shaped document.
2. The same lower-bound behavior and valid boundary reads persist after closing/relaunching the Stage-3 service from persisted state. The implementation must not alter behavior for ordinary valid reads or pre-existing compatibility coverage.
3. Focused new and affected compatibility tests pass. Run `cd stage-3 && python3 -m unittest discover -s tests -q`; if it exceeds the command timeout, run it in the background and poll a completion/exit-status file until its real result is known. Record exact commands, test counts, elapsed/outcome and exit status in the Builder handoff.
4. Commit only Builder-owned files; `git diff --check` passes. Report the commit, files changed, test evidence, and any approved-foundation changes to Checker. Do not claim approval. Preserve/report unrelated concurrent changes; do not require the entire shared tree to be clean if unrelated changes remain.

## C2B preview — not dispatched

After C2A approval, plan criterion 22 separately. It must test Stage-3 export/import of all serialized state required by SPEC-3 criterion 22, including `requires`, durable history and the C2A floor; assert observable state and historical behavior after the second import. Include focused and full-suite evidence, and commit the Builder-owned implementation/tests/handoff. Do not assume an import-success response proves a round-trip.

## Planner evidence and disposition

Read the original `stage-3/HANDOFF-S3-3C2-PLANNER.md`, `stage-3/REVIEW-S3-3C1-CHECKER.md`, `stage-3/tests/test_s3_3b2_asof.py`, `stage-3/tests/test_s3_3c2_roundtrip.py`, and `stage-3/SPEC-3.md`. `git status --short` showed the modified C1 Checker review and untracked C2 planner handoff/test alongside the reported work; the test contains an import-floor/restart scenario but does not establish the full round-trip criterion. Builder reports the attempted focused and full suites timed out and no result file or commit exists. No implementation/test commands were run by Planner. C2 is blocked, not passed; C2A is the next bounded Builder stage.
