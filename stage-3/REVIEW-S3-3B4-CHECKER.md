# Review S3-3B4 checkpoint — criteria 16 and 17

Implementation under review: `e760814` (`stage-3: record S3-3B4 recovery checkpoint`). Current HEAD at verification was `7f226d7`; its change after `e760814` was review-only, with no implementation or test-file changes.

## Criterion 16 — APPROVED

Requirement: historical summary has `day=as_of` and counts/risk from that day's exposures, using the specified weights.

- Reproduced `cd stage-3 && python3 -m unittest tests.test_s3_3b4_historical_reads -q`: exit 0; 26 tests, `OK`, 13.409s.
- The tests cover historical days 1, 2, and 9, including open, overdue, exploited-open, and risk values. The day-9 fixture advances using a distinct release key.

## Criterion 17 — APPROVED

- The same independently reproduced focused suite passed (26 tests, exit 0). Historical exposure assertions cover filters, ecosystem, deployment, limit/pagination, and cursor behavior on `as_of=8`, including expected rows and `has_more` values.

## Full-suite gate — APPROVED

- Reproduced `cd stage-3 && python3 -m unittest discover -s tests -q` in background to avoid the tool timeout: 228 tests in 119.663s, `OK`, exit 0.

## Scope and repository evidence

- `e760814` contains the implementation and test changes under review. `7f226d7` changed only `stage-3/REVIEW-S3-3B4-CHECKER.md` relative to `e760814`; it did not change implementation or test files.
- `git diff --check e760814..HEAD` produced no whitespace errors.
- At verification start, the working tree was clean. During this checking task, unrelated concurrent changes appeared in `stage-3/exposure_service/http.py` and the untracked `stage-3/tests/test_s3_3b5_deployment_asof.py`; neither was created or modified by this checker. They are outside the S3-3B4 review scope and must be preserved. The tree therefore cannot truthfully be reported clean at this point.

Criteria 16 and 17 have reproduced evidence, and the full-suite gate passed. S3-3B4 evidence is approved; repository scope/cleanliness requires planner resolution of the concurrent files before closure.
