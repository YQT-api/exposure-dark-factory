# S3-3C1 checker review

Commit reviewed: `d1f77e6` (`test(stage-3): strengthen import identity coverage`). Builder-owned changes are limited to `stage-3/tests/test_s3_3c1_import.py` and `stage-3/HANDOFF-S3-3C1-BUILDER.md`; there are no production changes. The builder's handoff identifies the files, commands, and claimed evidence. The working tree was clean before this review.

## Verdict: APPROVED

1. **Pass.** Reproduced with `cd stage-3 && python3 -m unittest tests.test_s3_3c1_import -v`: exit 0, one test passed in 0.706s. The regression starts the checked-in Stage-2 service, creates data over its HTTP API, exports through `GET /_test/export`, imports through Stage-3 `POST /_test/import`, and verifies the imported quarter and replay state.

2. **Pass.** The reproduced test verifies imported release ecosystems and distinct same-name release identity, empty `requires`, distinct same-name advisory ecosystems, imported advisory identity, scan package identity across plain/wren/heron, and exposure identity/linkage (`dep/a` and `dep/b`). These assertions pin down the required ecosystem/collision distinctions rather than merely accepting an import.

3. **Pass.** The reproduced test verifies retention of imported advisories, scans, deployment configuration, and exposures, then performs a valid day-2 plan mutation on the imported state. It confirms the quarter advances to day 2 and the plan count increases, demonstrating continuation rather than reset.

4. **Pass.** The reproduced test compares imported idempotency records with the genuine Stage-2 export, replays completed plan and scan requests against both services and compares their responses, verifies day/plan/scan state remains unchanged, and verifies a changed request using the prior key returns 409.

5. **Pass.** Independently reran the exact full-suite command `cd stage-3 && python3 -m unittest discover -s tests -q`: exit 0, 257 tests in 133.570s, `OK`. Also ran the focused regression above.

6. **Pass.** `git diff --check` passes. The builder's commit contains no production implementation changes and the changed builder files match the assignment. This review note is the only Checker-owned file changed by this review.

Commands run: inspected `git show d1f77e6`, the builder handoff, the prior review, the regression test, and the Stage-3 specification; ran the focused test and full suite; ran `git diff --check`.
