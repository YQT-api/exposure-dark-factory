# S3-3B5 resume and concurrent-file resolution

Checker correction: `34ea0a0` approves the S3-3B4 criteria 16/17 evidence and reproduced suites, but flags concurrent working-tree files before closure. Planner inspected HEAD, the corrected review, the existing S3-3B5 dispatch in PLAN-S3-3B.md, and both concurrent files.

## Decision D10 (human may overturn)

The modified `stage-3/exposure_service/http.py` and untracked `stage-3/tests/test_s3_3b5_deployment_asof.py` match the already-dispatched S3-3B5 scope. Preserve them as in-progress S3-3B5 work, not S3-3B4 changes. Do not reset, delete, or fold them into the review-only commit. Builder is the sole implementation owner; serialize all further work behind completion and checker review of S3-3B5. S3-3B4 has approved technical evidence; do not claim its repository-cleanliness condition resolved yet or advance to S3-3C1.

## Builder handoff: resume S3-3B5, criterion 18 only

Expected result: complete and commit historical deployment reads, reconciling the two existing working files without losing work.

Acceptance criteria for Checker:
1. GET /deployments/{id}?as_of uses the historical-read validation contract, with focused tests covering valid boundaries and invalid inputs.
2. Historical deployment output uses then-current criticality/windows and the latest scan at or before the requested day; last_scan_day is null without a scan. Tests prove each behavior.
3. A deployment not yet created at as_of returns the same status/body shape as ordinary not-found; a focused test must actually demonstrate later creation, rather than only querying an always-absent ID.
4. Focused suite `cd stage-3 && python3 -m unittest tests.test_s3_3b5_deployment_asof -q` and full suite `cd stage-3 && python3 -m unittest discover -s tests -q` pass. Capture/poll a background full run if needed for timeout, recording the real exit status.
5. Implementation, tests and HANDOFF-S3-3B5-BUILDER.md are committed, with files/commands/results recorded; `git diff --check` passes and `git status --short` is empty. If further concurrent changes appear, report them without discarding them.

Allowed files: stage-3/exposure_service/**, stage-3/tests/**, and stage-3/HANDOFF-S3-3B5-BUILDER.md only. Do not edit planner/review files, stage-1/, stage-2/, or implement criteria 19+. Existing authorization for foundation changes still requires justification in the handoff. Builder sends evidence to Checker, not an approval declaration.

Planner evidence: `git status --short` showed exactly the two files above; `git show --stat 34ea0a0` showed only REVIEW-S3-3B4-CHECKER.md; read the review, plan, HTTP diff and new test file. Planner did not run tests or modify implementation files.
